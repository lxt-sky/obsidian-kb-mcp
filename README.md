# obsidian-kb-mcp

[![CI](https://github.com/lxt-sky/obsidian-kb-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/lxt-sky/obsidian-kb-mcp/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/lxt-sky/obsidian-kb-mcp?display_name=tag)](https://github.com/lxt-sky/obsidian-kb-mcp/releases)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue)](https://www.python.org/)
[![MCP](https://img.shields.io/badge/protocol-MCP-4B5563)](https://modelcontextprotocol.io/)
[![License](https://img.shields.io/badge/license-Apache--2.0-green)](LICENSE)

一个把本地 Obsidian 知识库暴露给任意 MCP 客户端的 **MCP server**：让 Claude Code、Codex、Trae、DSH 等 Agent 工具直接检索、读取、写入、校验你的知识库。

用官方 Python SDK（`mcp.server.fastmcp`，FastMCP）实现，**16 个工具**，支持 stdio / Streamable HTTP / SSE 三种传输，默认零端口依赖。

> **English** — An MCP server that exposes a local Obsidian vault to any MCP client: 16 tools for search, read/write, metadata, backlinks, Dataview and frontmatter validation. Ships as stdio / Streamable HTTP / SSE, with a filesystem fallback that works even when Obsidian is closed. Python ≥ 3.10, Apache-2.0.

## 特性

- **真实 MCP 协议实现**：基于官方 `mcp` SDK 的 FastMCP，`@mcp.tool()` 声明工具，schema 由类型注解自动生成。
- **16 个工具**：覆盖搜索 / 读取 / 写入 / 元数据 / 图谱 / 规范校验全场景。
- **混合数据通道**：Obsidian 运行时走 `obsidian-local-rest-api`（实时数据、Dataview）；未运行时自动回退文件系统直读——**永远可用**。
- **三种传输**：`stdio`（默认，兼容所有客户端）/ `streamable-http`（端点 `/mcp`）/ `sse`（旧客户端）。
- **只读模式**：`--readonly` 由白名单移除全部写工具，并把移除结果打印出来，便于审计。
- **密钥显式配置**：API Key 只从 `config.json` 或 `OBSIDIAN_API_KEY` 读取，代码不自动发现；`config.json` 已在 `.gitignore` 中。
- **规范即代码**：`rules/frontmatter-spec.yaml` 描述 frontmatter 规范，`validate_note` / `audit_kb` 两个工具把它落地为可执行校验。
- **跨平台 CI**：GitHub Actions 在 Linux / Windows / macOS 上跑同一套测试（Python 3.10 与 3.12）。

## 工具清单

| 类别 | 工具 | 说明 |
|---|---|---|
| 搜索 | `search_notes` | 文件名 + 全文 + 标签 + frontmatter 综合检索，支持目录/标签/字段过滤 |
| 搜索 | `fuzzy_search_notes` | 模糊文件名搜索（类似 Quick Switcher，支持子序列与拼写容错） |
| 读取 | `read_note` | 读取完整笔记（含 frontmatter），按 `max_chars` 截断 |
| 读取 | `list_files` | 列目录，可递归、可按文件类型过滤 |
| 读取 | `get_note_info` | 轻量元信息：frontmatter / 行数 / 字符数 / 词数 / 出链 |
| 读取 | `get_backlinks` | 反向链接（谁引用了这篇笔记） |
| 写入 | `create_note` | 建笔记（可带 frontmatter），自动建父目录，可 `overwrite` |
| 写入 | `update_note` | `append` / `replace` / `search_replace` 三种更新模式 |
| 写入 | `move_note` | 移动或重命名 |
| 写入 | `delete_note` | 删除（不可恢复，需谨慎） |
| 元数据 | `manage_frontmatter` | 原子化 get / set / delete 单个字段 |
| 元数据 | `manage_tags` | 标签 list / add / remove |
| 查询 | `execute_dataview` | 执行 Dataview DQL 或 DataviewJS（需 Obsidian + CDP，不可用时降级提示） |
| 概览 | `get_vault_stats` | 笔记总数、体积、领域分布、标签数、REST API 状态 |
| 校验 | `validate_note` | 单篇是否合规（必填字段、枚举值、日期格式） |
| 校验 | `audit_kb` | 全库/子目录体检：合规率、问题分布、违规清单 |

## 架构

```
server.py   ← MCP 协议层：FastMCP 实例、16 个 @mcp.tool()、CLI（--transport/--host/--port/--readonly）
vault.py    ← 数据访问层：REST 优先 + 文件系统降级、frontmatter 解析、规范校验、标签/图谱
cdp.py      ← Dataview 通道：通过 CDP 连到运行中的 Obsidian 执行查询（可选依赖 websocket-client）
rules/      ← frontmatter 规范（YAML），被校验工具读取
tests/      ← 只读白名单测试、HTTP 传输测试、共用探针工具
```

设计上把「协议」「数据访问」「可选能力」分开：即使 Obsidian 没开、`websocket-client` 没装，其余 15 个工具照常工作。

## 快速开始

### 方式一：从源码运行

```bash
git clone https://github.com/lxt-sky/obsidian-kb-mcp.git
cd obsidian-kb-mcp
pip install -r requirements.txt   # mcp / pyyaml / websocket-client（后两者可选降级）
cp config.example.json config.json # 填 vault_path；api_key 可留空（仅文件系统模式）
python server.py                   # stdio
```

国内网络可加镜像：`pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple`。

### 方式二：安装 Release 里的 wheel

从 [Releases](https://github.com/lxt-sky/obsidian-kb-mcp/releases) 下载 `obsidian_kb_mcp-<version>-py3-none-any.whl`：

```bash
pip install ./obsidian_kb_mcp-0.1.0-py3-none-any.whl
obsidian-kb-mcp            # 等价于 python server.py，走 stdio
```

### 接进 MCP 客户端

以 Claude Code 的 `.mcp.json` 为例：

```json
{
  "mcpServers": {
    "obsidian-kb": {
      "command": "python",
      "args": ["/path/to/obsidian-kb-mcp/server.py"],
      "env": {
        "OBSIDIAN_VAULT_PATH": "/path/to/your/Obsidian-vault",
        "OBSIDIAN_API_KEY": ""
      }
    }
  }
}
```

远程 / 局域网：

```bash
python server.py --transport http --host 127.0.0.1 --port 8765   # 端点 /mcp
python server.py --transport http --host 127.0.0.1 --readonly     # 只读，移除写工具
python server.py --transport sse                                  # 旧版 SSE，端点 /sse
```

## 测试

一条命令跑完全部测试（自动准备依赖与临时 vault，CI 与本地同一入口）：

```bash
pip install -r requirements-dev.txt
bash scripts/ci_test.sh
```

- `test_readonly_whitelist.py`：验证 `--readonly` 确实移除了全部写工具、只保留读工具。
- `test_transport_http.py`：拉起真实 HTTP 传输子进程，校验 `/mcp` 端点、Host 校验与请求校验失败路径；另有 stdio 回归（逐条读写，确认无参数启动仍是 16 工具）。
- `probe_util.py`：共用探针（异步工具调用、进程探活、端口探测）。

测试不需要真实知识库：未设置 `OBSIDIAN_VAULT_PATH` 时，脚本会用 `mktemp -d`
造一个最小 vault（含 frontmatter 笔记与双链）。想跑真实数据就自行导出该变量。

CI：推送到 `master` 或提 PR 会触发 [GitHub Actions](.github/workflows/ci.yml)，
在 Linux / Windows / macOS × Python 3.10 / 3.12 上跑同一套命令，并额外构建、
校验 wheel 与 sdist。Gitee 镜像仓保留 `Gitee Go` 流水线（`.workflow/ci.yml`）。

## 设计取舍

| 选择 | 理由 |
|---|---|
| REST 优先、文件系统兜底 | Obsidian 关闭时工具链不能整体失效；实时性 vs 可用性折中 |
| 密钥只从配置/环境变量读，不自动发现 | 自动发现意味着代码知道你的 token 存在哪，写进日志就泄露；显式配置是唯一安全默认 |
| 只读用「移除工具」而不是「拒绝调用」 | 对模型侧是结构性的：工具不在列表里，就不可能被误调用 |
| 规范写成 YAML 再落成工具 | 规范能被人读、被工具执行、被 CI 调用，避免文档与实现漂移 |
| 工具返回 JSON 字符串 | 所有 MCP 客户端都能解析，不依赖各自的富内容支持 |
| 单一 `vault.py` 而不是一堆 service | 知识库是单用户本地场景，过度分层只增加跳转成本 |

## 限制

- 单用户、本地优先；HTTP 传输默认只监听回环地址，暴露到局域网请自行加鉴权与防火墙。
- `execute_dataview` 依赖 Obsidian 运行 + `--remote-debugging-port`，否则返回降级提示。
- 不做内容语义索引（向量检索）；搜索是文件名/全文/元数据关键词级别。

## 贡献

- 开发、测试与不可破坏的契约见 [CONTRIBUTING.md](CONTRIBUTING.md)。
- 安全问题请按 [SECURITY.md](SECURITY.md) 私下报告，不要开公开 Issue。
- Bug / 功能建议用仓库的 Issue 模板；PR 会按模板检查契约。

## 许可

[Apache-2.0](LICENSE)