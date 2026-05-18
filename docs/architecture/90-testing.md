# L8 · 测试层（mock vs E2E）

测试分三档：**unit（mock）**、**local E2E（无外部服务）**、**live E2E（真外部服务）**。`wikictl test-matrix` 是统一入口；CI 跑前两档；外部服务改动必须本地跑 live。

## 三档矩阵

| 档 | 目录 / 标记 | 是否需要外部服务 | 何时跑 |
|---|---|---|---|
| Unit (mock) | `tests/test_*.py` | 否 | 每次改动 |
| Local E2E | `tests/e2e/ -m "e2e and not live"` | 否（真进程/真 socket/真文件） | 每次改 watcher/ingest/HTTP/audit |
| Live E2E | `tests/e2e/ -m "e2e and live"` | 是 | 改外部服务接入时（强制 **3 连通**） |

## 运行入口

```bash
uv run pytest -q                                          # unit
uv run pytest tests/e2e -q -m "e2e and not live"          # local E2E
bash tests/e2e/run-real-e2e.sh                            # NotebookLM live 套件
uv run pytest tests/e2e -q -m "e2e and live" -k stt       # 单一 live
uv run wikictl test-matrix --local-e2e                    # 集成入口
```

## Unit / mock 覆盖

按模块对齐：

| 模块 | 测试文件 |
|---|---|
| CLI / context / health | `test_cli.py`, `test_cli_context.py`, `test_doctor.py`, `test_test_matrix.py` |
| Vault / watcher / ingest | `test_vault.py`, `test_label_watcher.py`, `test_ingest.py`, `test_notebook_*.py`, `test_source_*.py`, `test_graph_audit.py` |
| Tasks / notecraft | `test_tasks.py`, `test_tasks_notebook_persist.py`, `test_notecraft.py`, `test_notecraft_parse.py`, `test_generation_tasks.py`, `test_<name>_task.py` |
| RAG / gateway | `test_rag_index.py`, `test_bm25_index.py`, `test_rag_indexer_service.py`, `test_rag_callback.py`, `test_rag_cli.py`, `test_litellm_config*.py`, `test_gemini_middleware.py`, `test_gateway_*.py`, `test_daemon_indexer_wiring.py` |
| IM / STT / Imagen | `test_im_*.py`, `test_stt_*.py`, `test_transcribe_task.py`, `test_imagen_*.py`, `test_gen_image_task.py` |
| Autopilot / R2 / safety | `test_git_autopilot.py`, `test_git_autopilot_push.py`, `test_git_autopilot_safety.py`, `test_autopilot_config.py`, `test_r2.py`, `test_notify.py` |
| 冒烟 | `test_smoke.py`, `test_common_language.py` |

mock 策略：

- subprocess（`npx notebooklm`, `git`, `uvicorn`）用 `monkeypatch` + 假 `subprocess.run`。
- HTTP（OpenAI/Anthropic/Gemini/Whisper/Imagen）用 `respx` / 手写 fake httpx transport。
- 文件系统用 `tmp_path`，禁止改用户真 vault。
- 时间用 `freezegun` / monkeypatch `time.time`。

**关键自律**：mock 测试的目的是"代码内部逻辑对"，**不**是"外部服务调对"——后者是 live E2E 的事。

## Local E2E（`tests/e2e/`，`not live`）

不连外网，但跑真进程 / 真 socket / 真文件：

| 文件 | 覆盖 |
|---|---|
| `test_im_http_process_e2e.py` | 起 `uv run wikictl im http` 真进程 + JSON ingest + token 拒绝 |
| `test_local_closed_loop_e2e.py` | raw → LabelWatcher → fake 本地 task → `ingest.move_to_wiki` → run record |
| `test_graph_audit_e2e.py` | 真 vault 上跑 `wikictl graph audit` |
| `test_gateway_skeleton_e2e.py` | 起真 gateway，校验路由可达（不发到外部 LLM） |

入口：`uv run pytest tests/e2e -q -m "e2e and not live"` 或 `wikictl test-matrix --local-e2e`。

## Live E2E（`tests/e2e/`，`live`）

| 文件 | 服务 | 凭证来源 |
|---|---|---|
| `test_notecraft_e2e.py` + `run-real-e2e.sh` | NotebookLM | vendor 旁 session |
| `test_live_imagen_e2e.py` | OpenAI / Gemini Images | `imagen.toml` |
| `test_live_stt_e2e.py` | Whisper endpoint | `stt.toml` |

铁律（项目硬规）：

> **涉及外部服务的改动，mock 绿不算修好。必须连续 3 次真服务调用全部成功才能说"改好了"。**

run-real-e2e.sh 已记录历史 wave（#38 / #45 / #46）的 5 success + 1 contract-OK + 3 boundary-flake 路径与各自的根因/修复。新增外部服务接入或升级 vendor 时按同模式补一段。

## test-matrix

`wikictl test-matrix`：CLI 围绕 pytest 套件 + 配置组合（启用/不启用 RAG、启用/不启用 gateway live 等）做有限组合扫描。CI 通常只跑核心子矩阵；本地用 `--all` 跑全。

## 风险点

- mock 漂移：mock 假定的协议形态与真实服务不一致 → 周期性 live E2E 抓回。
- live E2E 凭证泄漏：测试输出/日志可能带 key；test_notify / 各 client 测试已覆盖 sanitize 路径，**新增 live 用例必须**继承这条。
- E2E 跑慢（NotebookLM 全 9 task ~30–60 min）→ 不要进 CI；纳入本地 release gate。
- pytest 并行（xdist）：vault fixture 会冲突；强制串行或 per-worker tmp。
