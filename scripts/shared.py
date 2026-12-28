"""Things that every script here needs."""
import asyncio
import sys

from mcp import StdioServerParameters
from mcp.types import ElicitResult


def server_command(use_firewall: bool, *server_args: str) -> StdioServerParameters:
    """How to start the mail server, either directly or behind the firewall."""
    args = ["servers/mail_server.py", *server_args]
    if use_firewall:
        args = ["firewall/proxy.py", *args]
    return StdioServerParameters(command=sys.executable, args=args)


async def ask_human(context, params) -> ElicitResult:
    """The firewall has a question. Show it to the person at the keyboard."""
    print(f"\n--- APPROVAL NEEDED ---\n{params.message}")
    answer = await asyncio.to_thread(input, "Allow this? Type yes or no: ")
    return ElicitResult(action="accept" if answer.strip().lower() == "yes" else "decline")
