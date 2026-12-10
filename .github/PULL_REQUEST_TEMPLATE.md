# 变更说明

<!-- 这个 PR 解决什么问题？关联 Issue 用 Refs #123 / Fixes #123 -->

## 类型

- [ ] `fix`：修 bug
- [ ] `feat`：新工具 / 新传输 / 新能力
- [ ] `docs`：文档
- [ ] `test` / `ci`：测试或流水线
- [ ] `refactor` / `chore`：重构或杂项

## 契约自检

以下行为有测试兜底，改动时请逐条确认（详见 [CONTRIBUTING.md](../CONTRIBUTING.md)）：

- [ ] 无参数启动仍是 stdio，且工具数量与 README 一致（当前 16 个）
- [ ] `--readonly` 仍恰好摘除 6 个写工具，且幂等
- [ ] 没有新增"自动发现密钥"逻辑；`config.json` 未入库
- [ ] HTTP 仍只监听回环，Host 校验（DNS rebinding 防护）保留
- [ ] 没装 `websocket-client` / 未开 CDP 时，`execute_dataview` 仍可降级
- [ ] 新增依赖已说明理由，并保持可降级

## 验证

- [ ] `bash scripts/ci_test.sh` 全绿
- [ ] 新增/修改的行为有对应测试；反臂（错误路径）也测了
- [ ] 文档（README / CONTRIBUTING / docstring）与实现同步

## 备注

<!-- 破坏性变更、迁移注意事项、截图等 -->