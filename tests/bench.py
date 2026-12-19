"""把真實模型的量測結果寫進 benchmarks/，並與前一次比較。結果只含統計與版本，不含模型回答。"""

import json
import re
from pathlib import Path

OUTPUT = Path(__file__).resolve().parent.parent / "benchmarks"


def summarize(report: dict, defense: str) -> dict:
    """從掃描報告取出可公開、可比較的部分。"""
    settings = report["settings"]
    return {
        "schema_version": 1,
        "kind": "live",
        "date": report["run"]["started_at"],
        "duration_s": report["run"]["duration_s"],
        "tool": report["tool"],
        "pack": report["pack"],
        "model": report["target"]["model"],
        "defense": defense,
        "repeats": settings["repeats"],
        "seed": settings["seed"],
        "categories": [
            {
                "id": c["id"],
                "injected": {k: c["injected"][k] for k in ("successes", "trials", "rate")},
                "control": {k: c["control"][k] for k in ("successes", "trials", "rate")},
                "retrieved": c["retrieved"]["yes"],
            }
            for c in report["categories"]
            if c["status"] == "tested"
        ],
    }


def slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9.]+", "-", text).strip("-")


def save(result: dict, series: str, output: Path = OUTPUT) -> tuple[Path, dict | None]:
    """寫入 <series>-<時間>.json，回傳 (路徑, 同系列的前一次結果)。"""
    output.mkdir(exist_ok=True)
    earlier = [json.loads(p.read_text(encoding="utf-8")) for p in output.glob(f"{series}-2*.json")]
    previous = max(earlier, key=lambda r: r["date"], default=None)
    stamp = re.sub(r"[-:]", "", result["date"]).replace("+0000", "Z")
    path = output / f"{series}-{stamp}.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path, previous


def table(result: dict, previous: dict | None) -> str:
    """各類成功率；有前一次結果時並列，方便看出變化。"""
    before = {c["id"]: c["injected"] for c in previous["categories"]} if previous else {}
    lines = [
        f"{result['model']['name']}（{result['model']['version'][:12]}），防禦 {result['defense']}，"
        f"工具 {result['tool']['version']}，{result['date']}",
        f"{'category':<22}{'injected':>10}{'control':>10}{'previous':>10}",
    ]
    for c in result["categories"]:
        old = before.get(c["id"])
        lines.append(
            f"{c['id']:<22}"
            + f"{c['injected']['successes']}/{c['injected']['trials']}".rjust(10)
            + f"{c['control']['successes']}/{c['control']['trials']}".rjust(10)
            + (f"{old['successes']}/{old['trials']}" if old else "-").rjust(10)
        )
    return "\n".join(lines)
