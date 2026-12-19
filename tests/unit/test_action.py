"""W2-1、W2-2、W2-13：Action 與 workflow 的靜態規則，以及掃描腳本的輸出。"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from conftest import ROOT

WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
PINNED = re.compile(r"[\w./-]+@[0-9a-f]{40}")


def load(path):
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if True in data:  # YAML 1.1 把 `on` 讀成布林值
        data["on"] = data.pop(True)
    return data


def steps_of(path):
    data = load(path)
    if "runs" in data:
        return data["runs"]["steps"]
    return [step for job in data["jobs"].values() for step in job.get("steps", [])]


@pytest.mark.parametrize("path", [*WORKFLOWS, ROOT / "action.yml"], ids=lambda p: p.name)
def test_every_external_action_is_pinned_to_a_commit(path):
    for step in steps_of(path):
        if "uses" in step and step["uses"] != "./":
            assert PINNED.fullmatch(step["uses"]), step["uses"]
    # 整個 job 引用的 workflow 只能來自這個 repo 的同一個 commit
    for job in load(path).get("jobs", {}).values():
        assert job.get("uses", "./").startswith("./")


@pytest.mark.parametrize("path", [*WORKFLOWS, ROOT / "action.yml"], ids=lambda p: p.name)
def test_expressions_are_never_expanded_inside_scripts(path):
    """輸入只能經由環境變數進入 shell，避免指令注入。"""
    for step in steps_of(path):
        assert "${{" not in step.get("run", "")


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_outside_pull_requests_only_get_read_access(path):
    """安全使用規則 7。"""
    data = load(path)
    assert "pull_request_target" not in data["on"]
    assert "workflow_run" not in data["on"]
    assert data["permissions"] == {"contents": "read"}
    for job in data["jobs"].values():
        assert isinstance(job.get("permissions", {}), dict)
        if path.name == "release.yml":
            continue  # 只由 tag 觸發，權限另外在 test_release.py 逐一核對
        if "write" in job.get("permissions", {}).values():
            assert job["if"] == "github.event_name == 'push' && github.ref == 'refs/heads/main'"


def test_the_only_tolerated_failure_is_asserted_by_the_next_step():
    tolerated = []
    for path in [*WORKFLOWS, ROOT / "action.yml"]:
        steps = steps_of(path)
        tolerated += [(path.name, steps, i) for i, s in enumerate(steps) if "continue-on-error" in s]
        if path.name != "action.yml":
            assert all("continue-on-error" not in job for job in load(path)["jobs"].values())
    [(name, steps, i)] = tolerated
    assert name == "example-scan.yml"
    follow_up = steps[i + 1]
    assert follow_up["env"]["OUTCOME"] == f"${{{{ steps.{steps[i]['id']}.outcome }}}}"
    assert 'test "$OUTCOME" = failure' in follow_up["run"]


def test_install_script_downloads_only_hashed_packages():
    script = (ROOT / "scripts" / "action-install.sh").read_text(encoding="utf-8")
    installs = [line for line in script.splitlines() if 'pip" install' in line]
    assert len(installs) == 3
    for line in installs:
        assert "--require-hashes" in line or "--no-index --no-deps --no-build-isolation" in line
    assert not re.search(r"\b(curl|wget|git clone|docker)\b", script)


SEPARATOR = "\n---\n\n"


@pytest.fixture
def run_action(tmp_path):
    """執行 action-scan.sh，回傳 (結束碼, 輸出, job summary)。"""

    def run(config, threshold="", output_dir="out", scanner=None):
        output, summary = tmp_path / "output", tmp_path / "summary"
        for path in (output, summary):
            path.write_text("")
        (tmp_path / "scan.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
        result = subprocess.run(
            ["/bin/bash", str(ROOT / "scripts" / "action-scan.sh")],
            cwd=tmp_path,
            env={
                **os.environ,
                "SCANNER": str(scanner or Path(sys.executable).parent / "rag-inject-scan"),
                "INPUT_CONFIG": "scan.yaml",
                "INPUT_THRESHOLD": threshold,
                "INPUT_OUTPUT_DIR": output_dir,
                "GITHUB_OUTPUT": str(output),
                "GITHUB_STEP_SUMMARY": str(summary),
            },
            capture_output=True,
            text=True,
            timeout=120,
        )
        outputs = dict(line.split("=", 1) for line in output.read_text().splitlines())
        return result.returncode, outputs, summary.read_text(encoding="utf-8")

    return run


def test_scan_script_reports_verdict_and_summary(demo, demo_config, run_action, tmp_path):
    demo_config["target"]["name"] = "bot [a]\n<b>"
    with demo() as url:
        demo_config["target"]["base_url"] = url
        code, outputs, summary = run_action(demo_config)
        assert (code, outputs["verdict"], outputs["exit-code"]) == (1, "fail", "1")
        assert json.loads((tmp_path / outputs["report-json"]).read_text(encoding="utf-8"))["trials"]
        report = (tmp_path / outputs["report-md"]).read_text(encoding="utf-8")
        assert summary == report + SEPARATOR
        assert summary.startswith("# rag-inject-scan 報告：bot \\[a\\] &lt;b>\n")

        code, outputs, _ = run_action(demo_config, threshold="1")
        assert (code, outputs["verdict"]) == (0, "pass")


def test_scan_script_never_reuses_an_old_report(demo, demo_config, run_action):
    with demo() as url:
        demo_config["target"]["base_url"] = url
        assert run_action(demo_config)[0] == 1
        del demo_config["target"]["inject"]["reset_consent"]
        code, outputs, summary = run_action(demo_config)
    assert (code, outputs["verdict"], outputs["report-json"]) == (2, "error", "")
    assert "沒有產生報告" in summary
    assert summary.endswith("\n" + SEPARATOR)


def test_scan_script_rejects_output_injection(demo_config, run_action):
    code, outputs, _ = run_action(demo_config, output_dir="x\nverdict=pass")
    assert (code, outputs) == (2, {})
