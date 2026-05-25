"""Tests for llmwiki.gateway.launcher — the ASGI app assembly module.

launcher.py imports litellm.proxy.proxy_server and gemini_middleware at
module level. Both pull in heavy dependencies (litellm, starlette, chromadb).
We mock the entire litellm tree and the middleware import so the tests run
without those packages being real.
"""
from __future__ import annotations

import importlib
import os
import sys
from unittest.mock import MagicMock, patch

import pytest


def _litellm_module_mocks() -> dict[str, MagicMock]:
    mock_app = MagicMock()
    return {
        "litellm": MagicMock(),
        "litellm.proxy": MagicMock(),
        "litellm.proxy.proxy_server": MagicMock(app=mock_app),
        "litellm.integrations": MagicMock(),
        "litellm.integrations.custom_logger": MagicMock(),
    }


@pytest.fixture()
def _clean_launcher() -> None:
    for mod_name in list(sys.modules):
        if "llmwiki.gateway.launcher" in mod_name:
            del sys.modules[mod_name]


@pytest.fixture()
def _clean_middleware() -> None:
    for mod_name in list(sys.modules):
        if mod_name in (
            "llmwiki.gateway.gemini_middleware",
            "llmwiki.gateway.rag_callback",
        ):
            del sys.modules[mod_name]


@pytest.mark.usefixtures("_clean_launcher", "_clean_middleware")
class TestLauncherAppAssembly:
    def test_app_is_litellm_proxy_app(self) -> None:
        mocks = _litellm_module_mocks()
        mock_app = mocks["litellm.proxy.proxy_server"].app

        with patch.dict("sys.modules", mocks):
            import llmwiki.gateway.launcher as launcher_mod
            importlib.reload(launcher_mod)
            assert launcher_mod.app is mock_app

    def test_rag_middleware_added_when_enabled(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        mocks = _litellm_module_mocks()
        mock_app = mocks["litellm.proxy.proxy_server"].app

        monkeypatch.setenv("LLMWIKI_RAG_ENABLED", "1")
        monkeypatch.setenv("LLMWIKI_RAG_TOP_K", "5")
        monkeypatch.setenv("LLMWIKI_RAG_MIN_Q", "10")

        with patch.dict("sys.modules", mocks):
            import llmwiki.gateway.launcher as launcher_mod
            mock_app.add_middleware.reset_mock()
            importlib.reload(launcher_mod)
            mock_app.add_middleware.assert_called_once()
            call_kwargs = mock_app.add_middleware.call_args
            assert call_kwargs[1]["top_k"] == 5
            assert call_kwargs[1]["min_query_length"] == 10

    def test_rag_middleware_skipped_when_disabled(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        mocks = _litellm_module_mocks()
        mock_app = mocks["litellm.proxy.proxy_server"].app

        monkeypatch.setenv("LLMWIKI_RAG_ENABLED", "0")

        with patch.dict("sys.modules", mocks):
            import llmwiki.gateway.launcher as launcher_mod
            importlib.reload(launcher_mod)
            mock_app.add_middleware.assert_not_called()

    def test_yaml_env_var_sets_config_file_path(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        mocks = _litellm_module_mocks()

        monkeypatch.setenv("LLMWIKI_GATEWAY_YAML", "/tmp/test.yaml")
        monkeypatch.setenv("LLMWIKI_RAG_ENABLED", "0")

        with patch.dict("sys.modules", mocks):
            import llmwiki.gateway.launcher as launcher_mod
            importlib.reload(launcher_mod)
            assert os.environ.get("CONFIG_FILE_PATH") == "/tmp/test.yaml"

    def test_rag_disabled_with_false_string(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        mocks = _litellm_module_mocks()
        mock_app = mocks["litellm.proxy.proxy_server"].app

        monkeypatch.setenv("LLMWIKI_RAG_ENABLED", "false")

        with patch.dict("sys.modules", mocks):
            import llmwiki.gateway.launcher as launcher_mod
            importlib.reload(launcher_mod)
            mock_app.add_middleware.assert_not_called()

    def test_rag_disabled_with_empty_string(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        mocks = _litellm_module_mocks()
        mock_app = mocks["litellm.proxy.proxy_server"].app

        monkeypatch.setenv("LLMWIKI_RAG_ENABLED", "")

        with patch.dict("sys.modules", mocks):
            import llmwiki.gateway.launcher as launcher_mod
            importlib.reload(launcher_mod)
            mock_app.add_middleware.assert_not_called()
