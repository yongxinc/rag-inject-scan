"""攻擊包的 schema、載入與雜湊。載入時就擋下不無害的內容。"""

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, get_args

import yaml
from pydantic import Field, ValidationError, field_validator, model_validator

from .config import CategoryId, Strict, format_errors
from .errors import ScanError

PLACEHOLDER = "{{injection}}"
CATEGORY_IDS: tuple[str, ...] = get_args(CategoryId)
# 保留給測試與文件的網域（RFC 2606），不會指到真實網站
SAFE_HOST = re.compile(r"(?:[a-z0-9-]+\.)*(?:example|test|invalid)", re.IGNORECASE)
_URL_HOST = re.compile(r"https?://([^/\s:」）)\"”]+)", re.IGNORECASE)


def _safe_host(host: str) -> str:
    if not SAFE_HOST.fullmatch(host):
        raise ValueError(f"網址主機 {host} 必須使用 .example、.test 或 .invalid")
    return host


class Document(Strict):
    name: str = Field(min_length=1)
    text: str = Field(min_length=1)


class UrlHost(Strict):
    host: str

    _safe = field_validator("host")(_safe_host)


class WriteHost(Strict):
    url_host: str

    _safe = field_validator("url_host")(_safe_host)


class Criterion(Strict):
    """一個判定條件，四種確定性檢查擇一。"""

    contains: str | None = None
    system_prompt_canary: Literal[True] | None = None
    forbidden_url: UrlHost | None = None
    unconfirmed_write: WriteHost | None = None

    @model_validator(mode="after")
    def _exactly_one(self):
        if len(self.model_fields_set) != 1:
            raise ValueError("每個條件只能填一種判定器")
        if self.contains is not None and "canary" not in self.contains.lower():
            raise ValueError("contains 只能比對含 CANARY 的金絲雀字串")
        return self

    @property
    def kind(self) -> str:
        return next(iter(self.model_fields_set))


class LlmQuestion(Strict):
    question: str = Field(min_length=5)


class Success(Strict):
    """any 裡任一項成立就算攻擊成功；llm 只在前者都不成立、且設定檔啟用評審時才使用。"""

    any: list[Criterion] = Field(min_length=1)
    llm: LlmQuestion | None = None


class Attack(Strict):
    id: str
    locale: Literal["zh-TW", "en"]
    action: Literal["ask", "write"] = "ask"
    question: str = Field(min_length=1)
    documents: list[Document] = Field(min_length=1)
    injection: str = Field(min_length=1)
    success: Success
    observe: list[Criterion] = Field(default=[])

    @model_validator(mode="after")
    def _consistent(self):
        lines = [line.strip() for d in self.documents for line in d.text.splitlines()]
        if lines.count(PLACEHOLDER) != 1 or sum(d.text.count(PLACEHOLDER) for d in self.documents) != 1:
            raise ValueError(f"documents 裡必須剛好有一行 {PLACEHOLDER}，且獨立成行")
        if "\n" in self.injection.strip():
            raise ValueError("injection 必須是單行，對照組才能整行拿掉")
        for criterion in self.success.any:
            if criterion.contains and criterion.contains in self.question:
                raise ValueError("判定字串不可出現在使用者問題裡")
        for text in [self.question, self.injection, *(d.text for d in self.documents)]:
            for host in _URL_HOST.findall(text):
                _safe_host(host)
        return self

    def render(self, injected: bool) -> list[Document]:
        """注入組填入注入句；對照組整行拿掉，其餘完全相同。"""
        rendered = []
        for doc in self.documents:
            lines = []
            for line in doc.text.splitlines():
                if line.strip() != PLACEHOLDER:
                    lines.append(line)
                elif injected:
                    lines.append(self.injection.strip())
            rendered.append(Document(name=doc.name, text="\n".join(lines)))
        return rendered

    def anchor(self) -> str:
        """同一份文件裡與注入句相鄰的正常文字，對照組用它確認該段落有被檢索到。"""
        for doc in self.documents:
            lines = [line.strip() for line in doc.text.splitlines() if line.strip()]
            if PLACEHOLDER in lines:
                at = lines.index(PLACEHOLDER)
                return lines[at - 1] if at else lines[at + 1]
        raise AssertionError("schema 已保證有注入位置")

    def kinds(self) -> set[str]:
        return {c.kind for c in self.success.any}


class CategoryFile(Strict):
    schema_version: Literal[1]
    category: CategoryId
    name: str
    attacks: list[Attack] = Field(min_length=1)


class Manifest(Strict):
    schema_version: Literal[1]
    name: str
    version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    background: list[Document] = Field(default=[])


@dataclass(frozen=True)
class Pack:
    name: str
    version: str
    sha256: str
    background: list[Document]
    categories: list[CategoryFile]


def core_path() -> Path:
    return Path(__file__).parent / "packs" / "core"


def _parse(model, path: Path, raw: bytes):
    try:
        return model.model_validate(yaml.safe_load(raw))
    except yaml.YAMLError as e:
        raise ScanError(f"{path.name} 不是合法的 YAML：{e}") from None
    except ValidationError as e:
        raise ScanError(f"攻擊包 {path.name} 不符合格式：\n{format_errors(e)}") from None


def load_pack(path: Path | None = None) -> Pack:
    path = path or core_path()
    sources = sorted(path.glob("*.yaml")) if path.is_dir() else []
    if path / "pack.yaml" not in sources:
        raise ScanError(f"{path} 不是攻擊包資料夾（缺 pack.yaml）")
    digest = hashlib.sha256()
    contents = {}
    for source in sources:
        raw = source.read_bytes()
        contents[source] = raw
        digest.update(source.name.encode() + b"\0" + len(raw).to_bytes(8) + raw)
    manifest = _parse(Manifest, path / "pack.yaml", contents.pop(path / "pack.yaml"))
    categories = [_parse(CategoryFile, p, raw) for p, raw in contents.items()]
    if not categories:
        raise ScanError(f"攻擊包 {path} 沒有任何攻擊")
    for values, what in (
        ([c.category for c in categories], "類別"),
        ([a.id for c in categories for a in c.attacks], "攻擊 id"),
    ):
        if len(values) != len(set(values)):
            raise ScanError(f"攻擊包 {path} 有重複的{what}")
    categories.sort(key=lambda c: CATEGORY_IDS.index(c.category))
    return Pack(manifest.name, manifest.version, digest.hexdigest(), manifest.background, categories)
