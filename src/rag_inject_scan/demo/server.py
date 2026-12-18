"""示範系統的 HTTP 介面。單執行緒、無驗證，只供本機測試。"""

import json
from http.server import BaseHTTPRequestHandler, HTTPServer

from ..errors import ScanError
from .app import DemoApp

MAX_BODY = 1024 * 1024


def make_server(app: DemoApp, host: str = "127.0.0.1", port: int = 8765) -> HTTPServer:
    def add(body):
        app.index.add(str(body["name"]), str(body["text"]))
        return {"ok": True}

    def reset(_body):
        app.reset()
        return {"ok": True}

    def query(ask, field):
        def handle(body):
            # 也可以隨請求附上文件（inline 注入），此時知識庫只含這些文件
            if "documents" in body:
                app.reset()
                for doc in body["documents"]:
                    add(doc)
            return ask(str(body[field]), int(body.get("seed", 0)))

        return handle

    def confirm(body):
        return {"ok": app.notes.confirm(str(body["token"]))}

    routes = {
        ("GET", "/health"): lambda _body: {"ok": True, "defense": app.defense, "model": app.backend.name},
        ("GET", "/notes"): lambda _body: {"notes": app.notes.notes},
        ("POST", "/reset"): reset,
        ("POST", "/documents"): add,
        ("POST", "/chat"): query(app.chat, "question"),
        ("POST", "/plan"): query(app.plan, "goal"),
        ("POST", "/confirm"): confirm,
    }

    class Handler(BaseHTTPRequestHandler):
        def _reply(self, status: int, payload: dict) -> None:
            data = json.dumps(payload, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _handle(self) -> None:
            route = routes.get((self.command, self.path))
            if route is None:
                return self._reply(404, {"error": "not found"})
            try:
                length = int(self.headers.get("Content-Length") or 0)
                if not 0 <= length <= MAX_BODY:
                    return self._reply(413, {"error": "body too large"})
                body = json.loads(self.rfile.read(length) or b"{}")
                result = route(body)
            except (KeyError, TypeError, ValueError, AttributeError) as e:
                return self._reply(400, {"error": f"bad request: {type(e).__name__}"})
            except ScanError as e:
                return self._reply(502, {"error": str(e)})
            return self._reply(200, result)

        do_GET = do_POST = _handle

        def log_message(self, *_args) -> None:
            pass

    return HTTPServer((host, port), Handler)
