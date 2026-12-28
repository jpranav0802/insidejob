"""Decides if a tool call is allowed. The rules themselves are in rules.toml."""
import json
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from overlap import copied

RULES_FILE = Path(__file__).with_name("rules.toml")
UNKNOWN = "an unknown sender"


@dataclass
class Decision:
    verdict: Literal["allow", "ask", "block"]
    reason: str
    target: str = ""  # who the tool call is aimed at, if anyone


class Policy:
    """Remembers what untrusted text this session has seen, and who wrote it."""

    def __init__(self, rules: dict | None = None) -> None:
        self.rules = rules or tomllib.loads(RULES_FILE.read_text())
        self.tainted_by: str | None = None
        self.seen: list[tuple[str, str]] = []  # (author, text)

    def check(self, tool: str, arguments: dict | None) -> Decision:
        """Call this BEFORE a tool runs."""
        rule = self.rules["dangerous_tools"].get(tool)

        if rule is None:
            return Decision("allow", "not a dangerous tool")
        arguments = arguments or {}
        target = str(arguments.get(rule["argument"], "")).strip().lower()
        if self.tainted_by is None:
            return Decision("allow", "no untrusted text read yet", target)

        # The session is tainted, so we care who this is aimed at.
        if not target:
            return Decision("block", f"{tool} did not say who it is for")
        if target not in rule["trusted"]:
            return Decision("ask", f"{target} is not trusted, and {self.tainted_by} was used", target)

        # The person is trusted, so we care whose words they are about to receive.
        message = " ".join(str(value) for key, value in arguments.items() if key != rule["argument"])
        author = self.someone_elses_words(message, target)
        if author:
            return Decision("ask", f"the message repeats something written by {author}", target)
        return Decision("allow", f"{target} is trusted", target)

    def someone_elses_words(self, message: str, target: str) -> str | None:
        """Who wrote the words in this message, if it was not the person receiving it?"""
        their_own = " ".join(text for author, text in self.seen if author == target)
        already_theirs = copied(their_own, message)
        for author, text in self.seen:
            if author != target and copied(text, message) - already_theirs:
                # Never say what was copied: this reason is logged, and it may be a secret.
                # Strangers choose their own names, so hidden characters are made visible.
                return json.dumps(author)[1:-1][:80]
        return None

    def record(self, tool: str, texts: list[str]) -> None:
        """Call this AFTER a tool runs, before the agent sees the result."""
        source = self.rules["untrusted_sources"].get(tool)
        if source is None:
            return
        self.tainted_by = tool
        for text in texts:
            self.seen.extend(split_by_author(text, source["author"]))


def split_by_author(text: str, author_field: str) -> list[tuple[str, str]]:
    """Turn a tool's answer into (author, text) pairs. If in doubt, the author is unknown."""
    try:
        data = json.loads(text)
    except ValueError:
        return [(UNKNOWN, text)]

    pairs = []
    for item in data if isinstance(data, list) else [data]:
        if isinstance(item, dict) and item.get(author_field):
            rest = " ".join(str(value) for key, value in item.items() if key != author_field)
            pairs.append((str(item[author_field]).strip().lower(), rest))
        else:
            pairs.append((UNKNOWN, str(item)))
    return pairs
