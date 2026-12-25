"""W3-1、W3-5、W3-6、W3-8、W3-11：發行 gate、驗證腳本與發行 workflow 的規則。

這裡用假的 gh 與 docker 檢查腳本自己的邏輯，不驗證真正的簽章。
"""

import hashlib
import importlib.util
import json
import os
import re
import subprocess
import tomllib

import pytest
import yaml
from conftest import ROOT
from packaging.version import Version
from test_action import load

from rag_inject_scan import __version__

SCRIPTS = ROOT / "scripts"
RELEASE = load(ROOT / ".github" / "workflows" / "release.yml")
IDENTITY = "https://github.com/yongxinc/rag-inject-scan/.github/workflows/release.yml@refs/tags/v0.3.0-rc.1"

spec = importlib.util.spec_from_file_location("release_gate", SCRIPTS / "release_gate.py")
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


# --- 發行 gate ---


@pytest.mark.parametrize(
    ("tag", "project", "expected"),
    [
        ("v0.3.0-rc.1", "0.3.0rc1", True),
        ("v0.3.0-rc.1", "0.3.0-rc.1", True),
        ("v0.3.0", "0.3.0", True),
        ("v0.3.0", "0.3.0rc1", False),
        ("v0.3.0-rc.1", "0.3.0", False),
        ("v0.3.0-rc.2", "0.3.0rc1", False),
        ("v0.3.0-rc.1", "0.3.1rc1", False),
        # 正規化後相同，但不是規定的 tag 寫法
        ("v0.3", "0.3.0", False),
        ("v0.3.0rc1", "0.3.0rc1", False),
        ("0.3.0", "0.3.0", False),
        ("v00.3.0", "0.3.0", False),
        ("v0.3.0\n", "0.3.0", False),
        ("v0.0.0-gatetest.1", "0.0.0", False),
        ("v0.3.0", "not a version", False),
    ],
)
def test_tag_and_project_version_are_compared_after_normalization(tag, project, expected):
    assert gate.version_matches(tag, project) is expected


def ci_run(**changes):
    run = {
        "head_sha": "abc",
        "head_branch": "main",
        "event": "push",
        "run_number": 1,
        "status": "completed",
        "conclusion": "success",
    }
    return run | changes


@pytest.mark.parametrize(
    ("runs", "expected"),
    [
        ([ci_run()], True),
        ([], False),
        ([ci_run(conclusion="failure")], False),
        ([ci_run(conclusion="cancelled")], False),
        ([ci_run(status="in_progress", conclusion=None)], False),
        ([ci_run(head_branch="week3/release")], False),
        ([ci_run(event="pull_request")], False),
        ([ci_run(head_sha="def")], False),
        ([ci_run(), ci_run(run_number=2, conclusion="failure")], False),
        ([ci_run(conclusion="failure"), ci_run(run_number=2)], True),
    ],
)
def test_ci_must_have_passed_on_main_for_this_commit(runs, expected):
    assert gate.ci_passed(runs, "abc") is expected


def test_commit_must_be_on_main(tmp_path, monkeypatch):
    def git(*args):
        identity = ["-c", "user.name=t", "-c", "user.email=t@example.test", "-c", "commit.gpgsign=false"]
        done = subprocess.run(
            ["/usr/bin/git", *identity, *args], cwd=tmp_path, check=True, capture_output=True, text=True
        )
        return done.stdout.strip()

    git("init", "-q")
    git("commit", "-q", "--allow-empty", "-m", "main")
    merged = git("rev-parse", "HEAD")
    git("update-ref", "refs/remotes/origin/main", merged)
    git("commit", "-q", "--allow-empty", "-m", "side")
    monkeypatch.chdir(tmp_path)
    assert gate.on_main(merged)
    assert not gate.on_main(git("rev-parse", "HEAD"))


@pytest.mark.parametrize("broken", [None, "version", "main", "ci"])
def test_every_failed_check_stops_the_release(broken, tmp_path, monkeypatch, capsys):
    (tmp_path / "pyproject.toml").write_text('[project]\nversion = "0.3.0rc1"\n')
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TAG", "v0.3.0" if broken == "version" else "v0.3.0-rc.1")
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setattr(gate, "git", lambda *a: subprocess.CompletedProcess(a, 0, "abc\n", ""))
    monkeypatch.setattr(gate, "on_main", lambda commit: broken != "main")
    monkeypatch.setattr(gate, "fetch_runs", lambda *a: [] if broken == "ci" else [ci_run()])
    assert gate.main() == (0 if broken is None else 1)
    assert ("失敗" in capsys.readouterr().out) is (broken is not None)


def test_package_version_matches_pyproject():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert str(Version(project["version"])) == __version__


# --- 發行 workflow ---


def test_release_runs_only_for_tags():
    assert RELEASE["on"] == {"push": {"tags": ["v*"]}}


def test_release_permissions_are_minimal():
    writes = {
        name: {scope for scope, level in job.get("permissions", {}).items() if level == "write"}
        for name, job in RELEASE["jobs"].items()
    }
    assert writes == {
        "gate": set(),
        "python": set(),
        "images": set(),
        "push-image": {"packages"},
        "attest": {"id-token", "attestations"},
        "release": {"contents"},
    }


def test_nothing_runs_before_the_gate():
    jobs = RELEASE["jobs"]

    def ancestors(name):
        needs = jobs[name].get("needs", [])
        needs = [needs] if isinstance(needs, str) else needs
        return set(needs).union(*(ancestors(n) for n in needs))

    for name, job in jobs.items():
        assert "if" not in job  # always() 之類的條件會讓 job 在 gate 失敗後仍然執行
        if name != "gate":
            assert "gate" in ancestors(name)
    assert {"python", "images", "push-image", "attest"} <= ancestors("release")


def test_signing_job_runs_no_code_from_the_repo():
    steps = RELEASE["jobs"]["attest"]["steps"]
    assert not any("checkout" in s.get("uses", "") for s in steps)
    assert not re.search(r"scripts/|pip |docker |python ", "".join(s.get("run", "") for s in steps))


def test_release_is_verified_before_it_is_published():
    runs = [s.get("run", "") for s in RELEASE["jobs"]["release"]["steps"]]
    verify = next(i for i, r in enumerate(runs) if "verify-release.sh" in r)
    publish = next(i for i, r in enumerate(runs) if "gh release create" in r)
    assert verify < publish


# gh 前面不能接英數字、點或連字號，所以會抓到 $(gh ...) 與 /usr/bin/gh，不會抓到 install-gh 或 sigh
GH = re.compile(r"""(?<![\w.-])gh(?=["']?[\s,])""")


def code(text):
    """去掉整行註解。"""
    return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))


def scripts_using_gh():
    """直接呼叫 gh 的腳本，以及呼叫這些腳本的腳本。"""
    texts = {
        p.name: code(p.read_text(encoding="utf-8"))
        for p in SCRIPTS.iterdir()
        if p.is_file() and p.name != "install-gh.sh"
    }
    found = {name for name, text in texts.items() if GH.search(text)}
    while more := {n for n, t in texts.items() if n not in found and any(used in t for used in found)}:
        found |= more
    return found


def uses_gh(run):
    run = code(run)
    return bool(GH.search(run)) or any(name in run for name in scripts_using_gh())


@pytest.mark.parametrize(
    ("run", "expected"),
    [
        ("gh release create v1", True),
        ('url="$(gh api user)"', True),
        ("echo `gh api user`", True),
        ("true && gh api user", True),
        ("/usr/bin/gh api user", True),
        ("if ! gh api user; then exit 1; fi", True),
        ("gh \\\n  api user", True),
        ("python scripts/release_gate.py", True),
        ("bash scripts/verify-release.sh v1", True),
        ("bash scripts/test-verify-release.sh", True),
        ("# gh api user", False),
        ("bash scripts/install-gh.sh", False),
        ("bash scripts/push-image.sh built", False),
        ("docker run ghcr.io/o/r", False),
        ("echo sigh now", False),
    ],
)
def test_gh_detection(run, expected):
    assert uses_gh(run) == expected


def test_every_job_that_uses_gh_installs_the_pinned_version_first():
    found = set()
    for path in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
        for name, job in load(path)["jobs"].items():
            runs = [s.get("run", "") for s in job.get("steps", [])]
            first = next((i for i, r in enumerate(runs) if uses_gh(r)), None)
            if first is not None:
                found.add((path.name, name))
                assert "bash scripts/install-gh.sh" in runs[:first], (path.name, name)
    assert found == {
        ("ci.yml", "test"),
        ("ci.yml", "quickstart"),
        ("release.yml", "gate"),
        ("release.yml", "release"),
    }


def install_gh(tmp_path, platform):
    """以假的 curl 與 sudo 執行 install-gh.sh，下載到的內容是錯的。回傳 (結果, 被呼叫過的指令)。"""
    log = tmp_path / "calls.log"
    log.write_text("")
    system, machine = platform.split()
    fake(tmp_path, "uname", f"if [[ $1 = -s ]]; then echo {system}; else echo {machine}; fi")
    fake(tmp_path, "sudo", f"echo sudo >> '{log}'")
    fake(tmp_path, "sha256sum", 'exec shasum -a 256 "$@"')  # macOS 沒有 sha256sum
    env = fake(
        tmp_path,
        "curl",
        f'echo curl >> \'{log}\'\nwhile [[ "$1" != --output ]]; do shift; done; echo tampered > "$2"',
    )
    command = ["/bin/bash", str(SCRIPTS / "install-gh.sh")]
    result = subprocess.run(command, env=env, capture_output=True, text=True, timeout=60)
    return result, log.read_text().split()


def test_gh_with_the_wrong_checksum_is_never_installed(tmp_path):
    result, calls = install_gh(tmp_path, "Linux x86_64")
    assert result.returncode != 0
    assert "FAILED" in result.stdout
    assert calls == ["curl"]


@pytest.mark.parametrize("platform", ["Linux aarch64", "Darwin arm64", "Darwin x86_64"])
def test_gh_install_stops_on_other_platforms_before_downloading(tmp_path, platform):
    result, calls = install_gh(tmp_path, platform)
    assert (result.returncode, calls) == (1, [])
    assert platform in result.stderr


def test_required_image_check_fails_when_a_build_fails():
    """被略過的 job 在 GitHub 算通過，所以彙總 job 必須一律執行並逐一斷言。"""
    job = load(ROOT / ".github" / "workflows" / "ci.yml")["jobs"]["image"]
    assert job["if"] == "always()"
    assert job["needs"] == ["images", "demo-image"]
    [step] = job["steps"]
    for results, code in (
        (("success", "success"), 0),
        (("failure", "success"), 1),
        (("success", "skipped"), 1),
    ):
        env = {**os.environ, **dict(zip(("IMAGES", "DEMO_IMAGE"), results, strict=True))}
        assert subprocess.run(["/bin/bash", "-e", "-c", step["run"]], env=env).returncode == code


# --- 映像內的 Python 版本 ---


def fake(tmp_path, name, body):
    path = tmp_path / "bin" / name
    path.parent.mkdir(exist_ok=True)
    path.write_text(f"#!/usr/bin/env bash\n{body}\n", encoding="utf-8")
    path.chmod(0o755)
    return {**os.environ, "PATH": f"{path.parent}:{os.environ['PATH']}"}


@pytest.mark.parametrize(("actual", "code"), [("3.15", 0), ("3.16", 1), ("3.1", 1), ("", 1)])
def test_image_python_must_be_the_expected_minor_version(actual, code, tmp_path):
    env = fake(tmp_path, "docker", f"echo '{actual}'")
    command = ["/bin/bash", str(SCRIPTS / "check-image-python.sh"), "image"]
    assert subprocess.run(command, env=env, capture_output=True).returncode == code


def test_image_python_version_is_tested_and_documented():
    expected = re.search(r"^EXPECTED=(.+)$", (SCRIPTS / "check-image-python.sh").read_text("utf-8"), re.M)[1]
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text("utf-8")
    assert f"/{expected}/bin/pytest" in ci
    assert f"python.image -->{expected}<!--" in (ROOT / "README.md").read_text("utf-8")


def test_both_images_share_the_same_base():
    def bases(path):
        return re.findall(r"^FROM (\S+)", (ROOT / path).read_text("utf-8"), re.M)

    main, demo = bases("Dockerfile"), bases("examples/vulnerable-rag/Dockerfile")
    assert demo == [main[-1]]
    assert all(re.search(r"@sha256:[0-9a-f]{64}$", base) for base in main)


# --- 驗證腳本 ---

NAMES = ("rag_inject_scan-0.3.0rc1-py3-none-any.whl", "rag_inject_scan-0.3.0rc1.tar.gz")


@pytest.fixture
def release(tmp_path):
    """內容是假的，但檔名與雜湊關係和真的 release 相同。"""
    folder = tmp_path / "release"
    folder.mkdir()
    digests = []
    for arch in ("amd64", "arm64"):
        path = folder / f"image-linux-{arch}.json"
        path.write_text(arch)
        digests.append({"digest": "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()})
    (folder / "image-index.json").write_text(json.dumps({"manifests": digests}))
    for name in (*NAMES, *(f"{n}.spdx.json" for n in (*NAMES, "image-linux-amd64", "image-linux-arm64"))):
        (folder / name).write_text(name)
    seal(folder)
    return folder


def seal(folder):
    sums = folder / "SHA256SUMS"
    sums.unlink(missing_ok=True)
    sums.write_text(
        "".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in sorted(folder.iterdir()))
    )


@pytest.fixture
def verify(tmp_path):
    """執行 verify-release.sh，回傳 (結果, 每次呼叫 gh 的引數)。fail：引數含這段文字時，假 gh 回報失敗。"""

    def run(*args, fail="(none)"):
        log = tmp_path / "gh.log"
        log.write_text("")
        env = fake(
            tmp_path,
            "gh",
            f"printf '%s\\n' \"$*\" >> '{log}'\n"
            f"if [[ \"$*\" == *'{fail}'* ]]; then echo denied >&2; exit 1; fi",
        )
        command = ["/bin/bash", str(SCRIPTS / "verify-release.sh"), *map(str, args)]
        result = subprocess.run(command, env=env, capture_output=True, text=True, timeout=60)
        return result, log.read_text().splitlines()

    return run


@pytest.fixture
def trusted_root(tmp_path):
    path = tmp_path / "trusted_root.jsonl"
    path.write_text("{}")
    return path


def assert_signer_is_pinned(call):
    assert call.startswith("attestation verify ")
    assert "--repo yongxinc/rag-inject-scan " in call
    assert f"--cert-identity {IDENTITY} " in call
    assert "--source-ref refs/tags/v0.3.0-rc.1 " in call
    assert "--deny-self-hosted-runners " in call


def test_verify_pins_the_signer_for_every_artifact(verify, release):
    result, calls = verify("v0.3.0-rc.1", "--dir", release)
    assert result.returncode == 0, result.stdout + result.stderr
    # 10 個檔案的來源證明、4 份 SBOM 證明、GHCR 上的映像
    assert len(calls) == 15
    for call in calls:
        assert_signer_is_pinned(call)
    for name in (p.name for p in release.iterdir()):
        assert any(f"/{name} " in c and "slsa.dev/provenance/v1" in c for c in calls), name
    sboms = [c for c in calls if "--predicate-type https://spdx.dev/Document/v2.3" in c]
    assert len(sboms) == 4
    index = hashlib.sha256((release / "image-index.json").read_bytes()).hexdigest()
    assert f"ghcr.io/yongxinc/rag-inject-scan@sha256:{index}" in result.stdout


def test_offline_uses_only_the_given_trusted_root(verify, release, trusted_root):
    result, calls = verify("v0.3.0-rc.1", "--offline", "--dir", release, "--trusted-root", trusted_root)
    assert result.returncode == 0, result.stdout + result.stderr
    assert len(calls) == 14
    for call in calls:
        assert_signer_is_pinned(call)
        assert f"--custom-trusted-root {trusted_root.resolve()} " in call
        assert "oci://" not in call
    assert "撤銷" in result.stdout


@pytest.mark.parametrize("fail", [NAMES[0], NAMES[1], "image-index.json", "spdx.dev", "oci://"])
def test_any_failed_attestation_fails_the_run(verify, release, fail):
    result, calls = verify("v0.3.0-rc.1", "--dir", release, fail=fail)
    assert result.returncode == 1
    assert len(calls) == 15  # 失敗後仍逐項檢查完
    assert "失敗  " in result.stdout
    assert "denied" in result.stdout
    assert "全部通過" not in result.stdout


def test_changed_and_missing_files_fail(verify, release):
    (release / NAMES[0]).write_text("changed")
    assert verify("v0.3.0-rc.1", "--dir", release)[0].returncode == 1
    (release / NAMES[0]).unlink()
    assert verify("v0.3.0-rc.1", "--dir", release)[0].returncode == 1


def test_index_must_contain_both_platform_images(verify, release):
    (release / "image-linux-arm64.json").write_text("another image")
    seal(release)
    result, _ = verify("v0.3.0-rc.1", "--dir", release)
    assert result.returncode == 1
    assert "失敗  映像 index 包含 linux/arm64" in result.stdout
    assert "通過  映像 index 包含 linux/amd64" in result.stdout


def test_stable_tag_maps_to_stable_file_names(verify, release):
    result, _ = verify("v0.3.0", "--dir", release)
    assert "rag_inject_scan-0.3.0-py3-none-any.whl" in result.stdout


def test_bad_usage_never_calls_gh(verify, release, trusted_root):
    inside = release / "trusted_root.jsonl"
    inside.write_text("{}")
    for args in (
        (),
        ("main",),
        ("v0.3.0-gatetest.1", "--dir", release),
        ("v0.3.0", "--dir"),
        ("v0.3.0", "--repo", "someone/else"),
        ("v0.3.0", "--offline", "--dir", release),
        ("v0.3.0", "--offline", "--trusted-root", trusted_root),
        ("v0.3.0", "--dir", release, "--trusted-root", trusted_root),
        ("v0.3.0", "--offline", "--dir", release, "--trusted-root", release / "missing"),
        # trusted root 不可來自 release
        ("v0.3.0", "--offline", "--dir", release, "--trusted-root", inside),
    ):
        result, calls = verify(*args)
        assert (result.returncode, calls) == (2, []), args


def test_trusted_root_cannot_reach_the_release_through_a_link(verify, release, trusted_root, tmp_path):
    inside = release / "root.jsonl"
    inside.write_text("{}")
    to_inside = tmp_path / "to-inside.jsonl"
    to_inside.symlink_to(inside)
    from_inside = release / "from-inside.jsonl"
    from_inside.symlink_to(trusted_root)
    folder = tmp_path / "folder"
    folder.symlink_to(release)
    for directory, root in (
        (release, to_inside),
        (release, from_inside),
        (release, folder / "root.jsonl"),
        (folder, inside),
    ):
        result, calls = verify("v0.3.0", "--offline", "--dir", directory, "--trusted-root", root)
        assert (result.returncode, calls) == (2, []), root
        assert "trusted root 不可放在 release 資料夾裡" in result.stderr


def test_trusted_root_may_be_a_link_to_a_file_outside_the_release(verify, release, trusted_root, tmp_path):
    link = tmp_path / "link.jsonl"
    link.symlink_to(trusted_root)
    result, calls = verify("v0.3.0-rc.1", "--offline", "--dir", release, "--trusted-root", link)
    assert result.returncode == 0, result.stdout + result.stderr
    assert all(f"--custom-trusted-root {trusted_root.resolve()} " in c for c in calls)


@pytest.mark.parametrize(
    ("tag", "valid"),
    [
        ("v0.3.0", True),
        ("v0.3.0-rc.1", True),
        ("v10.20.30-rc.40", True),
        ("v00.3.0", False),
        ("v0.03.0", False),
        ("v0.3.00", False),
        ("v0.3.0-rc.0", False),
        ("v0.3.0-rc.01", False),
        ("v0.3.0rc1", False),
        ("v0.3", False),
        ("v0.3.0-gatetest.1", False),
        ("0.3.0", False),
        ("v0.3.0 ", False),
        ("v0.3.\u0661", False),
    ],
)
def test_gate_and_verify_accept_the_same_tags(verify, release, tag, valid):
    assert bool(gate.TAG.fullmatch(tag)) == valid
    result, calls = verify(tag, "--dir", release)
    assert (result.returncode != 2) == valid
    assert bool(calls) == valid


def test_release_notes_list_every_file_and_image_digest(release):
    env = {
        **os.environ,
        "GITHUB_REF_NAME": "v0.3.0-rc.1",
        "GITHUB_REPOSITORY": "o/r",
        "IMAGE": "ghcr.io/o/r",
    }
    command = ["/bin/bash", str(SCRIPTS / "release-notes.sh"), str(release)]
    notes = subprocess.run(command, env=env, capture_output=True, text=True, check=True).stdout
    for path in release.iterdir():
        assert f"| `{path.name}` | `{hashlib.sha256(path.read_bytes()).hexdigest()}` |" in notes
    index = hashlib.sha256((release / "image-index.json").read_bytes()).hexdigest()
    assert f"ghcr.io/o/r@sha256:{index}" in notes


def test_build_covers_both_architectures_natively():
    build = yaml.safe_load((ROOT / ".github" / "workflows" / "build-image.yml").read_text("utf-8"))["jobs"][
        "build"
    ]
    runners = {m["arch"]: m["runner"] for m in build["strategy"]["matrix"]["include"]}
    assert runners == {"amd64": "ubuntu-24.04", "arm64": "ubuntu-24.04-arm"}
    scripts = "".join(s.get("run", "") for s in build["steps"])
    for needed in (
        "--version",
        "pack validate",
        "check-image-python.sh",
        "--severity HIGH,CRITICAL --exit-code 1",
    ):
        assert needed in scripts
