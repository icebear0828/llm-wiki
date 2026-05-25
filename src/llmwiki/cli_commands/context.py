from __future__ import annotations

from pathlib import Path

import typer

from llmwiki.cli_commands._common import console, discover_vault_root

context_app = typer.Typer(no_args_is_help=True, help="CLI context file management")


@context_app.command("regen")
def context_regen(
    vault_path: Path | None = typer.Option(None, "--vault"),
) -> None:
    from llmwiki import cli_context

    root = discover_vault_root(vault_path)
    try:
        written = cli_context.regenerate(vault_root=root)
    except RuntimeError as e:
        console.print(f"[red]{e}[/red]")
        raise typer.Exit(code=1) from e
    for _name, path in written.items():
        console.print(f"[green]wrote[/green] {path}")
    console.print(f"[cyan]{len(written)} files[/cyan]")
