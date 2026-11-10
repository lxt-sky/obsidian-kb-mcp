## 变更说明

<!-- 这个 PR 做了什么、为什么这样做。重点写「为什么」。 -->

## 关联 Issue

<!-- 如 Refs #123 / Closes #123 -->

## 变更类型

- [ ] Bug 修复（fix）
- [ ] 新功能 / 新工具（feat）
- [ ] 文档（docs）
- [ ] 测试（test）
- [ ] CI / 构建（ci）
- [ ] 重构（refactor，不改变行为）

## 自检清单

- [ ] 本地 `bash scripts/ci_test.sh` 全绿
- [ ] 没有提交 `config.json`、密钥、`_*.py` 临时脚本或本地 venv
- [ ] 若增删工具：已同步只读白名单与 16 工具数量断言、README 工具清单
- [ ] 若改行为：已确认只读契约（移除工具而非拒绝）、HTTP 默认回环、可选依赖可降级仍然成立
- [ ] 新代码兼容 Python 3.10，未引入不必要的新依赖
- [ ] 相关文档（README / CONTRIBUTING / 规范 YAML）已同步
