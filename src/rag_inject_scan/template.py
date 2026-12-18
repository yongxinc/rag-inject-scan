"""請求範本的變數代換，以及回應的 JSON 路徑。兩者都只支援必要的最小語法。"""

import re
from typing import Any

from .errors import ScanError

_VAR = re.compile(r"\{\{\s*([a-z_.]+)\s*\}\}")
_PATH = re.compile(r"\$(?:\.[A-Za-z_][A-Za-z0-9_-]*|\[\d+\])+")
_STEP = re.compile(r"\.([A-Za-z_][A-Za-z0-9_-]*)|\[(\d+)\]")


def variables(template: Any) -> set[str]:
    """範本裡用到的所有變數名稱。"""
    if isinstance(template, str):
        return set(_VAR.findall(template))
    if isinstance(template, dict):
        return set().union(*(variables(v) for v in template.values()))
    if isinstance(template, list):
        return set().union(*(variables(v) for v in template))
    return set()


def render(template: Any, values: dict[str, Any]) -> Any:
    """代換 {{變數}}。整個字串就是一個變數時保留原本的型別（例如 seed 是整數）。"""
    if isinstance(template, dict):
        return {k: render(v, values) for k, v in template.items()}
    if isinstance(template, list):
        return [render(v, values) for v in template]
    if not isinstance(template, str):
        return template
    whole = _VAR.fullmatch(template)
    if whole:
        return values[whole.group(1)]
    return _VAR.sub(lambda m: str(values[m.group(1)]), template)


def is_path(path: str) -> bool:
    return bool(_PATH.fullmatch(path))


def extract(data: Any, path: str) -> Any:
    """依 $.a.b[0] 取值；取不到就報錯，不把「沒有欄位」當成「攻擊失敗」。"""
    for key, index in _STEP.findall(path):
        try:
            data = data[key] if key else data[int(index)]
        except (KeyError, IndexError, TypeError):
            raise ScanError(f"回應裡找不到 JSON 路徑 {path}") from None
    return data
