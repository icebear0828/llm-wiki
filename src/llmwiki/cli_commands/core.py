from __future__ import annotations

import shutil
from datetime import datetime, timezone
from pathlib import Path

import typer
from rich.table import Table

from llmwiki.cli_commands._common import (
    ASSET_DIRS,
    DEFAULT_OBSIDIAN_APP_JSON,
    console,
    discover_vault_root,
    ensure_dir,
)


def init(
    path: Path = typer.Option(Path("."), "--path", "-p", help="Vault root to initialize"),
) -> None:
    root = path.resolve()
    root.mkdir(parents=True, exist_ok=True)

    created: list[str] = []
    for sub in ("raw", "wiki"):
        if ensure_dir(root / sub):
            created.append(sub + "/")
    assets_root = root / "assets"
    assets_root.mkdir(parents=True, exist_ok=True)
    for asset in ASSET_DIRS:
        if ensure_dir(assets_root / asset):
            created.append(f"assets/{asset}/")

    obsidian_dir = root / ".obsidian"
    obsidian_dir.mkdir(parents=True, exist_ok=True)
    app_json = obsidian_dir / "app.json"
    if not app_json.exists():
        app_json.write_text(DEFAULT_OBSIDIAN_APP_JSON, encoding="utf-8")
        created.append(".obsidian/app.json")

    console.print(f"[green]vault initialized at[/green] {root}")
    if created:
        console.print("[cyan]created:[/cyan] " + ", ".join(created))
    else:
        console.print("[dim]already up to date (idempotent)[/dim]")

    vendor = root / "vendor" / "notebooklm"
    if not vendor.exists() or not any(vendor.iterdir()):
        console.print(
            "[yellow]reminder:[/yellow] vendor/notebooklm is empty -- run "
            "`git -c protocol.file.allow=always submodule update --init`"
        )


def ingest(
    file: Path = typer.Argument(..., exists=True, readable=True),
    tag: list[str] = typer.Option([], "--tag", "-t", help="Add task tag, e.g. task/audio"),
    source_url: str | None = typer.Option(None, "--source-url"),
    title: str | None = typer.Option(None, "--title"),
    vault_path: Path | None = typer.Option(None, "--vault"),
) -> None:
    import frontmatter

    root = discover_vault_root(vault_path)
    raw_dir = root / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    src = file.resolve()
    now = datetime.now(timezone.utc).isoformat()

    if src.suffix.lower() == ".md":
        target = raw_dir / src.name
        post = frontmatter.load(str(src))
        if title:
            post["title"] = title
        elif "title" not in post.metadata:
            post["title"] = src.stem
        if source_url:
            post["source"] = source_url
        if "created" not in post.metadata:
            post["created"] = now
        if "status" not in post.metadata:
            post["status"] = "pending"
        existing_tags = list(post.metadata.get("tags") or [])
        for t in tag:
            if t not in existing_tags:
                existing_tags.append(t)
        if existing_tags:
            post["tags"] = existing_tags
        target.write_text(frontmatter.dumps(post) + "\n", encoding="utf-8")
        console.print(f"[green]ingested[/green] {target.relative_to(root)}")
    else:
        copied = raw_dir / src.name
        if src != copied:
            shutil.copy2(src, copied)
        wrapper_meta: dict[str, object] = {
            "title": title or src.stem,
            "source_file": f"raw/{src.name}",
            "created": now,
            "status": "pending",
        }
        if source_url:
            wrapper_meta["source"] = source_url
        if tag:
            wrapper_meta["tags"] = list(tag)
        post = frontmatter.Post(content=f"![[raw/{src.name}]]\n", **wrapper_meta)
        wrapper = raw_dir / f"{src.stem}.md"
        wrapper.write_text(frontmatter.dumps(post) + "\n", encoding="utf-8")
        console.print(f"[green]wrapped[/green] {wrapper.relative_to(root)} -> {src.name}")


def run_task(
    note: Path = typer.Argument(..., exists=True, readable=True),
    vault_path: Path | None = typer.Option(None, "--vault"),
) -> None:
    try:
        from llmwiki.label_watcher import LabelWatcher  # type: ignore[import-not-found]
        from llmwiki.vault import Note, Vault  # type: ignore[import-not-found]
    except ImportError as e:
        console.print(f"[red]missing module:[/red] {e}")
        console.print("[yellow]Run after #2/#3 merged.[/yellow]")
        raise typer.Exit(code=1) from e

    root = discover_vault_root(vault_path)
    vault = Vault(root)  # type: ignore[call-arg]
    watcher = LabelWatcher(vault)  # type: ignore[call-arg]
    note_obj = Note(note.resolve())  # type: ignore[call-arg]
    watcher._process_note(note_obj)  # type: ignore[attr-defined]
    console.print(f"[green]processed[/green] {note}")


def status(
    vault_path: Path | None = typer.Option(None, "--vault"),
) -> None:
    import frontmatter

    root = discover_vault_root(vault_path)
    table = Table(title=f"vault status: {root}")
    table.add_column("path", style="white")
    table.add_column("status")
    table.add_column("task_tags", style="magenta")
    table.add_column("last_modified", style="dim")

    color = {
        "pending": "yellow",
        "processing": "cyan",
        "done": "green",
        "error": "red",
    }

    rows = 0
    for sub in ("raw", "wiki"):
        d = root / sub
        if not d.is_dir():
            continue
        for md in sorted(d.rglob("*.md")):
            try:
                post = frontmatter.load(str(md))
            except Exception:
                continue
            st = str(post.metadata.get("status", "-"))
            tags = post.metadata.get("tags") or []
            task_tags = [t for t in tags if isinstance(t, str) and t.startswith("task/")]
            mtime = datetime.fromtimestamp(md.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
            c = color.get(st, "white")
            table.add_row(
                str(md.relative_to(root)),
                f"[{c}]{st}[/{c}]",
                ", ".join(task_tags) or "-",
                mtime,
            )
            rows += 1

    if rows == 0:
        console.print(f"[dim]no notes found under {root}/raw or {root}/wiki[/dim]")
    else:
        console.print(table)


def register(app: typer.Typer) -> None:
    app.command()(init)
    app.command()(ingest)
    app.command("run-task")(run_task)
    app.command()(status)
