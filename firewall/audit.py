"""Writes down every decision the firewall makes, one line of JSON each."""
import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

# The tests set DECISION_LOG so they never write to your real log.
DEFAULT_FILE = Path(__file__).parent.parent / "logs" / "decisions.jsonl"
LOG_FILE = Path(os.environ.get("DECISION_LOG", DEFAULT_FILE))


class AuditLog:
    def __init__(self) -> None:
        self.session = uuid.uuid4().hex[:8]  # tells one run apart from another
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)

    def write(self, tool: str, target: str, outcome: str, reason: str) -> None:
        """We record who a message was for, but never what it said. That part is private."""
        entry = {
            "time": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "session": self.session,
            "tool": tool,
            "target": target,
            "outcome": outcome,
            "reason": reason,
        }
        with LOG_FILE.open("a") as file:
            file.write(json.dumps(entry) + "\n")
