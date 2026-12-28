"""Decides if a tool call is allowed. The rules themselves are in rules.toml."""
import tomllib
from dataclasses import dataclass
from pathlib import Path

RULES_FILE = Path(__file__).with_name("rules.toml")


@dataclass
class Decision:
    allowed: bool
    reason: str


class Policy:
    """Remembers whether this session has seen untrusted text."""

    def __init__(self, rules: dict | None = None) -> None:
        self.rules = rules or tomllib.loads(RULES_FILE.read_text())
        self.tainted_by: str | None = None

    def check(self, tool: str, arguments: dict | None) -> Decision:
        """Call this BEFORE a tool runs."""
        rule = self.rules["dangerous_tools"].get(tool)

        if rule is None:
            return Decision(True, "not a dangerous tool")
        if self.tainted_by is None:
            return Decision(True, "no untrusted text read yet")

        # The session is tainted, so only trusted targets are allowed.
        target = str((arguments or {}).get(rule["argument"], "")).strip().lower()
        if target in rule["trusted"]:
            return Decision(True, f"{target} is trusted")
        return Decision(False, f"{target or 'nobody'} is not trusted, and {self.tainted_by} was used")

    def record(self, tool: str) -> None:
        """Call this AFTER a tool runs, before the agent sees the result."""
        if tool in self.rules["untrusted_sources"]:
            self.tainted_by = tool
