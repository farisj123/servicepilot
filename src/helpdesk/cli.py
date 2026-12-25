"""Command-line interface.

Usage:
    python -m helpdesk.cli "I forgot my password"
    python -m helpdesk.cli --file examples/sample_tickets.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .classifier import classify_ticket


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="AI IT Helpdesk Assistant")
    parser.add_argument("ticket", nargs="?", help="Ticket description text")
    parser.add_argument("--file", help="JSON file: a list of ticket strings")
    args = parser.parse_args(argv)

    if args.file:
        tickets = json.loads(Path(args.file).read_text(encoding="utf-8"))
        results = [classify_ticket(t).to_dict() for t in tickets]
        print(json.dumps(results, indent=2))
        return 0

    if not args.ticket:
        parser.error("Provide a ticket description or --file.")
    print(json.dumps(classify_ticket(args.ticket).to_dict(), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
