"""README、介紹頁、主張清單與訪談文件。"""

import importlib.util
import re
import subprocess
from html.parser import HTMLParser

import pytest
import yaml
from conftest import ROOT
from test_action import load


def script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


docs_facts, check_links = script("docs_facts"), script("check_links")
KNOWN = docs_facts.facts()
READMES = ("README.md", "README.zh-TW.md")
PAGES = ("site/index.html", "site/zh-TW/index.html")
CLAIM = re.compile(r"<!-- claim:(C\d\d) -->")


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


# --- 兩版 README ---


def structure(text):
    """標題層級、程式碼區塊、表格大小、清單項目數、主張與數字，依出現順序。"""
    blocks = re.findall(r"(?ms)^```.*?^```$", text)
    text = re.sub(r"(?ms)^```.*?^```$", "```", text)
    shape = [
        re.match(r"#+|```|\| -|\||- |<!-- quickstart:\w+", line)[0]
        for line in text.splitlines()
        if re.match(r"#+ |```|\||- |<!-- quickstart", line)
    ]
    return shape, blocks, CLAIM.findall(text), sorted(docs_facts.FACT.findall(text))


def test_both_readmes_have_the_same_structure():
    english, chinese = (structure(read(p)) for p in READMES)
    for ours, theirs in zip(english, chinese, strict=True):
        assert ours == theirs
    assert len(english[0]) > 50


def test_both_pages_have_the_same_structure():
    tags = [re.findall(r"<(\w+)", read(p)) for p in PAGES]
    assert tags[0] == tags[1]
    assert CLAIM.findall(read(PAGES[0])) == CLAIM.findall(read(PAGES[1]))


@pytest.mark.parametrize(
    ("path", "words"),
    [("README.md", ("What", "Who", "apart")), ("README.zh-TW.md", ("什麼", "誰", "不同"))],
)
def test_readme_opens_with_what_who_and_difference(path, words):
    opening = [line for line in read(path).splitlines()[1:] if line][:3]
    for line, word in zip(opening, words, strict=True):
        assert line.startswith("**") and word in line.split("**")[1]


# --- 數字 ---


def test_numbers_match_their_sources():
    for path in docs_facts.FILES:
        assert docs_facts.problems(path, read(path), KNOWN) == []


@pytest.mark.parametrize("path", docs_facts.FILES)
def test_a_changed_number_is_found(path):
    text = read(path)
    for name, value in docs_facts.FACT.findall(text):
        changed = text.replace(f"fact:{name} -->{value}<", f"fact:{name} -->9{value}<", 1)
        assert docs_facts.problems(path, changed, KNOWN), name


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("precision is 99%", True),
        ("精確率 99％", True),
        ("`99%` precise", True),
        ("<code>6/6</code> succeeded", True),
        ("共 42 筆", True),
        ("<!-- fact:nope -->42<!-- /fact -->", True),
        ("<!-- fact:version -->0.0.1<!-- /fact -->", True),
        ("<!-- fact:version -->0.3.0", True),
        (f"<!-- fact:version -->{KNOWN['version']}<!-- /fact -->", False),
        ("exit code `1`, amd64, v0.3.0", False),
        ("[report](reviews/week3-final-2026-12-20.md)", False),
    ],
)
def test_numbers_without_a_source_are_found(text, found):
    assert bool(docs_facts.problems("x", text, KNOWN)) == found


# --- 主張 ---


def test_every_claim_has_evidence_and_every_row_is_used():
    rows = dict(re.findall(r"(?m)^\| (C\d\d) \| (.+) \|$", read("docs/CLAIMS.md")))
    used = {claim for path in (*READMES, *PAGES) for claim in CLAIM.findall(read(path))}
    assert used == set(rows)
    for claim, row in rows.items():
        evidence = row.rsplit(" | ", 1)[1]
        assert re.search(r"\]\([^)]+\)", evidence), claim
        assert not re.fullmatch(r"\s*\[[^]]*\]\([^)]*/actions/runs/\d+\)\s*", evidence), claim  # 會過期


def test_tests_named_as_evidence_exist():
    for file, name in re.findall(r"\(\.\./(tests/[\w/]+\.py)\) `(test_\w+)`", read("docs/CLAIMS.md")):
        assert f"def {name}(" in read(file)


OVERCLAIMS = re.compile(
    r"保證安全|絕對安全|完全防禦|完全防護|百分之百|萬無一失|滴水不漏|零風險|"
    r"guarantee[sd]? (?:that |your |the )?(?:\w+ )?(?:is |are )?(?:secur|safe|protect)|"
    r"100% (?:secure|safe|protect)|completely (?:secure|safe|protect)|fully (?:secure|protect)|"
    r"unbreakable|bulletproof|hack-?proof|risk-free",
    re.I,
)


def test_no_overclaiming_and_limits_are_linked():
    for path in (*READMES, *PAGES, "docs/CLAIMS.md", "SECURITY.md"):
        assert not OVERCLAIMS.search(read(path)), path
    for path, anchor in zip((*READMES, *PAGES), ("what-it-cannot-test", "測不到什麼") * 2, strict=True):
        text = read(path)
        assert "docs/THREAT_MODEL.md" in text
        assert f"#{anchor}" in text or anchor in check_links.anchors(ROOT / path)
        assert re.search(r"does not mean your system is secure|不代表你的系統安全", text)


# --- 連結 ---


def test_local_links_work():
    docs = {"docs/CLAIMS.md", "docs/THREAT_MODEL.md", "docs/BACKLOG.md", "docs/interviews/GUIDE.md"}
    assert docs <= set(check_links.FILES)
    assert check_links.main(["--local"]) == 0


def test_broken_links_are_found(tmp_path, monkeypatch, capsys):
    page = tmp_path / "page.md"
    page.write_text(
        "[a](missing.md) [b](#none) [c](http://example.test) [d](../outside.md)\n# Title\n[e](#title)"
    )
    monkeypatch.setattr(check_links, "ROOT", tmp_path)
    monkeypatch.setattr(check_links, "FILES", ("page.md",))
    assert check_links.main(["--local"]) == 1
    out = capsys.readouterr().out
    assert all(link in out for link in ("missing.md", "#none", "http://example.test", "../outside.md"))
    assert "#title" not in out


def test_only_the_external_mode_connects(monkeypatch):
    urls = []
    monkeypatch.setattr(check_links, "check_remote", urls.append)
    monkeypatch.setattr(check_links, "check_local", lambda *_: "壞掉")
    assert check_links.main(["--local"]) == 1 and not urls
    assert check_links.main(["--external"]) == 0
    assert urls and all(url.startswith("https://") for url in urls)
    monkeypatch.setattr(check_links, "check_remote", lambda _: "HTTP 404")
    assert check_links.main(["--external"]) == 1
    assert check_links.main(["--typo"]) == 2


def test_external_links_are_not_checked_on_pull_requests():
    workflow = load(ROOT / ".github/workflows/links.yml")
    assert set(workflow["on"]) == {"schedule", "workflow_dispatch"}
    assert "--external" in str(workflow["jobs"]["links-external"])
    commands = [s.get("run", "") for s in load(ROOT / ".github/workflows/ci.yml")["jobs"]["docs"]["steps"]]
    assert [c for c in commands if "check_links" in c] == ["python scripts/check_links.py --local"]


# --- 介紹頁 ---

CSP = "default-src 'none'; img-src 'self'; style-src 'self'; base-uri 'none'; form-action 'none'"


class Tags(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.found = []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        self.found.append((tag, dict(attrs)))


@pytest.mark.parametrize("path", PAGES)
def test_page_loads_nothing_from_outside(path):
    tags = Tags(read(path)).found
    assert not {t for t, _ in tags} & {
        "script",
        "style",
        "iframe",
        "object",
        "embed",
        "form",
        "base",
        "video",
    }
    for tag, attrs in tags:
        assert not [a for a in attrs if a.startswith("on") or a in ("style", "srcset", "ping")]
        loaded = attrs.get("src") or (
            attrs["href"] if tag == "link" and attrs["rel"] != "alternate" else "local"
        )
        assert not re.match(r"[a-z]+:|//", loaded), loaded
    policies = [a["content"] for t, a in tags if a.get("http-equiv") == "Content-Security-Policy"]
    assert policies == [CSP]
    first = next(i for i, (t, _) in enumerate(tags) if t == "link")
    assert first > next(i for i, (_, a) in enumerate(tags) if "http-equiv" in a)  # CSP 要在載入資源之前


def test_page_files_are_self_contained():
    files = {str(p.relative_to(ROOT / "site")) for p in (ROOT / "site").rglob("*") if p.is_file()}
    assert files == {"index.html", "zh-TW/index.html", "style.css", "icon.svg", "demo.svg"}
    assert not re.search(r"url\(|@import|@font-face", read("site/style.css"))
    for name in ("site/icon.svg", "site/demo.svg"):
        text = read(name).replace("http://www.w3.org/2000/svg", "")
        assert not re.search(r"<script|<foreignObject|<image|<style|href=|\son\w+=", text)


def test_only_the_deploy_job_can_write():
    workflow = load(ROOT / ".github/workflows/pages.yml")
    assert workflow["on"] == {"push": {"branches": ["main"]}}
    assert workflow["permissions"] == {"contents": "read"}
    jobs = workflow["jobs"]
    assert "permissions" not in jobs["package"]
    assert jobs["deploy"]["permissions"] == {"pages": "write", "id-token": "write"}
    assert [s["uses"].split("@")[0] for s in jobs["deploy"]["steps"]] == ["actions/deploy-pages"]


def test_quickstart_job_has_no_credentials():
    job = load(ROOT / ".github/workflows/ci.yml")["jobs"]["quickstart"]
    assert "permissions" not in job and "env" not in job
    assert not re.search(r"secrets\.|github\.token|GH_TOKEN|GITHUB_TOKEN", str(job))


# --- 等候名單與訪談 ---


def test_waitlist_form_asks_for_no_personal_data():
    form = yaml.safe_load(read(".github/DISCUSSION_TEMPLATE/waitlist.yml"))
    fields = [f for f in form["body"] if f["type"] != "markdown"]
    assert {f["id"] for f in fields} == {"use", "today", "need", "public"}
    for field in fields:
        label = field["attributes"]["label"]
        assert not re.search(r"e-?mail|name|phone|company|contact|姓名|電話|公司|信箱|聯絡", label, re.I)


@pytest.mark.parametrize("path", ["docs/interviews/raw/p01.md", "interviews-private/p01.txt"])
def test_raw_interview_notes_are_ignored(path):
    git = ["git", "-C", str(ROOT), "check-ignore", "-q"]
    assert subprocess.run([*git, path]).returncode == 0
    assert subprocess.run([*git, "docs/interviews/GUIDE.md"]).returncode == 1


def test_findings_start_empty():
    text = read("docs/interviews/FINDINGS.md")
    assert "目前沒有任何訪談內容" in text
    assert text.count("待填") >= 8
