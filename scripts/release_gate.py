"""發行前的檢查，任一項不符就以結束碼 1 中止。在 repo 根目錄執行，需要 gh 與完整的 git 歷史。

每一項都會檢查並印出結果，不會停在第一個失敗，方便從紀錄看出是哪一項擋下。
"""

import json
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

from packaging.version import InvalidVersion, Version

# 只接受 v0.3.0 與 v0.3.0-rc.1 這兩種寫法。scripts/verify-release.sh 用同一套規則，要一起改
TAG = re.compile(r"v((?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}(?:-rc\.[1-9][0-9]*)?)")
WORKFLOWS = ("ci.yml", "example-scan.yml")


def git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["/usr/bin/git", *args], capture_output=True, text=True)


def gh_api(path: str) -> subprocess.CompletedProcess:
    return subprocess.run(["/usr/bin/gh", "api", path], capture_output=True, text=True)


def version_matches(tag: str, project_version: str) -> bool:
    """PEP 440 會把 0.3.0-rc.1 寫成 0.3.0rc1，所以兩邊都正規化後再比。"""
    found = TAG.fullmatch(tag)
    if not found:
        return False
    try:
        return str(Version(found[1])) == str(Version(project_version))
    except InvalidVersion:
        return False


def on_main(commit: str) -> bool:
    return git("merge-base", "--is-ancestor", commit, "origin/main").returncode == 0


def ci_passed(runs: list[dict], commit: str) -> bool:
    """main 上這個 commit 最新一次執行必須已完成且成功。"""
    runs = [
        r for r in runs if r["head_sha"] == commit and r["head_branch"] == "main" and r["event"] == "push"
    ]
    latest = max(runs, key=lambda r: r["run_number"], default=None)
    return latest is not None and (latest["status"], latest["conclusion"]) == ("completed", "success")


def fetch_runs(repo: str, workflow: str, commit: str) -> list[dict]:
    path = f"repos/{repo}/actions/workflows/{workflow}/runs?head_sha={commit}&per_page=100"
    result = gh_api(path)
    if result.returncode != 0:
        raise SystemExit(f"查不到 {workflow} 的執行紀錄：{result.stderr.strip()}")
    return json.loads(result.stdout)["workflow_runs"]


def main() -> int:
    tag, repo = os.environ["TAG"], os.environ["GITHUB_REPOSITORY"]
    commit = git("rev-parse", "HEAD").stdout.strip()
    project = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    print(f"tag {tag}，commit {commit}，pyproject.toml 版本 {project}")
    checks = {
        "版本與 tag 相同": version_matches(tag, project),
        "commit 在 main 上": on_main(commit),
        **{
            f"{name} 在 main 上已通過": ci_passed(fetch_runs(repo, name, commit), commit)
            for name in WORKFLOWS
        },
    }
    for name, passed in checks.items():
        print(f"{'通過' if passed else '失敗'}  {name}")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
