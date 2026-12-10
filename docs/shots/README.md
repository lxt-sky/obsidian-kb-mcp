# docs/shots

本目录只放**真实客户端**的截图，不放示意图、终端转绘图或伪造回包。

| 文件名 | 状态 | 内容 |
|---|---|---|
| `trae-cn-mcp-panel.png` | **已提供** | Trae CN 主窗口「插件市场 → 管理 → MCP」页：`obsidian-kb ✓` 已启用（页头 MCP 5 项）。SHA256 `ACF18409D2FEB1C44BFB36206B30FA303FCE17C50F2785A50C3533C7618FEF61` |
| `trae-cn-get_vault_stats.png` | **已提供**（人侧 2026-12-10 14:38） | Trae CN 的 Chat 会话里 `get_vault_stats` 的渲染结果：157 篇 / 1260.1 KB / 162 标签 / 0 缺 frontmatter，领域 83·33·32·9。`rest_api_available: false`、`cdp_enabled: false` 状态行保留。原图由人侧提供，仅裁掉左侧任务列表与系统任务栏。SHA256 `1F60F695F847F9DCB1BDA12F20E16419A1BD2E74E9BC1FEB75F51DEF2EA5E0A1` |
| `dsh-get_vault_stats.png` | 可选 | DSH 界面里同一次调用的截图；DSH 侧已有更硬的证据：原始回包 + 进程树（见 `docs/mcp-接入验证.md` §2） |

已提供的图是怎么来的：用 Win32 `GetWindowRect` + `PrintWindow(hwnd, hdc, 2)`（`PW_RENDERFULLCONTENT`）把 Trae CN 窗口实际渲染到 Bitmap 后存盘，不是屏幕拼接、不是示意图。

聊天内那张为什么由人侧完成：本会话能截窗口、能读进程树，但对 Trae 输入框的键盘注入不稳定（`SendKeys`/剪贴板粘贴均未进入编辑区，只有 `Esc` 生效），继续盲点坐标有误触用户会话的风险，因此停手留人侧一分钟完成；人侧已于 14:38 回传，未做任何内容改动。**不伪造截图。**

已存在的可复核证据（非截图）：

- `docs/evidence/j2-j5-transcript.md`：stdio 会话原始 JSON-RPC（initialize / tools/list / tools/call / 反臂）。
- `docs/mcp-接入验证.md` §2–§3：DSH 真实调用回包与进程树；Trae 配置、进程树、MCP 面板截图。
- `docs/MCP-定位与发布.md` §5：干净 venv 安装与测试结果。
- `docs/mcp-release-plan.md` §5：wheel/sdist 产物与 SHA256。

补图时请包含客户端窗口标题/版本区域，避免只截一段无法归属的文本。