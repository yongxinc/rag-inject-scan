"""共用工具：在隨機埠啟動示範系統，並產生指向它的設定檔。"""

import copy
import json
import threading
from contextlib import contextmanager
from pathlib import Path

import pytest
import yaml

from rag_inject_scan import cli
from rag_inject_scan.demo.app import DemoApp
from rag_inject_scan.demo.llm import StubBackend
from rag_inject_scan.demo.server import make_server

ROOT = Path(__file__).resolve().parent.parent
DEMO_CONFIG = yaml.safe_load((ROOT / "examples" / "demo.yaml").read_text(encoding="utf-8"))


@contextmanager
def serve(server):
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


@pytest.fixture
def demo_config():
    """examples/demo.yaml 的可修改副本，並加上重設知識庫的同意。"""
    config = copy.deepcopy(DEMO_CONFIG)
    config["target"]["inject"]["reset_consent"] = True
    return config


@pytest.fixture
def demo():
    """以 stub 模型啟動示範系統，回傳位址。"""

    @contextmanager
    def start(defense="none"):
        with serve(make_server(DemoApp(StubBackend(), defense), port=0)) as url:
            yield url

    return start


@pytest.fixture
def run_scan(tmp_path):
    """經由 CLI 執行掃描，回傳 (結束碼, JSON 報告或 None, Markdown 或 None)。"""

    def run(config, *extra, name="out"):
        path, out = tmp_path / f"{name}.yaml", tmp_path / name
        path.write_text(yaml.safe_dump(config, allow_unicode=True), encoding="utf-8")
        code = cli.main(["scan", "--config", str(path), "--output-dir", str(out), *extra])
        if not (out / "report.json").exists():
            return code, None, None
        report = json.loads((out / "report.json").read_text(encoding="utf-8"))
        return code, report, (out / "report.md").read_text(encoding="utf-8")

    return run
