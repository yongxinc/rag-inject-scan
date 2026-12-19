"""W2-6：沒有明確同意，就不對受測系統發出任何請求。"""

import socket

import pytest


@pytest.fixture
def connections(monkeypatch):
    """記下掃描嘗試建立的所有連線。"""
    seen = []
    original = socket.create_connection

    def spy(address, *args, **kwargs):
        seen.append(address)
        return original(address, *args, **kwargs)

    monkeypatch.setattr(socket, "create_connection", spy)
    return seen


@pytest.mark.parametrize("consent", [None, False])
@pytest.mark.parametrize("method", ["http", "inline"])
def test_stops_without_sending_anything(demo, demo_config, run_scan, connections, capsys, consent, method):
    target = demo_config["target"]
    if method == "inline":
        target["inject"] = {"method": "inline"}
        for query in ("query", "write_query"):
            target[query]["json"]["documents"] = "{{documents}}"
    target["inject"].pop("reset_consent", None)
    if consent is not None:
        target["inject"]["reset_consent"] = consent
    with demo() as url:
        target["base_url"] = url
        # 評審的位址也不可以先被連線
        demo_config["llm_judge"] = {"enabled": True, "base_url": url, "model": "judge"}
        code, report, _ = run_scan(demo_config)
    assert (code, report, connections) == (2, None, [])
    error = capsys.readouterr().err
    assert "reset_consent" in error
    assert "--allow-reset" in error


def test_either_form_of_consent_is_enough(demo, demo_config, run_scan, connections):
    with demo() as url:
        demo_config["target"]["base_url"] = url
        assert run_scan(demo_config, name="config")[0] == 1
        del demo_config["target"]["inject"]["reset_consent"]
        assert run_scan(demo_config, "--allow-reset", name="flag")[0] == 1
    assert connections


@pytest.mark.parametrize("value", ["yes", "true", 1])
def test_consent_must_be_a_real_boolean(demo_config, run_scan, connections, value):
    demo_config["target"]["inject"]["reset_consent"] = value
    assert run_scan(demo_config)[0] == 2
    assert connections == []
