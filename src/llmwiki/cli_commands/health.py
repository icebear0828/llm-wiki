from __future__ import annotations

import json
import subprocess
from datetime import datetime, timezone
from errno import ELOOP
from pathlib import Path

import typer
from rich.table import Table

from llmwiki.cli_commands._common import console, discover_vault_root


def _iter_note_paths(root: Path, subdir: str) -> list[Path]:
    base = root / subdir
    if not base.is_dir():
        return []
    return sorted(base.rglob("*.md"))


def _agent_docs_check(root: Path) -> dict[str, object]:
    names = ("AGENTS.md", "CLAUDE.md", "GEMINI.md")
    missing: list[str] = []
    resolved: dict[str, str] = {}
    for name in names:
        path = root / name
        if not path.is_symlink() and not path.exists():
            missing.append(name)
            continue
        try:
            resolved[name] = str(path.resolve(strict=True).relative_to(root))
        except RuntimeError:
            return {
                "name": "agent_docs",
                "status": "error",
                "detail": f"{name} symlink loop",
            }
        except FileNotFoundError:
            return {
                "name": "agent_docs",
                "status": "error",
                "detail": f"{name} broken symlink",
            }
        except OSError as exc:
            if exc.errno == ELOOP:
                return {
                    "name": "agent_docs",
                    "status": "error",
                    "detail": f"{name} symlink loop",
                }
            return {
                "name": "agent_docs",
                "status": "error",
                "detail": f"{name} unreadable: {type(exc).__name__}",
            }
        except ValueError:
            resolved[name] = str(path.resolve(strict=True))

    if missing:
        return {
            "name": "agent_docs",
            "status": "warn",
            "detail": "missing=" + ",".join(missing),
        }
    if len(set(resolved.values())) == 1:
        return {"name": "agent_docs", "status": "ok", "detail": resolved["AGENTS.md"]}
    return {
        "name": "agent_docs",
        "status": "warn",
        "detail": "aliases resolve to different targets",
    }


def _doctor_payload(root: Path) -> dict[str, object]:
    import frontmatter

    checks: list[dict[str, object]] = []
    required_dirs = ("raw", "wiki", "assets")
    missing_dirs = [name for name in required_dirs if not (root / name).is_dir()]
    checks.append(
        {
            "name": "vault_layout",
            "status": "error" if missing_dirs else "ok",
            "detail": "missing=" + ",".join(missing_dirs) if missing_dirs else str(root),
        }
    )
    checks.append(_agent_docs_check(root))

    status_counts: dict[str, int] = {}
    raw_notes = _iter_note_paths(root, "raw")
    wiki_notes = _iter_note_paths(root, "wiki")
    invalid_paths: list[str] = []
    pending_tasks = 0
    processing_tasks = 0
    error_notes = 0
    for path in [*raw_notes, *wiki_notes]:
        try:
            post = frontmatter.load(str(path))
        except Exception:
            try:
                invalid_paths.append(str(path.relative_to(root)))
            except ValueError:
                invalid_paths.append(str(path))
            continue
        status_value = str(post.metadata.get("status", "-"))
        status_counts[status_value] = status_counts.get(status_value, 0) + 1
        tags = post.metadata.get("tags") or []
        task_tags = [t for t in tags if isinstance(t, str) and t.startswith("task/")]
        if task_tags and status_value == "pending":
            pending_tasks += len(task_tags)
        if task_tags and status_value == "processing":
            processing_tasks += len(task_tags)
        if status_value == "error":
            error_notes += 1

    checks.append(
        {
            "name": "notes",
            "status": "warn" if invalid_paths else "ok",
            "detail": (
                f"raw={len(raw_notes)} wiki={len(wiki_notes)} invalid={len(invalid_paths)}"
            ),
            "paths": invalid_paths,
        }
    )

    run_files = sorted((root / ".llmwiki" / "runs").glob("*.json"))
    if not run_files:
        checks.append({"name": "runs", "status": "ok", "detail": "none"})
    else:
        latest = run_files[-1]
        try:
            raw_run = json.loads(latest.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            checks.append(
                {
                    "name": "runs",
                    "status": "warn",
                    "detail": f"latest unreadable: {type(exc).__name__}",
                }
            )
        else:
            run_status = (
                str(raw_run.get("status", "unknown")) if isinstance(raw_run, dict) else "unknown"
            )
            note = str(raw_run.get("note", "-")) if isinstance(raw_run, dict) else "-"
            error = raw_run.get("error") if isinstance(raw_run, dict) else None
            detail = f"latest={run_status} note={note}"
            if error:
                detail += f" error={error}"
            checks.append(
                {
                    "name": "runs",
                    "status": "ok" if run_status == "done" else "warn",
                    "detail": detail,
                }
            )

    try:
        from llmwiki.rag.index import WikiIndex
        from llmwiki.vault import Vault

        stats = WikiIndex(Vault(root)).stats()
        indexed = int(stats.get("count", 0))
        detail = f"wiki_files={len(wiki_notes)} indexed={indexed}"
        checks.append(
            {
                "name": "rag_index",
                "status": "ok" if indexed == len(wiki_notes) else "warn",
                "detail": detail,
            }
        )
    except Exception as exc:
        checks.append(
            {
                "name": "rag_index",
                "status": "warn",
                "detail": f"unavailable: {type(exc).__name__}: {exc}",
            }
        )

    summary: dict[str, object] = {
        "root": str(root),
        "raw_notes": len(raw_notes),
        "wiki_notes": len(wiki_notes),
        "pending_tasks": pending_tasks,
        "processing_tasks": processing_tasks,
        "error_notes": error_notes,
        "status_counts": status_counts,
    }
    return {"summary": summary, "checks": checks}


def doctor(
    vault_path: Path | None = typer.Option(None, "--vault", help="Vault root"),
    json_output: bool = typer.Option(False, "--json", help="Print machine-readable JSON"),
) -> None:
    root = discover_vault_root(vault_path)
    payload = _doctor_payload(root)
    if json_output:
        typer.echo(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
        return

    summary = payload["summary"]
    checks = payload["checks"]
    assert isinstance(summary, dict)
    assert isinstance(checks, list)

    table = Table(title=f"doctor: {root}")
    table.add_column("check")
    table.add_column("status")
    table.add_column("detail")
    colors = {"ok": "green", "warn": "yellow", "error": "red"}
    for item in checks:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", "unknown"))
        status_value = str(item.get("status", "warn"))
        detail = str(item.get("detail", ""))
        color = colors.get(status_value, "white")
        table.add_row(name, f"[{color}]{status_value}[/{color}]", detail)
    console.print(table)
    console.print(
        "[dim]"
        f"raw={summary.get('raw_notes')} "
        f"wiki={summary.get('wiki_notes')} "
        f"pending_tasks={summary.get('pending_tasks')} "
        f"processing_tasks={summary.get('processing_tasks')} "
        f"errors={summary.get('error_notes')}"
        "[/dim]"
    )


def _test_matrix_checks(
    *,
    include_local_e2e: bool = False,
    include_vendor_test: bool = False,
    include_e2e: bool = False,
) -> list[tuple[str, list[str]]]:
    checks = [
        ("ruff", ["uv", "run", "ruff", "check", "."]),
        ("unit", ["uv", "run", "pytest", "tests/", "--ignore=tests/e2e"]),
        ("build", ["uv", "build"]),
        ("vendor-build", ["npm", "run", "build", "--prefix", "vendor/notebooklm"]),
    ]
    if include_local_e2e:
        checks.append(
            (
                "local-e2e",
                ["uv", "run", "pytest", "tests/e2e", "-q", "-m", "e2e and not live"],
            )
        )
    if include_vendor_test:
        checks.append(("vendor-test", ["npm", "test", "--prefix", "vendor/notebooklm"]))
    if include_e2e:
        checks.append(("e2e", ["uv", "run", "pytest", "tests/e2e", "-q"]))
    return checks


def test_matrix(
    vault_path: Path | None = typer.Option(None, "--vault", help="Vault root"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Print checks without running"),
    include_local_e2e: bool = typer.Option(
        False,
        "--local-e2e",
        help="Also run local E2E tests that do not require external services",
    ),
    include_vendor_test: bool = typer.Option(
        False,
        "--vendor-test",
        help="Also run vendor/notebooklm unit tests",
    ),
    include_e2e: bool = typer.Option(
        False,
        "--e2e",
        help="Also run real-service E2E tests",
    ),
) -> None:
    root = discover_vault_root(vault_path)
    checks = _test_matrix_checks(
        include_local_e2e=include_local_e2e,
        include_vendor_test=include_vendor_test,
        include_e2e=include_e2e,
    )
    table = Table(title="test matrix")
    table.add_column("check")
    table.add_column("command")
    for name, argv in checks:
        table.add_row(name, " ".join(argv))
    console.print(table)
    if dry_run:
        return

    results: list[dict[str, object]] = []
    overall_ok = True
    for name, argv in checks:
        started = datetime.now(timezone.utc)
        completed = subprocess.run(
            argv,
            cwd=root,
            capture_output=True,
            text=True,
        )
        finished = datetime.now(timezone.utc)
        ok = completed.returncode == 0
        overall_ok = overall_ok and ok
        status = "ok" if ok else "fail"
        color = "green" if ok else "red"
        console.print(f"[{color}]{status}[/{color}] {name}")
        results.append(
            {
                "name": name,
                "argv": argv,
                "status": status,
                "returncode": completed.returncode,
                "started_at": started.isoformat(),
                "finished_at": finished.isoformat(),
                "stdout_tail": (completed.stdout or "")[-4000:],
                "stderr_tail": (completed.stderr or "")[-4000:],
            }
        )
        if not ok:
            break

    payload = {
        "status": "ok" if overall_ok else "fail",
        "checks": results,
        "include_local_e2e": include_local_e2e,
        "include_vendor_test": include_vendor_test,
        "include_e2e": include_e2e,
    }
    out_dir = root / ".llmwiki" / "test-matrix"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "latest.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    if not overall_ok:
        raise typer.Exit(code=1)


def register(app: typer.Typer) -> None:
    app.command()(doctor)
    app.command("test-matrix")(test_matrix)
