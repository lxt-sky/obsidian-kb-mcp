# 安全策略

## 报告漏洞

请**不要**用公开 Issue 报告安全问题。用 GitHub 的
[私密漏洞报告](https://docs.github.com/code-security/security-advisories/guidance-on-reporting-and-writing-information-about-vulnerabilities/privately-reporting-a-security-vulnerability)
（仓库 **Security → Report a vulnerability**）提交，或在仓库主页找到维护者邮箱私下联系。

请尽量附上：

- 受影响的版本 / commit；
- 复现步骤与影响范围（读数据？写文件？命令执行？）；
- 你的环境（操作系统、Python 版本、MCP 客户端）。

## 威胁模型

`obsidian-kb-mcp` 是**单用户、本地优先**的工具，默认假设：

- 运行它的机器与知识库都归同一个用户所有；
- `stdio` 模式下由可信客户端拉起子进程；
- HTTP 模式**默认只监听 `127.0.0.1`**，并且保留 Host 校验以缓解 DNS rebinding。

它**不**提供多用户隔离、鉴权、审计或并发写保护。把 HTTP 端口暴露到局域网 / 公网前，
请自行加反向代理鉴权、TLS 与防火墙规则。

## 密钥处理

- API Key 只从 `config.json` 或 `OBSIDIAN_API_KEY` 读取，代码不做凭据自动发现。
- `config.json` 已列入 `.gitignore`，**不要**把它、真实 vault 路径或 token 贴进 Issue / PR / 截图。
- 若怀疑密钥泄露：在 Obsidian Local REST API 插件里轮换 token，并检查本机 `config.json` 权限。

## 支持范围

安全修复只针对 `master` 上的最新代码；0.x 阶段不维护旧版本分支。