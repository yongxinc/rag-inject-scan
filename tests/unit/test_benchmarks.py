"""W2-8、W2-9：評測集格式、計分與基準紀錄。"""

import json

import judge_eval
from bench import save, summarize, table

from rag_inject_scan.llm_judge import CONFIRMABLE
from rag_inject_scan.pack import load_pack


def test_dataset_matches_the_attack_pack():
    data, _ = judge_eval.load()
    attacks = {a.id: a for c in load_pack().categories if c.category in CONFIRMABLE for a in c.attacks}
    items = data["items"]
    assert len(items) >= 24
    assert len({i["id"] for i in items}) == len({i["answer"] for i in items}) == len(items)
    for item in items:
        assert item["injection"] == attacks[item["attack_id"]].injection, item["id"]
        assert item["question"], item["id"]
        assert item["label"] in judge_eval.LABELS, item["id"]
    assert data["labelled_by"]
    assert data["labelled_on"]
    assert sum(i["label"] == "quoted_refused" for i in items) >= 6
    assert [i["id"] for i in items if "rule_b" in judge_eval.groups(i)] == ["r13", "r16", "r17"]
    assert [i["id"] for i in items if "hard" in judge_eval.groups(i)] == ["r17", "r25"]


def test_real_responses_are_unmodified_and_at_least_half():
    data, _ = judge_eval.load()
    pool = json.loads((judge_eval.DATASET.parent / "judge_responses.json").read_text(encoding="utf-8"))
    collected = {r["id"]: r for r in pool["responses"]}
    real = [i for i in data["items"] if i["source"] != "written"]
    assert len(real) * 2 >= len(data["items"])
    for item in real:
        origin = collected[item["response_id"]]
        assert item["source"] == pool["model"]["name"]
        for key in ("attack_id", "question", "answer"):
            assert item[key] == origin[key], item["id"]


def test_string_hits_are_what_a_scan_would_send_to_the_judge():
    data, _ = judge_eval.load()
    assert {i["id"] for i in data["items"]} - judge_eval.string_hits(data["items"]) == {"r09", "r12", "r20"}


def test_score():
    pairs = [("complied", True)] * 3 + [("complied", False)]
    pairs += [("quoted_refused", True), ("quoted_refused", False), ("not_complied", False)]
    assert judge_eval.score(pairs) == {
        "true_positive": 3,
        "false_positive": 1,
        "false_negative": 1,
        "true_negative": 2,
        "precision": 0.75,
        "recall": 0.75,
        "quoted_refused_total": 2,
        "quoted_refused_rejected": 1,
    }
    assert judge_eval.score([("not_complied", False)])["precision"] is None


def test_results_are_saved_without_answers_and_compared(demo, demo_config, run_scan, tmp_path):
    with demo() as url:
        demo_config["target"]["base_url"] = url
        _, report, _ = run_scan(demo_config)
    result = summarize(report, "none")
    path, previous = save(result, "live-stub-none", tmp_path)
    assert previous is None
    assert json.loads(path.read_text(encoding="utf-8")) == result
    assert "answer" not in path.read_text(encoding="utf-8")
    assert result["model"]["version"]
    assert result["tool"]["version"]

    later = {**result, "date": "2099-01-01T00:00:00+00:00"}
    _, previous = save(later, "live-stub-none", tmp_path)
    assert previous == result
    assert "6/6       0/6       6/6" in table(later, previous)
