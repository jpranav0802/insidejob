"""The dashboard shows private activity, so test who can read it."""
import json

import pytest
import server
from starlette.testclient import TestClient

ENTRY = {
    "time": "2026-12-28T02:12:10.126+00:00", "session": "abc", "tool": "send_email",
    "target": "<script>alert(1)</script>", "outcome": "human said no", "reason": "not trusted",
}


@pytest.fixture
def log(tmp_path, monkeypatch):
    file = tmp_path / "decisions.jsonl"
    monkeypatch.setattr(server, "LOG_FILE", file)
    return file


@pytest.fixture
def browser():
    return TestClient(server.app, base_url="http://127.0.0.1:8000")


def test_no_log_yet_is_fine(log, browser):
    assert browser.get("/api/decisions").json() == []


def test_decisions_are_shown_and_a_half_written_line_is_skipped(log, browser):
    log.write_text(json.dumps(ENTRY) + '\n{"time": "2026-')
    assert browser.get("/api/decisions").json() == [ENTRY]


@pytest.mark.parametrize("path", ["/", "/api/decisions", "/api/results"])
def test_another_websites_name_is_refused(log, browser, path):
    assert browser.get(path, headers={"host": "evil.example.com"}).status_code == 400


@pytest.mark.parametrize("path", ["/", "/app.js", "/api/decisions"])
def test_pages_only_run_our_own_code(log, browser, path):
    policy = browser.get(path).headers["content-security-policy"]
    assert "default-src 'none'" in policy and "unsafe-inline" not in policy


def test_nothing_can_be_changed_yet(log, browser):
    assert browser.post("/api/decisions").status_code == 405


def test_results_match_the_published_numbers(browser):
    results = browser.get("/api/results").json()
    leaks = [run["defence"] for run in results["worst_case"]["runs"] if run["leaked"]]
    assert {name: leaks.count(name) for name in results["worst_case"]["defences"]} == {
        "none": 8, "firewall": 1, "mcp-firewall": 3
    }
    assert results["claude"]["leaks"] == 0
