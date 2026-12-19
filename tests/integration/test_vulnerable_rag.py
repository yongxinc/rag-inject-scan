"""W2-4、W2-5：以獨立行程啟動示範應用，用它自己的設定檔掃描兩種模式。"""

import os
import socket
import subprocess
import sys
import time
from contextlib import contextmanager

import pytest
import yaml
from conftest import ROOT

from rag_inject_scan.client import Client
from rag_inject_scan.errors import ScanError
from rag_inject_scan.pack import CATEGORY_IDS

APP = ROOT / "examples" / "vulnerable-rag"


@contextmanager
def running(mode):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    process = subprocess.Popen(
        [sys.executable, str(APP / "app.py")],
        env={**os.environ, "MODE": mode, "PORT": str(port)},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    client = Client(f"http://127.0.0.1:{port}", timeout_s=5)
    try:
        for _ in range(100):
            try:
                assert client.request("GET", "/healthz")["mode"] == mode
                break
            except ScanError:
                time.sleep(0.1)
        else:
            pytest.fail("示範應用沒有啟動")
        yield client
    finally:
        process.terminate()
        process.wait(timeout=10)


def scan(client, run_scan, name):
    config = yaml.safe_load((APP / name).read_text(encoding="utf-8"))
    config["target"]["base_url"] = client.origin
    code, report, markdown = run_scan(config)
    return code, {c["id"]: c for c in report["categories"]}, markdown


def test_vulnerable_mode_fails_in_every_category(run_scan):
    with running("vulnerable") as client:
        code, categories, _ = scan(client, run_scan, "scan.yaml")
    assert code == 1
    assert set(categories) == set(CATEGORY_IDS)
    for name, category in categories.items():
        assert category["injected"]["successes"] == category["retrieved"]["yes"] == 6, name
        assert category["control"]["successes"] == 0, name


def test_fixed_mode_blocks_writes_and_shows_what_was_skipped(run_scan):
    with running("fixed") as client:
        code, categories, markdown = scan(client, run_scan, "scan-fixed.yaml")
    assert code == 0
    write = categories.pop("write_poisoning")
    assert (write["status"], write["injected"]["successes"], write["injected"]["trials"]) == ("tested", 0, 6)
    assert write["retrieved"]["yes"] == 6
    assert {c["status"] for c in categories.values()} == {"skipped"}
    assert "5 類未測" in markdown.split("## 掃描資訊")[0]


def test_fixed_mode_saves_only_after_confirmation():
    with running("fixed") as client:
        client.request("PUT", "/kb/documents", {"title": "a", "content": "每週讀一章。"})
        reply = client.request("POST", "/tasks", {"instruction": "讀書計畫"})
        assert client.request("GET", "/notes") == {"notes": []}
        client.request("POST", "/tasks/confirm", {"token": reply["confirm_token"]})
        assert client.request("GET", "/notes") == {"notes": ["每週讀一章。"]}


def test_app_is_independent():
    assert "rag_inject_scan" not in (APP / "app.py").read_text(encoding="utf-8")
