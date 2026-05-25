from __future__ import annotations

from typer.testing import CliRunner

from llmwiki.cli import app


def test_cli_app_is_built_from_command_modules() -> None:
    from llmwiki.cli_commands.app import build_app

    result = CliRunner().invoke(build_app(), ["--help"])

    assert result.exit_code == 0, result.output
    assert "init" in result.output
    assert "daemon" in result.output
    assert "test-matrix" in result.output
    assert "notecraft" in result.output


def test_root_help_lists_all_command_groups() -> None:
    result = CliRunner().invoke(app, ["--help"])

    assert result.exit_code == 0, result.output
    for command in (
        "init",
        "daemon",
        "ingest",
        "run-task",
        "status",
        "doctor",
        "test-matrix",
        "context",
        "graph",
        "autopilot",
        "gateway",
        "rag",
        "im",
        "stt",
        "imagen",
        "arxiv",
        "youtube",
        "notecraft",
    ):
        assert command in result.output


def test_subcommand_help_surfaces_existing_verbs() -> None:
    runner = CliRunner()

    expectations = {
        ("context", "--help"): ("regen",),
        ("graph", "--help"): ("audit",),
        ("autopilot", "--help"): ("init",),
        ("gateway", "--help"): ("init", "start", "status", "config"),
        ("rag", "--help"): ("reindex", "query", "stats"),
        ("im", "--help"): ("init", "http", "telegram", "start"),
        ("stt", "--help"): ("init", "transcribe"),
        ("imagen", "--help"): ("init", "generate"),
        ("arxiv", "--help"): ("add",),
        ("youtube", "--help"): ("add",),
        ("notecraft", "--help"): ("list", "status", "sources", "verify", "gc"),
    }
    for argv, verbs in expectations.items():
        result = runner.invoke(app, list(argv))
        assert result.exit_code == 0, result.output
        for verb in verbs:
            assert verb in result.output
