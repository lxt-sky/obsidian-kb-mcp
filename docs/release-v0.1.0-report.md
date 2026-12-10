---
card_id: bb323f21-0eea-4cef-a27a-cbdbff4e3889
role: subcard
commit: 见 `git log -1 --format=%h`（本文件所在提交）
verdict: PASS（P1–P4 实测通过，P5 文档就绪；提交流程停在此处，待人授权 push）
gaps: ①卡会话只交了本地 tag，`dist/` 与发布文档缺失，由编排侧补齐（`git tag v0.1.0` 原指向 486b366，补文档后本地重打到 486b366 + 文档提交）；②Gitee Release 正文里不写真实 vault 路径与下载量；③CI 未在本轮远端复跑，只跑了本地 `pytest -q`
addressee: 人（发布授权）
next: 人确认后执行 `docs/release-v0.1.0.md` §4 的 push 序列（master → v0.1.0 → 网页建 Release），附件为 `dist/` 两件
date: 2026-12-10
---

# obsidian-kb-mcp v0.1.0 发布预检报告

## 0. 结论

本地发布物已就绪，**未 push、未建 Release**：`dist/` 有 whl 与 tar.gz，wheel 内含 `rules/frontmatter-spec.yaml`，干净 venv 装 wheel 后 stdio 会话跑通 16 工具、`get_vault_stats` 返回 `ok:true`、未知工具明确报错；本地附注 tag `v0.1.0` 已打。

## 1. 预检（P1）

```text
$ .ci-venv/Scripts/python.exe -m pytest -q      # OBSIDIAN_VAULT_PATH=.ci-vault
........                                                                 [100%]
8 passed in 8.86s
```

- 工作树干净（`git status --porcelain` 空；`dist/` 本轮加入 .gitignore）。
- `pyproject.toml`：name `obsidian-kb-mcp` / version `0.1.0` / license Apache-2.0 / readme README.md / requires-python `>=3.10`；依赖 `mcp>=1.2.0,<2`、`pyyaml>=6.0`、`websocket-client>=1.6.0`，与 `requirements.txt` 一致。

## 2. 构建（P2）

```text
$ python -m build --outdir dist        # 一次性 venv 装 build，不污染项目 venv
Successfully built obsidian_kb_mcp-0.1.0.tar.gz and obsidian_kb_mcp-0.1.0-py3-none-any.whl
```

| 产物 | 大小 | SHA256 |
|---|---|---|
| `dist/obsidian_kb_mcp-0.1.0-py3-none-any.whl` | 29,550 B | `EE4CF5F08E559F60B9A1E92099D9ECAC6EB3E53DABA9FCC9CCB57C18D2B72168` |
| `dist/obsidian_kb_mcp-0.1.0.tar.gz` | 42,442 B | `7EB6FC4FF2F464F5EBDAE8F08F1235BD5F4169DF30B8F04E3857EEB651F8FEE7` |

- wheel 内 `rules/frontmatter-spec.yaml` 存在；顶层模块 `server.py` / `vault.py` / `cdp.py`；入口 `[console_scripts] obsidian-kb-mcp = server:main`。

## 3. 干净环境冒烟（P3）

新建一次性 venv（Python 3.12）→ `pip install dist/*.whl` → 以 `obsidian-kb-mcp.exe` 起 stdio 会话（`OBSIDIAN_VAULT_PATH` 指向两篇笔记的临时库）：

```text
INIT:  protocolVersion 2024-11-05, serverInfo {"name":"obsidian-kb","version":"1.30.0"}
TOOLS: 16 ['search_notes', ..., 'get_vault_stats', 'validate_note', 'audit_kb']
STATS: {"ok": true, "vault_path": "...", "note_count": 2, "rest_api_available": false, "cdp_enabled": false, ...}
UNKNOWN: {"content":[{"type":"text","text":"Unknown tool: tool_that_does_not_exist"}], "isError": true}
EXIT: 0
```

反臂（未知工具）返回明确错误而非静默成功；测完删除临时 venv。

## 4. 本地 tag（P4）

```text
$ git tag -l 'v*'          # 打之前为空
$ git tag -a v0.1.0 -m "obsidian-kb-mcp v0.1.0: 16 工具 / stdio+http / 只读模式 / 可选 CDP"
$ git for-each-ref refs/tags/v0.1.0
refs/tags/v0.1.0  tag  2c3620f  ->  <发布提交>
```

⛔ 未 push tag。

## 5. 停手点

`docs/release-v0.1.0.md` §4 已列好逐条 push 与建 Release 的命令；**执行前需要人授权**（会改远端，且需要 Gitee 凭据）。

## 6. 可写 / 不可写句式

可写：
- 「提供 16 个 MCP 工具，stdio 与 streamable-http 两种传输，只读模式可选」
- 「DSH（DeepSeek Harness）与 Trae CN 两个客户端已实调 `get_vault_stats`」
- 「v0.1.0 发布物为 wheel + sdist，wheel 内含 frontmatter 规范文件」

不可写：
- 「有外部用户 / 下载量 N」
- 「已被 Claude Desktop / Cursor 验证」（本轮客户端口径是人裁替换为 DSH + Trae CN）
- 「生产级稳定」（0.1.0，单机单写者，CDP 可选）