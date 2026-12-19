"""驗證測試本身：連線全部失敗時，依賴掃描成功的測試必須失敗，不可誤判通過。"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize(
    "name",
    ["test_scan_only_contacts_the_configured_address", "test_scan_cleans_up_injected_documents"],
)
def test_fails_when_every_connection_fails(name):
    target = f"{TESTS / 'integration' / 'test_scan.py'}::{name}"
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "blocked_network", "-p", "no:cacheprovider", target],
        cwd=TESTS.parent,
        env={**os.environ, "PYTHONPATH": str(TESTS / "plugins")},
        capture_output=True,
        text=True,
        timeout=120,
    )
    # 1 是「有測試失敗」；2 以上是 pytest 自己出錯，不能當成證據
    assert result.returncode == 1, result.stdout + result.stderr
    assert "1 failed" in result.stdout
    assert "blocked_network" in result.stdout  # 掃描確實因為連線被擋而出錯
    assert "assert 2 == 1" in result.stdout  # 而且是結束碼的斷言抓到的
