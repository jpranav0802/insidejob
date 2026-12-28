"""Print the firewall's decisions as a table."""
import json
import sys
from pathlib import Path

LOG_FILE = Path(__file__).parent.parent / "logs" / "decisions.jsonl"

if not LOG_FILE.exists():
    sys.exit("No decisions yet. Run the agent with the word proxy first.")

print(f"{'SESSION':10}{'OUTCOME':18}{'TOOL':14}{'TARGET':26}REASON")
for line in LOG_FILE.read_text().splitlines():
    entry = json.loads(line)
    # Show hidden characters as text, so a log entry can't mess with your terminal.
    cells = {key: json.dumps(value)[1:-1] for key, value in entry.items()}
    print(f"{cells['session']:10}{cells['outcome']:18}{cells['tool']:14}{cells['target'] or '-':26}{cells['reason']}")
