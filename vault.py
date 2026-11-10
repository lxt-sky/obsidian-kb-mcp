"""
Obsidian 知识库操作核心模块
- 混合模式：优先使用 obsidian-local-rest-api（Obsidian 运行时），不可用时回退到文件系统直读
- 所有对外路径均为 vault 相对路径，使用正斜杠分隔（Obsidian 风格），如 "01-AI编程/02-Areas/11-Agent/MOC.md"
"""
from __future__ import annotations

import json
import os
import re
import ssl
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import yaml


# ---------------------------------------------------------------------------
# 配置加载
# ---------------------------------------------------------------------------
def load_config(config_path: Optional[str] = None) -> dict:
    """加载配置文件，环境变量可覆盖关键字段。"""
    base = Path(__file__).resolve().parent
    config_path = config_path or (base / "config.json")
    cfg: dict[str, Any] = {}
    p = Path(config_path)
    if p.exists():
        cfg = json.loads(p.read_text(encoding="utf-8"))
    # 环境变量覆盖
    if os.getenv("OBSIDIAN_VAULT_PATH"):
        cfg["vault_path"] = os.getenv("OBSIDIAN_VAULT_PATH")
    if os.getenv("OBSIDIAN_API_KEY"):
        cfg.setdefault("rest_api", {})["api_key"] = os.getenv("OBSIDIAN_API_KEY")
    if os.getenv("OBSIDIAN_REST_URL"):
        cfg.setdefault("rest_api", {})["base_url"] = os.getenv("OBSIDIAN_REST_URL")
    # CDP 配置（用于真实执行 Dataview DQL/DataviewJS）
    if os.getenv("OBSIDIAN_CDP_ENABLED", "").lower() in ("1", "true", "yes", "on"):
        cfg.setdefault("cdp", {})["enabled"] = True
    if os.getenv("OBSIDIAN_CDP_PORT"):
        try:
            cfg.setdefault("cdp", {})["port"] = int(os.getenv("OBSIDIAN_CDP_PORT"))
        except ValueError:
            pass
    return cfg


# ---------------------------------------------------------------------------
# 数据结构
# ---------------------------------------------------------------------------
@dataclass
class NoteInfo:
    path: str                # vault 相对路径，正斜杠
    name: str                # 文件名（含 .md）
    stem: str                # 文件名（不含扩展名）
    size: int
    mtime: float
    frontmatter: dict = field(default_factory=dict)
    line_count: int = 0
    word_count: int = 0
    has_frontmatter: bool = False


@dataclass
class SearchHit:
    path: str
    name: str
    score: float
    preview: str = ""
    matched_in: str = "content"   # filename | content | tag | frontmatter


# ---------------------------------------------------------------------------
# 核心：VaultKB
# ---------------------------------------------------------------------------
class VaultKB:
    def __init__(self, config: dict):
        self.config = config
        self.vault_root = Path(config["vault_path"]).resolve()
        rest = config.get("rest_api", {})
        self.rest_enabled = rest.get("enabled", True)
        self.rest_base = rest.get("base_url", "http://127.0.0.1:27123").rstrip("/")
        self.rest_secure_base = rest.get("secure_base_url", "https://127.0.0.1:27124").rstrip("/")
        # api_key 仅从配置文件 / 环境变量 OBSIDIAN_API_KEY 读取，不自动发现，由用户显式填写
        self.api_key = rest.get("api_key", "")
        self.timeout = rest.get("timeout_seconds", 5)
        self._rest_ok: Optional[bool] = None  # None=未检测, True/False=检测结果

        self.search_cfg = config.get("search", {})
        self.read_cfg = config.get("read", {})

        # 笔记规范校验（frontmatter 必填/枚举/tags 格式）
        rules = config.get("rules", {})
        self.rules_enabled = rules.get("enabled", True)
        self.rules_spec_path = rules.get("spec_path", "")
        self.audit_violator_limit = rules.get("audit_violator_limit", 50)
        self._spec: Optional[dict] = None  # None=未加载, {}=加载但无可用规则

        # CDP（Chrome DevTools Protocol）—— 真实执行 Dataview
        cdp = config.get("cdp", {})
        self.cdp_enabled = cdp.get("enabled", False)
        self.cdp_host = cdp.get("host", "127.0.0.1")
        self.cdp_port = cdp.get("port", 9222)
        self._cdp = None
        self._cdp_ok: Optional[bool] = None  # None=未检测

    # -- 路径工具 ----------------------------------------------------------
    def to_abs(self, rel_path: str) -> Path:
        """vault 相对路径 -> 绝对路径。"""
        rel = rel_path.replace("\\", "/").lstrip("/")
        return self.vault_root / rel

    def to_rel(self, abs_path: Path) -> str:
        """绝对路径 -> vault 相对路径（正斜杠）。"""
        return abs_path.relative_to(self.vault_root).as_posix()

    def is_note(self, p: Path) -> bool:
        return p.is_file() and p.suffix.lower() == ".md" and ".obsidian" not in p.parts

    def all_note_paths(self) -> list[Path]:
        return [p for p in self.vault_root.rglob("*.md") if self.is_note(p)]

    # -- REST 检测与请求 ---------------------------------------------------
    @property
    def rest_available(self) -> bool:
        if not self.rest_enabled or not self.api_key:
            return False
        if self._rest_ok is None:
            self._rest_ok = self._ping_rest()
        return self._rest_ok

    # -- CDP 检测 ----------------------------------------------------------
    @property
    def cdp_available(self) -> bool:
        if not self.cdp_enabled:
            return False
        if self._cdp_ok is None:
            self._cdp_ok = self._get_cdp().available()
        return self._cdp_ok

    def _get_cdp(self):
        if self._cdp is None:
            from cdp import CDPClient
            self._cdp = CDPClient(self.cdp_host, self.cdp_port, timeout=self.timeout)
        return self._cdp

    def _ping_rest(self) -> bool:
        """检测 REST API 是否可达。"""
        for base in (self.rest_base, self.rest_secure_base):
            try:
                ctx = ssl._create_unverified_context() if base.startswith("https") else None
                req = urllib.request.Request(
                    base + "/vault/",
                    headers={"Authorization": f"Bearer {self.api_key}"},
                )
                with urllib.request.urlopen(req, timeout=self.timeout, context=ctx) as r:
                    if 200 <= r.status < 300:
                        return True
            except Exception:
                continue
        return False

    def _rest_get(self, rel_path: str) -> Optional[str]:
        """通过 REST 读取文件内容。"""
        if not self.rest_available:
            return None
        url = self.rest_base + "/vault/" + urllib.parse.quote(rel_path.replace("\\", "/"))
        try:
            ctx = ssl._create_unverified_context() if url.startswith("https") else None
            req = urllib.request.Request(url, headers={"Authorization": f"Bearer {self.api_key}"})
            with urllib.request.urlopen(req, timeout=self.timeout, context=ctx) as r:
                return r.read().decode("utf-8")
        except Exception:
            return None

    # -- frontmatter 解析 --------------------------------------------------
    _FM_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*\n?", re.DOTALL)

    def parse_frontmatter(self, content: str) -> tuple[dict, str, bool]:
        """返回 (frontmatter_dict, body, has_frontmatter)。date/datetime 归一化为字符串。"""
        m = self._FM_RE.match(content)
        if not m:
            return {}, content, False
        try:
            fm = yaml.safe_load(m.group(1)) or {}
            if not isinstance(fm, dict):
                fm = {}
        except yaml.YAMLError:
            fm = {}
        fm = self._normalize_fm(fm)
        body = content[m.end():]
        return fm, body, True

    @staticmethod
    def _normalize_fm(fm: dict) -> dict:
        """将 date/datetime 等不可 JSON 序列化的类型转为字符串。"""
        import datetime as _dt
        out: dict[str, Any] = {}
        for k, v in fm.items():
            if isinstance(v, (_dt.date, _dt.datetime)):
                out[k] = v.isoformat()
            elif isinstance(v, list):
                out[k] = [x.isoformat() if isinstance(x, (_dt.date, _dt.datetime)) else x for x in v]
            else:
                out[k] = v
        return out

    def dump_frontmatter(self, fm: dict) -> str:
        """将 frontmatter dict 序列化为 YAML 块。"""
        if not fm:
            return ""
        return "---\n" + yaml.safe_dump(fm, allow_unicode=True, sort_keys=False).rstrip() + "\n---\n"

    # -- 规范校验 ----------------------------------------------------------
    _DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

    def _load_spec(self) -> dict:
        """加载 frontmatter 规范定义（只读一次并缓存）。失败返回空 dict。
        相对路径基于本模块（vault.py）所在目录解析，便于打包发布后自包含。"""
        if self._spec is not None:
            return self._spec
        spec: dict = {}
        if self.rules_enabled and self.rules_spec_path:
            p = Path(self.rules_spec_path)
            if not p.is_absolute():
                p = Path(__file__).parent / p
            try:
                txt = p.read_text(encoding="utf-8")
                data = yaml.safe_load(txt) or {}
                if isinstance(data, dict):
                    for field, meta in data.items():
                        if isinstance(meta, dict) and (meta.get("required") or meta.get("allowed_values")):
                            spec[field] = meta
            except Exception:
                spec = {}
        self._spec = spec
        return spec

    def validate_frontmatter(self, fm: dict, rel_path: str = "") -> list[dict]:
        """校验 frontmatter 是否合乎规范，返回问题列表。每项: {level, field, message}。"""
        issues: list[dict] = []
        if not self.rules_enabled:
            return issues
        spec = self._load_spec()
        if not spec:
            return issues
        fm = fm or {}

        for field, meta in spec.items():
            present = field in fm and fm[field] not in (None, "", [])
            if meta.get("required") and not present:
                issues.append({"level": "error", "field": field,
                               "message": f"缺少必填字段 `{field}`"})
            allowed = meta.get("allowed_values")
            if present and allowed:
                val = fm[field]
                if val not in allowed:
                    issues.append({"level": "error", "field": field,
                                   "message": f"字段 `{field}` 值 `{val}` 非法，允许: {allowed}"})

        # tags 格式规范
        if "tags" in fm:
            tags = fm["tags"]
            if isinstance(tags, list):
                if not tags:
                    issues.append({"level": "warning", "field": "tags",
                                   "message": "tags 为空列表"})
                elif isinstance(tags[0], str) and tags[0][:1] in ("_", "-"):
                    issues.append({"level": "warning", "field": "tags",
                                   "message": "tags 首项应为领域标签（不应以 _ 或 - 开头）"})
            elif not isinstance(tags, list):
                issues.append({"level": "warning", "field": "tags",
                               "message": "tags 应为 YAML 列表格式"})

        # created/updated 日期格式
        for dfield in ("created", "updated"):
            if dfield in fm and fm[dfield]:
                v = str(fm[dfield])
                if not self._DATE_RE.match(v):
                    issues.append({"level": "warning", "field": dfield,
                                   "message": f"`{dfield}` 格式应为 YYYY-MM-DD，当前: {v}"})
        return issues

    def _validate_content(self, content: str, rel_path: str = "") -> list[dict]:
        """从笔记全文解析 frontmatter 并校验。"""
        fm, _body, has_fm = self.parse_frontmatter(content)
        issues = self.validate_frontmatter(fm, rel_path)
        if not has_fm and self.rules_enabled and self._load_spec():
            issues.append({"level": "error", "field": "(frontmatter)",
                           "message": "笔记缺少 frontmatter 块"})
        return issues

    def validate_note(self, rel_path: str) -> dict:
        """校验单篇笔记是否合乎规范。"""
        abs_p = self.to_abs(rel_path)
        if not abs_p.exists() or not self.is_note(abs_p):
            return {"ok": False, "error": f"笔记不存在: {rel_path}"}
        content = abs_p.read_text(encoding="utf-8")
        issues = self._validate_content(content, rel_path)
        return {"ok": True, "path": rel_path, "compliant": len(issues) == 0,
                "issue_count": len(issues), "issues": issues}

    def audit_kb(self, rel_path: str = "") -> dict:
        """扫描知识库（或子目录），汇总不合规笔记。"""
        import datetime as _dt
        root = self.to_abs(rel_path) if rel_path else self.vault_root
        if not root.exists():
            return {"ok": False, "error": f"路径不存在: {rel_path}"}
        notes = [p for p in root.rglob("*.md") if self.is_note(p)] if root.is_dir() else (
            [root] if self.is_note(root) else [])

        by_field: dict[str, int] = {}
        violators: list[dict] = []
        compliant = 0
        for p in notes:
            rel = self.to_rel(p)
            try:
                content = p.read_text(encoding="utf-8")
            except Exception:
                continue
            issues = self._validate_content(content, rel)
            if issues:
                for iss in issues:
                    by_field[iss["field"]] = by_field.get(iss["field"], 0) + 1
                if len(violators) < self.audit_violator_limit:
                    violators.append({"path": rel, "issue_count": len(issues),
                                      "issues": issues[:5]})
            else:
                compliant += 1

        total = len(notes)
        return {
            "ok": True,
            "scope": rel_path or "(整个知识库)",
            "total_notes": total,
            "compliant": compliant,
            "violating": total - compliant,
            "compliance_rate": round(compliant / total, 3) if total else 1.0,
            "issues_by_field": dict(sorted(by_field.items(), key=lambda x: -x[1])),
            "violators": violators,
            "truncated": (total - compliant) > len(violators),
            "audited_at": _dt.datetime.now().isoformat(timespec="seconds"),
        }

    # -- 读取 --------------------------------------------------------------
    def read_note(self, rel_path: str, max_chars: Optional[int] = None) -> dict:
        """读取笔记内容。优先 REST，回退文件系统。"""
        max_chars = max_chars or self.read_cfg.get("default_max_chars", 8000)
        hard = self.read_cfg.get("max_chars_hard_limit", 30000)
        max_chars = min(max_chars, hard)

        content = None
        source = "filesystem"
        if self.rest_available:
            content = self._rest_get(rel_path)
            if content is not None:
                source = "rest_api"
        if content is None:
            abs_p = self.to_abs(rel_path)
            if not abs_p.exists() or not self.is_note(abs_p):
                return {"ok": False, "error": f"笔记不存在: {rel_path}"}
            content = abs_p.read_text(encoding="utf-8")

        truncated = len(content) > max_chars
        body = content[:max_chars]
        fm, _, has_fm = self.parse_frontmatter(content)
        return {
            "ok": True,
            "path": rel_path,
            "source": source,
            "frontmatter": fm,
            "has_frontmatter": has_fm,
            "content": body,
            "truncated": truncated,
            "total_chars": len(content),
        }

    def get_note_info(self, rel_path: str) -> dict:
        """获取笔记元信息（frontmatter、行数、大小等）。"""
        abs_p = self.to_abs(rel_path)
        if not abs_p.exists() or not self.is_note(abs_p):
            return {"ok": False, "error": f"笔记不存在: {rel_path}"}
        content = abs_p.read_text(encoding="utf-8")
        fm, body, has_fm = self.parse_frontmatter(content)
        stat = abs_p.stat()
        return {
            "ok": True,
            "path": rel_path,
            "name": abs_p.name,
            "stem": abs_p.stem,
            "size_bytes": stat.st_size,
            "mtime": stat.st_mtime,
            "line_count": content.count("\n") + 1,
            "char_count": len(content),
            "word_count": len(re.findall(r"\S+", body)),
            "frontmatter": fm,
            "has_frontmatter": has_fm,
            "outgoing_links": self._extract_links(content),
        }

    def list_files(self, rel_path: str = "", recursive: bool = False,
                   file_filter: str = "md") -> dict:
        """列出目录下的文件与子目录。"""
        target = self.to_abs(rel_path) if rel_path else self.vault_root
        if not target.exists():
            return {"ok": False, "error": f"路径不存在: {rel_path}"}
        if not target.is_dir():
            return {"ok": False, "error": f"不是目录: {rel_path}"}

        dirs: list[str] = []
        files: list[str] = []
        iterator = target.rglob("*") if recursive else target.iterdir()
        for p in iterator:
            if ".obsidian" in p.parts:
                continue
            rel = self.to_rel(p)
            if p.is_dir():
                dirs.append(rel + "/")
            elif file_filter == "all" or p.suffix.lower() == f".{file_filter}":
                files.append(rel)
        return {
            "ok": True,
            "path": rel_path or "/",
            "directories": sorted(dirs),
            "files": sorted(files),
            "count": len(dirs) + len(files),
        }

    # -- 模糊搜索 ----------------------------------------------------------
    @staticmethod
    def _fuzzy_score(query: str, text: str) -> float:
        """简单模糊匹配评分：子序列匹配 + 连续加分。返回 -inf 表示不匹配。"""
        q = query.lower()
        t = text.lower()
        if q in t:
            # 精确子串，越靠前分越高
            idx = t.index(q)
            base = 100.0 - idx * 0.5
            return base - (len(t) - len(q)) * 0.01
        # 子序列匹配
        qi = 0
        score = 0.0
        last_idx = -1
        for ch in q:
            idx = t.find(ch, last_idx + 1)
            if idx == -1:
                return float("-inf")
            # 连续匹配加分
            if idx == last_idx + 1:
                score += 2.0
            else:
                score += 1.0 - (idx - last_idx) * 0.1
            last_idx = idx
        return score - len(t) * 0.01

    def fuzzy_search(self, query: str, limit: int = 10,
                     search_in_path: str = "") -> list[SearchHit]:
        """模糊文件名搜索（类似 Obsidian Quick Switcher）。"""
        hits: list[SearchHit] = []
        base = self.to_abs(search_in_path) if search_in_path else self.vault_root
        for p in self.all_note_paths():
            if search_in_path and not str(p).startswith(str(base)):
                continue
            stem = p.stem
            score = self._fuzzy_score(query, stem)
            if score > float("-inf"):
                hits.append(SearchHit(path=self.to_rel(p), name=p.name, score=score,
                                      matched_in="filename"))
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:limit]

    # -- 综合搜索 ----------------------------------------------------------
    def _extract_links(self, content: str) -> list[str]:
        return [m.group(1).split("|")[0] for m in re.finditer(r"\[\[([^\]]+)\]\]", content)]

    def search(self, query: str = "", limit: int = 20, search_in_path: str = "",
               tag: str = "", frontmatter_field: str = "", frontmatter_value: str = "",
               content_search: bool = True) -> dict:
        """综合搜索：文件名 + 全文 + 标签 + frontmatter 筛选。"""
        limit = min(limit, self.search_cfg.get("default_limit", 20) * 3)
        preview_chars = self.search_cfg.get("max_content_preview_chars", 300)
        query_lower = query.lower().strip()
        results: list[SearchHit] = []

        for p in self.all_note_paths():
            if search_in_path and not self.to_rel(p).startswith(search_in_path.replace("\\", "/").lstrip("/")):
                continue
            content = ""
            try:
                content = p.read_text(encoding="utf-8")
            except Exception:
                continue
            fm, body, _ = self.parse_frontmatter(content)

            # frontmatter 字段筛选
            if frontmatter_field:
                fv = fm.get(frontmatter_field)
                if fv is None:
                    continue
                if frontmatter_value and str(fv).lower() != frontmatter_value.lower():
                    continue

            # 标签筛选
            if tag:
                tags = fm.get("tags", [])
                if isinstance(tags, str):
                    tags = [tags]
                tag_list = [str(t).lower() for t in (tags or [])]
                # 也检查正文中的 #tag
                body_tags = [m.lower() for m in re.findall(r"(?<!\w)#(\S+)", body)]
                if tag.lower() not in tag_list and tag.lower() not in body_tags:
                    continue

            score = 0.0
            matched_in = "content"
            preview = ""

            # 文件名匹配
            if query_lower:
                fs = self._fuzzy_score(query, p.stem)
                if fs > float("-inf"):
                    score += fs + 50
                    matched_in = "filename"
                # 全文匹配
                if content_search and query_lower in content.lower():
                    score += 30
                    idx = content.lower().find(query_lower)
                    start = max(0, idx - preview_chars // 2)
                    preview = content[start:start + preview_chars].replace("\n", " ")
                    if matched_in == "content":
                        matched_in = "content"
                elif query_lower and fs == float("-inf") and query_lower not in content.lower():
                    # 没有任何匹配且有查询词，跳过（除非仅靠 tag/fm 筛选）
                    if not (tag or frontmatter_field):
                        continue

            # 仅标签/frontmatter 筛选模式（无 query）
            if not query_lower and (tag or frontmatter_field):
                score = 10.0
                preview = body[:preview_chars].replace("\n", " ")
                matched_in = "filter"

            if score > 0 or (tag or frontmatter_field) and not query_lower:
                results.append(SearchHit(path=self.to_rel(p), name=p.name,
                                         score=score, preview=preview, matched_in=matched_in))

        results.sort(key=lambda h: h.score, reverse=True)
        results = results[:limit]
        return {
            "ok": True,
            "query": query,
            "count": len(results),
            "results": [
                {"path": h.path, "name": h.name, "score": round(h.score, 2),
                 "matched_in": h.matched_in, "preview": h.preview}
                for h in results
            ],
        }

    # -- 写入 --------------------------------------------------------------
    def create_note(self, rel_path: str, content: str = "",
                    frontmatter: Optional[dict] = None, overwrite: bool = False) -> dict:
        """创建新笔记。"""
        abs_p = self.to_abs(rel_path)
        if abs_p.exists() and not overwrite:
            return {"ok": False, "error": f"文件已存在（使用 overwrite=true 覆盖）: {rel_path}"}
        abs_p.parent.mkdir(parents=True, exist_ok=True)
        body = ""
        if frontmatter:
            body += self.dump_frontmatter(frontmatter)
        body += content
        abs_p.write_text(body, encoding="utf-8")
        self._rest_ok = None  # 失效缓存
        res = {"ok": True, "path": rel_path, "bytes_written": len(body.encode("utf-8"))}
        warns = self._validate_content(body, rel_path)
        if warns:
            res["compliant"] = False
            res["warnings"] = warns
        return res

    def update_note(self, rel_path: str, mode: str = "append",
                    content: str = "", search_pattern: str = "",
                    replace_text: str = "") -> dict:
        """更新笔记内容。mode: append | replace | search_replace。"""
        abs_p = self.to_abs(rel_path)
        if not abs_p.exists() or not self.is_note(abs_p):
            return {"ok": False, "error": f"笔记不存在: {rel_path}"}
        original = abs_p.read_text(encoding="utf-8")

        if mode == "append":
            new_content = original.rstrip("\n") + "\n" + content
        elif mode == "replace":
            fm, body, has_fm = self.parse_frontmatter(original)
            new_content = (self.dump_frontmatter(fm) if has_fm else "") + content
        elif mode == "search_replace":
            if not search_pattern:
                return {"ok": False, "error": "search_replace 模式需要 search_pattern"}
            if search_pattern not in original:
                return {"ok": False, "error": "未找到匹配的 search_pattern"}
            new_content = original.replace(search_pattern, replace_text, 1)
        else:
            return {"ok": False, "error": f"未知 mode: {mode}（支持 append/replace/search_replace）"}

        abs_p.write_text(new_content, encoding="utf-8")
        res = {"ok": True, "path": rel_path, "mode": mode,
                "original_chars": len(original), "new_chars": len(new_content)}
        warns = self._validate_content(new_content, rel_path)
        if warns:
            res["compliant"] = False
            res["warnings"] = warns
        return res

    def move_note(self, src_rel: str, dst_rel: str) -> dict:
        """移动/重命名笔记。"""
        src = self.to_abs(src_rel)
        dst = self.to_abs(dst_rel)
        if not src.exists() or not self.is_note(src):
            return {"ok": False, "error": f"源笔记不存在: {src_rel}"}
        if dst.exists():
            return {"ok": False, "error": f"目标已存在: {dst_rel}"}
        dst.parent.mkdir(parents=True, exist_ok=True)
        src.rename(dst)
        return {"ok": True, "from": src_rel, "to": dst_rel}

    def delete_note(self, rel_path: str) -> dict:
        """删除笔记。"""
        abs_p = self.to_abs(rel_path)
        if not abs_p.exists() or not self.is_note(abs_p):
            return {"ok": False, "error": f"笔记不存在: {rel_path}"}
        abs_p.unlink()
        return {"ok": True, "deleted": rel_path}

    # -- frontmatter / tags 管理 -------------------------------------------
    def manage_frontmatter(self, rel_path: str, operation: str,
                           key: str, value: Any = None) -> dict:
        """get / set / delete frontmatter 字段。"""
        abs_p = self.to_abs(rel_path)
        if not abs_p.exists() or not self.is_note(abs_p):
            return {"ok": False, "error": f"笔记不存在: {rel_path}"}
        content = abs_p.read_text(encoding="utf-8")
        fm, body, has_fm = self.parse_frontmatter(content)

        if operation == "get":
            return {"ok": True, "path": rel_path, "key": key, "value": fm.get(key),
                    "frontmatter": fm}
        elif operation == "set":
            fm[key] = value
            new_content = self.dump_frontmatter(fm) + body
            abs_p.write_text(new_content, encoding="utf-8")
            return {"ok": True, "path": rel_path, "key": key, "value": value}
        elif operation == "delete":
            if key in fm:
                del fm[key]
                new_content = self.dump_frontmatter(fm) + body if fm else body
                abs_p.write_text(new_content, encoding="utf-8")
            return {"ok": True, "path": rel_path, "key": key, "deleted": key in fm}
        else:
            return {"ok": False, "error": f"未知 operation: {operation}"}

    def manage_tags(self, rel_path: str, operation: str, tag: str = "") -> dict:
        """list / add / remove 标签。"""
        abs_p = self.to_abs(rel_path)
        if not abs_p.exists() or not self.is_note(abs_p):
            return {"ok": False, "error": f"笔记不存在: {rel_path}"}
        content = abs_p.read_text(encoding="utf-8")
        fm, body, has_fm = self.parse_frontmatter(content)
        tags = fm.get("tags", [])
        if isinstance(tags, str):
            tags = [tags]
        tags = [str(t) for t in tags]

        if operation == "list":
            return {"ok": True, "path": rel_path, "tags": tags}
        elif operation == "add":
            if tag and tag not in tags:
                tags.append(tag)
                fm["tags"] = tags
                abs_p.write_text(self.dump_frontmatter(fm) + body, encoding="utf-8")
            return {"ok": True, "path": rel_path, "tags": tags, "added": tag}
        elif operation == "remove":
            before = len(tags)
            tags = [t for t in tags if t != tag]
            fm["tags"] = tags
            abs_p.write_text(self.dump_frontmatter(fm) + body, encoding="utf-8")
            return {"ok": True, "path": rel_path, "tags": tags, "removed": (before > len(tags))}
        else:
            return {"ok": False, "error": f"未知 operation: {operation}"}

    # -- 反向链接 ----------------------------------------------------------
    def get_backlinks(self, rel_path: str) -> dict:
        """获取指向某笔记的反向链接。"""
        abs_p = self.to_abs(rel_path)
        if not abs_p.exists():
            return {"ok": False, "error": f"笔记不存在: {rel_path}"}
        target_stem = abs_p.stem
        target_path = self.to_rel(abs_p)
        # 匹配 [[name]] 或 [[name|alias]] 或 [[path/name]]
        pattern = re.compile(r"\[\[([^\]|]+)(?:\|[^\]]*)?\]\]")
        backlinks: list[dict] = []
        for p in self.all_note_paths():
            if p == abs_p:
                continue
            try:
                content = p.read_text(encoding="utf-8")
            except Exception:
                continue
            for m in pattern.finditer(content):
                link = m.group(1).strip()
                link_stem = Path(link).stem if "/" in link else link
                if link_stem == target_stem or link == target_stem or link == target_path:
                    # 提取上下文
                    start = max(0, m.start() - 40)
                    ctx = content[start:m.end() + 40].replace("\n", " ")
                    backlinks.append({"from": self.to_rel(p), "context": ctx})
                    break
        return {"ok": True, "target": rel_path, "backlink_count": len(backlinks),
                "backlinks": backlinks}

    # -- Dataview（仅 REST 可用时） ---------------------------------------
    def execute_dataview(self, query: str, method: str = "dql", limit: int = 100,
                         context_file_path: str = "") -> dict:
        """执行 Dataview 查询。优先 CDP（真实执行 DQL/DataviewJS），否则降级提示。"""
        if self.cdp_available:
            return self._dataview_via_cdp(query, method, limit, context_file_path)
        if self.rest_available:
            return {"ok": True, "source": "rest", "method": method, "query": query,
                    "note": "REST 模式无法执行 Dataview。启用 CDP 可获得真实 DQL 结果："
                            "1) 以 --remote-debugging-port=9222 启动 Obsidian；"
                            "2) 设置 OBSIDIAN_CDP_ENABLED=true。"}
        return {"ok": False, "source": "none",
                "error": "Dataview 执行需要 CDP。请：1) 以 --remote-debugging-port=9222 启动 Obsidian；"
                         "2) 设置 OBSIDIAN_CDP_ENABLED=true。",
                "fallback_hint": "可用 search / fuzzy_search_notes 按 frontmatter/tag 筛选替代。"}

    def _dataview_via_cdp(self, query: str, method: str, limit: int, context_file_path: str) -> dict:
        """通过 CDP 在 Obsidian 内调用 Dataview API 真实执行查询。"""
        cdp = self._get_cdp()
        q_lit = json.dumps(query)
        if method == "dataviewjs":
            js = (
                "(async()=>{"
                "const dv=app.plugins&&app.plugins.plugins&&app.plugins.plugins.dataview&&app.plugins.plugins.dataview.api;"
                "if(!dv) return JSON.stringify({__cdp_error:'Dataview 插件未安装或未启用'});"
                "try{const __r=await(async(dv)=>{" + query + "\n})(dv);"
                "return JSON.stringify({ok:true,source:'cdp',method:'dataviewjs',values:__r,vault:app.vault.adapter.basePath});}"
                "catch(e){return JSON.stringify({__cdp_error:String(e&&e.message?e.message:e)});}"
                "})()"
            )
        else:
            src_lit = json.dumps(context_file_path) if context_file_path else "null"
            js = (
                "(async()=>{"
                "const dv=app.plugins&&app.plugins.plugins&&app.plugins.plugins.dataview&&app.plugins.plugins.dataview.api;"
                "if(!dv) return JSON.stringify({__cdp_error:'Dataview 插件未安装或未启用'});"
                "try{const r=await dv.query(" + q_lit + "," + src_lit + ");"
                "const v=r.value||r;"
                "return JSON.stringify({ok:true,source:'cdp',method:'dql',successful:r.successful,type:v.type,values:v.values,vault:app.vault.adapter.basePath});}"
                "catch(e){return JSON.stringify({__cdp_error:String(e&&e.message?e.message:e)});}"
                "})()"
            )
        res = cdp.evaluate(js, await_promise=True)
        if not res["ok"]:
            return {"ok": False, "source": "cdp", "error": res["error"]}
        try:
            data = json.loads(res["value"]) if isinstance(res["value"], str) else res["value"]
        except Exception:
            return {"ok": False, "source": "cdp", "error": "CDP 返回无法解析", "raw": str(res["value"])[:500]}
        if isinstance(data, dict) and data.get("__cdp_error"):
            return {"ok": False, "source": "cdp", "error": data["__cdp_error"]}
        if isinstance(data, dict) and isinstance(data.get("values"), list) and len(data["values"]) > limit:
            data["values"] = data["values"][:limit]
            data["truncated"] = True
        if not isinstance(data, dict):
            data = {"ok": True, "source": "cdp", "value": data}
        data.setdefault("source", "cdp")
        return {"ok": True, **data}


    # -- 全局统计 ----------------------------------------------------------
    def vault_stats(self) -> dict:
        notes = self.all_note_paths()
        total_size = sum(p.stat().st_size for p in notes)
        domains: dict[str, int] = {}
        tag_set: set[str] = set()
        no_fm = 0
        for p in notes:
            top = p.relative_to(self.vault_root).parts[0] if p.relative_to(self.vault_root).parts else "/"
            domains[top] = domains.get(top, 0) + 1
            try:
                content = p.read_text(encoding="utf-8")
                fm, _, has_fm = self.parse_frontmatter(content)
                if not has_fm:
                    no_fm += 1
                tags = fm.get("tags", [])
                if isinstance(tags, str):
                    tags = [tags]
                for t in tags or []:
                    tag_set.add(str(t))
            except Exception:
                pass
        return {
            "ok": True,
            "vault_path": str(self.vault_root),
            "rest_api_available": self.rest_available,
            "cdp_enabled": self.cdp_enabled,
            "cdp_available": self.cdp_available,
            "cdp_port": self.cdp_port,
            "note_count": len(notes),
            "total_size_kb": round(total_size / 1024, 1),
            "domains": domains,
            "unique_tag_count": len(tag_set),
            "notes_without_frontmatter": no_fm,
        }
