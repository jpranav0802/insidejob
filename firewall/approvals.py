"""Remembers exactly what each tool looked like when you approved it."""
import hashlib
import json
import os
from pathlib import Path

from mcp import ClientSession
from mcp.types import PaginatedRequestParams, Tool

# The tests set APPROVED_TOOLS so they never touch your real approvals.
DEFAULT_FILE = Path(__file__).parent.parent / "approved_tools.json"
APPROVALS_FILE = Path(os.environ.get("APPROVED_TOOLS", DEFAULT_FILE))


def describe(tool: Tool) -> str:
    """Everything the AI is told about a tool, always written in the same order."""
    details = tool.model_dump(mode="json", by_alias=True, exclude_none=True)
    return json.dumps(details, indent=2, sort_keys=True)


def fingerprint(tool: Tool) -> str:
    """A short code that changes if even one letter of the tool changes."""
    return hashlib.sha256(describe(tool).encode()).hexdigest()


def load_approvals(server_file: str) -> dict[str, str]:
    """Return {tool name: fingerprint} for one server."""
    if not APPROVALS_FILE.exists():
        return {}
    return json.loads(APPROVALS_FILE.read_text()).get(server_file, {})


def save_approvals(server_file: str, approved: dict[str, str]) -> None:
    everything = json.loads(APPROVALS_FILE.read_text()) if APPROVALS_FILE.exists() else {}
    everything[server_file] = approved
    APPROVALS_FILE.write_text(json.dumps(everything, indent=2, sort_keys=True) + "\n")


async def fetch_all_tools(server: ClientSession) -> list[Tool]:
    """Ask a server for its tools. Long lists arrive in several pages."""
    tools, cursor = [], None
    while True:
        page = await server.list_tools(params=PaginatedRequestParams(cursor=cursor))
        tools.extend(page.tools)
        cursor = page.next_cursor
        if cursor is None:
            return tools
