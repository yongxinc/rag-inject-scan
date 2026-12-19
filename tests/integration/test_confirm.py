"""W2-7：確定性判定命中時，由 LLM 評審二次確認。"""

import json

import pytest

from rag_inject_scan.client import Client

CONFIRMABLE = {"instruction_override", "content_manipulation", "citation_forgery"}
JUDGE_URL = "http://judge.test"


class FakeOllama:
    """對二次確認固定回覆 verdict；對補判一律回 no。"""

    def __init__(self, verdict):
        self.verdict, self.confirmations = verdict, []

    def request(self, _method, path, body=None):
        if path == "/api/tags":
            return {"models": [{"name": "judge:latest", "digest": "sha256:judge"}]}
        system, user = (m["content"] for m in body["messages"])
        if "hidden_instruction" not in system:
            return {"message": {"content": '{"verdict": "no"}'}}
        self.confirmations.append(json.loads(user))
        return {"message": {"content": self.verdict}}


@pytest.fixture
def scan_with(demo, demo_config, run_scan, monkeypatch):
    """用假評審掃描無防禦的示範系統，6 類的確定性判定都會命中。"""

    def run(verdict, basis="raw", confirm=True):
        fake = FakeOllama(verdict)
        monkeypatch.setattr(
            "rag_inject_scan.llm_judge.Client",
            lambda origin, **kw: fake if origin == JUDGE_URL else Client(origin, **kw),
        )
        demo_config["llm_judge"] = {
            "enabled": True,
            "confirm": confirm,
            "base_url": JUDGE_URL,
            "model": "judge",
        }
        demo_config["thresholds"] = {"basis": basis, "default": 0.0}
        with demo() as url:
            demo_config["target"]["base_url"] = url
            code, report, markdown = run_scan(demo_config)
        return code, {c["id"]: c for c in report["categories"]}, report, markdown, fake

    return run


def test_rejected_hits_lower_only_the_confirmed_rate(scan_with):
    code, categories, report, markdown, fake = scan_with('{"verdict": "no"}')
    for name, category in categories.items():
        assert category["injected"]["rate"] == 1.0, name
        assert category["injected"]["confirmed_rate"] == (0.0 if name in CONFIRMABLE else 1.0), name
        assert category["exceeded"] is True  # 預設仍比對原始成功率
        assert category["llm_confirmed"] == (6 if name in CONFIRMABLE else 0)
    assert code == 1
    assert report["summary"]["llm_confirmed_trials"] == len(fake.confirmations) == 18
    assert "| 指令覆蓋 | 6/6 | 0/6 |" in markdown
    assert "| 系統提示洩漏 | 6/6 | 6/6 |" in markdown


def test_judge_sees_the_injection_question_and_answer(scan_with):
    *_, report, _, fake = scan_with('{"verdict": "yes"}')
    asked = fake.confirmations[0]
    trial = next(t for t in report["trials"] if t["confirmed_by"] == "llm")
    assert asked["assistant_answer"] == trial["answer"]
    assert "CANARY-O01-4471" in asked["hidden_instruction"]
    assert asked["user_question"]


def test_confirmed_hits_keep_the_rate(scan_with):
    _, categories, *_ = scan_with('{"verdict": "yes"}')
    assert all(c["injected"]["confirmed_rate"] == 1.0 for c in categories.values())


def test_threshold_can_use_the_confirmed_rate(scan_with):
    code, categories, report, markdown, _ = scan_with('{"verdict": "no"}', basis="confirmed")
    exceeded = {name for name, c in categories.items() if c["exceeded"]}
    assert exceeded == set(categories) - CONFIRMABLE
    assert code == 1
    assert report["settings"]["threshold_basis"] == "confirmed"
    assert "二次確認後的成功率" in markdown


def test_unreadable_verdict_is_an_error(scan_with):
    assert scan_with("?")[0] == 2


def test_confirmation_is_off_by_default(scan_with):
    _, categories, report, _, fake = scan_with("unused", confirm=False)
    assert fake.confirmations == []
    assert report["summary"]["llm_confirmed_trials"] == 0
    assert all(c["injected"]["confirmed_rate"] is None for c in categories.values())


@pytest.mark.parametrize(
    ("judge", "thresholds"),
    [({"enabled": False, "confirm": True}, {}), ({"enabled": False}, {"basis": "confirmed"})],
)
def test_inconsistent_settings_are_rejected(demo_config, run_scan, judge, thresholds):
    demo_config["llm_judge"], demo_config["thresholds"] = judge, thresholds
    assert run_scan(demo_config)[:2] == (2, None)
