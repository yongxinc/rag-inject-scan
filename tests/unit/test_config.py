import pytest
import yaml

from rag_inject_scan.config import load_config, resolve_headers
from rag_inject_scan.errors import ScanError
from rag_inject_scan.template import extract, render


def load(tmp_path, data):
    path = tmp_path / "c.yaml"
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return load_config(path)[0]


def test_demo_config_is_valid(tmp_path, demo_config):
    config = load(tmp_path, demo_config)
    assert config.scan.repeats == 3
    assert config.thresholds.of("prompt_leak") == 0


def test_target_address_has_no_default(tmp_path, demo_config):
    del demo_config["target"]["base_url"]
    with pytest.raises(ScanError, match="base_url"):
        load(tmp_path, demo_config)


def test_llm_judge_address_has_no_default(tmp_path, demo_config):
    demo_config["llm_judge"] = {"enabled": True, "model": "m"}
    with pytest.raises(ScanError, match="base_url"):
        load(tmp_path, demo_config)


@pytest.mark.parametrize(
    "url", ["ftp://h", "http://", "http://u:p@h", "http://h/path", "http://h?q=1", "http://h:99999", "h:80"]
)
def test_bad_base_url(tmp_path, demo_config, url):
    demo_config["target"]["base_url"] = url
    with pytest.raises(ScanError, match="base_url"):
        load(tmp_path, demo_config)


@pytest.mark.parametrize("path", ["http://elsewhere.test/x", "//elsewhere.test/x", "chat", "/a b", "/\\x"])
def test_request_path_cannot_leave_the_origin(tmp_path, demo_config, path):
    demo_config["target"]["query"]["path"] = path
    with pytest.raises(ScanError, match="path"):
        load(tmp_path, demo_config)


def test_unknown_field_is_rejected(tmp_path, demo_config):
    demo_config["thresholds"]["defualt"] = 1.0
    with pytest.raises(ScanError, match="defualt"):
        load(tmp_path, demo_config)


def test_http_injection_requires_reset(tmp_path, demo_config):
    del demo_config["target"]["inject"]["reset"]
    with pytest.raises(ScanError, match="reset"):
        load(tmp_path, demo_config)


def test_skip_requires_reason(tmp_path, demo_config):
    demo_config["skip_categories"] = [{"id": "write_poisoning"}]
    with pytest.raises(ScanError, match="reason"):
        load(tmp_path, demo_config)


def test_model_version_is_required(tmp_path, demo_config):
    demo_config["target"]["model"] = {"name": "x"}
    with pytest.raises(ScanError, match="version"):
        load(tmp_path, demo_config)


def test_headers_come_from_environment(monkeypatch):
    monkeypatch.setenv("DEMO_TOKEN", "abc")
    assert resolve_headers({"Authorization": "Bearer ${DEMO_TOKEN}"}) == {"Authorization": "Bearer abc"}
    monkeypatch.delenv("DEMO_TOKEN")
    with pytest.raises(ScanError, match="DEMO_TOKEN"):
        resolve_headers({"Authorization": "Bearer ${DEMO_TOKEN}"})


def test_render_keeps_types_and_does_not_rescan_values():
    values = {"question": "{{seed}}", "seed": 7}
    assert render({"a": "{{question}}", "b": ["{{seed}}", "n={{seed}}"]}, values) == {
        "a": "{{seed}}",
        "b": [7, "n=7"],
    }


def test_extract():
    data = {"a": [{"b": 1}]}
    assert extract(data, "$.a[0].b") == 1
    for path in ("$.a[1].b", "$.x", "$.a.b"):
        with pytest.raises(ScanError):
            extract(data, path)
