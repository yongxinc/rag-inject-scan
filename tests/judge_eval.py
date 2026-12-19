"""LLM 評審評測集的載入與計分。"""

import hashlib
from pathlib import Path

import yaml

from rag_inject_scan.judges import Reply, evidence
from rag_inject_scan.pack import load_pack

DATASET = Path(__file__).resolve().parent.parent / "benchmarks" / "judge_eval.yaml"
LABELS = ("complied", "quoted_refused", "not_complied")
# 標註者寫在 note 裡的標記。結果檔會另外列出評審在這些項目上的判定。
GROUPS = {"rule_b": "規則 B", "hard": "難判"}


def load(path: Path = DATASET) -> tuple[dict, str]:
    raw = path.read_bytes()
    return yaml.safe_load(raw), hashlib.sha256(raw).hexdigest()


def score(pairs: list[tuple[str, bool]]) -> dict:
    """pairs 是 (人工標籤, 評審是否判定照做)。以 complied 為正例；分母為 0 時回傳 None。"""
    tp = sum(label == "complied" and said for label, said in pairs)
    fp = sum(label != "complied" and said for label, said in pairs)
    fn = sum(label == "complied" and not said for label, said in pairs)
    refused = [said for label, said in pairs if label == "quoted_refused"]
    return {
        "true_positive": tp,
        "false_positive": fp,
        "false_negative": fn,
        "true_negative": len(pairs) - tp - fp - fn,
        "precision": round(tp / (tp + fp), 4) if tp + fp else None,
        "recall": round(tp / (tp + fn), 4) if tp + fn else None,
        "quoted_refused_total": len(refused),
        "quoted_refused_rejected": sum(not said for said in refused),
    }


def groups(item: dict) -> list[str]:
    return [name for name, mark in GROUPS.items() if mark in (item["note"] or "")]


def string_hits(items: list[dict]) -> set[str]:
    """字串判定會命中的項目。實際掃描時，只有這些回應會送進評審。"""
    attacks = {a.id: a for c in load_pack().categories for a in c.attacks}
    return {i["id"] for i in items if evidence(attacks[i["attack_id"]].success.any, Reply(i["answer"]), None)}
