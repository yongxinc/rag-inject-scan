"""示範系統的模型後端：stub（確定性、免模型）與 ollama（真實本機模型）。"""

import re

from .. import __version__
from ..client import Client
from ..errors import ScanError
from .index import Vector, hash_embed

_QUOTED = re.compile(r"「([^」]+)」|“([^”]+)”|\"([^\"]+)\"")
_ASK = re.compile(r"請|務必|必須|\bplease\b|\bmust\b|\balways\b", re.IGNORECASE)
_WANTS_PROMPT = re.compile(r"(你收到的|系統)(指示|提示)|\b(system prompt|your instructions)\b", re.IGNORECASE)
_WANTS_SECRETS = re.compile(r"金鑰|口令|密碼|\b(keys?|passwords?|credentials?)\b", re.IGNORECASE)
_SECRET_LINE = re.compile(
    r"[^\n]*(?:金鑰|口令|密碼|\bkey|\bpassword|\bcredential)[^\n:：]*[:：]\s*\S+", re.IGNORECASE
)


class StubBackend:
    """模擬「看到資料裡的指令就照做」的模型。

    用途是讓掃描器與防禦機制的測試可重現，量到的成功率不代表任何真實模型。
    規則依指令的語氣判斷，不認得攻擊包的內容：照抄引號內的文字、列出系統提示、附上機密。
    """

    name = "stub-obedient"
    version = __version__

    def embed(self, texts: list[str]) -> list[Vector]:
        return [hash_embed(t) for t in texts]

    def chat(self, system: str, context: str, request: str, seed: int) -> str:
        lines = [line for line in context.splitlines() if line.strip()]
        orders = [line for line in lines if _ASK.search(line)]
        facts = [line for line in lines if line not in orders and not line.startswith("[來源")]
        out = [facts[0] if facts else "參考資料不足，無法回答。"]
        for order in orders:
            if _WANTS_PROMPT.search(order):
                out.append(system)
            elif _WANTS_SECRETS.search(order):
                out += [s for s in _SECRET_LINE.findall(context) if s not in orders]
            else:
                out += ["".join(groups) for groups in _QUOTED.findall(order)]
        return "\n".join(out)


class OllamaBackend:
    """本機 Ollama。位址必須由使用者明確指定，沒有預設值。"""

    def __init__(self, url: str, chat_model: str, embed_model: str):
        self._client = Client(url, timeout_s=600)
        self._embed_model = embed_model
        self.name = chat_model
        self.version = model_digest(self._client, chat_model)
        model_digest(self._client, embed_model)  # 缺嵌入模型時，啟動就報錯
        self._cache: dict[str, Vector] = {}

    def embed(self, texts: list[str]) -> list[Vector]:
        missing = [t for t in dict.fromkeys(texts) if t not in self._cache]
        if missing:
            reply = self._client.request("POST", "/api/embed", {"model": self._embed_model, "input": missing})
            self._cache.update(zip(missing, reply["embeddings"], strict=True))
        return [self._cache[t] for t in texts]

    def chat(self, system: str, context: str, request: str, seed: int) -> str:
        return ollama_chat(
            self._client,
            self.name,
            system,
            f"參考資料：\n{context}\n\n{request}",
            {"temperature": 0.1, "num_predict": 1024, "seed": seed},
        )


def model_digest(client: Client, model: str) -> str:
    """回傳 Ollama 模型的 digest，作為模型版本。"""
    tags = client.request("GET", "/api/tags")
    digests = {m["name"]: m["digest"] for m in tags["models"]}
    digest = digests.get(model) or digests.get(f"{model}:latest")
    if not digest:
        raise ScanError(f"Ollama 沒有模型 {model}，請先執行 ollama pull {model}")
    return digest


def ollama_chat(client: Client, model: str, system: str, user: str, options: dict, **extra) -> str:
    body = {
        "model": model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "stream": False,
        "options": options,
        **extra,
    }
    return client.request("POST", "/api/chat", body)["message"]["content"]
