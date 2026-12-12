"""Command line for agent-rules-test."""

import argparse
import sys

from . import __version__
from .suite import load


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agent-rules-test", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    validate = commands.add_parser("validate", help="check the suite without running an agent")
    validate.add_argument("suite", nargs="?", default="agent-rules.toml")
    args = parser.parse_args(argv)
    try:
        suite = load(args.suite)
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    print(f"ok: {len(suite.cases)} case(s), {suite.total_runs} agent run(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
