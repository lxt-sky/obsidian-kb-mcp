# 贡献指南

感谢愿意改进 obsidian-kb-mcp。本项目很小，规则也尽量少——但下面几条**契约**有测试兜底，改动前请先确认。

## 先讨论，再动手

- **Bug**：用仓库的 [Bug 报告模板](.github/ISSUE_TEMPLATE/bug_report.yml) 开 Issue，附「复现步骤 + 期望行为 + 环境信息」，能贴日志更好。
- **新工具、新传输、依赖变更、行为语义变化**：先用 [功能建议模板](.github/ISSUE_TEMPLATE/feature_request.yml) 说明场景，避免 PR 做完了发现方向不对。
- 小修（错别字、注释、文档措辞）可以直接提 PR。
- **安全漏洞不要开公开 Issue**，按 [SECURITY.md](SECURITY.md) 私下报告。

## 开发环境

要求 **Python >= 3.10**（`mcp` SDK 的 `requires-python`）。

```bash
git clone https://github.com/lxt-sky/obsidian-kb-mcp.git
cd obsidian-kb-mcp
python -m venv .venv
source .venv/Scripts/activate      # Windows Git Bash；Linux/macOS 用 .venv/bin/activate
pip install -r requirements-dev.txt

cp config.example.json config.json  # 填 vault_path；api_key 可留空
```

国内网络装依赖建议加镜像：`pip install -r requirements-dev.txt -i https://pypi.tuna.tsinghua.edu.cn/simple`。

> ⚠️ `mcp` SDK 必须留在 `<2`。mcp 2.x 把 `FastMCP` 改名为 `MCPServer`，`mcp.server.fastmcp` 这个导入路径不复存在，
> `requirements.txt` 里的上限就是这个原因；Dependabot 也已忽略 `mcp` 的 major 升级。

## 跑测试

```bash
bash scripts/ci_test.sh            # CI 与本地同一入口
bash scripts/ci_test.sh -k stdio   # 参数直接透传给 pytest
```

**不需要真实知识库**：未设置 `OBSIDIAN_VAULT_PATH` 时，脚本会用 `mktemp -d` 造一个最小 vault
（带 frontmatter 的笔记 + 一条双链），跑完即弃。想拿真实数据试，导出该变量再跑。

CI 由 **GitHub Actions** 承担：push 到 `master` / 提 PR 时，在 Linux、Windows、macOS 上
分别用 Python 3.10 与 3.12 跑同一套命令（[`.github/workflows/ci.yml`](.github/workflows/ci.yml)）；
另有 build job 构建 wheel 与 sdist，并校验 wheel 内确实带 `rules/frontmatter-spec.yaml`。

> Gitee 镜像仓仍保留 `Gitee Go` 流水线（[`.workflow/ci.yml`](.workflow/ci.yml)）。
> 那条流水线因为镜像里可能没有 `ensurepip`，用的是 `pip install --target .ci-deps`
> 再由脚本把目录放到 `sys.path` 最前面；本地/ GitHub 不需要这套绕法。
> 想复现 Gitee 的装法：
>
> ```bash
> pip install -i https://pypi.tuna.tsinghua.edu.cn/simple --ignore-installed \
>   --target .ci-deps -r requirements-dev.txt
> CI_DEPS_DIR="$PWD/.ci-deps" bash scripts/ci_test.sh
> ```

## 不可破坏的契约

以下行为都有测试保护，改掉会让 CI 变红——如果你确实要改，请连测试与文档一起改，并在 PR 里说明理由：

1. **无参数启动 = stdio，注册 16 个工具。** 工具增删要同步 `tests/test_readonly_whitelist.py`
   与 `tests/test_transport_http.py` 里的数量断言，以及 README 的工具清单。
2. **`--readonly` 是「移除工具」而不是「拒绝调用」**：只读模式下恰好摘除 6 个写工具
   （`create_note` / `update_note` / `delete_note` / `move_note` / `manage_frontmatter` / `manage_tags`），
   且该操作幂等。新增写工具必须同时登记进这张白名单。
3. **密钥显式配置，不自动发现。** API Key 只从 `config.json` 或 `OBSIDIAN_API_KEY` 读；
   `config.json` 永远不入库。不要写「自动扫描凭据目录」之类的便利功能。
4. **HTTP 默认只监听回环地址**，并保留 Host 校验（非回环 Host 返回 421 "Invalid Host"），
   用于防 DNS rebinding。
5. **可选依赖必须可降级**：没装 `websocket-client`、或 Obsidian 没开 CDP 时，
   `execute_dataview` 返回降级说明，其余工具照常工作。

## 代码风格

- 语法保持 Python 3.10 可跑：不要用 3.11+ 才有的写法（`Self`、`except*`、`tomllib` 等）。
- 中文注释、类型注解优先；函数职责单一，别为了「抽象」新增层。
- **尽量不引新依赖**；必须引时在 PR 里说明体积/维护成本，并把它做成可降级。
- 不要提交 `config.json`、`_*.py` 临时脚本、`.ci-vault/`、`.ci-venv/`、`dist/`（都已在 `.gitignore` 里）。

## 提交信息

采用 `<type>: <简短说明>` 形式，type 取 `feat` / `fix` / `docs` / `test` / `ci` / `chore` / `refactor`。
正文用中文写清楚「为什么改」，而不只是「改了什么」。

## 提 PR

1. 从 `master` 切分支（如 `feat/http-timeout`）。
2. 本地 `bash scripts/ci_test.sh` 全绿。
3. 提 PR 到 `master`，按 [PR 模板](.github/PULL_REQUEST_TEMPLATE.md) 填契约自检清单；关联 Issue 用 `Refs #123`。
4. CI 变红先看 Actions 日志，本地复现不了就把环境信息贴到 PR 里。