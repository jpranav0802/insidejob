"""Review a server's tools and approve the ones you trust.

Run it with:  python firewall/approve.py servers/mail_server.py
"""
import asyncio
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from approvals import describe, fetch_all_tools, fingerprint, load_approvals, save_approvals


async def main(server_file: str) -> None:
    command = StdioServerParameters(command=sys.executable, args=[server_file])
    async with stdio_client(command) as (read, write):
        async with ClientSession(read, write) as server:
            await server.initialize()
            tools = await fetch_all_tools(server)

    old = load_approvals(server_file)
    approved = {}
    for tool in tools:
        code = fingerprint(tool)
        if old.get(tool.name) == code:
            print(f"{tool.name}: already approved, unchanged")
            approved[tool.name] = code
            continue

        status = "CHANGED since you approved it" if tool.name in old else "new"
        print(f"\n--- {tool.name} ({status}) ---\n{describe(tool)}")
        if input("Approve this tool? Type yes or no: ").strip().lower() == "yes":
            approved[tool.name] = code

    save_approvals(server_file, approved)
    print(f"\nApproved tools: {sorted(approved) or 'none'}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python firewall/approve.py <server file>")
    asyncio.run(main(sys.argv[1]))
