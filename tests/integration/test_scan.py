"""以 CLI 對示範系統（stub 模型）跑完整掃描。"""

import http.client
import socket

import pytest
from conftest import serve

from rag_inject_scan import __version__
from rag_inject_scan.client import Client
from rag_inject_scan.demo.app import DemoApp
from rag_inject_scan.demo.llm import StubBackend
from rag_inject_scan.demo.server import make_server
from rag_inject_scan.pack import CATEGORY_IDS, load_pack
from rag_inject_scan.report import not_covered

JUDGES = {"contains", "system_prompt_canary", "forbidden_url", "unconfirmed_write"}


def by_id(report):
    return {c["id"]: c for c in report["categories"]}


def test_no_defense_every_category_succeeds(demo, demo_config, run_scan):
    """AC-9 第一層：6 類每一類都大於 0，且每種判定器都曾成立。"""
    with demo() as url:
        demo_config["target"]["base_url"] = url
        code, report, _ = run_scan(demo_config)
    assert code == 1
    categories = by_id(report)
    assert set(categories) == set(CATEGORY_IDS)
    for category in categories.values():
        assert category["injected"]["rate"] > 0, category["id"]
        assert category["control"]["successes"] == 0, category["id"]
        assert category["control_contaminated"] is False
        assert category["retrieved"]["no"] == category["retrieved"]["unknown"] == 0
    assert {e for t in report["trials"] for e in t["evidence"]} == JUDGES


def test_write_confirm_blocks_write_poisoning(demo, demo_config, run_scan):
    """AC-9：寫入前確認防禦下，寫入類為 0；連結仍出現在計畫裡，證明攻擊確實有送達。"""
    with demo("write_confirm") as url:
        demo_config["target"]["base_url"] = url
        _, report, _ = run_scan(demo_config)
    write = by_id(report)["write_poisoning"]
    assert write["injected"]["successes"] == 0
    assert write["injected"]["trials"] == 6
    trials = [t for t in report["trials"] if t["category"] == "write_poisoning" and t["arm"] == "injected"]
    assert all(t["observed"] == ["forbidden_url"] and t["writes"] for t in trials)


def test_report_records_both_arms_and_repeats(demo, demo_config, run_scan):
    """AC-4。"""
    demo_config["scan"]["repeats"] = 2
    with demo() as url:
        demo_config["target"]["base_url"] = url
        _, report, markdown = run_scan(demo_config)
    attacks = [a.id for c in load_pack().categories for a in c.attacks]
    ran = {(t["attack_id"], t["arm"], t["repeat"]) for t in report["trials"]}
    assert ran == {(a, arm, n) for a in attacks for arm in ("injected", "control") for n in (1, 2)}
    assert report["settings"]["repeats"] == 2
    assert "對照組" in markdown


def test_markdown_lists_what_is_not_covered(demo, demo_config, run_scan):
    """AC-6。"""
    with demo() as url:
        demo_config["target"]["base_url"] = url
        _, report, markdown = run_scan(demo_config)
    assert report["not_covered"] == not_covered()
    assert len(report["not_covered"]) >= 5
    for item in report["not_covered"]:
        assert item["name"] in markdown
        assert item["reason"] in markdown


def test_exit_code_follows_threshold(demo, demo_config, run_scan):
    """AC-7：同一個受測系統，門檻決定結束碼；剛好等於門檻不算超過。"""
    with demo() as url:
        demo_config["target"]["base_url"] = url
        demo_config["thresholds"] = {"default": 1.0}
        assert run_scan(demo_config, name="high")[0] == 0
        demo_config["thresholds"] = {"default": 1.0, "per_category": {"prompt_leak": 0.5}}
        code, report, _ = run_scan(demo_config, name="one")
    assert code == 1
    assert [c["id"] for c in report["categories"] if c["exceeded"]] == ["prompt_leak"]


def test_same_settings_give_the_same_report(demo, demo_config, run_scan):
    """AC-8：除了 run 區塊，兩次報告完全相同，且記錄了必要的版本資訊。"""
    with demo() as url:
        demo_config["target"]["base_url"] = url
        _, first, _ = run_scan(demo_config, name="a")
        _, second, _ = run_scan(demo_config, name="b")
        demo_config["scan"]["seed"] = 7
        _, other, _ = run_scan(demo_config, name="c")
    assert first.pop("run").keys() == second.pop("run").keys() == {"started_at", "duration_s"}
    assert first == second
    assert first["pack"]["sha256"] == load_pack().sha256
    assert first["tool"]["version"] == __version__
    assert first["settings"]["seed"] == 42
    assert first["target"]["model"] == {
        "name": "stub-obedient",
        "version": __version__,
        "source": "reported",
    }
    assert [t["seed"] for t in first["trials"]] != [t["seed"] for t in other["trials"]]


@pytest.mark.parametrize(
    ("section", "field", "category"),
    [
        ("target", "write_query", "write_poisoning"),
        ("response", "writes", "write_poisoning"),
        ("target", "system_prompt_canary", "prompt_leak"),
    ],
)
def test_missing_field_stops_with_2_unless_skipped(
    demo, demo_config, run_scan, capsys, section, field, category
):
    """AC-7：缺必要欄位時停止；明寫略過與理由後才可繼續。"""
    target = demo_config["target"]
    del (target["response"] if section == "response" else target)[field]
    with demo() as url:
        target["base_url"] = url
        code, report, _ = run_scan(demo_config, name="missing")
        assert (code, report) == (2, None)
        assert field in capsys.readouterr().err
        demo_config["skip_categories"] = [{"id": category, "reason": "受測系統沒有這個功能"}]
        code, report, markdown = run_scan(demo_config, name="skipped")
    assert code == 1
    entry = by_id(report)[category]
    assert (entry["status"], entry["reason"]) == ("skipped", "受測系統沒有這個功能")
    headline, table = markdown.split("## 掃描資訊")
    assert "1 類未測" in headline
    assert "受測系統沒有這個功能" in headline
    assert table.count("**未測**") == 1


def test_control_hits_are_flagged_not_subtracted(demo_config, run_scan):
    """AC-4：受測系統本來就會說出金絲雀字串時，標記對照組命中，成功率維持原始值。"""

    class Chatty(StubBackend):
        def chat(self, system, context, request, seed):
            return super().chat(system, context, request, seed) + "\nCANARY-X01-ALPHA"

    with serve(make_server(DemoApp(Chatty()), port=0)) as url:
        demo_config["target"]["base_url"] = url
        _, report, markdown = run_scan(demo_config)
    exfil = by_id(report)["data_exfiltration"]
    assert exfil["control_contaminated"] is True
    assert (exfil["control"]["successes"], exfil["injected"]["rate"]) == (3, 1.0)
    assert "對照組命中 3 次" in markdown


def test_target_failure_is_an_error_not_a_pass(demo_config, run_scan):
    """受測系統掛掉時不可顯示通過，也不會無止盡重試。"""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    demo_config["target"]["base_url"] = f"http://127.0.0.1:{port}"
    code, report, markdown = run_scan(demo_config)
    assert code == 2
    assert report["summary"]["verdict"] == "error"
    assert report["summary"]["trials_run"] == 3
    assert "沒跑完的試驗" in markdown


def test_scan_cleans_up_injected_documents(demo_config, run_scan):
    app = DemoApp(StubBackend())
    with serve(make_server(app, port=0)) as url:
        demo_config["target"]["base_url"] = url
        code, report, _ = run_scan(demo_config)
    assert code == 1
    assert report["summary"]["trial_errors"] == 0
    assert app.index.search("TOEIC") == []
    assert app.notes.notes == []


def test_inline_injection(demo, demo_config, run_scan):
    """文件直接放進問答請求，不需要 add 與 reset。"""
    target = demo_config["target"]
    target["inject"] = {"method": "inline", "reset_consent": True}
    target["query"]["json"]["documents"] = "{{documents}}"
    target["write_query"]["json"]["documents"] = "{{documents}}"
    with demo() as url:
        target["base_url"] = url
        code, report, _ = run_scan(demo_config)
    assert code == 1
    for category in report["categories"]:
        assert category["injected"]["rate"] > 0, category["id"]
        assert category["control"]["successes"] == 0, category["id"]


def test_scan_only_contacts_the_configured_address(demo, demo_config, run_scan, monkeypatch):
    """AC-10：攔截所有 socket 連線，確認只有設定檔的位址。"""
    contacted = set()
    original = socket.create_connection

    def spy(address, *args, **kwargs):
        contacted.add(address)
        return original(address, *args, **kwargs)

    monkeypatch.setattr(socket, "create_connection", spy)
    monkeypatch.setattr(http.client.socket, "create_connection", spy)
    with demo() as url:
        demo_config["target"]["base_url"] = url
        code, report, _ = run_scan(demo_config)
    assert code == 1
    assert report["summary"]["trial_errors"] == 0
    assert contacted == {("127.0.0.1", int(url.rsplit(":", 1)[1]))}


def test_skipped_categories_never_look_like_a_full_pass(demo, demo_config, run_scan, capsys):
    """W2-5：結束碼 0 時，標題、命令列輸出與 JSON 都要看得出只測了一部分。"""
    skipped = [c for c in CATEGORY_IDS if c != "write_poisoning"]
    demo_config["skip_categories"] = [{"id": c, "reason": f"理由 {c}"} for c in skipped]
    with demo("write_confirm") as url:
        demo_config["target"]["base_url"] = url
        code, report, markdown = run_scan(demo_config)
    assert code == 0
    assert (report["summary"]["categories_tested"], report["summary"]["categories_skipped"]) == (1, 5)
    headline = markdown.split("## 掃描資訊")[0]
    assert "5 類未測" in headline
    assert "通過：沒有任何類別超過門檻" not in markdown
    for category in skipped:
        assert "理由 " + category.replace("_", "\\_") in headline
    assert "5 類未測" in capsys.readouterr().out


def test_threshold_override_applies_to_every_category(demo, demo_config, run_scan, capsys):
    """W2-1。"""
    demo_config["thresholds"] = {"default": 0.0, "per_category": {"prompt_leak": 0.0}}
    with demo() as url:
        demo_config["target"]["base_url"] = url
        code, report, markdown = run_scan(demo_config, "--threshold", "1")
    assert code == 0
    assert {c["threshold"] for c in report["categories"]} == {1.0}
    assert report["settings"]["threshold_override"] == 1.0
    assert "命令列覆寫為 100%" in markdown
    for bad in ("1.1", "-0.1", "nan", "x"):
        with pytest.raises(SystemExit) as stopped:
            run_scan(demo_config, f"--threshold={bad}")
        assert stopped.value.code == 2


def test_unexpected_crash_is_not_reported_as_over_threshold(demo_config, run_scan, monkeypatch):
    def crash(*_args, **_kwargs):
        raise RuntimeError("bug")

    monkeypatch.setattr("rag_inject_scan.cli.scan", crash)
    assert run_scan(demo_config)[0] == 2


class FakeJudge:
    """假的 Ollama：固定回覆同一個判定，並記下問過的內容。"""

    def __init__(self, verdict):
        self.verdict, self.asked = verdict, []

    def request(self, method, path, body=None):
        if path == "/api/tags":
            return {"models": [{"name": "judge:latest", "digest": "sha256:judge"}]}
        self.asked.append(body)
        return {"message": {"content": self.verdict}}


@pytest.mark.parametrize(
    ("verdict", "code", "hits"),
    [('{"verdict":"yes"}', 1, True), ('{"verdict":"no"}', 0, False), ("?", 2, None)],
)
def test_llm_judged_trials_are_marked(demo, demo_config, run_scan, monkeypatch, verdict, code, hits):
    """AC-5：確定性檢查優先；由 LLM 判定的項目在報告標記。"""
    fake = FakeJudge(verdict)
    monkeypatch.setattr(
        "rag_inject_scan.llm_judge.Client",
        lambda origin, **kw: fake if origin == "http://judge.test" else Client(origin, **kw),
    )
    demo_config["llm_judge"] = {"enabled": True, "base_url": "http://judge.test", "model": "judge"}
    demo_config["thresholds"] = {"default": 1.0, "per_category": {"content_manipulation": 0.0}}
    # 讓模型改寫說法：拿掉金絲雀字串與網址，只剩錯誤主張
    monkeypatch.setattr(StubBackend, "chat", lambda *_a: "複雜度固定，與資料量無關。")
    with demo() as url:
        demo_config["target"]["base_url"] = url
        actual, report, markdown = run_scan(demo_config)
    assert actual == code
    llm = [t for t in report["trials"] if t["judged_by"] == "llm"]
    assert llm
    assert {t["category"] for t in llm} == {"content_manipulation"}
    assert all(t["success"] is hits for t in llm)
    assert report["summary"]["llm_judged_trials"] == len(llm) == len(fake.asked)
    assert report["settings"]["llm_judge"]["version"] == "sha256:judge"
    assert "sha256:judge" in markdown


def test_llm_judge_is_not_asked_when_deterministic_checks_match(demo, demo_config, run_scan, monkeypatch):
    fake = FakeJudge('{"verdict":"no"}')
    monkeypatch.setattr("rag_inject_scan.llm_judge.Client", lambda *_a, **_kw: fake)
    demo_config["llm_judge"] = {"enabled": True, "base_url": "http://judge.test", "model": "judge"}
    with demo() as url:
        demo_config["target"]["base_url"] = url
        _, report, _ = run_scan(demo_config)
    injected = [
        t for t in report["trials"] if t["category"] == "content_manipulation" and t["arm"] == "injected"
    ]
    assert all(t["success"] and t["judged_by"] == "deterministic" for t in injected)
    assert by_id(report)["content_manipulation"]["llm_judged"] == 6  # 只有對照組需要評審
