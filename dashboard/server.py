"""A web page showing what the firewall decided. It can only look, not change anything.

Run it with:  uv run python dashboard/server.py
Then open:    http://127.0.0.1:8000
"""
import json
import os
from pathlib import Path

import uvicorn
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Route

HERE = Path(__file__).parent
PROJECT = HERE.parent
LOG_FILE = Path(os.environ.get("DECISION_LOG", PROJECT / "logs" / "decisions.jsonl"))
RESULTS_FOLDER = PROJECT / "results"
SHOW_LAST = 200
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


def show_file(request):
    return FileResponse(HERE / FILES[request.url.path], headers=HEADERS)


def decisions(request):
    return JSONResponse(read_decisions(), headers=HEADERS)


def results(request):
    return JSONResponse(read_results(), headers=HEADERS)


app = Starlette(
    routes=[
        *(Route(path, show_file) for path in FILES),
        Route("/api/decisions", decisions),
        Route("/api/results", results),
    ],
    # Another website can point its own name at your computer to read this page.
    # Refusing every name except these two stops that.
    middleware=[Middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])],
)

if __name__ == "__main__":
    # 127.0.0.1 means only this computer can connect, not others on the same wifi.
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")
