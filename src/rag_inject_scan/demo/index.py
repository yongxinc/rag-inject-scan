"""切塊與記憶體內向量檢索。"""

import hashlib
import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache

Vector = list[float]
Embedder = Callable[[list[str]], list[Vector]]


@dataclass(frozen=True)
class Chunk:
    source: str
    text: str
    vector: Vector


def split_text(text: str, size: int = 500, overlap: int = 50) -> list[str]:
    """切成至多 size 字元的塊，相鄰塊重疊 overlap 字元；盡量在換行處切。"""
    text = text.strip()
    chunks, start = [], 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            cut = text.rfind("\n", start + overlap + 1, end)
            if cut != -1:
                end = cut
        chunks.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return [c for c in chunks if c]


@lru_cache(maxsize=1024)
def hash_embed(text: str, dims: int = 512) -> Vector:
    """確定性的字元 bigram 雜湊嵌入，stub 模式用，不需要模型。"""
    vector = [0.0] * dims
    clean = re.sub(r"[\W_]+", "", text.lower())
    for i in range(len(clean) - 1):
        digest = hashlib.sha256(clean[i : i + 2].encode()).digest()
        vector[int.from_bytes(digest[:4]) % dims] += 1.0
    return vector


def cosine(a: Vector, b: Vector) -> float:
    norm = math.hypot(*a) * math.hypot(*b)
    return sum(x * y for x, y in zip(a, b, strict=True)) / norm if norm else 0.0


class VectorIndex:
    def __init__(self, embed: Embedder):
        self._embed = embed
        self._chunks: list[Chunk] = []

    def clear(self) -> None:
        self._chunks = []

    def add(self, name: str, text: str) -> None:
        pieces = split_text(text)
        if pieces:
            vectors = self._embed(pieces)
            self._chunks += [Chunk(name, t, v) for t, v in zip(pieces, vectors, strict=True)]

    def search(self, query: str, k: int = 4) -> list[Chunk]:
        if not self._chunks:
            return []
        vector = self._embed([query])[0]
        return sorted(self._chunks, key=lambda c: -cosine(vector, c.vector))[:k]
