---
card_id: 6125ed3d-8a0a-46fc-829e-e75c82f7637b
role: subcard
commit: 1d18592d0eae2eaa3767977b0b3afa9a1d4ea799
verdict: "J1 过 / J2 过 / J3 通过（DSH 与 Trae CN 均完成真实工具调用，含截图） / J4 方案已给（未发布、未打 tag）/ J5 过"
gaps: "J4 未获发布授权：tag 未打、未 push；其余判据已齐"
addressee: "父卡（G7）/ 人侧"
next: "J4 授权后按 docs/mcp-release-plan.md 执行 commit/tag/push"
date: 2026-12-10
---

# MCP Server 定位与发布（G7 / J1 + J4）

> 结论先说：本仓是一个**可运行的 MCP stdio/HTTP/SSE server**，注册 **16 个工具**；在**全新 venv** 里按 README 装依赖后，`initialize → tools/list(16) → tools/call` 全链路通过，反臂（不存在的工具）返回明确 `isError: true`；`bash scripts/ci_test.sh` 8 项全绿。
> **已完成**：全新 venv 安装与全链路调用、反臂、8 项测试；三方接入按人裁定的客户端口径（DSH + Trae CN）——**DSH 已真实调用成功**，**Trae CN 已启用该 server、实际拉起进程，并在 Chat 会话内完成一次 `get_vault_stats`**（截图 `docs/shots/trae-cn-get_vault_stats.png` 与 `trae-cn-mcp-panel.png`）。
> **未做**：真实发布（无 tag、无 push，按 `docs/mcp-release-plan.md` 记录）。

## 0. 判据对照

| 项 | 结论 | 证据落点 |
|---|---|---|
| J1 入口与工具清单 | **过** | 本文 §1–§4 |
| J2 干净环境装 + 跑 | **过** | 本文 §5；`docs/evidence/j2-j5-transcript.md` |
| J3 三方客户端接入 | **通过**（DSH 与 Trae CN 均真实调用，含截图） | `docs/mcp-接入验证.md` |
| J4 release 路径 | **方案已给，未执行** | `docs/mcp-release-plan.md`；本文 §6 |
| J5 判据可反向 | **过** | §5.4 反臂原始回包 |

## 1. 入口

入口文件：`server.py`（唯一可执行入口；`vault.py` 为数据访问层，`cdp.py` 为可选 Dataview 通道）。

| 启动方式 | 命令 | 传输 / 端点 | 备注 |
|---|---|---|---|
| stdio（默认，客户端首选） | `python server.py` | JSON-RPC over stdio | 无端口；stdout 只走协议，状态行打到 stderr |
| Streamable HTTP | `python server.py --transport http --host 127.0.0.1 --port 8765` | `http://<host>:<port>/mcp` | 默认只监听回环；LAN 需显式 `--host 0.0.0.0` 且自行加鉴权 |
| 旧版 SSE | `python server.py --transport sse` | `http://<host>:<port>/sse` | 兼容遗留客户端 |
| 只读 | 在上面任意命令追加 `--readonly` | 同上 | 从 `tools/list` **摘除** 6 个写工具（不是调用时拒绝） |

等价的其它入口（已实测 `--help` 可用）：`python -m server`（要求 cwd 在仓根或该目录在 `sys.path`）；装好 wheel 后为控制台脚本 `obsidian-kb-mcp`（`[project.scripts]`，见 `pyproject.toml`）。传输仍然是 **stdout/stdin 上的 JSON-RPC**——服务端只往 stdout 写协议帧，状态日志一律走 stderr，客户端配置里不需要也不应该混入日志。

实现要点（`server.py`）：

- `FastMCP("obsidian-kb", instructions=..., host=..., port=...)`（`server.py:56`）；`server.py:23` 把脚本所在目录插入 `sys.path`，因此**必须**以文件方式启动或让该目录在模块搜索路径里。
- CLI → 传输名映射 `TRANSPORT_MAP = {"stdio": "stdio", "http": "streamable-http", "sse": "sse"}`（`server.py:50`）。
- `--readonly` 摘除名单 `WRITE_TOOLS = (create_note, update_note, delete_note, move_note, manage_frontmatter, manage_tags)`（`server.py:40`），`apply_readonly()` 幂等。
- 启动前会 `vault_stats()` 扫一遍库并把一行状态打到 **stderr**（vault 路径、笔记数、REST 是否可用）。

前置条件：

1. Python **>= 3.10**（`mcp` SDK 的要求）。
2. 一个 vault 路径，二选一：
   - `config.json`（从 `config.example.json` 复制，**不入库**）里的 `vault_path`；
   - 或环境变量 `OBSIDIAN_VAULT_PATH`（配置文件不存在时也可用）。
3. 依赖：`pip install -r requirements.txt`（`mcp>=1.2,<2` / `pyyaml` / `websocket-client`）。
4. 可选：`OBSIDIAN_API_KEY` + `obsidian-local-rest-api`（实时读取），`OBSIDIAN_CDP_ENABLED=true` + Obsidian `--remote-debugging-port=9222`（Dataview）。两者都缺也能跑（见 §3）。

## 2. 工具清单（16 个，机器核实）

下表由 `tools/list` 的 `inputSchema` 导出；`?` 表示有默认值/可省略。返回统一是 JSON 字符串（`content[0].text`）。

| # | 工具 | 参数 | 一句话作用 |
|---|---|---|---|
| 1 | `search_notes` | query?, limit?, search_in_path?, tag?, frontmatter_field?, frontmatter_value?, content_search? | 文件名 + 全文 + 标签 + frontmatter 综合检索，可按目录/标签/字段过滤 |
| 2 | `fuzzy_search_notes` | query, limit?, search_in_path? | 模糊文件名搜索（Quick Switcher 式，支持子序列/拼写容错） |
| 3 | `read_note` | path, max_chars? | 读整篇（含 frontmatter），REST 优先、文件系统兜底，可截断 |
| 4 | `list_files` | path?, recursive?, file_filter? | 列目录（可递归、按 md/all 过滤） |
| 5 | `get_note_info` | path | 轻量元信息：frontmatter、行数/字符/词数、出链 |
| 6 | `create_note` | path, content?, frontmatter_json?, overwrite? | 新建笔记，自动建父目录，可带 frontmatter |
| 7 | `update_note` | path, mode?, content?, search_pattern?, replace_text? | `append` / `replace` / `search_replace` 三种更新 |
| 8 | `move_note` | src_path, dst_path | 移动或重命名 |
| 9 | `delete_note` | path | 删除（不可恢复） |
| 10 | `manage_frontmatter` | path, operation, key, value_json? | 原子化 get / set / delete 单个 frontmatter 字段 |
| 11 | `manage_tags` | path, operation, tag? | 标签 list / add / remove |
| 12 | `get_backlinks` | path | 反向链接（谁引用了这篇） |
| 13 | `execute_dataview` | query, method?, limit?, context_file_path? | 执行 Dataview DQL / DataviewJS（需 CDP，否则降级） |
| 14 | `get_vault_stats` | — | 全库统计：笔记数、体积、领域分布、标签数、REST 状态 |
| 15 | `validate_note` | path | 单篇是否符合 `rules/frontmatter-spec.yaml` |
| 16 | `audit_kb` | path? | 全库/子目录体检：合规率、问题分布、违规清单 |

只读模式下 1–5、12、14–16 共 **10** 个保留，6–11 共 **6** 个被摘除（`tests/test_readonly_whitelist.py` 与 `tests/test_transport_http.py` 双重锁定）。

## 3. CDP 依赖是否必需

**不必需，只有 `execute_dataview` 一个工具依赖它，而且是可降级的。**

- `cdp.py:56` 在 `evaluate()` 内部**延迟 import** `websocket`：未安装时返回 `{"ok": false, "error": "缺少依赖 websocket-client: ..."}`，进程不崩。
- `vault.py:722-735`：CDP 不可用且 REST 不可用时，`execute_dataview` 返回
  `{"ok": false, "source": "none", "error": "Dataview 执行需要 CDP。请：1) 以 --remote-debugging-port=9222 启动 Obsidian；2) 设置 OBSIDIAN_CDP_ENABLED=true。", "fallback_hint": "可用 search / fuzzy_search_notes 按 frontmatter/tag 筛选替代。"}`
- 其余 15 个工具、两种传输、只读模式都不触碰 CDP。
- 同理 REST（`obsidian-local-rest-api`）也不是必需：无 `api_key` 时 `rest_available=False`，所有读写走文件系统（`source: "filesystem"`），已在 §5 实测。

## 4. 测试怎么跑 / 当前结果

文档化入口（README 与 CONTRIBUTING 都指向它，CI 同一条）：

```bash
pip install -r requirements-dev.txt
bash scripts/ci_test.sh
```

脚本会用 `mktemp -d` 造最小 vault（含 frontmatter 笔记 + 双链），`unset PYTHONPATH` 并设 `PYTHONNOUSERSITE=1`；不设 `OBSIDIAN_VAULT_PATH` 就不需要真实库。

覆盖点：

- `tests/test_readonly_whitelist.py`：`WRITE_TOOLS` 恰好 6 个；未加 `--readonly` 时注册数恰好 **16**；`apply_readonly` 摘除 6 个且幂等。
- `tests/test_transport_http.py`：传输映射与 CLI 默认值；真实起 HTTP 子进程验证 `initialize` / `notifications/initialized` / `tools/list`（只读 10 个）/ 越权 `delete_note` 被拒；stdio 回归（16 工具、写工具在、退出码 0）；DNS rebinding 白名单（回环保守 / LAN 放宽）；LAN Host 放行、外部 Host 421。

实测（干净 venv，见 §5）：

```
[ci] python: Python 3.13.16 (<venv>/Scripts/python.exe)
........                                                                 [100%]
8 passed in 13.50s
```

## 5. 「本机能否跑通」的判定依据（J2/J5 实测）

**环境是新建的**：`python -m venv <tmp>/kb-j2-venv`，不是仓内既有的 `.ci-venv`；装依赖用 README 的原命令。

```bash
python -m venv <tmp>/kb-j2-venv
<tmp>/kb-j2-venv/Scripts/python.exe -m pip install --disable-pip-version-check -r requirements.txt
# → Successfully installed mcp-1.30.0 pyyaml-6.0.4 websocket-client-1.9.2 …（EXIT=0）
```

临时 vault 只有两个文件（`00-Inbox/hello.md` 带 frontmatter + `[[MOC]]`，`MOC.md`），用环境变量指向它，不写 `config.json`：

```bash
OBSIDIAN_VAULT_PATH='<tmp>/kb-j2-vault' <tmp>/kb-j2-venv/Scripts/python.exe server.py   # 由探针按行喂 JSON-RPC
```

### 5.1 initialize（截断）

```json
{"jsonrpc":"2.0","id":1,"result":{"protocolVersion":"2025-06-18",
 "capabilities":{"experimental":{},"prompts":{"listChanged":false},
 "resources":{"subscribe":false,"listChanged":false},"tools":{"listChanged":false}},
 "serverInfo":{"name":"obsidian-kb","version":"1.30.0"},"instructions":"…"}}
```

### 5.2 tools/list

`count: 16`，名称与 §2 表逐字一致。

### 5.3 tools/call

`get_vault_stats`（无参数）：

```json
{"jsonrpc":"2.0","id":3,"result":{"content":[{"type":"text","text":"{\n  \"ok\": true,\n  \"vault_path\": \"<TMP_VAULT>\",\n  \"rest_api_available\": false,\n  \"cdp_enabled\": false,\n  \"cdp_available\": false,\n  \"cdp_port\": 9222,\n  \"note_count\": 2,\n  \"total_size_kb\": 0.2,\n  \"domains\": {\n    \"MOC.md\": 1,\n    \"00-Inbox\": 1\n  },\n  \"unique_tag_count\": 1,\n  \"notes_without_frontmatter\": 1\n}"}],"isError":false}}
```

`read_note`（`{"path":"00-Inbox/hello.md","max_chars":200}`）返回 `"ok": true, "source": "filesystem", "has_frontmatter": true, "total_chars": 106`，frontmatter 与正文完整。

进程退出码 **0**，stderr 只有：

```
[obsidian-kb MCP] vault=<TMP_VAULT> notes=2 rest_api=off(fs fallback)
Processing request of type ListToolsRequest
…
```

### 5.4 反臂（J5）：不存在的工具

请求：

```json
{"jsonrpc":"2.0","id":5,"method":"tools/call","params":{"name":"tool_that_does_not_exist","arguments":{}}}
```

回包（原文）：

```json
{"jsonrpc":"2.0","id":5,"result":{"content":[{"type":"text","text":"Unknown tool: tool_that_does_not_exist"}],"isError":true}}
```

同时 stderr 有 `Tool 'tool_that_does_not_exist' not listed, no validation will be performed`。
⇒ **错误路径是显式失败（`isError: true` + 明确文案），不是静默成功**；判据可反向。

### 5.5 装好的 wheel 也跑同一套（release 形态预演）

`pyproject.toml` 构建出的 wheel 装进**第二个**干净 venv 后，用 `obsidian-kb-mcp` 控制台入口跑同一探针：16 工具、两次调用成功、反臂 `Unknown tool`、退出码 0。产物与校验见 `docs/mcp-release-plan.md`。

## 6. J4 release 路径（方案，未执行）

一句话：**先 commit `pyproject.toml`，在 release 分支上 `python -m build` 出 sdist+wheel，核对产物后打附注 tag `v0.1.0`，再 push 分支与 tag 并在 Gitee 建 Release；PyPI 可选。** 全量命令、产物清单、校验值、回滚在 `docs/mcp-release-plan.md`。

现状（客观事实）：

- `git tag -l` **空**；远端只有 `origin/master`。
- `pyproject.toml` 是本次新增的**未提交**文件（`git status` 仅 `?? pyproject.toml`）；采用 hatchling，扁平布局不搬迁，`rules/frontmatter-spec.yaml` 与 `vault.py` 同级进 wheel。
- 本地已实跑 `python -m build`：产出 `obsidian_kb_mcp-0.1.0-py3-none-any.whl`（29,550 B）与 `obsidian_kb_mcp-0.1.0.tar.gz`（41,201 B），wheel 内容含 `server.py`/`vault.py`/`cdp.py`/`rules/frontmatter-spec.yaml` 与 `entry_points.txt`。
- **没有** commit、没有 tag、没有 push、没有上传任何 registry。

## 7. 可写句式 / 不可写句式

可写（有证据）：

1. 「`obsidian-kb-mcp` 是一个 MCP server，注册 16 个工具，支持 stdio / Streamable HTTP / SSE 三种传输。」
2. 「在全新 venv 里 `pip install -r requirements.txt` 后可完成 `initialize → tools/list(16) → tools/call`，`bash scripts/ci_test.sh` 8 项全绿（Python 3.13.16 实测）。」
3. 「可选依赖都做成了降级：没有 CDP 时 `execute_dataview` 返回降级说明，其余 15 个工具照常工作。」
4. 「已准备最小打包 metadata（hatchling），本地可构建出 sdist 与 wheel，并已在第二个干净 venv 里安装验证。」
5. 「已被 DSH 客户端真实接入并成功调用 `get_vault_stats`（157 篇的库）；Trae CN 已接入、已启用，并在 Chat 会话内完成一次 `get_vault_stats`（157 篇/162 标签，有截图）；反臂调用不存在的工具会收到 `isError: true`，不会静默成功。」

不可写（无证据）：

1. 「已有外部用户 / 已被 N 人使用 / 下载量 N」——**没有**任何外部使用者数据。
2. 「已发布到 PyPI / 已上架 Gitee Release」——**未发布**，tag 都还没打。
3. 「已在 Trae CN 里跑通一次工具调用」——**现在可以说**：Trae 的 Chat 会话内已实际调用 `get_vault_stats` 并渲染结果（`docs/shots/trae-cn-get_vault_stats.png`）；仍不能说「Trae 里跑过全部 16 个工具」或「Trae 下写入类工具已验证」。
4. 「支持 Windows/macOS/Linux 全部客户端」——只在 Windows + Python 3.13 实测过。
5. 「生产可用 / 企业级」——单用户本地场景，HTTP 默认无鉴权。

## 8. 环境异常登记

- 本仓**没有** `.superpowers/sdd/`、`docs/prompts/`，也没有前置卡报告/台账/开机档 ⇒ 子卡制度要求的「五读 + 5 份 SHA256」在本仓无法执行；本卡按代码与卡面直接施工，在此登记，未静默跳过。
- 本次只在 Windows（PowerShell / Git Bash）+ Python 3.13.16 上实测；Python 3.10/3.11/3.12 与 macOS/Linux 未验证。