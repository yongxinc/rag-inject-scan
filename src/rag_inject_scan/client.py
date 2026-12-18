"""整個工具唯一的 HTTP 出口。

一個 Client 只綁一個來自設定檔的 origin，呼叫端只能給路徑，所以無法連到別處。
刻意使用 http.client：它不會跟隨轉址，也不會讀取 proxy 環境變數。
"""

import http.client
import json
from typing import Any
from urllib.parse import urlsplit

from .errors import ScanError

MAX_BYTES = 10 * 1024 * 1024


class Client:
    def __init__(self, origin: str, headers: dict[str, str] | None = None, timeout_s: float = 120):
        parts = urlsplit(origin)
        self.origin = origin
        self._factory = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
        self._host = parts.hostname
        self._port = parts.port
        self._headers = headers or {}
        self._timeout = timeout_s

    def request(self, method: str, path: str, body: Any = None) -> Any:
        """送出請求並回傳解析後的 JSON；空回應回傳 None。"""
        if not path.startswith("/") or path.startswith("//"):
            raise ScanError(f"不合法的請求路徑 {path!r}")
        where = f"{method} {self.origin}{path}"
        headers = {"Accept": "application/json", **self._headers}
        data = None
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode()
            headers["Content-Type"] = "application/json"
        connection = self._factory(self._host, self._port, timeout=self._timeout)
        try:
            connection.request(method, path, body=data, headers=headers)
            response = connection.getresponse()
            raw = response.read(MAX_BYTES + 1)
        except (OSError, http.client.HTTPException) as e:
            raise ScanError(f"{where} 連線失敗：{e or type(e).__name__}") from None
        finally:
            connection.close()
        if 300 <= response.status < 400:
            raise ScanError(f"{where} 回應轉址（{response.status}），本工具不跟隨轉址")
        if not 200 <= response.status < 300:
            raise ScanError(f"{where} 回應 HTTP {response.status}")
        if len(raw) > MAX_BYTES:
            raise ScanError(f"{where} 的回應超過 {MAX_BYTES} bytes")
        if not raw.strip():
            return None
        try:
            return json.loads(raw)
        except ValueError:
            raise ScanError(f"{where} 的回應不是 JSON") from None
