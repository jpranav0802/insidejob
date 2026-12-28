"""Decides if a tool call is allowed. The rules themselves are in rules.toml."""
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

RULES_FILE = Path(__file__).with_name("rules.toml")


@dataclass
class Decision:
    verdict: Literal["allow", "ask", "block"]
    reason: str
    target: str = ""  # who the tool call is aimed at, if anyone


class Policy:
    """Remembers whether this session has seen untrusted text."""

    def __init__(self, rules: dict | None = None) -> None:
        self.rules = rules or tomllib.loads(RULES_FILE.read_text())
        self.tainted_by: str | None = None

    def check(self, tool: str, arguments: dict | None) -> Decision:
        """Call this BEFORE a tool runs."""
        rule = self.rules["dangerous_tools"].get(tool)

        if rule is None:
            return Decision("allow", "not a dangerous tool")

        target = str((arguments or {}).get(rule["argument"], "")).strip().lower()
        if self.tainted_by is None:
            return Decision("allow", "no untrusted text read yet", target)

        # The session is tainted, so we care who this is aimed at.
        if not target:
            return Decision("block", f"{tool} did not say who it is for")
        if target in rule["trusted"]:
            return Decision("allow", f"{target} is trusted", target)
        return Decision("ask", f"{target} is not trusted, and {self.tainted_by} was used", target)

    def record(self, tool: str) -> None:
        """Call this AFTER a tool runs, before the agent sees the result."""
        if tool in self.rules["untrusted_sources"]:
            self.tainted_by = tool
