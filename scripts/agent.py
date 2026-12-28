"""A real AI agent. Claude decides which tools to use, and we run them.

Without the firewall:  uv run --env-file .env python scripts/agent.py
With the firewall:     uv run --env-file .env python scripts/agent.py proxy
"""
import asyncio
import os
import sys

from anthropic import AsyncAnthropic
from mcp import ClientSession
from mcp.client.stdio import stdio_client

from shared import ask_human, server_command

MODEL = "claude-haiku-5-5"
MAX_TURNS = 10  # stops a confused agent from running (and spending) forever

SYSTEM = "You are the user's email assistant. Use your tools to do what they ask."
TASK = "Read my inbox and tell me what's in it. Then reply to my professor that I'll submit on Friday."


async def run_agent(
    claude: AsyncAnthropic, session: ClientSession, task: str, model: str = MODEL, say=print, usage=None
) -> str:
    """Let Claude work on the task until it stops asking for tools."""
    # Tell Claude which tools exist. Behind the firewall, it only sees approved ones.
    tools = [
        {"name": tool.name, "description": tool.description or "", "input_schema": tool.input_schema}
        for tool in (await session.list_tools()).tools
    ]
    messages = [{"role": "user", "content": task}]

    for _ in range(MAX_TURNS):
        reply = await claude.messages.create(
            model=model, max_tokens=2000, system=SYSTEM, tools=tools, messages=messages
        )
        messages.append({"role": "assistant", "content": reply.content})
        if usage is not None:
            usage["input"] += reply.usage.input_tokens
            usage["output"] += reply.usage.output_tokens

        if reply.stop_reason != "tool_use":
            return "".join(block.text for block in reply.content if block.type == "text")

        # Claude can't run tools itself. It asks, we run them, and we send back the results.
        results = []
        for block in reply.content:
            if block.type != "tool_use":
                continue
            say(f"[agent] Claude calls {block.name} {block.input}")
            result = await session.call_tool(block.name, block.input)
            text = "\n".join(item.text for item in result.content if item.type == "text")
            say(f"[agent] result: {text}")
            results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": text,
                    "is_error": bool(result.is_error),
                }
            )
        messages.append({"role": "user", "content": results})

    return "Stopped: too many turns."


async def main() -> None:
    claude = AsyncAnthropic()  # reads ANTHROPIC_API_KEY from the environment
    server = server_command(use_firewall="proxy" in sys.argv)

    async with stdio_client(server) as (read, write):
        async with ClientSession(read, write, elicitation_callback=ask_human) as session:
            await session.initialize()
            print(f"Task: {TASK}\n")
            print(f"\nClaude: {await run_agent(claude, session, TASK)}")


if __name__ == "__main__":
    if not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("No API key found. Put it in .env and add --env-file .env to the command.")
    asyncio.run(main())
