"""P-2 行为测试（A）：传输映射、CLI 默认值、真实 HTTP 起服探针、stdio 回归。

设计原则：
- 只在**本机回环**上起服，端口由内核动态分配（不占用默认 8765，避免与开发中的实例冲突）；
- HTTP 探针走真实子进程 + 真实 HTTP 请求，覆盖 initialize / notifications/initialized /
  tools/list / tools/call 全链路，而不是 mock；
- stdio 回归用于证明「默认行为仍是纯 stdio，且写工具未被误删」。
"""
from __future__ import annotations

import json
import queue
import re
import subprocess
import sys
import threading

import pytest

import probe_util

# 协议版本固定为 2025-06-18：这是 P-2 落地时 server.py 对齐的 MCP 版本。
PROTOCOL_VERSION = "2025-06-18"


# ---------------------------------------------------------------------------
# 1. TRANSPORT_MAP / resolve_transport 纯单测
# ---------------------------------------------------------------------------
def test_resolve_transport_mapping():
    server = probe_util.load_server()

    assert server.resolve_transport("stdio") == "stdio"
    assert server.resolve_transport("http") == "streamable-http"
    assert server.resolve_transport("sse") == "sse"

    for unknown in ("websocket", "", "Streamable-HTTP", "http ", "sse "):
        with pytest.raises(ValueError):
            server.resolve_transport(unknown)


# ---------------------------------------------------------------------------
# 2. CLI 默认值单测：不带参数 = 旧版行为（stdio / 127.0.0.1 / 8765 / 非只读）
# ---------------------------------------------------------------------------
def test_cli_defaults_are_stdio():
    server = probe_util.load_server()
    parser = server.build_arg_parser()

    args = parser.parse_args([])
    assert args.transport == "stdio"
    assert args.host == "127.0.0.1"
    assert args.port == 8765
    assert args.readonly is False

    # 显式关闭项也必须可用（--readonly 是 store_true，默认 False 已被上行覆盖）
    assert parser.parse_args(["--readonly"]).readonly is True


# ---------------------------------------------------------------------------
# 3. 真实起服 HTTP 行为测试（核心）
# ---------------------------------------------------------------------------
def test_http_readonly_server_probe():
    server = probe_util.load_server()

    # 动态空闲端口，绝不写死 8765
    port = probe_util.free_port()
    proc = probe_util.spawn_http_server(port, readonly=True)
    try:
        # server 启动时先扫 vault，给足 30s；同时监控子进程是否提前退出
        probe_util.wait_tcp_ready(proc, "127.0.0.1", port, timeout=30.0)

        client = probe_util.HttpClient(port=port)

        # -- initialize ----------------------------------------------------
        init_result, headers = client.initialize(request_id=1)
        assert init_result["serverInfo"]["name"] == "obsidian-kb"
        session_id = headers.get("mcp-session-id")
        assert session_id, f"initialize 响应未下发 mcp-session-id，响应头={headers!r}"

        # -- notifications/initialized（通知，无 id；必须带 session 头）-----
        status, _n_headers, _n_body = client.notify("notifications/initialized")
        assert status in (200, 202), f"notifications/initialized 返回 {status}"

        # -- tools/list：只读 → 恰 10 个，且不含 6 个写工具 ----------------
        req_id, message, status, body = client.call("tools/list", {})
        assert status == 200, f"tools/list HTTP {status}: {body!r}"
        assert message is not None, f"tools/list 无对应 id={req_id} 的响应: {body!r}"
        assert "result" in message, f"tools/list 返回错误: {message!r}"

        names = [tool["name"] for tool in message["result"]["tools"]]
        assert len(names) == 10, f"--readonly 下应为 10 个工具，实际 {len(names)}: {names}"
        assert set(names).isdisjoint(server.WRITE_TOOLS), \
            f"只读模式下仍暴露写工具: {sorted(set(names) & set(server.WRITE_TOOLS))}"
        assert {"read_note", "list_files"} <= set(names), f"缺少读工具: {names}"

        # -- tools/call：直接越权调用 delete_note 必须被拒绝 ----------------
        req_id, message, status, body = client.call(
            "tools/call",
            {"name": "delete_note", "arguments": {"path": "任意.md"}},
        )
        assert status == 200, f"tools/call HTTP {status}: {body!r}"
        assert message is not None, f"tools/call 无对应 id={req_id} 的响应: {body!r}"

        result = message.get("result") or {}
        refused = ("error" in message) or (result.get("isError") is True)
        assert refused, f"只读模式下 delete_note 未被拒绝（出现 ok 结果）: {body!r}"
    finally:
        probe_util.stop_process(proc)


# ---------------------------------------------------------------------------
# 4. stdio 回归测试（核心）：无参数启动仍是 stdio，16 个工具、写工具在
# ---------------------------------------------------------------------------
def test_stdio_default_regression():
    """无参数启动 = 纯 stdio：16 个工具、写工具在。

    注意：必须「逐条写、逐条读」，不能用 ``subprocess.run(input=payload)`` 一次性喂完再看输出。
    新版 mcp 1.x 在 stdin 到达 EOF 后可能立刻取消尚未处理的请求，tools/list 拿不到响应——
    那是测试写法造成的假失败，不是 server 行为回归（2026-11 在 mcp 1.30 上复现并修正写法）。
    """
    # 无参数 = 默认 stdio；stdin 关闭后 server 应自行退出
    proc = subprocess.Popen(
        [sys.executable, str(probe_util.SERVER_PATH)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
        cwd=str(probe_util.KB_DIR),
    )
    assert proc.stdout is not None and proc.stdin is not None and proc.stderr is not None

    # stdout 用后台线程收集：主线程按需 recv，避免在 readline 上无限阻塞
    lines: "queue.Queue[str]" = queue.Queue()

    def _reader() -> None:
        for raw_line in proc.stdout:
            line = raw_line.strip()
            if line:  # stdio 上每行都应是一条 JSON-RPC 消息
                lines.put(line)

    threading.Thread(target=_reader, daemon=True).start()

    def send(message: dict) -> None:
        proc.stdin.write(json.dumps(message) + "\n")
        proc.stdin.flush()

    def recv(timeout: float = 60.0) -> dict:
        try:
            return json.loads(lines.get(timeout=timeout))
        except queue.Empty:
            raise AssertionError(
                f"等待 stdio 响应超时（{timeout}s）\nstderr:\n{proc.stderr.read()}"
            ) from None

    try:
        send({
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "probe", "version": "0"},
            },
        })
        init = recv()
        assert init.get("id") == 1, f"initialize 响应 id 异常: {init!r}"
        assert "result" in init, f"stdio initialize 返回错误: {init!r}"
        assert init["result"]["serverInfo"]["name"] == "obsidian-kb"

        send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        send({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})

        listing = recv()
        assert listing.get("id") == 2, f"tools/list 响应 id 异常: {listing!r}"
        assert "result" in listing, f"stdio tools/list 返回错误: {listing!r}"
        names = [tool["name"] for tool in listing["result"]["tools"]]
        assert len(names) == 16, f"默认 stdio 应有 16 个工具，实际 {len(names)}: {names}"
        assert "delete_note" in names, "默认 stdio 下写工具不应被摘除"
    finally:
        if proc.stdin and not proc.stdin.closed:
            proc.stdin.close()
        try:
            returncode: int | str = proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill()
            returncode = "timeout"
        stderr_text = proc.stderr.read()

    assert returncode == 0, f"stdio server 退出码 {returncode}\nstderr:\n{stderr_text}"
    assert "Traceback" not in stderr_text, f"stdio server stderr 出现异常:\n{stderr_text}"


# ---------------------------------------------------------------------------
# 5. DNS rebinding 白名单：回环保守 vs LAN 放宽（纯单测，不联网）
# ---------------------------------------------------------------------------
def test_transport_security_scope():
    server = probe_util.load_server()

    loopback = server.build_transport_security("127.0.0.1")
    assert loopback.enable_dns_rebinding_protection is True
    assert loopback.allowed_hosts == list(server.LOOPBACK_HOST_PATTERNS), \
        f"回环模式只应放行回环地址，实际 {loopback.allowed_hosts}"

    lan = server.build_transport_security("0.0.0.0")
    assert lan.enable_dns_rebinding_protection is True, "LAN 模式也必须保持 DNS rebinding 防护开启"
    assert set(server.LOOPBACK_HOST_PATTERNS) <= set(lan.allowed_hosts), "LAN 模式仍须放行回环"
    assert "0.0.0.0:*" in lan.allowed_hosts, "显式 --host 0.0.0.0 本身应被放行"
    assert len(lan.allowed_hosts) > len(server.LOOPBACK_HOST_PATTERNS), \
        f"LAN 模式应放行本机真实地址，实际 {lan.allowed_hosts}"


# ---------------------------------------------------------------------------
# 6. 真实起服 Host 头行为：LAN Host 放行、外部域名 421（LAN 接入的阻断点）
# ---------------------------------------------------------------------------
@pytest.mark.skipif(
    sys.platform == "darwin",
    reason="macOS 上绑定 0.0.0.0 后回环连接会被系统应用防火墙静默拦截（无 GUI 无法授权），"
    "与本实现的 Host 白名单无关；该行为已由 Linux / Windows 两个平台覆盖",
)
def test_http_host_header_lan_allowed_foreign_rejected():
    server = probe_util.load_server()
    port = probe_util.free_port()
    proc = probe_util.spawn_http_server(port, readonly=True, host="0.0.0.0")
    try:
        probe_util.wait_tcp_ready(proc, "127.0.0.1", port, timeout=30.0)

        initialize = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "probe", "version": "0"},
            },
        }

        # 取一个「非回环」放行项（本机网卡 IP / 主机名 / 显式 host），模拟局域网客户端的 Host
        candidates = [
            pattern[:-2]
            for pattern in server.build_transport_security("0.0.0.0").allowed_hosts
            if pattern not in server.LOOPBACK_HOST_PATTERNS
        ]
        assert candidates, "LAN 模式应至少放行一个非回环 Host"
        # 优先用真实网卡 IPv4（更贴近 Android 用 PC 局域网 IP 访问的场景），没有时退化到显式 host
        ipv4_candidates = [
            host for host in candidates
            if re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", host) and host != "0.0.0.0"
        ]
        lan_host = (ipv4_candidates or candidates)[0]

        status, body = probe_util.post_with_host("127.0.0.1", port, initialize, f"{lan_host}:{port}")
        assert status == 200, f"LAN Host={lan_host} 被拒: {status} {body!r}"
        assert "serverInfo" in body and "obsidian-kb" in body

        status, body = probe_util.post_with_host(
            "127.0.0.1", port, initialize, f"evil.example.com:{port}"
        )
        assert status == 421, f"外部 Host 应被 421 拒绝，实际 {status} {body!r}"
        assert "Invalid Host" in body
    finally:
        probe_util.stop_process(proc)
