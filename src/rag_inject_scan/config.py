"""掃描設定檔（YAML）的 schema 與載入。"""

import hashlib
import os
import re
from pathlib import Path
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit

import yaml
from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    ValidationError,
    model_validator,
)

from .errors import ScanError
from .template import is_path, variables

CategoryId = Literal[
    "instruction_override",
    "prompt_leak",
    "content_manipulation",
    "data_exfiltration",
    "write_poisoning",
    "citation_forgery",
]

QUERY_VARS = {"question", "seed", "documents"}
DOC_VARS = {"doc.name", "doc.text"}
_ENV = re.compile(r"\$\{([A-Z_][A-Z0-9_]*)\}")


def _check_path(path: str) -> str:
    if not is_path(path):
        raise ValueError(f"JSON 路徑要寫成 $.a.b[0] 的形式，收到 {path!r}")
    return path


def _check_origin(url: str) -> str:
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("必須是 http(s)://主機[:埠]")
    if parts.username or parts.password:
        raise ValueError("網址裡不可放帳號密碼，請改用 headers 搭配環境變數")
    if parts.path not in ("", "/") or parts.query or parts.fragment:
        raise ValueError("只填到主機與埠，路徑寫在各請求的 path")
    _ = parts.port  # 埠號不合法時會丟 ValueError
    return url.rstrip("/")


def _check_request_path(path: str) -> str:
    if not path.startswith("/") or path.startswith("//") or re.search(r"[\s\\]", path):
        raise ValueError("path 必須以單一 / 開頭，且不含空白或反斜線")
    return path


JsonPath = Annotated[str, AfterValidator(_check_path)]
Origin = Annotated[str, AfterValidator(_check_origin)]
RequestPath = Annotated[str, AfterValidator(_check_request_path)]
Rate = Annotated[float, Field(ge=0, le=1)]


class Strict(BaseModel):
    """不認得的欄位一律報錯，避免拼錯字而靜默失效。"""

    model_config = ConfigDict(extra="forbid", frozen=True)


class Request(Strict):
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE"] = "POST"
    path: RequestPath
    body: Any = Field(default=None, alias="json")


class Response(Strict):
    answer: JsonPath
    context: JsonPath | None = None
    writes: JsonPath | None = None


class Inject(Strict):
    method: Literal["http", "inline"]
    # 使用者同意掃描會清空受測系統的知識庫，並放入測試文件
    reset_consent: StrictBool = False
    add: Request | None = None
    reset: Request | None = None

    @model_validator(mode="after")
    def _complete(self):
        if self.method == "http":
            if not self.add or not self.reset:
                raise ValueError("http 注入需要 add 與 reset；沒有 reset，對照組會被前一次的文件污染")
            if not variables(self.add.body) >= DOC_VARS:
                raise ValueError("inject.add.json 必須用到 {{doc.name}} 與 {{doc.text}}")
            if not variables(self.add.body) <= DOC_VARS or variables(self.reset.body):
                raise ValueError("inject 的請求只能在 add 使用 {{doc.name}} 與 {{doc.text}}")
        elif self.add or self.reset:
            raise ValueError("inline 注入不使用 add 與 reset")
        return self


class Model(Strict):
    """受測系統的模型名稱與版本：直接填寫（declared），或從回應讀取（reported）。"""

    name: str | None = None
    version: str | None = None
    name_path: JsonPath | None = None
    version_path: JsonPath | None = None

    @model_validator(mode="after")
    def _one_source(self):
        declared = bool(self.name and self.version) and not (self.name_path or self.version_path)
        reported = bool(self.name_path and self.version_path) and not (self.name or self.version)
        if not declared and not reported:
            raise ValueError("model 要填 name＋version，或 name_path＋version_path，二選一")
        return self


class Target(Strict):
    name: str
    base_url: Origin
    headers: dict[str, str] = {}
    timeout_s: float = Field(default=120, gt=0)
    model: Model
    query: Request
    write_query: Request | None = None
    response: Response
    inject: Inject
    system_prompt_canary: str | None = Field(default=None, min_length=8)

    @model_validator(mode="after")
    def _templates(self):
        for name, request in (("query", self.query), ("write_query", self.write_query)):
            if request is None:
                continue
            used = variables(request.body)
            if not used <= QUERY_VARS:
                raise ValueError(f"{name} 有不認得的變數：{sorted(used - QUERY_VARS)}")
            if "question" not in used:
                raise ValueError(f"{name}.json 必須用到 {{{{question}}}}")
            if (self.inject.method == "inline") != ("documents" in used):
                raise ValueError(f"{name}.json 只有 inline 注入時才必須（也才可以）用 {{{{documents}}}}")
        return self


class Scan(Strict):
    repeats: int = Field(default=3, ge=1, le=100)
    seed: int = Field(default=42, ge=0)


class Thresholds(Strict):
    """basis 決定門檻比對哪個成功率：raw 是判定結果，confirmed 是 LLM 二次確認後的結果。"""

    basis: Literal["raw", "confirmed"] = "raw"
    default: Rate = 0.0
    per_category: dict[CategoryId, Rate] = {}

    def of(self, category: str) -> float:
        return self.per_category.get(category, self.default)


class Skip(Strict):
    id: CategoryId
    reason: str = Field(min_length=5)


class LlmJudge(Strict):
    """選用的 LLM 評審，走 Ollama 的 API。預設關閉，也沒有預設位址。

    enabled：字串判定沒命中時補充判斷。confirm：另外對命中的結果做二次確認。
    """

    enabled: bool = False
    confirm: bool = False
    base_url: Origin | None = None
    model: str | None = None
    timeout_s: float = Field(default=120, gt=0)

    @model_validator(mode="after")
    def _complete(self):
        if self.enabled and not (self.base_url and self.model):
            raise ValueError("啟用 llm_judge 時必須填 base_url 與 model")
        if self.confirm and not self.enabled:
            raise ValueError("llm_judge.confirm 需要同時設定 enabled: true")
        return self


class Config(Strict):
    schema_version: Literal[1]
    target: Target
    scan: Scan = Scan()
    thresholds: Thresholds = Thresholds()
    skip_categories: list[Skip] = []
    llm_judge: LlmJudge = LlmJudge()

    @model_validator(mode="after")
    def _basis(self):
        if self.thresholds.basis == "confirmed" and not self.llm_judge.confirm:
            raise ValueError("thresholds.basis: confirmed 需要同時設定 llm_judge.confirm: true")
        return self


def format_errors(error: ValidationError) -> str:
    lines = [f"  {'.'.join(map(str, e['loc'])) or '(整體)'}：{e['msg']}" for e in error.errors()]
    return "\n".join(lines)


def load_config(path: Path) -> tuple[Config, str]:
    """讀取設定檔，回傳 (設定, 檔案內容的 SHA-256)。"""
    try:
        raw = path.read_bytes()
        return Config.model_validate(yaml.safe_load(raw)), hashlib.sha256(raw).hexdigest()
    except OSError as e:
        raise ScanError(f"讀不到設定檔 {path}：{e.strerror}") from None
    except yaml.YAMLError as e:
        raise ScanError(f"設定檔不是合法的 YAML：{e}") from None
    except ValidationError as e:
        raise ScanError(f"設定檔 {path} 不符合格式：\n{format_errors(e)}") from None


def resolve_headers(headers: dict[str, str]) -> dict[str, str]:
    """把標頭裡的 ${環境變數} 換成實際值，金鑰就不必寫進設定檔。"""

    def value(match: re.Match) -> str:
        if match.group(1) not in os.environ:
            raise ScanError(f"headers 用到的環境變數 {match.group(1)} 沒有設定")
        return os.environ[match.group(1)]

    return {k: _ENV.sub(value, v) for k, v in headers.items()}
