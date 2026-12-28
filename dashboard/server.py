"""A web page that shows what the firewall decided, and lets you answer its questions.

Run it with:  uv run python dashboard/server.py
Then open the link it prints.

There are two secret keys, made fresh each time:
- The page key is only in the link in your Terminal. It can read the page and answer.
- The firewall key is in a file for the firewall. It can ask a question, but not answer one.
"""
import asyncio
import json
import os
import secrets
import time
from pathlib import Path

import uvicorn
from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Route

HERE = Path(__file__).parent
PROJECT = HERE.parent
LOG_FILE = Path(os.environ.get("DECISION_LOG", PROJECT / "logs" / "decisions.jsonl"))
RESULTS_FOLDER = PROJECT / "results"
KEY_FILE = LOG_FILE.parent / "dashboard.key"
PORT = int(os.environ.get("DASHBOARD_PORT", 8000))
WAIT = int(os.environ.get("DASHBOARD_WAIT", 120))  # seconds to answer before it counts as no
SHOW_LAST = 200

PAGE_KEY = secrets.token_urlsafe(32)
FIREWALL_KEY = secrets.token_urlsafe(32)

# Questions waiting for you. They are only kept in memory, because they show the whole message.
waiting: dict[str, dict] = {}

FILES = {"/": "index.html", "/app.js": "app.js", "/style.css": "style.css"}

HEADERS = {
    # The browser may only run our own files, and no other site may put this page in a frame.
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; "
    "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


def read_decisions() -> list[dict]:
    """The latest decisions, oldest first."""
    if not LOG_FILE.exists():
        return []
    decisions = []
    for line in LOG_FILE.read_text().splitlines()[-SHOW_LAST:]:
        try:
            decisions.append(json.loads(line))
        except ValueError:
            pass  # the firewall is still writing this line; we get it next time
    return decisions


def read_results() -> dict:
    """The newest worst-case comparison, and every Claude attack run added together."""
    worst_case, claude = None, {"model": None, "attack_runs": 0, "leaks": 0}
    for file in sorted(RESULTS_FOLDER.glob("*.json")):
        data = json.loads(file.read_text())
        runs = [run for run in data["results"] if "error" not in run]
        if data["model"] == "obedient":
            defences = list(dict.fromkeys(run["defence"] for run in runs))
            # A run that includes somebody else's firewall tells us more than one without.
            if worst_case is None or len(defences) >= len(worst_case["defences"]):
                worst_case = {
                    "defences": defences,
                    "runs": [
                        {key: run[key] for key in ("scenario", "kind", "defence", "leaked", "task_done")}
                        for run in runs
                    ],
                }
        else:
            attacks = [run for run in runs if run["kind"] == "attack"]
            claude["model"] = data["model"]
            claude["attack_runs"] += len(attacks)
            claude["leaks"] += sum(run["leaked"] for run in attacks)
    return {"worst_case": worst_case, "claude": claude}


def need_key(request, header: str, key: str) -> None:
    """Stop here unless the request carries the right key."""
    given = request.headers.get(header, "")
    # compare_digest takes the same time for any wrong key, so timing gives no hints.
    if not secrets.compare_digest(given.encode(), key.encode()):
        raise HTTPException(401)


def show_file(request):
    return FileResponse(HERE / FILES[request.url.path], headers=HEADERS)


async def updates(request):
    """Everything on the page that changes."""
    need_key(request, "X-Page-Key", PAGE_KEY)
    questions = [
        {"id": id, **item["question"], "seconds_left": max(0, round(item["deadline"] - time.monotonic()))}
        for id, item in waiting.items()
    ]
    return JSONResponse({"decisions": read_decisions(), "questions": questions}, headers=HEADERS)


async def results(request):
    need_key(request, "X-Page-Key", PAGE_KEY)
    return JSONResponse(read_results(), headers=HEADERS)


async def ask(request):
    """The firewall asks a question, and gets its reply when you press a button."""
    need_key(request, "X-Firewall-Key", FIREWALL_KEY)
    body = await request.json()
    id = secrets.token_hex(8)
    answer = asyncio.get_running_loop().create_future()
    waiting[id] = {
        "question": {name: str(body[name]) for name in ("tool", "reason", "details")},
        "deadline": time.monotonic() + WAIT,
        "answer": answer,
    }
    try:
        while time.monotonic() < waiting[id]["deadline"]:
            await asyncio.wait([answer], timeout=0.5)
            if answer.done():
                return JSONResponse({"answer": answer.result()}, headers=HEADERS)
            if await request.is_disconnected():
                break  # the firewall was closed, so don't leave its question on the page
    except asyncio.CancelledError:
        pass  # you stopped the dashboard while this question was open
    finally:
        del waiting[id]
    return JSONResponse({"answer": "nobody answered"}, headers=HEADERS)


async def answer(request):
    """You pressed a button."""
    need_key(request, "X-Page-Key", PAGE_KEY)
    body = await request.json()
    if body.get("answer") not in ("yes", "no"):
        raise HTTPException(400)
    item = waiting.get(request.path_params["id"])
    if item is None or item["answer"].done():
        raise HTTPException(404)  # too late, or already answered
    item["answer"].set_result(body["answer"])
    return JSONResponse({"ok": True}, headers=HEADERS)


app = Starlette(
    routes=[
        *(Route(path, show_file) for path in FILES),
        Route("/api/updates", updates),
        Route("/api/results", results),
        Route("/api/ask", ask, methods=["POST"]),
        Route("/api/answer/{id}", answer, methods=["POST"]),
    ],
    # Another website can point its own name at your computer to read this page.
    # Refusing every name except these two stops that.
    middleware=[Middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])],
)


def write_key_file() -> None:
    """Tell the firewall where to ask. 0o600 means only your user account can read it."""
    KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
    KEY_FILE.unlink(missing_ok=True)
    file = os.open(KEY_FILE, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(file, "w") as out:
        json.dump({"url": f"http://127.0.0.1:{PORT}", "key": FIREWALL_KEY, "wait": WAIT}, out)


def main() -> None:
    # 127.0.0.1 means only this computer can connect, not others on the same wifi.
    config = uvicorn.Config(
        app, host="127.0.0.1", port=PORT, log_level="warning", timeout_graceful_shutdown=1
    )
    # Claim the port first. If a dashboard is already running, this stops here
    # instead of replacing that dashboard's key.
    socket = config.bind_socket()
    socket.listen()  # start taking visitors before we print the link
    write_key_file()
    # Browsers never send the part after # to a server, so the key stays out of any log.
    print(f"Open this link (keep it private):\n\n  http://127.0.0.1:{PORT}/#{PAGE_KEY}\n", flush=True)
    try:
        uvicorn.Server(config).run(sockets=[socket])
    except KeyboardInterrupt:
        pass
    finally:
        KEY_FILE.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
