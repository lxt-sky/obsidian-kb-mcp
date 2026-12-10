# obsidian-kb-mcp v0.1.0

本地 Obsidian 知识库的 MCP Server：16 个工具，覆盖检索、读写、frontmatter 管理、反链与知识库体检。

## 亮点

- **16 个工具**：`search_notes` / `fuzzy_search_notes` / `read_note` / `list_files` / `get_note_info` / `create_note` / `update_note` / `move_note` / `delete_note` / `manage_frontmatter` / `manage_tags` / `get_backlinks` / `execute_dataview` / `get_vault_stats` / `validate_note` / `audit_kb`
- **三种传输**：stdio（默认，客户端拉起子进程）、Streamable HTTP（`--transport http --host 127.0.0.1 --port 8765`，端点 `/mcp`）、旧版 SSE（`--transport sse`，端点 `/sse`）
- **只读模式**：`--readonly` 从工具列表里摘除 6 个写工具（不是调用时拒绝）
- **CDP 可选**：Obsidian 开着远程调试端口时可用 `execute_dataview` 原生执行 Dataview；关着则明确返回不可用，不静默降级
- **永远可用**：Obsidian 没开 REST API 时自动回退文件系统直读，除 Dataview 外的工具照常工作
- **安装即用**：`pip install obsidian_kb_mcp-0.1.0-py3-none-any.whl`，`obsidian-kb-mcp` 直接起 stdio

## 安装

```bash
python -m venv .venv
.venv/Scripts/pip install obsidian_kb_mcp-0.1.0-py3-none-any.whl   # Windows
# .venv/bin/pip install obsidian_kb_mcp-0.1.0-py3-none-any.whl     # macOS / Linux
```

## 客户端接入（stdio）

```json
{
  "mcpServers": {
    "obsidian-kb": {
      "command": "<venv>/Scripts/obsidian-kb-mcp.exe",
      "args": [],
      "env": { "OBSIDIAN_VAULT_PATH": "<你的 vault 绝对路径>" }
    }
  }
}
```

也可以不写 `env`，把 `{"vault_path": "<vault>"}` 放进 `config.json` 与可执行文件同目录。真实路径与密钥只写进本机客户端配置。

DSH 与 Trae CN 的实测接入过程见 [`docs/mcp-接入验证.md`](mcp-接入验证.md)（含截图）。

## 附件

| 文件 | 说明 |
|---|---|
| `obsidian_kb_mcp-0.1.0-py3-none-any.whl` | wheel，含 `server.py` / `vault.py` / `cdp.py` / `rules/`，装完即有 `obsidian-kb-mcp` 命令 |
| `obsidian_kb_mcp-0.1.0.tar.gz` | sdist，含源码、测试与 CI 配置 |

## 限制

- 0.1.0，单机单写者；不做多用户 / 并发写保护。
- HTTP 默认只监听回环地址；暴露到局域网请自行加鉴权与防火墙。
- 搜索是关键词级别（文件名 / 全文 / 元数据），不做向量语义检索。
- 未在 PyPI 发布；请从本 Release 下载 wheel 安装。