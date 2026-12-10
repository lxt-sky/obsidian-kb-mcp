# obsidian-kb-mcp v0.1.0

本地 Obsidian 知识库的 MCP Server：16 个工具，覆盖检索、读写、frontmatter 管理、反链与知识库体检。

## 亮点

- **16 个工具**：`search_notes` / `fuzzy_search_notes` / `read_note` / `list_files` / `get_note_info` / `create_note` / `update_note` / `move_note` / `delete_note` / `manage_frontmatter` / `manage_tags` / `get_backlinks` / `execute_dataview` / `get_vault_stats` / `validate_note` / `audit_kb`
- **两种传输**：stdio（默认，客户端拉起子进程）与 streamable-http（`--transport http --host 127.0.0.1 --port 8765`，端点 `/mcp`）
- **只读模式**：`--readonly` 只挂检索与读取类工具
- **CDP 可选**：Obsidian 开着远程调试端口时可用 `execute_dataview` 原生执行 Dataview；关着则明确返回不可用，不静默降级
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

DSH 与 Trae CN 的实测接入过程见 `docs/mcp-接入验证.md`（含截图）。

## 附件

| 文件 | SHA256 |
|---|---|
| `obsidian_kb_mcp-0.1.0-py3-none-any.whl` | `EE4CF5F08E559F60B9A1E92099D9ECAC6EB3E53DABA9FCC9CCB57C18D2B72168` |
| `obsidian_kb_mcp-0.1.0.tar.gz` | `7EB6FC4FF2F464F5EBDAE8F08F1235BD5F4169DF30B8F04E3857EEB651F8FEE7` |

## 限制

- 0.1.0，单机单写者；不做多用户/并发写保护。
- `report/`、`dist/` 不入库；`config.json` 含本机路径，已 gitignore。
- 未在本仓之外分发过，无外部用户数据。

## 4. 发布序列（待人授权）

```bash
cd D:/WorkSpace/Projects/obsidian-kb-mcp
git log --oneline -1                 # 确认要发的提交
git push origin master               # 1) 推主分支
git tag -l 'v0.1.0'                  # 2) 确认本地 tag 在
git push origin v0.1.0               # 3) 推附注 tag
```

4) 网页建 Release：<https://gitee.com/sanmen54/obsidian-kb-mcp/releases/new?tag_name=v0.1.0>
   标题 `v0.1.0`；正文用本文件「亮点 / 安装 / 客户端接入 / 附件 / 限制」；上传两个附件。

## 5. 回滚

- 只打了本地 tag：`git tag -d v0.1.0`
- 已 push tag：`git push origin :refs/tags/v0.1.0`，再删 Gitee Release。
- 已推 master 且发现缺陷：在 `v0.1.1` 修，⛔ 不强推、不挪 tag。