from __future__ import annotations

import json
from pathlib import Path

import typer
from rich.table import Table

from llmwiki.cli_commands._common import console, discover_vault_root

graph_app = typer.Typer(no_args_is_help=True, help="Knowledge graph audits")


@graph_app.command("audit")
def graph_audit(
    vault_path: Path | None = typer.Option(None, "--vault", help="Vault root"),
    json_output: bool = typer.Option(False, "--json", help="Print machine-readable JSON"),
) -> None:
    from llmwiki.graph_audit import audit_vault_graph

    root = discover_vault_root(vault_path)
    payload = audit_vault_graph(root)
    if json_output:
        typer.echo(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
        return

    summary = payload["summary"]
    checks = payload["checks"]
    assert isinstance(summary, dict)
    assert isinstance(checks, list)

    table = Table(title=f"graph audit: {root}")
    table.add_column("check")
    table.add_column("status")
    table.add_column("count")
    colors = {"ok": "green", "warn": "yellow", "error": "red"}
    for item in checks:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", "unknown"))
        status_value = str(item.get("status", "warn"))
        count = str(item.get("count", 0))
        color = colors.get(status_value, "white")
        table.add_row(name, f"[{color}]{status_value}[/{color}]", count)
    console.print(table)
    console.print(
        "[dim]"
        f"wiki={summary.get('wiki_notes')} "
        f"raw={summary.get('raw_notes')} "
        f"broken_links={summary.get('broken_links')} "
        f"broken_embeds={summary.get('broken_embeds')} "
        f"missing_sources={summary.get('missing_sources')} "
        f"ambiguous_links={summary.get('ambiguous_links')} "
        f"orphans={summary.get('orphans')} "
        f"task_tags_after_done={summary.get('task_tags_after_done')}"
        "[/dim]"
    )
