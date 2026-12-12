"""Command line: validate a suite, or run it with real agents."""

import argparse
import sys
from dataclasses import replace
from pathlib import Path

from . import __version__
from .report import write_json, write_junit
from .runner import Run, Score, run_suite
from .suite import AGENTS, load


def _progress(score: Score, run: Run) -> None:
    detail = f": {'; '.join(run.problems)}" if run.problems else ""
    print(f"  {score.agent} / {score.case} #{len(score.runs)} {run.status}{detail}", file=sys.stderr)


def _line(score: Score, threshold: float) -> str:
    if not score.valid:
        return f"INVALID  {score.agent} / {score.case}: no run finished"
    low, high = score.interval()
    verdict = "PASS" if score.rate >= threshold else "FAIL"
    skipped = f", {score.count('invalid')} invalid" if score.count("invalid") else ""
    return (
        f"{verdict:7}  {score.agent} / {score.case}: {score.count('pass')}/{score.valid} runs"
        f" (likely {low:.0%} to {high:.0%}{skipped})"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agent-rules-test", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    validate = commands.add_parser("validate", help="check the suite without running an agent")
    runner = commands.add_parser("run", help="run the agents (uses your account or API credit)")
    runner.add_argument("--agent", action="append", choices=AGENTS, help="run only this agent (repeatable)")
    runner.add_argument("--runs", type=int, help="override runs")
    runner.add_argument("--max-usd", type=float, help="start no new run above this reported cost (Claude only)")
    runner.add_argument("--json", type=Path, metavar="FILE", help="write a JSON report")
    runner.add_argument("--junit", type=Path, metavar="FILE", help="write a JUnit XML report")
    for sub in (validate, runner):
        sub.add_argument("suite", nargs="?", default="agent-rules.toml")
    args = parser.parse_args(argv)
    try:
        suite = load(args.suite)
        if args.command == "validate":
            print(f"ok: {len(suite.cases)} case(s), {suite.total_runs} agent run(s)")
            return 0
        if args.runs is not None and args.runs < 1:
            raise ValueError("--runs must be at least 1")
        suite = replace(suite, agents=tuple(args.agent or suite.agents), runs=args.runs or suite.runs)
        scores = run_suite(suite, args.max_usd, _progress)
        if args.json:
            write_json(args.json, scores, suite.threshold)
        if args.junit:
            write_junit(args.junit, scores, suite.threshold)
    except (OSError, ValueError, RuntimeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    for score in scores:
        print(_line(score, suite.threshold))
    cost = sum(run.cost_usd for score in scores for run in score.runs)
    if cost:
        print(f"reported cost: ${cost:.2f}")
    if any(score.valid and score.rate < suite.threshold for score in scores):
        return 1
    return 3 if any(not score.valid for score in scores) else 0


if __name__ == "__main__":
    sys.exit(main())
