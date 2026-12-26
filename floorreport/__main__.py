raise SystemExit(3)
"""Command line entry point for floorreport.

Usage:
    python3 -m floorreport LOG [--html OUT] [--json]

Prints the plain text report for LOG to stdout. With --html OUT, also
writes the standalone HTML report page to OUT as UTF-8. With --json,
prints the summary dict as one JSON object (followed by a newline)
instead of the text report.

Exit codes:
    0  success
    2  the log is missing or bad (message on stderr, no traceback)
"""

from __future__ import annotations

import argparse
import json
import sys

from .core import load_attempts, summarize
from .page import render_page
from .text import render_text


def _build_parser() -> argparse.ArgumentParser:
    """Build the argument parser for the floorreport command line."""
    parser = argparse.ArgumentParser(
        prog="python3 -m floorreport",
        description=(
            "Report how a software factory is doing from its "
            "attempt log (JSON Lines)."
        ),
    )
    parser.add_argument(
        "log",
        metavar="LOG",
        help="path to the attempt log file (JSON Lines)",
    )
    parser.add_argument(
        "--html",
        metavar="OUT",
        default=None,
        help="also write the standalone HTML report page to this path (UTF-8)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="print the summary as one JSON object to stdout "
        "instead of the text report",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the command line. Returns the exit code (0 or 2)."""
    args = _build_parser().parse_args(argv)
    try:
        attempts = load_attempts(args.log)
    except ValueError as exc:
        # A bad log line; the message already contains 'line N'.
        print(f"floorreport: {args.log}: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        # Missing or unreadable file; the message names the file.
        print(f"floorreport: {exc}", file=sys.stderr)
        return 2

    summary = summarize(attempts)
    if args.json:
        sys.stdout.write(json.dumps(summary) + "\n")
    else:
        sys.stdout.write(render_text(summary) + "\n")

    if args.html:
        with open(args.html, "w", encoding="utf-8") as handle:
            handle.write(render_page(summary, attempts))
    return 0


if __name__ == "__main__":
    sys.exit(main())