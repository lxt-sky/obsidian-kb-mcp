---
card_id: 6125ed3d-8a0a-46fc-829e-e75c82f7637b
role: subcard
commit: 1d18592d0eae2eaa3767977b0b3afa9a1d4ea799
verdict: "方案已给，未执行（未 commit/tag/push/上传）"
gaps: "缺少发布授权与 Gitee/PyPI 凭据"
addressee: "人侧"
next: "授权后按 §4 顺序执行；先确认 §2 的 tag 未被占用"
date: 2026-12-10
---

# Release 方案（G7 / J4）

> **2026-12-10 更新：仓库主托管已迁到 GitHub。** 本文保留为当时的 Gitee 发布预案；
> 当前发布以 `docs/release-v0.1.0.md`、`.github/workflows/release.yml`（tag `v*` 自动构建并挂附件）
> 为准，Gitee 仅作镜像。

> **本方案未执行。** 当前仓库没有 tag、没有 Release、没有上传任何 registry；本文只给可复现的命令序列与回滚。
> 触发条件：需要人明确授权「提交 + 打 tag + push」。凭据（Gitee token / PyPI token）由人侧持有，本会话不读取、不写入。

## 1. 现状盘点（实测）

```text
$ git tag -l
（空，0 个 tag）

$ git branch -a
* master
  remotes/origin/HEAD -> origin/master
  remotes/origin/master

$ git status --short
?? pyproject.toml        # 本次新增，未提交

$ git log -1 --format='%H %s'
1d18592d0eae2eaa3767977b0b3afa9a1d4ea799 ci: 改用 pip --target 装依赖，修复 runner 无 ensurepip 时 venv 里没有 pytest
```

- 远端：`origin` = `https://gitee.com/sanmen54/obsidian-kb-mcp.git`。
- `pyproject.toml` 是本次补的最小打包 metadata（hatchling），**尚未提交**；内容是发布的前提。
- 既有 CI（`.workflow/ci.yml`）只在 push `master` 时跑测试，不会自动发布。

## 2. 版本与 tag 约定

- 首个发布版本：**`0.1.0`**，tag = **`v0.1.0`**（附注 tag）。
- 语义化版本：修 bug → patch，加工具/加传输 → minor，破坏契约（工具名、默认传输、只读名单）→ major。
- `v*` tag **只增不改**：已存在的 tag 绝不 force push、绝不移动。发布前先跑 `git ls-remote --tags origin` 确认目标 tag 不存在。
- 发布物来自 **tag 指向的 commit**，不允许「工作区里改了但没进 commit 就打包」。

## 3. 发布前检查（全绿才继续）

1. `bash scripts/ci_test.sh` → 8 passed（见 `docs/MCP-定位与发布.md` §4）。
2. `git status --short` 只有预期文件（`pyproject.toml`、`docs/**`、`docs/shots/**`）。
3. `git diff` 里**没有** `config.json`、`_*.py`、`.ci-vault/`、`.ci-venv/`、任何 token / cookie / 本机绝对路径。
4. `grep -rn "D:\\\\\|C:\\\\\|/Users/" README.md docs/ pyproject.toml` 无真实本机路径（占位符 `<REPO>`/`<VAULT>` 除外）。
5. 版本号与 `pyproject.toml` 的 `version` 一致：`grep '^version' pyproject.toml`。

## 4. 命令序列（逐条，占位符按需替换）

```bash
set -euo pipefail
cd <REPO>

# 0) 确认 tag 未被占用（输出为空才继续）
git ls-remote --tags origin | grep -F 'refs/tags/v0.1.0' || true

# 1) 从 master 切发布分支（遵守「不直接 push main」）
git switch -c release/v0.1.0 master

# 2) 提交打包 metadata 与文档
git add pyproject.toml docs/
git commit -m "chore: 补最小打包 metadata 与 MCP 定位/接入/发布文档（G7）"

# 3) 构建（build 用一次性工具环境，不污染项目 venv）
python -m venv <TMP>/build-venv
<TMP>/build-venv/Scripts/python.exe -m pip install -U build
<TMP>/build-venv/Scripts/python.exe -m build --outdir dist/

# 4) 核对产物：必须同时存在 whl 与 tar.gz，且 wheel 内含 rules/
ls -l dist/
python - <<'PY'
import zipfile, glob
whl = glob.glob("dist/*.whl")[0]
names = zipfile.ZipFile(whl).namelist()
need = {"server.py", "vault.py", "cdp.py", "rules/frontmatter-spec.yaml"}
missing = need - set(names)
assert not missing, f"wheel 缺文件: {missing}"
print("wheel ok:", whl)
PY

# 5) 在干净 venv 里装 wheel 并冒烟（initialize + tools/list + get_vault_stats）
python -m venv <TMP>/smoke-venv
<TMP>/smoke-venv/Scripts/python.exe -m pip install dist/*.whl
OBSIDIAN_VAULT_PATH='<TMP>/smoke-vault' <TMP>/smoke-venv/Scripts/python.exe - <<'PY'
# 用官方 SDK 客户端做一次真实 stdio 会话；无 vault 时先建一个最小库
import anyio, json, os
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def main():
    params = StdioServerParameters(command=r"<TMP>/smoke-venv/Scripts/obsidian-kb-mcp.exe", args=[])
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            tools = await s.list_tools()
            assert len(tools.tools) == 16, len(tools.tools)
            res = await s.call_tool("get_vault_stats", {})
            print("tools:", len(tools.tools))
            print("stats ok:", json.loads(res.content[0].text)["ok"])
anyio.run(main)
PY

# 6) 打附注 tag（只在全部检查通过后）
git tag -a v0.1.0 -m "obsidian-kb-mcp 0.1.0"

# 7) 推送分支与 tag（需要人授权 + 凭据）
git push -u origin release/v0.1.0
git push origin v0.1.0

# 8) Gitee Release（网页或 API），附件用第 3 步产物
#    https://gitee.com/sanmen54/obsidian-kb-mcp/releases/new?tag_name=v0.1.0
#    标题：v0.1.0；说明：16 工具 / 三种传输 / 只读模式 / 可选 CDP；附件上传 dist/*.whl dist/*.tar.gz
```

### 4.1 上传 PyPI（可选，且**未验证**）

```bash
<TMP>/build-venv/Scripts/python.exe -m pip install -U twine
<TMP>/build-venv/Scripts/python.exe -m twine check dist/*
<TMP>/build-venv/Scripts/python.exe -m twine upload dist/*     # 需要 PYPI_TOKEN
```

注意：

- 包名 `obsidian-kb-mcp` 在 PyPI 是否可用**未核实**（本会话未联网查 registry，也未上传）；若被占用需改名并同步 README。
- PyPI 上传后不可覆盖同版本，只能 yank + 发新版。
- wheel 是 `py3-none-any`，但**只在 Windows + CPython 3.13 实测**；其它平台未验证。

## 5. 本次实际产物（本地构建，未发布）

构建命令（在装了 `build` + `hatchling` 的干净 venv 里）：

```bash
python -m build --outdir <TMP>/kb-dist
# → Successfully built obsidian_kb_mcp-0.1.0.tar.gz and obsidian_kb_mcp-0.1.0-py3-none-any.whl
```

| 产物 | 大小 | SHA256 |
|---|---|---|
| `obsidian_kb_mcp-0.1.0-py3-none-any.whl` | 29,550 B | `EE4CF5F08E559F60B9A1E92099D9ECAC6EB3E53DABA9FCC9CCB57C18D2B72168` |
| `obsidian_kb_mcp-0.1.0.tar.gz` | 41,201 B | `EFB9A8AC3772C8F6D78FEB074EB1CBB0E269C8C8C378792ABE4C57517ED7AFF2` |

wheel 内容（机器核实）：

```text
cdp.py
rules/frontmatter-spec.yaml
server.py
vault.py
obsidian_kb_mcp-0.1.0.dist-info/{METADATA,WHEEL,entry_points.txt,licenses/LICENSE,RECORD}
entry_points → [console_scripts] obsidian-kb-mcp = server:main
```

> ⚠️ 上面的 SHA256 只对**本次构建**有效。wheel/sdist 内含构建时间戳，重新构建 hash 会变；对外发布时以 Release 页附件与 checksum 文件为准。

## 6. 回滚

按「影响面从小到大」：

```bash
# A. 只打了本地 tag，还没 push
git tag -d v0.1.0

# B. 已 push tag
git push origin :refs/tags/v0.1.0
#    Gitee 网页删除同名 Release（API: DELETE /repos/{owner}/{repo}/releases/{id}）

# C. 已推 release 分支，发现缺陷
git switch master
git revert <release-commit>          # 不用 reset --hard 改写历史
git push origin master

# D. 已上传 PyPI（不可删除同版本）
#    PyPI 网页 → Manage → Yank，然后修版本号发 0.1.1
```

**绝对不要**：`git push --force` 到 `master` 或 `v*` tag、`git tag -f` 覆盖已发布 tag、`git reset --hard` 后强推。

## 7. 未做 / 待授权清单

- [ ] commit `pyproject.toml` 与 `docs/**`（本会话**未提交**）
- [ ] 打 `v0.1.0` tag（**未打**）
- [ ] push 分支与 tag（**未 push**）
- [ ] Gitee Release 附件上传（**未上传**）
- [ ] PyPI 发布（**未发布**，包名可用性也未核实）
- [ ] 发布后复核：`pip install obsidian-kb-mcp==0.1.0` 于全新环境（待发布后执行）