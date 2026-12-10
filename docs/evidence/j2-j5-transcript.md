# J2 / J5 原始证据（stdio 会话）

- 采集时间：2026-12-10（Asia/Shanghai）
- 代码版本：`1d18592d0eae2eaa3767977b0b3afa9a1d4ea799`
- 环境：**新建** venv（`python -m venv <TMP>/kb-j2-venv`），Python 3.13.16，依赖按 `requirements.txt` 安装
- 客户端：本仓 `_probe_stdio.py` 的同构探针（逐条写、逐条读，避免 stdin EOF 取消未处理请求）
- vault：`<TMP>/kb-j2-vault`，两个笔记（`00-Inbox/hello.md` 带 frontmatter + `[[MOC]]`，`MOC.md`）；无 `config.json`，只用 `OBSIDIAN_VAULT_PATH`
- 脱敏：本机临时绝对路径替换为 `<TMP>`；无 token / cookie

## 1. 安装（README 原命令）

```text
$ python -m venv <TMP>/kb-j2-venv
$ <TMP>/kb-j2-venv/Scripts/python.exe -m pip install --disable-pip-version-check -r requirements.txt
Collecting mcp<2,>=1.2.0 (from -r requirements.txt (line 4))
  Downloading mcp-1.30.0-py3-none-any.whl (234 kB)
…
Installing collected packages: websocket-client, typing-extensions, …, pydantic-settings, jsonschema, mcp
Successfully installed annotated-types-0.8.0 anyio-4.16.0 attrs-26.1.0 certifi-2026.11.20 cffi-2.1.1
click-8.5.1 cryptography-51.0.1 h11-0.16.0 httpcore-1.0.9 httpx-0.29.0 httpx-sse-0.4.3 idna-3.21
jsonschema-4.26.0 jsonschema-specifications-2025.9.1 mcp-1.30.0 pycparser-3.12 pydantic-2.14.4
pydantic-core-2.50.5 pydantic-settings-2.16.4 pyjwt-2.15.1 python-dotenv-1.2.4 python-multipart-0.0.34
pywin32-312 pyyaml-6.0.4 referencing-0.37.0 rpds-py-2026.9.1 sse-starlette-3.7.1 starlette-1.10.0
typing-extensions-4.16.0 typing-inspection-0.4.5 uvicorn-0.56.0 websocket-client-1.9.2
EXIT=0
```

（直连 PyPI 约 12 分钟，最慢 24 kB/s；未使用镜像，以贴合 README。）

## 2. initialize

请求：

```json
{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"j2-probe","version":"1.0"}}}
```

响应：

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "result": {
    "protocolVersion": "2025-06-18",
    "capabilities": {
      "experimental": {},
      "prompts": { "listChanged": false },
      "resources": { "subscribe": false, "listChanged": false },
      "tools": { "listChanged": false }
    },
    "serverInfo": { "name": "obsidian-kb", "version": "1.30.0" },
    "instructions": "Obsidian 知识库操作工具集。知识库路径已内置配置，所有路径参数使用 vault 相对路径（正斜杠分隔，如 '01-AI编程/02-Areas/11-Agent/MOC.md'）。当不确定文件名时，先用 fuzzy_search_notes 或 search_notes 定位，再用 read_note 读取。写入操作（create/update/move/delete）会直接修改本地文件，请谨慎。"
  }
}
```

## 3. tools/list

```text
count: 16
names: search_notes, fuzzy_search_notes, read_note, list_files, get_note_info,
create_note, update_note, move_note, delete_note, manage_frontmatter, manage_tags,
get_backlinks, execute_dataview, get_vault_stats, validate_note, audit_kb
```

`inputSchema` 导出的参数（`?` = 有默认值/可省略）：

```text
search_notes            query:string?, limit:integer?, search_in_path:string?, tag:string?,
                        frontmatter_field:string?, frontmatter_value:string?, content_search:boolean?
fuzzy_search_notes      query:string, limit:integer?, search_in_path:string?
read_note               path:string, max_chars:integer?
list_files              path:string?, recursive:boolean?, file_filter:string?
get_note_info           path:string
create_note             path:string, content:string?, frontmatter_json:string?, overwrite:boolean?
update_note             path:string, mode:string?, content:string?, search_pattern:string?, replace_text:string?
move_note               src_path:string, dst_path:string
delete_note             path:string
manage_frontmatter      path:string, operation:string, key:string, value_json:string?
manage_tags             path:string, operation:string, tag:string?
get_backlinks           path:string
execute_dataview        query:string, method:string?, limit:integer?, context_file_path:string?
get_vault_stats         （无参数）
validate_note           path:string
audit_kb                path:string?
```

## 4. tools/call — get_vault_stats

```json
{
  "jsonrpc": "2.0",
  "id": 3,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "{\n  \"ok\": true,\n  \"vault_path\": \"<TMP_VAULT>\",\n  \"rest_api_available\": false,\n  \"cdp_enabled\": false,\n  \"cdp_available\": false,\n  \"cdp_port\": 9222,\n  \"note_count\": 2,\n  \"total_size_kb\": 0.2,\n  \"domains\": {\n    \"MOC.md\": 1,\n    \"00-Inbox\": 1\n  },\n  \"unique_tag_count\": 1,\n  \"notes_without_frontmatter\": 1\n}"
      }
    ],
    "structuredContent": {
      "result": "{\n  \"ok\": true,\n  … \n  \"note_count\": 2\n}"
    },
    "isError": false
  }
}
```

## 5. tools/call — read_note

请求参数：`{"path":"00-Inbox/hello.md","max_chars":200}`

```json
{
  "jsonrpc": "2.0",
  "id": 4,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "{\n  \"ok\": true,\n  \"path\": \"00-Inbox/hello.md\",\n  \"source\": \"filesystem\",\n  \"frontmatter\": {\n    \"type\": \"permanent\",\n    \"status\": \"active\",\n    \"tags\": [\n      \"测试\"\n    ],\n    \"created\": \"2026-01-01\"\n  },\n  \"has_frontmatter\": true,\n  \"content\": \"---\\ntype: permanent\\nstatus: active\\ntags: [测试]\\ncreated: 2026-01-01\\n---\\n# Hello J2\\n\\n干净环境冒烟笔记，含一个双链 [[MOC]]。\\n\",\n  \"truncated\": false,\n  \"total_chars\": 106\n}"
      }
    ],
    "isError": false
  }
}
```

## 6. 反臂（J5）：不存在的工具

请求：

```json
{"jsonrpc":"2.0","id":5,"method":"tools/call","params":{"name":"tool_that_does_not_exist","arguments":{}}}
```

响应（原文，未改写）：

```json
{
  "jsonrpc": "2.0",
  "id": 5,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "Unknown tool: tool_that_does_not_exist"
      }
    ],
    "isError": true
  }
}
```

server stderr 同步输出：

```text
Tool 'tool_that_does_not_exist' not listed, no validation will be performed
```

## 7. 进程收尾

```text
===== server exit =====
returncode: 0
stderr: [obsidian-kb MCP] vault=<TMP_VAULT> notes=2 rest_api=off(fs fallback)
Processing request of type ListToolsRequest
Processing request of type CallToolRequest
Processing request of type CallToolRequest
Processing request of type CallToolRequest
Tool 'tool_that_does_not_exist' not listed, no validation will be performed
```

## 8. pytest（同一干净 venv）

```text
$ OBSIDIAN_VAULT_PATH='<TMP>/kb-j2-vault' \
  PYTHON='<TMP>/kb-j2-venv/Scripts/python.exe' bash scripts/ci_test.sh
[ci] python: Python 3.13.16 (<TMP>/kb-j2-venv/Scripts/python.exe)
........                                                                 [100%]
8 passed in 13.50s
```

## 9. 装好的 wheel 复跑（release 形态预演）

第二个干净 venv（`<TMP>/kb-wheel-venv`）装 `obsidian_kb_mcp-0.1.0-py3-none-any.whl` 后，用 `obsidian-kb-mcp` 控制台入口跑同一探针：

```text
count: 16
get_vault_stats → "ok": true, "note_count": 2
read_note       → "ok": true, "source": "filesystem"
反臂            → "Unknown tool: tool_that_does_not_exist", "isError": true
returncode: 0
```

## 10. DSH 客户端真实调用（J3，人裁定客户端口径后补）

本会话宿主 DSH（DeepSeek Harness，desktop profile）已把 `obsidian-kb` 注册为 MCP server。经它调用 `get_vault_stats`，回包（脱敏，去掉本机库路径）：

```json
{"ok": true, "note_count": 157, "total_size_kb": 1260.1,
 "domains": {"03-雪夜枫落的微信": 9, "00-移动开发": 33, "01-AI编程": 83, "02-项目与代码库": 32},
 "unique_tag_count": 162, "notes_without_frontmatter": 0,
 "rest_api_available": false, "cdp_enabled": false, "cdp_available": false}
```

进程证据（server 由 DSH 拉起并保活）：

```text
PID 4548  parent 2776  C:\…\Python312\python.exe  <DEPLOYED_SERVER_PY>   （2026-12-08 15:17:52 启动）
PID 2776  DeepSeek Harness.exe … --expose-internals …\dsh-desktop-host\…  C:\Users\<USER>\.dsh\profiles\desktop …
```

代码一致性：该部署副本的 `server.py` / `vault.py` / `cdp.py` 与本仓对应文件 **SHA256 全同**
（`A08019ECA94A…` / `9DB0FA089203…` / `BAEA7F99FEDD…`），即 DSH 验证的就是本仓实现。

## 11. Trae CN 配置 + 同命令验证（J3）

```text
安装：<TRAE_INSTALL_DIR>（注册表：TRAE CN (User)，3.4.20）
配置：%APPDATA%\Trae CN\User\mcp.json → mcpServers.obsidian-kb { type: stdio, command: <PYTHON312>, args: [<SERVER_PY>] }
解释器：C:\…\Python312\python.exe = 3.12.10，mcp 1.x / pyyaml 6.0.3 已装
```

用 Trae 配置里的同一解释器 + 同一 `server.py` + 真实库跑 stdio 会话：

```text
tools/list count: 16
get_vault_stats → "ok": true, "note_count": 157
read_note("00-Inbox/hello.md") → {"ok": false, "error": "笔记不存在: 00-Inbox/hello.md"}
反臂 tool_that_does_not_exist → "Unknown tool: tool_that_does_not_exist", "isError": true
returncode: 0
```

⇒ Trae 的配置命令可用；IDE 窗口内的那次调用待人侧（见 `docs/mcp-接入验证.md` §3.3）。

## 12. Trae CN 客户端接入的进程级证据（J3，2026-12-10 14:21）

用户打开 Trae CN 后，其 MCP 宿主进程直接拉起本 server（`Win32_Process` 查询，原样摘录）：

```text
PID    PPID   Created             CommandLine
14764  5356   2026-12-10 14:21:47  python.exe  …\mcp-obsidian-kb\server.py
5356   9808   2026-12-10 14:20:52  "Trae CN.exe" --type=utility --utility-sub-type=node.mojom.NodeService …
9808   …      2026-12-10 14:19:53  "Trae CN.exe"                                  （主窗口，标题 … - TRAE CN）
```

- 5356 是 Trae 的 Node utility 进程（MCP 客户端宿主），14764 是它 fork 出的 Python stdio server ⇒ **Trae 侧接入成立**，不是「配置写了但没生效」。
- 另有 PID 5084 的 `python.exe …server.py`，父进程 `DeepSeek Harness.exe`（DSH 侧），两者互不干扰。
- Trae 的 MCP 管理页（插件市场 → 管理 → MCP）显示 `obsidian-kb ✓`，页头「MCP 5」；窗口截图存 `docs/shots/trae-cn-mcp-panel.png`，SHA256 `ACF18409D2FEB1C44BFB36206B30FA303FCE17C50F2785A50C3533C7618FEF61`。
- 日志侧无有效信号：`%APPDATA%\Trae CN\logs\20261210T141953\` 下 `mcp-servers-main.log` 为 0 字节，全文检索 obsidian/mcp 无命中，故以进程树 + 面板为准。
- 边界：那张面板图证明「已加载/已启用/已拉起进程」，**不单独证明** Chat 里发生过一次 `tools/call`；会话内调用由 `docs/shots/trae-cn-get_vault_stats.png` 补齐（§13）。

`<TMP>` = 本机临时目录（不写进仓库配置，不参与发布）。
## 13. Trae CN 会话内调用（人侧，2026-12-10 14:38）

人在 Trae CN 新建任务并让 Agent 调用 `obsidian-kb` 的 `get_vault_stats`。界面把回包渲染成两张表，关键数值：

| 字段 | 值 |
|---|---|
| 笔记总数 | 157 |
| 总体积 | 1260.1 KB |
| 唯一标签数 | 162 |
| 缺 frontmatter 笔记 | 0 |
| 领域分布 | 01-AI编程 83 · 00-移动开发 33 · 02-项目与代码库 32 · 03-雪夜枫落的微信 9 |

- 与 DSH 回包（§10）及命令行探针（§9）三处数值一致，83+33+32+9=157，可交叉复核。
- 状态行保留 `rest_api_available: false`、`cdp_enabled: false`（端口 9222 未连接），说明读类工具在无 REST/CDP 时仍可用。
- 截图：`docs/shots/trae-cn-get_vault_stats.png`（1516×908，人侧原图裁剪左侧任务列表与系统任务栏），SHA256 `1F60F695F847F9DCB1BDA12F20E16419A1BD2E74E9BC1FEB75F51DEF2EA5E0A1`。
- 至此 J3 的「真实调用 + 真截图」在人侧完成；本文档此前的「待人侧」表述以本节为准。
