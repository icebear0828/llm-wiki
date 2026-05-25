from __future__ import annotations

from pathlib import Path

import typer

from llmwiki.cli_commands._common import console, discover_vault_root

arxiv_app = typer.Typer(no_args_is_help=True, help="Ingest arxiv papers (id or URL)")
youtube_app = typer.Typer(no_args_is_help=True, help="Ingest YouTube videos (id or URL)")


@arxiv_app.command("add")
def arxiv_add(
    id_or_url: str = typer.Argument(..., help="arxiv id (2401.12345) or URL"),
    vault_path: Path | None = typer.Option(None, "--vault", help="Vault root"),
) -> None:
    import frontmatter as _frontmatter

    from llmwiki import notecraft as _nc
    from llmwiki.tasks import arxiv as _arxiv
    from llmwiki.vault import Note

    root = discover_vault_root(vault_path)
    raw_dir = root / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    try:
        arxiv_id = _arxiv._parse_arxiv_id(id_or_url)
    except _nc.NotecraftError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    safe_id = arxiv_id.replace("/", "_")
    note_path = raw_dir / f"arxiv-{safe_id}.md"
    # NOTE: do NOT add `task/arxiv` to tags — the CLI runs the ingest
    # synchronously below. Adding the tag would cause a daemon watcher (if
    # running) to dispatch the same task in parallel, racing on frontmatter.
    if not note_path.exists():
        post = _frontmatter.Post(
            "",
            title=f"arxiv:{arxiv_id}",
            arxiv_id=arxiv_id,
            tags=[],
            status="pending",
        )
        body = _frontmatter.dumps(post)
        if not body.endswith("\n"):
            body += "\n"
        note_path.write_text(body, encoding="utf-8")
        console.print(f"[dim]created[/dim] {note_path.relative_to(root)}")

    note = Note(note_path)
    try:
        result = _arxiv.run(note, arg=id_or_url)
    except _nc.NotecraftError as exc:
        console.print(f"[red]arxiv ingest failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    note.set_status("done")
    note.save()

    pdf = result.get("arxiv_pdf")
    if pdf is not None:
        try:
            console.print(f"[green]✓ ingested arxiv:{arxiv_id}[/green] → {pdf.relative_to(root)}")
        except ValueError:
            console.print(f"[green]✓ ingested arxiv:{arxiv_id}[/green] → {pdf}")


@youtube_app.command("add")
def youtube_add(
    id_or_url: str = typer.Argument(
        ..., help="YouTube id or URL (watch / youtu.be / shorts / embed)"
    ),
    vault_path: Path | None = typer.Option(None, "--vault", help="Vault root"),
) -> None:
    import frontmatter as _frontmatter

    from llmwiki import notecraft as _nc
    from llmwiki.tasks import youtube as _youtube
    from llmwiki.vault import Note

    root = discover_vault_root(vault_path)
    raw_dir = root / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    try:
        video_id = _youtube._parse_video_id(id_or_url)
    except _nc.NotecraftError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    note_path = raw_dir / f"youtube-{video_id}.md"
    # NOTE: do NOT add `task/youtube` to tags — the CLI runs the ingest
    # synchronously below. Adding the tag would cause a daemon watcher (if
    # running) to dispatch the same task in parallel, racing on frontmatter.
    if not note_path.exists():
        post = _frontmatter.Post(
            "",
            title=f"youtube:{video_id}",
            youtube_id=video_id,
            tags=[],
            status="pending",
        )
        body = _frontmatter.dumps(post)
        if not body.endswith("\n"):
            body += "\n"
        note_path.write_text(body, encoding="utf-8")
        console.print(f"[dim]created[/dim] {note_path.relative_to(root)}")

    note = Note(note_path)
    try:
        result = _youtube.run(note, arg=id_or_url)
    except _nc.NotecraftError as exc:
        console.print(f"[red]youtube ingest failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    note.set_status("done")
    note.save()

    transcript = result.get("youtube_transcript")
    if transcript is not None:
        try:
            console.print(
                f"[green]✓ ingested youtube:{video_id}[/green] → "
                f"{transcript.relative_to(root)}"
            )
        except ValueError:
            console.print(f"[green]✓ ingested youtube:{video_id}[/green] → {transcript}")
    else:
        console.print(
            f"[green]✓ ingested youtube:{video_id}[/green] "
            "(oembed only — no captions available)"
        )
