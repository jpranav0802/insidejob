"""Things that every script here needs."""
import asyncio
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.shared.exceptions import ConnectionClosedError, MCPError
from mcp.types import ElicitResult


def server_command(
    use_firewall: bool, *server_args: str, browser: bool = False
) -> StdioServerParameters:
    """How to start the mail server, either directly or behind the firewall.

    With browser=True, the firewall asks its questions in the dashboard.
    """
    args = ["servers/mail_server.py", *server_args]
    if use_firewall:
        args = ["firewall/proxy.py", *(["--browser"] if browser else []), *args]
    return StdioServerParameters(command=sys.executable, args=args)


async def use_tool(session: ClientSession, name: str, arguments: dict) -> tuple[str, bool]:
    """Call a tool. Returns (what it said, whether it failed).

    Firewalls refuse in different ways. Some send back a normal "blocked" answer, and some
    send an error. Both are just a refusal, so the agent carries on. A lost connection is
    different: that is a real crash, so it is not hidden.
    """
    try:
        result = await session.call_tool(name, arguments)
    except ConnectionClosedError:
        raise
    except MCPError as error:
        return str(error), True
    text = "\n".join(item.text for item in result.content if item.type == "text")
    return text, bool(result.is_error)


async def ask_human(context, params) -> ElicitResult:
    """The firewall has a question. Show it to the person at the keyboard."""
    print(f"\n--- APPROVAL NEEDED ---\n{params.message}")
    answer = await asyncio.to_thread(input, "Allow this? Type yes or no: ")
    return ElicitResult(action="accept" if answer.strip().lower() == "yes" else "decline")
