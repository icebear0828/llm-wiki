from __future__ import annotations

import logging
import signal
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

import typer

from llmwiki.cli_commands._common import console


def _build_rag_indexer(vault: object) -> object | None:
    """Build and return a started IndexerService driving the hybrid index, or
    None if RAG is disabled in gateway config or initialization fails.

    Cold-start: if Chroma is empty, do a one-shot reindex_all() so the daemon
    starts useful immediately. Failures here must NOT abort the daemon — the
    fastembed model download or Chroma init can fail and the rest of the
    watcher pipeline should still run.
    """
    try:
        from llmwiki.gateway.config import GatewayConfig
        from llmwiki.rag.index import WikiIndex
        from llmwiki.rag.indexer_service import IndexerService
        from llmwiki.vault import Vault as _Vault
    except ImportError as e:
        console.print(f"[yellow]rag indexer disabled:[/yellow] {e}")
        return None

    assert isinstance(vault, _Vault)
    cfg = GatewayConfig.load(vault.root)
    if not cfg.rag_enabled:
        return None

    try:
        index = WikiIndex(vault)
        if int(index.stats().get("count", 0)) == 0:
            n = index.reindex_all()
            console.print(f"[cyan]rag cold-start reindex:[/cyan] {n} notes")
        service = IndexerService(vault, index)
        service.start()
        console.print("[green]rag indexer started[/green]")
        return service
    except Exception as e:
        console.print(f"[yellow]rag indexer init failed:[/yellow] {e}")
        return None


def _configure_daemon_logging(vault_root: Path) -> Path:
    log_dir = vault_root / ".llmwiki" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / "daemon.log"
    logger = logging.getLogger("llmwiki")
    logger.setLevel(logging.INFO)
    for handler in logger.handlers:
        if getattr(handler, "_llmwiki_daemon_log_path", None) == str(log_path):
            return log_path
    handler = RotatingFileHandler(
        log_path,
        maxBytes=5 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
    )
    setattr(handler, "_llmwiki_daemon_log_path", str(log_path))
    logger.addHandler(handler)
    return log_path


def daemon(
    vault_path: Path | None = typer.Option(None, "--vault", help="Vault root"),
) -> None:
    try:
        from llmwiki.config import Config
        from llmwiki.git_autopilot import GitAutopilot  # type: ignore[import-not-found]
        from llmwiki.label_watcher import LabelWatcher  # type: ignore[import-not-found]
        from llmwiki.vault import Vault  # type: ignore[import-not-found]
    except ImportError as e:
        console.print(f"[red]missing module:[/red] {e}")
        console.print("[yellow]Run after #2/#3 merged.[/yellow]")
        raise typer.Exit(code=1) from e

    cfg = Config.load(vault_path)
    vault = Vault(cfg.vault_root)  # type: ignore[call-arg]

    im_config = None
    try:
        from llmwiki.im.config import ImConfig

        im_config = ImConfig.load(cfg.vault_root)
    except FileNotFoundError:
        im_config = None
    except ImportError:
        im_config = None

    watcher = LabelWatcher(vault, im_config=im_config)  # type: ignore[call-arg]
    try:
        from llmwiki.autopilot_config import AutopilotConfig

        autopilot_cfg = AutopilotConfig.load(cfg.vault_root)
    except (ImportError, FileNotFoundError, ValueError):
        autopilot_cfg = None
    autopilot = GitAutopilot(  # type: ignore[call-arg]
        vault,
        debounce_seconds=cfg.debounce_seconds,
        autopilot_cfg=autopilot_cfg,
    )
    log_path = _configure_daemon_logging(vault.root)
    logging.getLogger(__name__).info("daemon starting vault=%s", vault.root)

    import threading

    shutdown = threading.Event()
    rag_indexer: object | None = None

    def _stop(*_: object) -> None:
        console.print("[yellow]stopping...[/yellow]")
        try:
            watcher.stop()
        except Exception:
            pass
        try:
            autopilot.stop()
        except Exception:
            pass
        if rag_indexer is not None:
            try:
                rag_indexer.stop()  # type: ignore[attr-defined]
            except Exception:
                pass
        shutdown.set()

    # Install handlers BEFORE _build_rag_indexer (which can block 30-90s on
    # fastembed model download during cold start). The closure reads
    # rag_indexer at signal-delivery time, so the late assignment below is
    # observed correctly.
    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    rag_indexer = _build_rag_indexer(vault)
    watcher.start()
    autopilot.start()
    console.print(f"[green]daemon running[/green] vault={cfg.vault_root}")
    console.print(f"[dim]logs[/dim] {log_path.relative_to(vault.root)}")
    # Don't use signal.pause(): SIGCHLD from subprocesses would wake it and
    # let the function return. An Event only set by SIGINT/SIGTERM is correct.
    shutdown.wait()
    sys.exit(0)


def register(app: typer.Typer) -> None:
    app.command()(daemon)
