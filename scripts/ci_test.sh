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

# Gitee Go 的 build@python 步骤会把自带的 pytest-html 工具目录注入 PYTHONPATH，
# 那里面的 typing_extensions 是旧版（没有 sentinel），而 anyio / pydantic（mcp 的依赖）
# 会 `from typing_extensions import sentinel` ⇒ 收集阶段直接 ImportError:
#   cannot import name 'sentinel' from 'typing_extensions'
# 测试只能依赖当前解释器已装好的包，所以这里清掉外部注入的路径与用户 site。
if [ -n "${PYTHONPATH:-}" ]; then
  echo "[ci] 忽略外部 PYTHONPATH: $PYTHONPATH"
fi
unset PYTHONPATH
export PYTHONNOUSERSITE=1

# CI 上用 `pip install --target .ci-deps` 装依赖（见 .workflow/ci.yml），
# 这里把该目录放到 sys.path 最前面；本地不设这个变量就用解释器已装好的包。
if [ -n "${CI_DEPS_DIR:-}" ]; then
  if [ -d "$CI_DEPS_DIR" ]; then
    export PYTHONPATH="$CI_DEPS_DIR"
    echo "[ci] 依赖目录: $CI_DEPS_DIR"
  else
    echo "[ci] 警告: CI_DEPS_DIR=$CI_DEPS_DIR 不存在，改用解释器已装的依赖" >&2
  fi
fi

echo "[ci] python: $("$PYTHON" -V 2>&1) ($PYTHON)"

if ! "$PYTHON" -c 'import pytest' >/dev/null 2>&1; then
  echo "[ci] 当前解释器缺少 pytest，请先安装开发依赖: pip install -r requirements-dev.txt" >&2
  exit 1
fi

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
