"""共享探针工具：加载 server.py、拉起真实 HTTP 子进程、做 JSON-RPC over HTTP 探活。

为什么需要这些 helper（而不是直接 import server）：
- 目录名 ``mcp-obsidian-kb`` 含连字符，无法 ``import server``，只能用 importlib 按文件路径加载；
- server.py 在 import 时会扫描 vault（约 1~2s），所以模块级只加载一次，两个测试文件共享；
- HTTP 探针只用标准库（http.client / socket / subprocess），**不引入任何第三方依赖**；
- 响应体解析同时兼容纯 JSON 与 SSE（``data: {...}`` 行），不锁定某个 SDK 版本的默认响应模式。
"""
from __future__ import annotations

import http.client
import importlib.util
import json
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

TESTS_DIR = Path(__file__).resolve().parent
KB_DIR = TESTS_DIR.parent
SERVER_PATH = KB_DIR / "server.py"

# server.py 的 import 会加载 config.json + 扫描 vault，成本约 1~2s，进程内只做一次。
_loaded_module: Any | None = None


def load_server() -> Any:
    """按文件路径加载 mcp-obsidian-kb/server.py 并返回模块对象（进程内缓存）。"""
    global _loaded_module
    if _loaded_module is not None:
        return _loaded_module

    spec = importlib.util.spec_from_file_location("obsidian_kb_server", SERVER_PATH)
    assert spec is not None and spec.loader is not None, f"无法加载 {SERVER_PATH}"
    module = importlib.util.module_from_spec(spec)
    # 注册进 sys.modules，避免模块内 dataclass/自引用类解析失败
    sys.modules["obsidian_kb_server"] = module
    spec.loader.exec_module(module)
    _loaded_module = module
    return module


def free_port(host: str = "127.0.0.1") -> int:
    """向内核借一个当前空闲的 TCP 端口（bind :0 后立即关闭）。"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        return int(sock.getsockname()[1])


def wait_tcp_ready(proc: subprocess.Popen, host: str, port: int,
                   timeout: float = 30.0, interval: float = 0.1) -> None:
    """轮询 TCP 连通性，直到端口可连接；子进程提前退出则立刻报错并带上 stderr。"""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            stdout, stderr = proc.communicate()
            raise AssertionError(
                f"server 子进程提前退出 (rc={proc.returncode})\n"
                f"--- stdout ---\n{stdout}\n--- stderr ---\n{stderr}"
            )
        try:
            with socket.create_connection((host, port), timeout=0.5):
                return
        except OSError:
            time.sleep(interval)
    raise AssertionError(f"等待 http://{host}:{port} 可连接超时（{timeout}s）")


def spawn_http_server(port: int, readonly: bool = True,
                      host: str = "127.0.0.1") -> subprocess.Popen:
    """以真实子进程方式启动 server.py（Streamable HTTP）。"""
    args = [
        sys.executable, str(SERVER_PATH),
        "--transport", "http",
        "--host", host,
        "--port", str(port),
    ]
    if readonly:
        args.append("--readonly")
    return subprocess.Popen(
        args,
        cwd=str(KB_DIR),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def stop_process(proc: subprocess.Popen, timeout: float = 10.0) -> None:
    """terminate → wait → kill，确保不残留子进程（含 uvicorn 内部的监听 socket）。"""
    if proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=timeout)


def parse_mcp_messages(body: str) -> list[dict]:
    """把 HTTP 响应体解析成 JSON-RPC 消息列表。

    兼容两种形态：
    - 纯 JSON（``Content-Type: application/json``，可能为单对象）；
    - SSE（``text/event-stream``，每个事件是若干 ``data:`` 行）。
    """
    text = (body or "").strip()
    if not text:
        return []

    if text.startswith("{") or text.startswith("["):
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            parsed = None
        else:
            return parsed if isinstance(parsed, list) else [parsed]

    messages: list[dict] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line.startswith("data:"):
            continue
        data = line[len("data:"):].strip()
        if not data:
            continue
        try:
            messages.append(json.loads(data))
        except json.JSONDecodeError:
            continue
    return messages


def find_message(messages: list[dict], request_id: Any) -> dict | None:
    """按 JSON-RPC id 找响应（忽略 notification / server 主动消息）。"""
    for message in messages:
        if message.get("id") == request_id:
            return message
    return None


def post_with_host(host: str, port: int, payload: dict, host_header: str,
                   timeout: float = 60.0) -> tuple[int, str]:
    """向 127.0.0.1 发 POST，但伪造 Host 头（用于验证 DNS rebinding 白名单）。

    返回 (HTTP 状态码, 响应体文本)。连接始终打本机地址，Host 头由调用方指定。
    """
    conn = http.client.HTTPConnection(host, port, timeout=timeout)
    try:
        conn.request(
            "POST", "/mcp",
            body=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
                "Host": host_header,
            },
        )
        response = conn.getresponse()
        return response.status, response.read().decode("utf-8", "replace")
    finally:
        conn.close()


class HttpClient:
    """极简 MCP Streamable HTTP 客户端（标准库实现，仅覆盖探针需要的四种交互）。"""

    def __init__(self, host: str = "127.0.0.1", port: int = 8765, path: str = "/mcp"):
        self.host = host
        self.port = port
        self.path = path
        self.session_id: str | None = None
        self.protocol_version: str | None = None
        self._next_id = 1

    # -- 低层 ---------------------------------------------------------------
    def _post(self, payload: dict, timeout: float = 60.0):
        headers = {
            "Content-Type": "application/json",
            # Streamable HTTP 要求客户端同时接受 json 与 sse（否则 406）
            "Accept": "application/json, text/event-stream",
        }
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        if self.protocol_version:
            headers["MCP-Protocol-Version"] = self.protocol_version

        conn = http.client.HTTPConnection(self.host, self.port, timeout=timeout)
        try:
            conn.request(
                "POST", self.path,
                body=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                headers=headers,
            )
            response = conn.getresponse()
            status = response.status
            response_headers = {k.lower(): v for k, v in response.getheaders()}
            body = response.read().decode("utf-8", "replace")
        finally:
            conn.close()
        return status, response_headers, body

    # -- 高层 ---------------------------------------------------------------
    def initialize(self, request_id: int = 1) -> tuple[dict, dict]:
        """握手；返回 (initialize result, 响应头)。成功后保存 session id / 协商版本。"""
        status, headers, body = self._post({
            "jsonrpc": "2.0",
            "id": request_id,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "probe", "version": "0"},
            },
        })
        assert status == 200, f"initialize HTTP 状态异常: {status}, body={body!r}"
        message = find_message(parse_mcp_messages(body), request_id)
        assert message is not None, f"initialize 响应里找不到 id={request_id}: body={body!r}"
        assert "result" in message, f"initialize 返回了错误: {message!r}"

        self.session_id = headers.get("mcp-session-id")
        self.protocol_version = message["result"].get("protocolVersion")
        return message["result"], headers

    def notify(self, method: str, params: dict | None = None):
        """发通知（无 id），返回 (status, headers, body)。"""
        payload: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            payload["params"] = params
        return self._post(payload)

    def call(self, method: str, params: dict | None = None,
             request_id: int | None = None, timeout: float = 60.0):
        """发请求，返回 (request_id, 响应消息或 None, status, body)。"""
        if request_id is None:
            request_id = self._next_id
            self._next_id += 1
        status, _headers, body = self._post({
            "jsonrpc": "2.0",
            "id": request_id,
            "method": method,
            "params": params or {},
        }, timeout=timeout)
        message = find_message(parse_mcp_messages(body), request_id)
        return request_id, message, status, body
