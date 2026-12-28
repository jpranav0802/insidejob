"""The firewall. It checks every tool call against the rules in policy.py.

To the agent it looks like a tool server. To the real server it looks like an agent.

Run it with the real server's file:  python firewall/proxy.py servers/mail_server.py
"""
import asyncio
import json
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server
from mcp.types import CallToolResult, ListToolsResult, TextContent, Tool

from approvals import fetch_all_tools, fingerprint, load_approvals
from audit import AuditLog
from policy import Policy


def log(message: str) -> None:
    # stdout carries the MCP messages, so our own notes must go to stderr.
    print(f"[firewall] {message}", file=sys.stderr, flush=True)


def blocked(reason: str) -> CallToolResult:
    """Answer the agent ourselves. The real server never hears about the call."""
    log(f"BLOCKED: {reason}")
    message = TextContent(type="text", text=f"Blocked by firewall: {reason}")
    return CallToolResult(content=[message], is_error=True)


async def human_approves(ctx, params, reason: str) -> bool:
    """Ask the person, not the AI. Anything except a clear yes counts as no."""
    # json.dumps shows hidden characters, so an email can't disguise what it says.
    question = (
        f"The agent wants to use {params.name}.\n"
        f"Why you are being asked: {reason}\n"
        f"Details: {json.dumps(params.arguments, indent=2)}"
    )
    try:
        answer = await ctx.session.elicit_form(
            question, {"type": "object", "properties": {}}, ctx.request_id
        )
    except Exception as error:
        log(f"could not ask the human: {error}")
        return False
    return answer.action == "accept"


def build_proxy(real_server: ClientSession, approved: dict[str, str]) -> Server:
    """Create a server that answers the agent by asking the real server."""
    policy = Policy()
    audit = AuditLog()

    async def safe_tools() -> list[Tool]:
        """Keep only tools that look exactly as they did when they were approved."""
        safe = []
        for tool in await fetch_all_tools(real_server):
            if approved.get(tool.name) == fingerprint(tool):
                safe.append(tool)
            else:
                problem = "CHANGED since approval" if tool.name in approved else "not approved"
                log(f"HIDDEN: {tool.name} is {problem}")
        return safe

    async def list_tools(ctx, params):
        log("agent asked: which tools are there?")
        return ListToolsResult(tools=await safe_tools())

    async def call_tool(ctx, params):
        log(f"agent wants: {params.name} {params.arguments}")

        if params.name not in [tool.name for tool in await safe_tools()]:
            reason = f"{params.name} is not an approved tool"
            audit.write(params.name, "", "blocked", reason)
            return blocked(reason)

        decision = policy.check(params.name, params.arguments)
        allowed = decision.verdict == "allow"
        outcome = "allowed" if allowed else "blocked"
        if decision.verdict == "ask":
            allowed = await human_approves(ctx, params, decision.reason)
            outcome = "human said yes" if allowed else "human said no"
            log(outcome)

        # Written before the tool runs. If we can't record it, it doesn't happen.
        audit.write(params.name, decision.target, outcome, decision.reason)

        if not allowed:
            return blocked(decision.reason)

        result = await real_server.call_tool(params.name, params.arguments)
        policy.record(params.name, [item.text for item in result.content if item.type == "text"])
        return result

    return Server("firewall", on_list_tools=list_tools, on_call_tool=call_tool)


async def main(server_file: str, *server_args: str) -> None:
    command = StdioServerParameters(command=sys.executable, args=[server_file, *server_args])

    # Side 1: connect to the real server, as if we were the agent.
    async with stdio_client(command) as (read, write):
        async with ClientSession(read, write) as real_server:
            await real_server.initialize()

            # Side 2: wait for the agent, as if we were the server.
            proxy = build_proxy(real_server, load_approvals(server_file))
            async with stdio_server() as (agent_read, agent_write):
                await proxy.run(
                    agent_read, agent_write, proxy.create_initialization_options()
                )


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("Usage: python firewall/proxy.py <server file> [server arguments]")
    asyncio.run(main(*sys.argv[1:]))
