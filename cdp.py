"""
CDP (Chrome DevTools Protocol) 客户端 —— 连接以 --remote-debugging-port 启动的 Obsidian。
用途：在 Obsidian 渲染进程的 JS 运行时中执行代码，从而调用 Dataview 插件 API 真正执行 DQL / DataviewJS。
依赖：websocket-client
"""
from __future__ import annotations

import json
import ssl
import urllib.request
from typing import Any, Optional


class CDPError(Exception):
    pass


class CDPClient:
    """轻量 CDP 客户端：每次 evaluate 时发现 page target → 建 WebSocket → Runtime.evaluate → 关闭。"""

    def __init__(self, host: str = "127.0.0.1", port: int = 9222, timeout: float = 5.0):
        self.host = host
        self.port = port
        self.timeout = timeout
        self._base = f"http://{host}:{port}"

    # -- 探测 --------------------------------------------------------------
    def available(self) -> bool:
        """探测 CDP 端点是否就绪（Obsidian 已带调试端口启动）。短超时，避免拖慢调用方。"""
        try:
            with urllib.request.urlopen(f"{self._base}/json/version", timeout=1.0) as r:
                data = json.loads(r.read().decode("utf-8"))
            return "webSocketDebuggerUrl" in data or "Browser" in data
        except Exception:
            return False

    def _pick_page_ws_url(self) -> str:
        """从 /json 目标列表中选一个 page 类型 target 的 webSocketDebuggerUrl。"""
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        with urllib.request.urlopen(f"{self._base}/json", timeout=self.timeout) as r:
            targets = json.loads(r.read().decode("utf-8"))
        # 优先 page；Obsidian 主窗口一般是 page
        pages = [t for t in targets if t.get("type") == "page" and t.get("webSocketDebuggerUrl")]
        if not pages:
            pages = [t for t in targets if t.get("webSocketDebuggerUrl")]
        if not pages:
            raise CDPError("未找到可用的 CDP page target，请确认 Obsidian 主窗口已打开")
        return pages[0]["webSocketDebuggerUrl"]

    # -- 执行 --------------------------------------------------------------
    def evaluate(self, expression: str, await_promise: bool = True) -> dict:
        """执行 JS 表达式，返回 {ok: bool, value: Any, error: str}。value 已 returnByValue 序列化。"""
        try:
            import websocket  # 延迟导入，未安装时其他功能仍可用
        except ImportError as e:
            return {"ok": False, "error": f"缺少依赖 websocket-client: {e}"}

        try:
            ws_url = self._pick_page_ws_url()
        except Exception as e:
            return {"ok": False, "error": f"CDP 连接失败: {e}"}

        try:
            ws = websocket.create_connection(
                ws_url, timeout=self.timeout, skip_utf8_validation=True,
                suppress_origin=True,
            )
        except Exception as e:
            return {"ok": False, "error": f"WebSocket 连接失败: {e}"}

        msg_id = 1
        try:
            payload = {
                "id": msg_id,
                "method": "Runtime.evaluate",
                "params": {
                    "expression": expression,
                    "returnByValue": True,
                    "awaitPromise": await_promise,
                    "userGesture": True,
                    "allowUnsafeEvalBlockedByCSP": False,
                },
            }
            ws.send(json.dumps(payload))
            raw = ws.recv()
            resp = json.loads(raw)
        except Exception as e:
            return {"ok": False, "error": f"CDP 通信失败: {e}"}
        finally:
            try:
                ws.close()
            except Exception:
                pass

        if resp.get("id") != msg_id:
            return {"ok": False, "error": "CDP 响应 id 不匹配"}
        result = resp.get("result", {})
        ex = result.get("exceptionDetails")
        if ex:
            return {"ok": False, "error": self._fmt_exception(ex)}
        res_obj = result.get("result", {})
        if res_obj.get("type") == "undefined":
            return {"ok": True, "value": None}
        return {"ok": True, "value": res_obj.get("value")}

    @staticmethod
    def _fmt_exception(ex: dict) -> str:
        text = ex.get("text", "")
        exc = ex.get("exception", {})
        desc = exc.get("description") or exc.get("value") or ""
        return f"{text} {desc}".strip() or "JS 执行异常"
