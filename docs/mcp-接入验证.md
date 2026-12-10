---
card_id: 6125ed3d-8a0a-46fc-829e-e75c82f7637b
role: subcard
commit: 1d18592d0eae2eaa3767977b0b3afa9a1d4ea799
verdict: "J3 通过：DSH 与 Trae CN 均已完成真实工具调用；Trae CN 的 get_vault_stats 结果已在会话内渲染并有截图"
gaps: "无（J3 判据齐）；J4 仍未获发布授权"
addressee: "父卡（G7）/ 人侧"
next: "J4 授权后按 docs/mcp-release-plan.md 执行 commit/tag/push"
date: 2026-12-10
---

# 三方客户端接入验证（G7 / J3）

## 0. 客户端口径（人裁定，覆盖卡面原文）

卡面原写「Claude Desktop 或 Cursor」。用户 2026-12-10 明确：**「没必要限定客户端，装DSH和Trae即可」**，并说明**本机已装 Trae CN**。
本轮因此以 **DSH（DeepSeek Harness，本会话宿主）+ Trae CN** 作为接入客户端；Claude Desktop / Cursor 不再作为验收对象。

## 1. 结论

| 客户端 | 状态 | 证据 |
|---|---|---|
| **DSH**（DeepSeek Harness，desktop profile） | **通过** | 本会话内真实调用 `mcp__obsidian-kb__get_vault_stats` 成功；进程树显示 DSH 主进程直接拉起 `server.py` |
| **Trae CN 3.4.20** | **通过** | `mcp.json` 已含 `obsidian-kb`；MCP 管理页 `obsidian-kb ✓`；Trae 进程拉起 `server.py`（PID 14764 ← 5356）；**Chat 会话内实际调用 `get_vault_stats` 并在界面渲染出 157 篇/162 标签/领域分布**（截图 `docs/shots/trae-cn-get_vault_stats.png`） |

> 两个客户端指向的是**同一份代码**：部署副本 `…\mcp-obsidian-kb\server.py`、`vault.py`、`cdp.py` 与本仓对应文件 **SHA256 全部相同**（`A08019EC…` / `9DB0FA08…` / `BAEA7F99…`），所以验证的是本仓实现，不是另一个分叉。

## 2. DSH（已真跑通）

### 2.1 真实工具调用

本会话宿主即为 DSH 客户端。经它调用 `get_vault_stats`，回包（脱敏，只留统计结论）：

```json
{"ok": true, "note_count": 157, "total_size_kb": 1260.1,
 "domains": {"03-雪夜枫落的微信": 9, "00-移动开发": 33, "01-AI编程": 83, "02-项目与代码库": 32},
 "unique_tag_count": 162, "notes_without_frontmatter": 0,
 "rest_api_available": false, "cdp_enabled": false}
```

### 2.2 进程级证据（客户端确实拉起了这个 server）

```text
PID 4548  Parent 2776  C:\…\Python312\python.exe  …\mcp-obsidian-kb\server.py   （启动于 2026-12-08 15:17:52）
PID 2776  DeepSeek Harness.exe … --expose-internals …\dsh-desktop-host\…  C:\Users\<USER>\.dsh\profiles\desktop …
```

父进程是 DSH 桌面宿主 ⇒ stdio 子进程由 DSH 按 MCP 协议拉起并保活。

### 2.3 DSH 配置片段（占位符）

`~/.dsh/cordis.patch.yml` 中的注册项，形状如下（`<PYTHON>` = 装好依赖的解释器，`<SERVER_PY>` = server.py 绝对路径）：

```yaml
- insert:
    - id: obsidian-kb-mcp
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: obsidian-kb
        transport: stdio
        command: '<PYTHON>'
        args:
          - '<SERVER_PY>'
```

DSH 侧不需要 `env`：`vault_path` / REST 地址 / api_key 统一由 server 自己旁边的 `config.json` 提供（该文件已 gitignore，不入库）。

## 3. Trae CN（接入已成立）

### 3.0 接入证据（进程 + 面板）

Trae CN 运行后，MCP 客户端宿主进程（`Trae CN.exe --type=utility --utility-sub-type=node.mojom.NodeService`，PID 5356）直接拉起了本 server：

```text
PID 14764  Parent 5356  python.exe  …\mcp-obsidian-kb\server.py   创建于 2026-12-10 14:21:47
PID 5356           Trae CN.exe --type=utility --utility-sub-type=node.mojom.NodeService …
```

Trae 的「插件市场 → 管理 → MCP」页把这台 server 列为已启用：

![Trae CN MCP 管理页：obsidian-kb 已启用](shots/trae-cn-mcp-panel.png)

（截图 `docs/shots/trae-cn-mcp-panel.png`，SHA256 `ACF18409D2FEB1C44BFB36206B30FA303FCE17C50F2785A50C3533C7618FEF61`；
画面为 Trae CN 主窗口的 PrintWindow 渲染，右侧即 MCP 管理列表，`obsidian-kb` 带绿色对勾，页头显示 MCP 5 项。）

> 说明：这张图证明的是「Trae 已加载并启用了该 MCP server」，**不是**聊天内工具调用回包；聊天内那一次调用仍待人侧补（原因见 §3.4）。

### 3.1 安装与配置现状

```text
安装：`<TRAE_INSTALL_DIR>`（注册表 DisplayName = TRAE CN (User)，版本 3.4.20）
配置：%APPDATA%\Trae CN\User\mcp.json —— 已有 obsidian-kb 条目（type stdio）
```

配置内容（脱敏）：

```json
{
  "mcpServers": {
    "obsidian-kb": {
      "type": "stdio",
      "command": "<PYTHON312>",
      "args": ["<DEPLOYED_SERVER_PY>"]
    }
  }
}
```

### 3.2 用 Trae 配置里的同一解释器做命令级验证

Trae 的 `command` 是 Python 3.12.10（`mcp` 1.x 已装）。直接用它 + 同一 `server.py` 跑标准 stdio 会话（真实 vault）：

```text
tools/list count: 16
get_vault_stats → "ok": true, "note_count": 157
read_note("00-Inbox/hello.md") → {"ok": false, "error": "笔记不存在: 00-Inbox/hello.md"}   # 正确报错，不是崩溃
反臂 tool_that_does_not_exist → "Unknown tool: tool_that_does_not_exist", "isError": true
returncode: 0
```

⇒ Trae 配置里那条命令**能拉起 16 工具 server 并正确应答**；剩下的是在 Trae 窗口里点一次。

### 3.3 会话内真实调用（已完成）

用户 2026-12-10 14:38 在 Trae CN 新任务里让 Agent 调 `get_vault_stats`，界面把回包渲染成两张表（笔记总数、总体积、唯一标签数、缺 frontmatter 数；领域分布 4 行），并保留了 `rest_api_available: false, cdp_enabled: false` 的状态提示：

![Trae CN 会话内的 get_vault_stats 结果](shots/trae-cn-get_vault_stats.png)

（截图由人侧提供，已裁剪掉左侧任务列表与系统任务栏；`docs/shots/trae-cn-get_vault_stats.png`，SHA256 `1F60F695F847F9DCB1BDA12F20E16419A1BD2E74E9BC1FEB75F51DEF2EA5E0A1`。）

数值与 DSH 侧回包、命令行探针三处一致（157 / 1260.1 KB / 162 / 0；83+33+32+9=157），可交叉复核。

### 3.4 人侧一句话（已由人侧完成，记录备查）

本会话能用 Win32 `PrintWindow` 截到 Trae 窗口、也能确认进程树，但对 IDE 输入框的键盘注入不稳定（`SendKeys`/剪贴板粘贴均未进入编辑区，仅 `Esc` 生效），继续盲点坐标有误触用户会话的风险，故没有代按；这一步由人侧在 14:38 完成并回传截图。原图未做任何内容改动，仅裁掉左侧任务列表与系统任务栏。

## 4. 通用配置模板（给其它客户端复用）

stdio 形态对任何 MCP 客户端都一样，三处占位符替换即可：

```json
{
  "mcpServers": {
    "obsidian-kb": {
      "command": "<PYTHON>",
      "args": ["<SERVER_PY>"],
      "env": { "OBSIDIAN_VAULT_PATH": "<VAULT>" }
    }
  }
}
```

- `env` 可省略，改为在 `server.py` 同目录放 `config.json`（`{"vault_path": "…"}`，已 gitignore）。
- 需要 HTTP 的客户端：`<PYTHON> <SERVER_PY> --transport http --host 127.0.0.1 --port 8765`，端点 `/mcp`；只读加 `--readonly`。
- 真实路径与密钥只写进客户端本机配置，不写进仓库文档/样例。

## 5. 验收勾选

- [x] DSH：`get_vault_stats` 真实返回 `ok: true`（本会话）。
- [x] DSH：进程树证明 server 由客户端拉起。
- [x] Trae CN：`mcp.json` 已有 obsidian-kb 条目。
- [x] Trae CN：用配置中的解释器跑通 `initialize / tools/list(16) / tools/call / 反臂`。
- [x] Trae CN：客户端进程已拉起该 server（PID 14764 ← Trae 5356）。
- [x] Trae CN：MCP 管理页显示 `obsidian-kb ✓`（截图 `trae-cn-mcp-panel.png`）。
- [x] Trae CN：Chat 会话内触发一次并截图（`trae-cn-get_vault_stats.png`，人侧 14:38 完成）。
- [x] 截图已落 `docs/shots/`。

## 6. 截图说明

- `docs/shots/trae-cn-mcp-panel.png` —— Trae CN 主窗口的 MCP 管理页，`obsidian-kb ✓`。真实窗口渲染（`PrintWindow` + `PW_RENDERFULLCONTENT`），非示意图。
- `docs/shots/trae-cn-get_vault_stats.png` —— Trae CN 会话内 `get_vault_stats` 的渲染结果（157 篇 / 1260.1 KB / 162 标签 / 领域 83·33·32·9）。由人侧提供原图，只裁掉左侧任务列表与系统任务栏，内容零改动。
- DSH 侧不依赖截图：原始 JSON-RPC 回包 + 进程树，可复核且更强。