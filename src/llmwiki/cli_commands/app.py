from __future__ import annotations

import typer

from llmwiki.cli_commands import (
    autopilot,
    context,
    core,
    daemon,
    gateway,
    graph,
    health,
    im,
    imagen,
    notecraft,
    rag,
    source_imports,
    stt,
)


def build_app() -> typer.Typer:
    app = typer.Typer(no_args_is_help=True, add_completion=False)

    app.add_typer(context.context_app, name="context")
    app.add_typer(graph.graph_app, name="graph")
    app.command()(core.init)
    daemon.register(app)
    app.command()(core.ingest)
    app.command("run-task")(core.run_task)
    app.command()(core.status)
    health.register(app)
    app.add_typer(gateway.gateway_app, name="gateway")
    app.add_typer(autopilot.autopilot_app, name="autopilot")
    app.add_typer(rag.rag_app, name="rag")
    app.add_typer(im.im_app, name="im")
    app.add_typer(stt.stt_app, name="stt")
    app.add_typer(imagen.imagen_app, name="imagen")
    app.add_typer(source_imports.arxiv_app, name="arxiv")
    app.add_typer(source_imports.youtube_app, name="youtube")
    app.add_typer(notecraft.notecraft_app, name="notecraft")
    return app
