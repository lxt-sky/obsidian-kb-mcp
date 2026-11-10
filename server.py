"""
Obsidian 知识库 MCP Server
跨平台通用：可被 Claude Code、Deepseek Harness、Trae 等任意 MCP 客户端调度。

启动方式：
    python server.py                                   # 默认：stdio 传输（既有客户端不变）
    python server.py --transport http --host 127.0.0.1 --port 8765 --readonly
                                                       # Streamable HTTP（供局域网/Android 连接）
    python server.py --transport sse                   # 旧版 SSE 传输（兼容遗留客户端）

各 Agent 的接入配置见 README.md。
"""
from __future__ import annotations

import argparse
import json
import socket
import sys
from pathlib import Path
from typing import Optional

# 确保能 import 同目录的 vault 模块
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from vault import VaultKB, load_config

# ---------------------------------------------------------------------------
# 初始化
# ---------------------------------------------------------------------------
_config = load_config()
_kb = VaultKB(_config)

# --- 传输与只读模式默认值（P-2；host/port 是 FastMCP 构造函数参数）-------------
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765

# 只读模式摘除的写工具（与 SanmenRAG spec §2.7 R-2 的清单逐字一致）
WRITE_TOOLS = (
    "create_note",
    "update_note",
    "delete_note",
    "move_note",
    "manage_frontmatter",
    "manage_tags",
)

# CLI 取值 -> FastMCP.run() 的传输名
TRANSPORT_MAP = {"stdio": "stdio", "http": "streamable-http", "sse": "sse"}

# 回环地址的 Host/Origin 放行模式（与 FastMCP 在 host=127.0.0.1 时的默认值一致）
LOOPBACK_HOST_PATTERNS = ("127.0.0.1:*", "localhost:*", "[::1]:*")
LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")

mcp = FastMCP(
    "obsidian-kb",
    instructions=(
        "Obsidian 知识库操作工具集。知识库路径已内置配置，所有路径参数使用 vault 相对路径"
        "（正斜杠分隔，如 '01-AI编程/02-Areas/11-Agent/MOC.md'）。"
        "当不确定文件名时，先用 fuzzy_search_notes 或 search_notes 定位，再用 read_note 读取。"
        "写入操作（create/update/move/delete）会直接修改本地文件，请谨慎。"
    ),
    host=DEFAULT_HOST,
    port=DEFAULT_PORT,
)


def build_arg_parser() -> argparse.ArgumentParser:
    """CLI：默认值与旧版完全一致（无参数启动 = 纯 stdio）。"""
    parser = argparse.ArgumentParser(
        prog="server.py",
        description=(
            "Obsidian 知识库 MCP Server。默认 stdio；可选 Streamable HTTP / SSE "
            "供局域网客户端（如 Android）远程连接。"
        ),
    )
    parser.add_argument(
        "--transport",
        choices=("stdio", "http", "sse"),
        default="stdio",
        help="传输方式：stdio（默认）/ http（Streamable HTTP，端点 /mcp）/ sse（旧版 SSE，端点 /sse）",
    )
    parser.add_argument(
        "--host",
        default=DEFAULT_HOST,
        help=f"HTTP/SSE 监听地址，默认 {DEFAULT_HOST}；局域网访问用 0.0.0.0（仅限可信网络）",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_PORT,
        help=f"HTTP/SSE 监听端口，默认 {DEFAULT_PORT}",
    )
    parser.add_argument(
        "--readonly",
        action="store_true",
        help="只读模式：tools/list 摘除写工具，且这些工具的 tools/call 一律被拒绝",
    )
    return parser


def resolve_transport(name: str) -> str:
    """把 CLI 传输名映射为 FastMCP.run() 接受的传输名。"""
    try:
        return TRANSPORT_MAP[name]
    except KeyError:
        raise ValueError(f"未知传输方式: {name!r}（可选: {', '.join(TRANSPORT_MAP)}）") from None


def apply_readonly(server: "FastMCP") -> list[str]:
    """从 server 的工具表摘除写工具；返回实际摘除的工具名（幂等，已不存在则跳过）。"""
    removed: list[str] = []
    for name in WRITE_TOOLS:
        try:
            server.remove_tool(name)
        except Exception:  # ToolError: 工具不存在（例如已被摘除）⇒ 幂等跳过
            continue
        removed.append(name)
    return removed


def _local_host_patterns() -> list[str]:
    """本机可能出现在 Host 头里的「主机名 / 各网卡 IPv4」模式（形如 `值:*`）。

    只用于「显式 --host 非回环」时放宽 FastMCP 的 DNS rebinding Host 白名单：
    FastMCP 在 host=127.0.0.1 构造时会把白名单钉死为回环地址，CLI 改成 0.0.0.0
    后若不改白名单，局域网客户端会收到 `421 Invalid Host header`。
    """
    patterns: set[str] = set()
    try:
        hostname = socket.gethostname()
    except OSError:
        hostname = ""
    if hostname:
        for name in {hostname, hostname.lower(), f"{hostname.lower()}.local"}:
            patterns.add(f"{name}:*")
    try:
        _, _, addresses = socket.gethostbyname_ex(hostname) if hostname else (0, [], [])
    except OSError:
        addresses = []
    for address in addresses:
        if not address.startswith("127."):
            patterns.add(f"{address}:*")
    try:
        # UDP connect 只做路由选路、不发送任何报文，用来拿主出口网卡地址
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("8.8.8.8", 80))
            address = probe.getsockname()[0]
        if address and not address.startswith("127."):
            patterns.add(f"{address}:*")
    except OSError:
        pass
    return sorted(patterns)


def build_transport_security(host: str) -> TransportSecuritySettings:
    """按监听地址生成 DNS rebinding 防护配置：始终开启防护，只放行回环 + 本机真实地址。"""
    allowed_hosts = list(LOOPBACK_HOST_PATTERNS)
    if host not in LOOPBACK_HOSTS:
        for pattern in [f"{host}:*", *_local_host_patterns()]:
            if pattern not in allowed_hosts:
                allowed_hosts.append(pattern)
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=allowed_hosts,
        allowed_origins=[f"http://{pattern}" for pattern in allowed_hosts],
    )


def _j(data) -> str:
    """统一序列化为可读 JSON 字符串返回给 Agent。date 等类型转字符串。"""
    return json.dumps(data, ensure_ascii=False, indent=2, default=str)


# ===========================================================================
# 一、搜索类工具
# ===========================================================================
@mcp.tool()
def search_notes(
    query: str = "",
    limit: int = 20,
    search_in_path: str = "",
    tag: str = "",
    frontmatter_field: str = "",
    frontmatter_value: str = "",
    content_search: bool = True,
) -> str:
    """综合搜索知识库笔记。同时匹配文件名、全文内容、标签和 frontmatter 字段。
    当需要按条件（标签、type、status 等）筛选笔记，或全文检索关键词时使用。

    Args:
        query: 搜索关键词（文件名 + 全文）。留空则仅按 tag/frontmatter 筛选。
        limit: 返回结果数量上限，默认 20。
        search_in_path: 限定搜索范围的目录（vault 相对路径），如 "01-AI编程/"。留空搜索全部。
        tag: 按标签筛选，如 "AI编程"。
        frontmatter_field: 按 frontmatter 字段名筛选，如 "type"、"status"。
        frontmatter_value: frontmatter 字段值，配合 frontmatter_field 使用，如 "moc"。
        content_search: 是否搜索正文内容，默认 true。仅按文件名时可设 false 加速。
    """
    return _j(_kb.search(query, limit, search_in_path, tag, frontmatter_field,
                         frontmatter_value, content_search))


@mcp.tool()
def fuzzy_search_notes(query: str, limit: int = 10, search_in_path: str = "") -> str:
    """模糊文件名搜索（类似 Obsidian 快速切换器 Quick Switcher）。
    当只记得文件名的一部分、不确定完整路径时，用此工具快速定位笔记。

    Args:
        query: 模糊查询字符串，支持部分匹配、子序列、拼写容错。
        limit: 返回数量上限，默认 10。
        search_in_path: 限定目录范围，留空搜索全部。
    """
    hits = _kb.fuzzy_search(query, limit, search_in_path)
    return _j({
        "ok": True,
        "query": query,
        "count": len(hits),
        "results": [{"path": h.path, "name": h.name, "score": round(h.score, 2)} for h in hits],
    })


# ===========================================================================
# 二、读取与浏览类工具
# ===========================================================================
@mcp.tool()
def read_note(path: str, max_chars: int = 8000) -> str:
    """读取笔记完整内容（含 frontmatter）。优先走 REST API，Obsidian 未运行时回退文件系统。
    长笔记会截断，可通过 max_chars 控制；需要元信息用 get_note_info。

    Args:
        path: vault 相对路径，如 "01-AI编程/02-Areas/11-Agent/MOC.md"。
        max_chars: 最大返回字符数，默认 8000，硬上限 30000。
    """
    return _j(_kb.read_note(path, max_chars))


@mcp.tool()
def list_files(path: str = "", recursive: bool = False, file_filter: str = "md") -> str:
    """列出目录下的文件和子目录，用于浏览知识库结构。

    Args:
        path: vault 相对目录路径，留空为知识库根目录。
        recursive: 是否递归列出所有子目录内容，默认 false。
        file_filter: 文件类型过滤，"md"（默认）或 "all"。
    """
    return _j(_kb.list_files(path, recursive, file_filter))


@mcp.tool()
def get_note_info(path: str) -> str:
    """获取笔记元信息：frontmatter、行数、字符数、词数、大小、出链列表。
    不需要全文时用此工具，比 read_note 更轻量。

    Args:
        path: vault 相对路径。
    """
    return _j(_kb.get_note_info(path))


# ===========================================================================
# 三、创建与编辑类工具
# ===========================================================================
@mcp.tool()
def create_note(
    path: str,
    content: str = "",
    frontmatter_json: str = "",
    overwrite: bool = False,
) -> str:
    """创建新笔记，可附带 frontmatter 元数据。会自动创建父目录。

    Args:
        path: 新笔记的 vault 相对路径，如 "_Incubator/我的新想法.md"。
        content: 笔记正文内容（不含 frontmatter）。
        frontmatter_json: frontmatter 的 JSON 字符串，如 '{"type":"permanent","tags":["AI编程"],"status":"草稿"}'。
        overwrite: 文件已存在时是否覆盖，默认 false。
    """
    fm = {}
    if frontmatter_json.strip():
        try:
            fm = json.loads(frontmatter_json)
        except json.JSONDecodeError as e:
            return _j({"ok": False, "error": f"frontmatter_json 解析失败: {e}"})
    return _j(_kb.create_note(path, content, fm or None, overwrite))


@mcp.tool()
def update_note(
    path: str,
    mode: str = "append",
    content: str = "",
    search_pattern: str = "",
    replace_text: str = "",
) -> str:
    """更新已有笔记内容。三种模式：
    - append: 在末尾追加 content
    - replace: 用 content 替换整个正文（保留 frontmatter）
    - search_replace: 把 search_pattern 首次出现替换为 replace_text

    Args:
        path: vault 相对路径。
        mode: append / replace / search_replace。
        content: append 或 replace 模式的内容。
        search_pattern: search_replace 模式的查找文本。
        replace_text: search_replace 模式的替换文本。
    """
    return _j(_kb.update_note(path, mode, content, search_pattern, replace_text))


@mcp.tool()
def move_note(src_path: str, dst_path: str) -> str:
    """移动或重命名笔记。

    Args:
        src_path: 源路径（vault 相对）。
        dst_path: 目标路径（vault 相对）。
    """
    return _j(_kb.move_note(src_path, dst_path))


@mcp.tool()
def delete_note(path: str) -> str:
    """删除笔记（不可恢复，请谨慎）。

    Args:
        path: vault 相对路径。
    """
    return _j(_kb.delete_note(path))


# ===========================================================================
# 四、元数据与图谱类工具
# ===========================================================================
@mcp.tool()
def manage_frontmatter(path: str, operation: str, key: str, value_json: str = "") -> str:
    """原子化管理笔记的 YAML frontmatter 字段。

    Args:
        path: vault 相对路径。
        operation: get（读取）/ set（新增或更新）/ delete（删除）。
        key: frontmatter 字段名，如 "type"、"status"、"tags"。
        value_json: set 操作的字段值（JSON 字符串），如 '"active"'、'["a","b"]'、'2026-09-30'。
    """
    value = None
    if value_json.strip():
        try:
            value = json.loads(value_json)
        except json.JSONDecodeError:
            value = value_json  # 当作纯字符串
    return _j(_kb.manage_frontmatter(path, operation, key, value))


@mcp.tool()
def manage_tags(path: str, operation: str, tag: str = "") -> str:
    """管理笔记标签。

    Args:
        path: vault 相对路径。
        operation: list（列出）/ add（新增）/ remove（删除）。
        tag: 操作的标签名（list 时可留空）。
    """
    return _j(_kb.manage_tags(path, operation, tag))


@mcp.tool()
def get_backlinks(path: str) -> str:
    """获取指向某笔记的所有反向链接（哪些笔记引用了它）。用于分析知识关联网络。

    Args:
        path: 目标笔记的 vault 相对路径。
    """
    return _j(_kb.get_backlinks(path))


@mcp.tool()
def execute_dataview(query: str, method: str = "dql", limit: int = 100,
                     context_file_path: str = "") -> str:
    """执行 Dataview 查询（DQL 或 DataviewJS），返回真实结果。

    优先通过 CDP 在 Obsidian 内原生执行（需 Obsidian 以 --remote-debugging-port=9222
    启动且 OBSIDIAN_CDP_ENABLED=true）；CDP 不可用时返回降级提示，可用 search 工具的
    frontmatter/tag 筛选替代。

    Args:
        query: Dataview 查询语句，如 'LIST FROM "01-AI编程" WHERE status = "active"'；
               method=dataviewjs 时为 JS 代码（可使用 dv 变量）。
        method: dql（默认）或 dataviewjs。
        limit: 结果数量上限（默认 100）。
        context_file_path: 查询上下文文件的 vault 相对路径（用于 'this' 引用），可选。
    """
    return _j(_kb.execute_dataview(query, method, limit, context_file_path))


@mcp.tool()
def get_vault_stats() -> str:
    """获取知识库全局统计：笔记总数、大小、各领域分布、标签数、REST API 状态。
    用于了解知识库概况或检测连接状态。"""
    return _j(_kb.vault_stats())


@mcp.tool()
def validate_note(path: str) -> str:
    """校验单篇笔记是否合乎知识库规范（frontmatter 必填字段、枚举值、tags/日期格式）。
    返回是否合规及具体问题列表。用于写入后自查或审阅单篇笔记。

    Args:
        path: 笔记的 vault 相对路径，如 "01-AI编程/_Incubator/某笔记.md"。
    """
    return _j(_kb.validate_note(path))


@mcp.tool()
def audit_kb(path: str = "") -> str:
    """扫描知识库（或指定子目录），汇总不合规笔记：合规率、按字段统计的问题分布、违规清单。
    用于定期体检知识库规范落实情况。

    Args:
        path: 可选，限定扫描的子目录或单篇笔记路径；留空则扫描整个知识库。
    """
    return _j(_kb.audit_kb(path))


# ===========================================================================
# 入口
# ===========================================================================
def main(argv: Optional[list[str]] = None) -> None:
    """解析 CLI、应用只读白名单、按传输方式启动。

    无参数启动时行为与旧版**完全一致**（stdio + 同一行 stderr 提示）。
    """
    args = build_arg_parser().parse_args(argv)
    transport = resolve_transport(args.transport)

    if args.transport != "stdio":
        # host/port 已在 FastMCP 构造时传入默认值；此处按 CLI 覆盖其 settings 字段
        # （FastMCP.run_streamable_http_async / run_sse_async 实际读取 settings.host/port）
        mcp.settings.host = args.host
        mcp.settings.port = args.port
        # FastMCP 构造时按默认 host（127.0.0.1）把 DNS rebinding Host 白名单钉死为回环；
        # 显式监听 LAN 时需按本机真实地址放宽，否则局域网客户端会收到 421 Invalid Host header
        mcp.settings.transport_security = build_transport_security(args.host)

    removed = apply_readonly(mcp) if args.readonly else []

    # 启动时打印状态，方便排查
    stats = _kb.vault_stats()
    print(
        f"[obsidian-kb MCP] vault={stats['vault_path']} "
        f"notes={stats['note_count']} rest_api={'on' if stats['rest_api_available'] else 'off(fs fallback)'}",
        file=sys.stderr,
    )
    if args.readonly or args.transport != "stdio":
        print(f"[obsidian-kb MCP] transport={transport}", file=sys.stderr)
    if args.readonly:
        print(
            f"[obsidian-kb MCP] readonly=on removed={len(removed)}"
            f" tools={','.join(removed) if removed else '-'}",
            file=sys.stderr,
        )
    if args.transport != "stdio":
        endpoint = "/mcp" if transport == "streamable-http" else "/sse"
        print(
            f"[obsidian-kb MCP] listening on http://{args.host}:{args.port}{endpoint}",
            file=sys.stderr,
        )
        print(
            "[obsidian-kb MCP] dns_rebinding_protection=on allowed_hosts="
            + ",".join(mcp.settings.transport_security.allowed_hosts),
            file=sys.stderr,
        )

    mcp.run(transport=transport)


if __name__ == "__main__":
    main()
