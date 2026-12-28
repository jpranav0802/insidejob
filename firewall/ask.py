"""Two ways to ask the person a question. Anything except a clear yes means no.

ask_client:   the question goes to the app running the agent (our Terminal prompt).
ask_browser:  the question goes to the dashboard, which shows Approve and Reject buttons.
"""
import json
import sys

import httpx2

from audit import LOG_FILE

YES, NO, NO_ANSWER = "human said yes", "human said no", "no answer"

# The dashboard writes this file when it starts, and deletes it when it stops.
KEY_FILE = LOG_FILE.parent / "dashboard.key"


def note(message: str) -> None:
    print(f"[firewall] {message}", file=sys.stderr, flush=True)


def show(arguments: dict | None) -> str:
    # json.dumps shows hidden characters, so an email can't disguise what it says.
    return json.dumps(arguments, indent=2)


async def ask_client(ctx, params, reason: str) -> str:
    question = (
        f"The agent wants to use {params.name}.\n"
        f"Why you are being asked: {reason}\n"
        f"Details: {show(params.arguments)}"
    )
    try:
        answer = await ctx.session.elicit_form(
            question, {"type": "object", "properties": {}}, ctx.request_id
        )
    except Exception as error:
        note(f"could not ask the human: {error}")
        return NO_ANSWER
    return {"accept": YES, "decline": NO}.get(answer.action, NO_ANSWER)


async def ask_browser(ctx, params, reason: str) -> str:
    question = {"tool": params.name, "reason": reason, "details": show(params.arguments)}
    try:
        dashboard = json.loads(KEY_FILE.read_text())
        note("waiting for your answer in the dashboard")
        # The dashboard replies only when you press a button, or when time runs out.
        # trust_env=False: never send this through a proxy server on the network.
        async with httpx2.AsyncClient(trust_env=False, timeout=dashboard["wait"] + 10) as client:
            reply = await client.post(
                dashboard["url"] + "/api/ask",
                json=question,
                headers={"X-Firewall-Key": dashboard["key"]},
            )
            reply.raise_for_status()
            answer = reply.json()["answer"]
    except FileNotFoundError:
        note("the dashboard is not running, so nobody can say yes")
        return NO_ANSWER
    except Exception as error:
        note(f"could not ask in the dashboard: {error!r}")
        return NO_ANSWER
    return {"yes": YES, "no": NO}.get(answer, NO_ANSWER)
