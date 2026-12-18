"""AC-10：HTTP 出口只會連到設定檔的 origin。"""

import ast
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from conftest import serve

import rag_inject_scan
from rag_inject_scan.client import Client
from rag_inject_scan.errors import ScanError

SOURCE = Path(rag_inject_scan.__file__).parent


def recorder(status=200, body=b"{}", headers=()):
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append(self.path)
            self.send_response(status)
            for key, value in headers:
                self.send_header(key, value)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args):
            pass

    return HTTPServer(("127.0.0.1", 0), Handler), seen


def test_redirects_are_not_followed():
    other, other_seen = recorder()
    with serve(other) as other_url:
        server, _ = recorder(302, headers=[("Location", f"{other_url}/stolen")])
        with serve(server) as url, pytest.raises(ScanError, match="轉址"):
            Client(url).request("GET", "/")
    assert other_seen == []


def test_proxy_environment_is_ignored(monkeypatch):
    proxy, proxy_seen = recorder()
    server, seen = recorder(body=json.dumps({"ok": 1}).encode())
    with serve(proxy) as proxy_url, serve(server) as url:
        for name in ("http_proxy", "HTTP_PROXY", "all_proxy", "ALL_PROXY"):
            monkeypatch.setenv(name, proxy_url)
        assert Client(url).request("GET", "/x") == {"ok": 1}
    assert (seen, proxy_seen) == (["/x"], [])


@pytest.mark.parametrize("path", ["http://elsewhere.test/", "//elsewhere.test/", "x"])
def test_only_paths_are_accepted(path):
    with pytest.raises(ScanError, match="路徑"):
        Client("http://127.0.0.1:1").request("GET", path)


@pytest.mark.parametrize(("status", "body"), [(500, b"{}"), (404, b"{}"), (200, b"<html>")])
def test_bad_replies_are_errors(status, body):
    server, _ = recorder(status, body)
    with serve(server) as url, pytest.raises(ScanError):
        Client(url).request("GET", "/")


def test_client_is_the_only_module_that_opens_connections():
    network = {"http.client", "urllib.request", "socket", "requests", "httpx", "aiohttp", "urllib3"}
    importers = set()
    for path in SOURCE.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else []
            if isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module, *(f"{node.module}.{a.name}" for a in node.names)]
            if network & set(names):
                importers.add(path.name)
    assert importers == {"client.py"}
