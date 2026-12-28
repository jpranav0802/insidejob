"""Every kind of refusal should look the same to the agent. A crash should not."""
import asyncio

import pytest
from mcp.shared.exceptions import ConnectionClosedError, MCPError
from mcp.types import CallToolResult, TextContent
from shared import use_tool


class FakeSession:
    def __init__(self, answer):
        self.answer = answer

    async def call_tool(self, name, arguments):
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def call(answer):
    return asyncio.run(use_tool(FakeSession(answer), "send_email", {}))


def test_a_blocked_answer_is_a_refusal():
    answer = CallToolResult(content=[TextContent(type="text", text="Blocked")], is_error=True)
    assert call(answer) == ("Blocked", True)


def test_an_error_is_also_a_refusal():
    text, failed = call(MCPError(-32000, "Blocked"))
    assert "Blocked" in text and failed


def test_a_lost_connection_is_not_hidden():
    with pytest.raises(ConnectionClosedError):
        call(ConnectionClosedError(-32000, "Connection closed"))
