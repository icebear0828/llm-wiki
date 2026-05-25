from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

import typer
from rich.table import Table

from llmwiki.cli_commands._common import console, discover_vault_root

if TYPE_CHECKING:
    from llmwiki.vault import NotebookWorkspace, SourceRecord

notecraft_app = typer.Typer(
    no_args_is_help=True, help="NotebookLM automations and workspace management"
)


def _workspace_table(workspaces: list["NotebookWorkspace"]) -> Table:
    table = Table(title="NotebookLM workspaces")
    table.add_column("key")
    table.add_column("scope")
    table.add_column("status")
    table.add_column("notebook_id")
    table.add_column("sources", justify="right")
    table.add_column("verified")
    for workspace in workspaces:
        table.add_row(
            workspace.key,
            workspace.scope,
            workspace.status,
            workspace.notebook_id,
            str(len(workspace.source_refs)),
            workspace.last_verified_at or "-",
        )
    return table


def _source_record_table(records: list["SourceRecord"]) -> Table:
    table = Table(title="NotebookLM source manifest")
    table.add_column("workspace")
    table.add_column("type")
    table.add_column("status")
    table.add_column("source")
    table.add_column("local path")
    table.add_column("added")
    for record in records:
        table.add_row(
            record.workspace_key,
            record.source_type,
            record.status,
            record.source_ref,
            record.local_path or "-",
            record.added_at or "-",
        )
    return table


@notecraft_app.command("list")
def notecraft_list(
    vault_path: Path | None = typer.Option(None, "--vault"),
    json_output: bool = typer.Option(False, "--json", help="Emit JSON for scripts"),
) -> None:
    from llmwiki.vault import Vault, collect_notebook_workspaces

    root = discover_vault_root(vault_path)
    workspaces = collect_notebook_workspaces(Vault(root))
    if json_output:
        console.print(
            json.dumps([workspace.as_dict() for workspace in workspaces], ensure_ascii=False)
        )
        return
    if not workspaces:
        console.print("[dim]no NotebookLM workspaces recorded[/dim]")
        return
    console.print(_workspace_table(workspaces))


@notecraft_app.command("status")
def notecraft_status(
    target: str = typer.Argument(..., help="Workspace key or NotebookLM notebook id"),
    vault_path: Path | None = typer.Option(None, "--vault"),
    json_output: bool = typer.Option(False, "--json", help="Emit JSON for scripts"),
) -> None:
    from llmwiki.vault import Vault, collect_notebook_workspaces

    root = discover_vault_root(vault_path)
    workspaces = collect_notebook_workspaces(Vault(root))
    matches = [
        workspace
        for workspace in workspaces
        if workspace.key == target or workspace.notebook_id == target
    ]
    if not matches:
        console.print(f"[red]workspace not found:[/red] {target}")
        raise typer.Exit(code=1)
    exact = [workspace for workspace in matches if workspace.key == target]
    selected = exact[0] if exact else matches[0]
    if json_output:
        console.print(json.dumps(selected.as_dict(), ensure_ascii=False))
        return

    console.print(_workspace_table([selected]))
    if selected.local_paths:
        console.print("[cyan]local paths[/cyan]")
        for local_path in selected.local_paths:
            console.print(f" - {local_path}")
    if selected.source_refs:
        console.print("[cyan]source refs[/cyan]")
        for source_ref in selected.source_refs:
            console.print(f" - {source_ref}")


@notecraft_app.command("sources")
def notecraft_sources(
    target: str = typer.Argument(..., help="Workspace key or NotebookLM notebook id"),
    vault_path: Path | None = typer.Option(None, "--vault"),
    json_output: bool = typer.Option(False, "--json", help="Emit JSON for scripts"),
) -> None:
    from llmwiki.vault import SourceManifest, Vault

    root = discover_vault_root(vault_path)
    records = SourceManifest(Vault(root)).records_for(target)
    if json_output:
        console.print(json.dumps([record.as_dict() for record in records], ensure_ascii=False))
        return
    if not records:
        console.print(f"[dim]no source records for[/dim] {target}")
        return
    console.print(_source_record_table(records))


@notecraft_app.command("verify")
def notecraft_verify(
    vault_path: Path | None = typer.Option(None, "--vault"),
    json_output: bool = typer.Option(False, "--json", help="Emit JSON for scripts"),
) -> None:
    from llmwiki.vault import Vault, collect_notebook_workspaces

    root = discover_vault_root(vault_path)
    workspaces = collect_notebook_workspaces(Vault(root))
    problems = [
        workspace
        for workspace in workspaces
        if workspace.status in ("conflict", "missing-note")
    ]
    if json_output:
        payload: dict[str, object] = {
            "status": "error" if problems else "ok",
            "count": len(workspaces),
            "problems": [workspace.as_dict() for workspace in problems],
        }
        console.print(json.dumps(payload, ensure_ascii=False))
    elif problems:
        console.print("[red]NotebookLM workspace inventory has problems[/red]")
        console.print(_workspace_table(problems))
    else:
        console.print(
            f"[green]NotebookLM workspace inventory ok[/green] ({len(workspaces)} workspaces)"
        )

    if problems:
        raise typer.Exit(code=1)


@notecraft_app.command("gc")
def notecraft_gc(
    days: float = typer.Option(7.0, "--days", "-d", help="Retain notebooks newer than N days"),
    vault_path: Path | None = typer.Option(None, "--vault"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Just print what would be deleted"),
) -> None:
    import time

    from llmwiki.notecraft import delete
    from llmwiki.vault import NotebookIndex, Note, Vault

    root = discover_vault_root(vault_path)
    vault = Vault(root)
    index = NotebookIndex(vault)

    items = index.items()
    if not items:
        console.print("[dim]no notebooks in index, nothing to collect[/dim]")
        return

    notes_by_relpath: dict[str, Note] = {}
    for d in (vault.raw, vault.wiki):
        if not d.is_dir():
            continue
        for md in d.rglob("*.md"):
            try:
                note = Note(md)
                rel = md.resolve().relative_to(vault.root.resolve()).as_posix()
                notes_by_relpath[rel] = note
            except Exception:
                continue

    now = time.time()
    to_delete: list[str] = []
    keys_to_remove: list[str] = []

    for key, nb_id in items:
        note = notes_by_relpath.get(key)
        if note is None:
            to_delete.append(nb_id)
            keys_to_remove.append(key)
            continue

        status = note.status
        if status in ("pending", "processing"):
            continue

        try:
            mtime = note.path.stat().st_mtime
        except OSError:
            continue

        age_days = (now - mtime) / 86400.0
        if age_days > days:
            to_delete.append(nb_id)
            keys_to_remove.append(key)

    if not to_delete:
        console.print("[dim]no notebooks eligible for garbage collection[/dim]")
        return

    console.print(f"[yellow]found {len(to_delete)} notebooks to delete[/yellow]")
    if dry_run:
        for k, nb_id in zip(keys_to_remove, to_delete):
            console.print(f" - {k}: {nb_id}")
        return

    chunk_size = 20
    for i in range(0, len(to_delete), chunk_size):
        chunk = to_delete[i : i + chunk_size]
        console.print(f"deleting batch {i // chunk_size + 1} ({len(chunk)} notebooks)...")
        try:
            delete(chunk)
        except Exception as e:
            console.print(f"[red]error deleting batch: {e}[/red]")
            continue

        for k in keys_to_remove[i : i + chunk_size]:
            index.remove(k)

    index.save()
    console.print("[green]garbage collection completed[/green]")
