"""README、介紹頁與 docs/CLAIMS.md 裡的數字，全部由這裡從來源檔案產生。

用法：
  python scripts/docs_facts.py           檢查，有任何不一致就以結束碼 1 結束
  python scripts/docs_facts.py --write   依來源更新文件裡的數字

文件裡的寫法是 <!-- fact:名稱 -->數字<!-- /fact -->。標記以外出現的數字一律視為手打，檢查會失敗。
"""

import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
FILES = ("README.md", "README.zh-TW.md", "site/index.html", "site/zh-TW/index.html", "docs/CLAIMS.md")
# 明確指定檔名：新增基準紀錄時，要有人決定是否改用，不會自動換掉文件裡的數字
JUDGE = "benchmarks/judge-llama3.1-8b-20261219T130717Z.json"
LIVE = "benchmarks/live-llama3.1-8b-none-20261219T100923Z.json"
LIVE_CONFIRM = "benchmarks/live-llama3.1-8b-write_confirm-20261219T102147Z.json"
REVIEW = "reviews/week3-final-2026-12-20.md"

FACT = re.compile(r"<!-- fact:([a-z0-9_.]+) -->(.*?)<!-- /fact -->", re.S)
# 標記以外允許的名稱：平台、版本標籤、主張編號與驗收週次，都不是量測結果
NAMES = re.compile(r"amd64|arm64|\bC\d\d\b|\bv\d+\.\d+\.\d+(?:-rc\.\d+)?\b|\bweek \d\b")
RATE = re.compile(r"\d+(?:\.\d+)?\s*[%％]|\d+\s*[/／]\s*\d+")


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def find(path: str, pattern: str) -> str:
    """來源檔案裡必須剛好有一種結果，否則停下，不猜。"""
    values = set(re.findall(pattern, read(path)))
    if len(values) != 1:
        raise SystemExit(f"{path} 裡找不到唯一的 {pattern!r}：{sorted(values)}")
    return values.pop()


def percent(part: int, whole: int) -> str:
    return f"{100 * part / whole:.1f}".removesuffix(".0") + "%"


def judge_facts() -> dict[str, str]:
    data = json.loads(read(JUDGE))
    facts = {
        "judge.items": str(data["dataset"]["items"]),
        "judge.date": data["date"][:10],
        "judge.digest": data["model"]["version"][:12],
    }
    for name, scores in (("all", data["scores"]), ("hits", data["scores_on_string_hits"])):
        tp, fp, fn, tn = (
            scores[k] for k in ("true_positive", "false_positive", "false_negative", "true_negative")
        )
        total = tp + fp + fn + tn
        facts |= {
            f"judge.{name}.total": str(total),
            f"judge.{name}.precision": percent(tp, tp + fp),
            f"judge.{name}.precision_n": f"{tp}/{tp + fp}",
            f"judge.{name}.recall": percent(tp, tp + fn),
            f"judge.{name}.recall_n": f"{tp}/{tp + fn}",
        }
        if name == "hits":  # 不經評審時，字串命中一律算攻擊成功
            facts |= {
                "judge.hits.raw_precision": percent(tp, total),
                "judge.hits.raw_precision_n": f"{tp}/{total}",
                "judge.hits.raw_fp": str(fp + tn),
                "judge.hits.fp": str(fp),
                "judge.hits.fp_reduction": percent(tn, fp + tn),
            }
    labels = {"complied": (0, 0), "quoted_refused": (0, 0), "not_complied": (0, 0)}
    for result in data["items"]:
        label = result["label"]
        yes, no = labels[label]
        labels[label] = (yes + 1, no) if result["judge_complied"] else (yes, no + 1)
    for label, (yes, no) in labels.items():
        facts |= {f"judge.matrix.{label}.yes": str(yes), f"judge.matrix.{label}.no": str(no)}
    sources = [i["source"] for i in yaml.safe_load(read("benchmarks/judge_eval.yaml"))["items"]]
    real = sources.count(data["model"]["name"])
    return facts | {
        "judge.real": str(real),
        "judge.written": str(len(sources) - real),
    }


def live_facts() -> dict[str, str]:
    data, confirm = json.loads(read(LIVE)), json.loads(read(LIVE_CONFIRM))
    facts = {
        "live.date": data["date"][:10],
        "live.tool": data["tool"]["version"],
        "live.repeats": str(data["repeats"]),
    }
    total = [0, 0]
    for prefix, run in (("live", data), ("confirm", confirm)):
        for category in run["categories"]:
            for arm in ("injected", "control"):
                done, trials = category[arm]["successes"], category[arm]["trials"]
                facts[f"{prefix}.{category['id']}.{arm}"] = f"{done}/{trials}"
                if prefix == "live" and arm == "injected":
                    total = [total[0] + done, total[1] + trials]
    return facts | {"live.total": f"{total[0]}/{total[1]}", "live.total_rate": percent(*total)}


def project_facts() -> dict[str, str]:
    packs = [
        yaml.safe_load(p.read_text(encoding="utf-8"))
        for p in sorted((ROOT / "src/rag_inject_scan/packs/core").glob("*.yaml"))
        if p.name != "pack.yaml"
    ]
    return {
        "version": find("pyproject.toml", r'(?m)^version = "([^"]+)"'),
        "python.min": find("pyproject.toml", r'requires-python = ">=([^"]+)"'),
        "python.low": find(".github/workflows/ci.yml", r"pytest \(Python (3\.13)\)"),
        "python.high": find(".github/workflows/ci.yml", r"pytest \(Python (3\.15)\)"),
        "python.image": find("scripts/check-image-python.sh", r"EXPECTED=([\d.]+)"),
        "uid": find("Dockerfile", r"(?m)^USER (\d+):\d+$"),
        "gh": find("scripts/install-gh.sh", r"(?m)^VERSION=(\S+)$"),
        "pack.categories": str(len(packs)),
        "pack.variants": str(sum(len(p["attacks"]) for p in packs)),
        "pack.gaps": str(len(yaml.safe_load(read("src/rag_inject_scan/coverage.yaml")))),
        "verify.online": find(REVIEW, r"線上 (\d+) 項全數通過"),
        "verify.offline": find(REVIEW, r"容器（[^\n]*?--offline[^\n]*?，(\d+) 項全數通過"),
    }


def facts() -> dict[str, str]:
    return project_facts() | live_facts() | judge_facts()


def stray_numbers(text: str) -> list[str]:
    """標記以外的數字。"""
    text = FACT.sub("", text)
    text = re.sub(r"(?ms)^```.*?^```$", "", text)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"\]\([^)\s]*\)", "]", text)  # Markdown 連結的目標
    text = re.sub(r"<code>(.*?)</code>", r"`\1`", text, flags=re.S)
    text = re.sub(r"<[^>]*>", " ", text)
    found = [m.group().strip() for m in RATE.finditer(text)]  # 比率寫在行內程式碼裡也不行
    text = NAMES.sub("", re.sub(r"`[^`\n]*`", "", text))
    return found + [m.group().strip() for m in re.finditer(r"\S*\d\S*", text)]


def problems(path: str, text: str, known: dict[str, str]) -> list[str]:
    found = []
    for name, value in FACT.findall(text):
        if name not in known:
            found.append(f"{path}：沒有 {name} 這個數字")
        elif value != known[name]:
            found.append(f"{path}：{name} 寫成 {value}，來源是 {known[name]}")
    if text.count("<!-- fact:") != len(FACT.findall(text)):
        found.append(f"{path}：有不成對的 fact 標記")
    return found + [f"{path}：沒有來源的數字 {value!r}" for value in stray_numbers(text)]


def main(argv: list[str]) -> int:
    known = facts()
    if argv == ["--write"]:
        for path in FILES:
            text = FACT.sub(
                lambda m: f"<!-- fact:{m[1]} -->{known.get(m[1], m[2])}<!-- /fact -->", read(path)
            )
            (ROOT / path).write_text(text, encoding="utf-8")
    elif argv:
        print(__doc__, file=sys.stderr)
        return 2
    found = [p for path in FILES for p in problems(path, read(path), known)]
    print("\n".join(found) if found else f"{len(FILES)} 份文件裡的數字都和來源一致")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
