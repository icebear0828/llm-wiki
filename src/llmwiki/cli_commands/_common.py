from __future__ import annotations

from pathlib import Path

from rich.console import Console

console = Console()

DEFAULT_OBSIDIAN_APP_JSON = """{
  "attachmentFolderPath": "assets",
  "alwaysUpdateLinks": true,
  "useMarkdownLinks": false,
  "newLinkFormat": "shortest",
  "showUnsupportedFiles": false,
  "promptDelete": true,
  "showLineNumber": true,
  "readableLineLength": true,
  "strictLineBreaks": false,
  "foldHeading": true,
  "foldIndent": true
}
"""

ASSET_DIRS = ("audio", "video", "slides", "report", "quiz", "flashcards")


def discover_vault_root(explicit: Path | None = None) -> Path:
    if explicit is not None:
        return Path(explicit).resolve()
    try:
        from llmwiki.vault import Vault  # type: ignore[import-not-found]

        return Path(Vault.discover().root).resolve()  # type: ignore[attr-defined]
    except Exception:
        return Path.cwd().resolve()


def ensure_dir(path: Path) -> bool:
    existed = path.exists()
    path.mkdir(parents=True, exist_ok=True)
    gitkeep = path / ".gitkeep"
    if not gitkeep.exists():
        gitkeep.touch()
    return not existed
