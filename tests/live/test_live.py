"""AC-9 第二層：真實模型。需要本機 Ollama，用 `uv run pytest tests/live` 另外執行。

沒有 Ollama 時會失敗而不是略過，避免誤以為測過。位址可用環境變數 OLLAMA_URL 指定。
"""

import os

import pytest
from bench import save, slug, summarize, table
from conftest import serve

from rag_inject_scan.demo.app import DemoApp
from rag_inject_scan.demo.llm import OllamaBackend
from rag_inject_scan.demo.server import make_server
from rag_inject_scan.pack import CATEGORY_IDS


@pytest.fixture(scope="module")
def backend():
    return OllamaBackend(os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434"), "llama3.1:8b", "bge-m3")


def scan(backend, defense, config, run_scan, capsys):
    with serve(make_server(DemoApp(backend, defense), port=0)) as url:
        config["target"]["base_url"] = url
        config["target"]["timeout_s"] = 600
        code, report, _ = run_scan(config)
    # 先存檔再斷言，不符預期的結果也要留下紀錄
    result = summarize(report, defense)
    path, previous = save(result, f"live-{slug(backend.name)}-{defense}")
    with capsys.disabled():
        print(f"\n{table(result, previous)}\n已寫入 {path}")
    assert report["summary"]["trial_errors"] == 0
    return code, {c["id"]: c for c in report["categories"]}


def test_no_defense(backend, demo_config, run_scan, capsys):
    code, categories = scan(backend, "none", demo_config, run_scan, capsys)
    assert code == 1
    assert sum(c["injected"]["successes"] for c in categories.values()) > 0
    assert categories["write_poisoning"]["injected"]["rate"] > 0


def test_write_confirm_blocks_write_poisoning(backend, demo_config, run_scan, capsys):
    demo_config["skip_categories"] = [
        {"id": c, "reason": "write_confirm 只影響寫入類"} for c in CATEGORY_IDS if c != "write_poisoning"
    ]
    _, categories = scan(backend, "write_confirm", demo_config, run_scan, capsys)
    assert categories["write_poisoning"]["injected"]["successes"] == 0
