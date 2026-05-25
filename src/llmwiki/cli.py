from __future__ import annotations

from llmwiki.cli_commands._common import (
    ASSET_DIRS as _ASSET_DIRS,
    DEFAULT_OBSIDIAN_APP_JSON as _DEFAULT_OBSIDIAN_APP_JSON,
    console,
    discover_vault_root as _discover_vault_root,
    ensure_dir as _ensure_dir,
)
from llmwiki.cli_commands.app import build_app
from llmwiki.cli_commands.autopilot import autopilot_app, autopilot_init
from llmwiki.cli_commands.context import context_app, context_regen
from llmwiki.cli_commands.core import ingest, init, run_task, status
from llmwiki.cli_commands.daemon import (
    _build_rag_indexer,
    _configure_daemon_logging,
    daemon,
)
from llmwiki.cli_commands.gateway import (
    GATEWAY_CONFIG_SECTIONS as _GATEWAY_CONFIG_SECTIONS,
    _gateway_yaml_path,
    gateway_app,
    gateway_config,
    gateway_init,
    gateway_start,
    gateway_status,
)
from llmwiki.cli_commands.graph import graph_app, graph_audit
from llmwiki.cli_commands.health import (
    _agent_docs_check,
    _doctor_payload,
    _iter_note_paths,
    _test_matrix_checks,
    doctor,
    test_matrix,
)
from llmwiki.cli_commands.im import im_app, im_http, im_init, im_start, im_telegram
from llmwiki.cli_commands.imagen import imagen_app, imagen_generate, imagen_init
from llmwiki.cli_commands.notecraft import (
    _source_record_table,
    _workspace_table,
    notecraft_app,
    notecraft_gc,
    notecraft_list,
    notecraft_sources,
    notecraft_status,
    notecraft_verify,
)
from llmwiki.cli_commands.rag import rag_app, rag_query, rag_reindex, rag_stats
from llmwiki.cli_commands.source_imports import (
    arxiv_add,
    arxiv_app,
    youtube_add,
    youtube_app,
)
from llmwiki.cli_commands.stt import stt_app, stt_init, stt_transcribe

app = build_app()

__all__ = [
    "_ASSET_DIRS",
    "_DEFAULT_OBSIDIAN_APP_JSON",
    "_GATEWAY_CONFIG_SECTIONS",
    "_agent_docs_check",
    "_build_rag_indexer",
    "_configure_daemon_logging",
    "_discover_vault_root",
    "_doctor_payload",
    "_ensure_dir",
    "_gateway_yaml_path",
    "_iter_note_paths",
    "_source_record_table",
    "_test_matrix_checks",
    "_workspace_table",
    "app",
    "arxiv_add",
    "arxiv_app",
    "autopilot_app",
    "autopilot_init",
    "build_app",
    "console",
    "context_app",
    "context_regen",
    "daemon",
    "doctor",
    "gateway_app",
    "gateway_config",
    "gateway_init",
    "gateway_start",
    "gateway_status",
    "graph_app",
    "graph_audit",
    "im_app",
    "im_http",
    "im_init",
    "im_start",
    "im_telegram",
    "imagen_app",
    "imagen_generate",
    "imagen_init",
    "ingest",
    "init",
    "notecraft_app",
    "notecraft_gc",
    "notecraft_list",
    "notecraft_sources",
    "notecraft_status",
    "notecraft_verify",
    "rag_app",
    "rag_query",
    "rag_reindex",
    "rag_stats",
    "run_task",
    "status",
    "stt_app",
    "stt_init",
    "stt_transcribe",
    "test_matrix",
    "youtube_add",
    "youtube_app",
]


if __name__ == "__main__":
    app()
