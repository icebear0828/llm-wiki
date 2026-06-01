from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from llmwiki.gateway.config import GatewayConfig
from llmwiki.gateway.server import _resolve_uvicorn, health_check, start


class TestResolveUvicorn:
    def test_returns_path_when_found(self) -> None:
        with patch("llmwiki.gateway.server.shutil.which", return_value="/usr/bin/uvicorn"):
            assert _resolve_uvicorn() == "/usr/bin/uvicorn"

    def test_raises_when_not_found(self) -> None:
        with patch("llmwiki.gateway.server.shutil.which", return_value=None):
            with pytest.raises(FileNotFoundError, match="uvicorn not found"):
                _resolve_uvicorn()


class TestStart:
    def test_passes_correct_cmd_and_env(self, tmp_path: Path) -> None:
        cfg = GatewayConfig(port=9999, rag_enabled=False, rag_top_k=3, rag_min_query_length=20)
        yaml_path = tmp_path / "config.yaml"
        yaml_path.write_text("model_list: []\n")

        mock_popen = MagicMock(spec=subprocess.Popen)
        with (
            patch("llmwiki.gateway.server.shutil.which", return_value="/mock/uvicorn"),
            patch("llmwiki.gateway.server.subprocess.Popen", return_value=mock_popen) as popen_cls,
        ):
            result = start(cfg, yaml_path)

        assert result is mock_popen
        args, kwargs = popen_cls.call_args
        cmd = args[0]
        assert cmd[0] == "/mock/uvicorn"
        assert "llmwiki.gateway.launcher:app" in cmd
        assert "--port" in cmd
        assert cmd[cmd.index("--port") + 1] == "9999"
        assert "--host" in cmd
        assert cmd[cmd.index("--host") + 1] == "127.0.0.1"

        env = kwargs["env"]
        assert env["LLMWIKI_GATEWAY_YAML"] == str(yaml_path)
        assert env["LLMWIKI_RAG_ENABLED"] == "0"
        assert env["LLMWIKI_RAG_TOP_K"] == "3"
        assert env["LLMWIKI_RAG_MIN_Q"] == "20"

    def test_rag_enabled_flag(self, tmp_path: Path) -> None:
        cfg = GatewayConfig(port=8080, rag_enabled=True)
        yaml_path = tmp_path / "config.yaml"
        yaml_path.write_text("model_list: []\n")

        with (
            patch("llmwiki.gateway.server.shutil.which", return_value="/mock/uvicorn"),
            patch("llmwiki.gateway.server.subprocess.Popen", return_value=MagicMock()) as popen_cls,
        ):
            start(cfg, yaml_path)

        env = popen_cls.call_args[1]["env"]
        assert env["LLMWIKI_RAG_ENABLED"] == "1"

    def test_raises_when_uvicorn_missing(self, tmp_path: Path) -> None:
        cfg = GatewayConfig()
        yaml_path = tmp_path / "config.yaml"
        yaml_path.write_text("")

        with patch("llmwiki.gateway.server.shutil.which", return_value=None):
            with pytest.raises(FileNotFoundError):
                start(cfg, yaml_path)


class TestHealthCheck:
    def test_returns_true_on_200(self) -> None:
        mock_resp = MagicMock()
        mock_resp.status = 200
        mock_resp.__enter__ = lambda s: s
        mock_resp.__exit__ = MagicMock(return_value=False)

        with patch("llmwiki.gateway.server.request.urlopen", return_value=mock_resp):
            assert health_check(port=9999, timeout=1.0) is True

    def test_returns_true_on_4xx(self) -> None:
        mock_resp = MagicMock()
        mock_resp.status = 401
        mock_resp.__enter__ = lambda s: s
        mock_resp.__exit__ = MagicMock(return_value=False)

        with patch("llmwiki.gateway.server.request.urlopen", return_value=mock_resp):
            assert health_check(port=9999, timeout=1.0) is True

    def test_returns_false_on_timeout(self) -> None:
        from urllib.error import URLError

        def raise_url_error(*args: Any, **kwargs: Any) -> None:
            raise URLError("connection refused")

        with patch("llmwiki.gateway.server.request.urlopen", side_effect=raise_url_error):
            assert health_check(port=1, timeout=0.5) is False

    def test_tries_both_health_endpoints(self) -> None:
        from urllib.error import URLError

        calls: list[str] = []

        def track_calls(url: str, **kwargs: Any) -> None:
            calls.append(url)
            raise URLError("refused")

        with patch("llmwiki.gateway.server.request.urlopen", side_effect=track_calls):
            health_check(port=7777, timeout=0.6)

        liveliness_calls = [c for c in calls if "liveliness" in c]
        fallback_calls = [c for c in calls if "liveliness" not in c and "health" in c]
        assert len(liveliness_calls) >= 1
        assert len(fallback_calls) >= 1
