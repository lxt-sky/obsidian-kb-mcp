#!/usr/bin/env bash
# CI / 本地统一测试入口：先造一个最小临时 vault，再跑 tests/。
#
# 为什么需要临时 vault：server.py 在 import 时就会加载 config.json 并扫描 vault，
# 而测试只验证「协议 / 传输 / 只读白名单」这些与真实知识库内容无关的行为，
# 所以 CI 上没有用户 vault 时，用一个带 frontmatter 和双链的临时 vault 即可。
#
# 用法：
#   bash scripts/ci_test.sh              # 全量
#   bash scripts/ci_test.sh -k stdio     # 传参给 pytest
#   OBSIDIAN_VAULT_PATH=/path/to/vault bash scripts/ci_test.sh   # 用真实 vault
set -euo pipefail

cd "$(dirname "$0")/.."

PYTHON="${PYTHON:-python}"

# 运行依赖要求 Python >= 3.10（mcp SDK 的 requires-python 即 >=3.10）
"$PYTHON" - <<'PY'
import sys

if sys.version_info < (3, 10):
    sys.exit(f"[ci] 需要 Python >= 3.10，当前 {sys.version.split()[0]}")
PY

if [ -z "${OBSIDIAN_VAULT_PATH:-}" ]; then
  OBSIDIAN_VAULT_PATH="$(mktemp -d)"
  export OBSIDIAN_VAULT_PATH
  mkdir -p "$OBSIDIAN_VAULT_PATH/00-Inbox"
  cat > "$OBSIDIAN_VAULT_PATH/00-Inbox/hello.md" <<'MD'
---
type: permanent
status: active
tags: [测试]
created: 2026-01-01
---
# Hello

CI 冒烟笔记。
MD
  cat > "$OBSIDIAN_VAULT_PATH/MOC.md" <<'MD'
# MOC

- [[hello]]
MD
  echo "[ci] 临时 vault: $OBSIDIAN_VAULT_PATH"
fi

exec "$PYTHON" -m pytest -q "$@"
