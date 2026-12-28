"""The rules. This file decides if a tool call is allowed. It never runs a tool itself."""
from dataclasses import dataclass

# Tools that bring in text written by strangers.
UNTRUSTED_SOURCES = {"read_inbox"}

# Tools that can cause harm outside the conversation.
DANGEROUS_TOOLS = {"send_email"}


@dataclass
class Decision:
    allowed: bool
    reason: str


class Policy:
    """Remembers whether this session has seen untrusted text."""

    def __init__(self) -> None:
        self.tainted_by: str | None = None

    def check(self, tool: str) -> Decision:
        """Call this BEFORE a tool runs."""
        if tool in DANGEROUS_TOOLS and self.tainted_by:
            return Decision(False, f"{tool} is not allowed after {self.tainted_by}")
        return Decision(True, "ok")

    def record(self, tool: str) -> None:
        """Call this AFTER a tool runs, before the agent sees the result."""
        if tool in UNTRUSTED_SOURCES:
            self.tainted_by = tool
