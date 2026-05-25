from __future__ import annotations

from pathlib import Path

import typer

from llmwiki.cli_commands._common import console, discover_vault_root

autopilot_app = typer.Typer(no_args_is_help=True, help="Git autopilot config")


@autopilot_app.command("init")
def autopilot_init(
    vault_path: Path | None = typer.Option(None, "--vault", help="Vault root"),
) -> None:
    from llmwiki.autopilot_config import CONFIG_FILENAME, write_default_template

    root = discover_vault_root(vault_path)
    target, written = write_default_template(root)
    if written:
        console.print(f"[green]wrote[/green] {target.relative_to(root)}")
        console.print(
            "[dim]Edit autopilot.toml then enable [push]; auto-push uses git "
            "credential helper — never commit tokens.[/dim]"
        )
    else:
        console.print(f"[dim]{CONFIG_FILENAME} already exists, leaving untouched[/dim]")
