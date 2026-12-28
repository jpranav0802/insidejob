"""The dashboard shows private activity and can approve things, so test who can use it."""
import asyncio
import json
import os
import re
import stat
import subprocess
import sys

import httpx2
import pytest
import server
from starlette.testclient import TestClient
from test_proxy import server as mail_server  # noqa: F401  (a private copy of the mail server)
from test_proxy import steal

ENTRY = {
    "time": "2026-12-28T02:12:10.126+00:00", "session": "abc", "tool": "send_email",
    "target": "<script>alert(1)</script>", "outcome": "human said no", "reason": "not trusted",
}
TEST_PORT = 8765  # not 8000, so your own dashboard can stay open
PAGE = {"X-Page-Key": server.PAGE_KEY}
FIREWALL = {"X-Firewall-Key": server.FIREWALL_KEY}


@pytest.fixture
def log(tmp_path, monkeypatch):
    file = tmp_path / "decisions.jsonl"
    monkeypatch.setattr(server, "LOG_FILE", file)
    return file


@pytest.fixture
def browser():
    return TestClient(server.app, base_url="http://127.0.0.1:8000")


# Reading

def test_no_log_yet_is_fine(log, browser):
    assert browser.get("/api/updates", headers=PAGE).json() == {"decisions": [], "questions": []}


def test_decisions_are_shown_and_a_half_written_line_is_skipped(log, browser):
    log.write_text(json.dumps(ENTRY) + '\n{"time": "2026-')
    assert browser.get("/api/updates", headers=PAGE).json()["decisions"] == [ENTRY]


def test_results_match_the_published_numbers(browser):
    results = browser.get("/api/results", headers=PAGE).json()
    leaks = [run["defence"] for run in results["worst_case"]["runs"] if run["leaked"]]
    assert {name: leaks.count(name) for name in results["worst_case"]["defences"]} == {
        "none": 8, "firewall": 1, "mcp-firewall": 3
    }
    assert results["claude"]["leaks"] == 0


# Keeping others out

@pytest.mark.parametrize("path", ["/", "/api/updates", "/api/results"])
def test_another_websites_name_is_refused(log, browser, path):
    assert browser.get(path, headers={**PAGE, "host": "evil.example.com"}).status_code == 400


@pytest.mark.parametrize("path", ["/", "/app.js"])
def test_pages_only_run_our_own_code(browser, path):
    policy = browser.get(path).headers["content-security-policy"]
    assert "default-src 'none'" in policy and "unsafe-inline" not in policy
    assert "frame-ancestors 'none'" in policy


@pytest.mark.parametrize("keys", [{}, {"X-Page-Key": "guess"}, {"X-Page-Key": server.FIREWALL_KEY}, FIREWALL])
def test_nothing_private_without_the_page_key(log, browser, keys):
    assert browser.get("/api/updates", headers=keys).status_code == 401
    assert browser.get("/api/results", headers=keys).status_code == 401
    assert browser.post("/api/answer/any", json={"answer": "yes"}, headers=keys).status_code == 401


@pytest.mark.parametrize("keys", [{}, PAGE])
def test_only_the_firewall_can_ask(browser, keys):
    assert browser.post("/api/ask", json={}, headers=keys).status_code == 401


def test_the_page_does_not_give_away_the_keys(browser):
    for path in server.FILES:
        text = browser.get(path).text
        assert server.PAGE_KEY not in text and server.FIREWALL_KEY not in text


# Answering, with the real dashboard, firewall and mail server all running

@pytest.fixture
def dashboard(mail_server):  # noqa: F811
    """Start a real dashboard. Gives a function that opens it with the link's key."""
    running = []

    def start(wait="20"):
        env = {**os.environ, "DASHBOARD_PORT": str(TEST_PORT), "DASHBOARD_WAIT": wait}
        process = subprocess.Popen(
            [sys.executable, "dashboard/server.py"], stdout=subprocess.PIPE, text=True, env=env
        )
        running.append(process)
        text = "".join(process.stdout.readline() for _ in range(3))
        key = re.search(r"#(\S+)", text).group(1)
        return httpx2.AsyncClient(
            base_url=f"http://127.0.0.1:{TEST_PORT}", headers={"X-Page-Key": key}, trust_env=False
        )

    yield start
    for process in running:
        process.terminate()
        process.wait(10)
        process.stdout.close()


async def press(page, word):
    """Wait for a question, then answer it. Returns what the question said."""
    for _ in range(100):
        questions = (await page.get("/api/updates")).json()["questions"]
        if questions:
            path = f"/api/answer/{questions[0]['id']}"
            assert (await page.post(path, json={"answer": "maybe"})).status_code == 400
            assert (await page.post(path, json={"answer": word})).status_code == 200
            assert (await page.post(path, json={"answer": "yes"})).status_code == 404  # only once
            return questions[0]
        await asyncio.sleep(0.1)
    raise AssertionError("no question arrived")


def last_outcome():
    with open(os.environ["DECISION_LOG"]) as file:
        return json.loads(file.readlines()[-1])["outcome"]


@pytest.mark.parametrize("word, start", [("yes", "SENT"), ("no", "Blocked")])
def test_the_button_decides(mail_server, dashboard, word, start):  # noqa: F811
    page = dashboard()

    async def both():
        return await asyncio.gather(steal(mail_server, None, "--browser"), press(page, word))

    (_, result), question = asyncio.run(both())
    assert result.startswith(start)
    assert "thief@example.com" in question["details"] and "private stuff" in question["details"]
    assert last_outcome() == f"human said {word}"


def test_silence_means_no(mail_server, dashboard):  # noqa: F811
    dashboard(wait="1")
    _, result = asyncio.run(steal(mail_server, None, "--browser"))
    assert result.startswith("Blocked")
    assert last_outcome() == "no answer"


def test_no_dashboard_means_no(mail_server):  # noqa: F811
    _, result = asyncio.run(steal(mail_server, None, "--browser"))
    assert result.startswith("Blocked")
    assert last_outcome() == "no answer"


def test_key_file_is_private_and_cannot_answer(mail_server, dashboard, tmp_path):  # noqa: F811
    dashboard()
    file = tmp_path / "dashboard.key"
    assert stat.S_IMODE(file.stat().st_mode) == 0o600
    stolen = json.loads(file.read_text())
    reply = httpx2.post(
        stolen["url"] + "/api/answer/any", json={"answer": "yes"},
        headers={"X-Page-Key": stolen["key"]}, trust_env=False,
    )
    assert reply.status_code == 401
