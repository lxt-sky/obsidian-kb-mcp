"""P-2 行为测试（B）：只读白名单 —— WRITE_TOOLS 契约 + apply_readonly 摘除机制。

注意：**不要**对模块级 ``server.mcp`` 调用 ``apply_readonly``（会污染同进程其它用例），
这里每次都新建一个干净的 ``FastMCP("probe")`` 作为被测对象。
"""
from __future__ import annotations

import asyncio

from mcp.server.fastmcp import FastMCP

import probe_util

# 与 SanmenRAG spec §2.7 R-2 对齐的 6 个写工具（逐字）
EXPECTED_WRITE_TOOLS = {
    "create_note",
    "update_note",
    "delete_note",
    "move_note",
    "manage_frontmatter",
    "manage_tags",
}


# ---------------------------------------------------------------------------
# 5. WRITE_TOOLS 契约：恰好这 6 个名字（顺序无关）
# ---------------------------------------------------------------------------
def test_write_tools_whitelist_is_exactly_six():
    server = probe_util.load_server()

    assert isinstance(server.WRITE_TOOLS, (tuple, list))  # 契约写的是 tuple
    assert len(server.WRITE_TOOLS) == 6, f"写工具应为 6 个，实际: {server.WRITE_TOOLS!r}"
    assert set(server.WRITE_TOOLS) == EXPECTED_WRITE_TOOLS
    # 不加 --readonly 时这些工具必须真实存在于模块级 server 上（否则摘除测试会失去意义）
    registered = {tool.name for tool in asyncio.run(server.mcp.list_tools())}
    assert EXPECTED_WRITE_TOOLS <= registered
    assert len(registered) == 16


def _dummy_tool(tag: str):
    """构造签名合法的空工具；显式 name= 覆盖时 __name__ 只用于去重展示。"""
    def fn(path: str = "") -> str:
        return ""

    fn.__name__ = tag
    return fn


# ---------------------------------------------------------------------------
# 6. apply_readonly 机制：摘除 6 个写工具、读工具保留、二次调用幂等
# ---------------------------------------------------------------------------
def test_apply_readonly_removes_write_tools_and_is_idempotent():
    server = probe_util.load_server()

    fresh = FastMCP("probe")
    for name in sorted(EXPECTED_WRITE_TOOLS):
        fresh.add_tool(_dummy_tool(f"dummy_{name}"), name=name, description="dummy write tool")
    fresh.add_tool(_dummy_tool("dummy_read_probe"), name="read_probe",
                   description="dummy read tool")

    before = {tool.name for tool in asyncio.run(fresh.list_tools())}
    assert before == EXPECTED_WRITE_TOOLS | {"read_probe"}

    removed = server.apply_readonly(fresh)
    assert isinstance(removed, list)
    assert len(removed) == 6, f"应摘除 6 个写工具，实际: {removed!r}"
    assert set(removed) == EXPECTED_WRITE_TOOLS

    after = {tool.name for tool in asyncio.run(fresh.list_tools())}
    assert after == {"read_probe"}, f"只读后应只剩读工具，实际: {sorted(after)}"

    # 幂等：再调一次不报错、返回空列表，读工具不受影响
    assert server.apply_readonly(fresh) == []
    assert {tool.name for tool in asyncio.run(fresh.list_tools())} == {"read_probe"}
