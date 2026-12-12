"""Run the agents and collect results."""

import contextlib
import os
import shutil
import signal
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from .events import read
from .rules import broken
from .suite import Case, Suite, SuiteError
from .workspace import Workspace


@dataclass(frozen=True)
class Run:
    status: str  # "pass", "fail" or "invalid"
    problems: list[str] = field(default_factory=list)
    cost_usd: float = 0.0


@dataclass
class Score:
    case: str
    agent: str
    runs: list[Run] = field(default_factory=list)

    def count(self, status: str) -> int:
        return sum(run.status == status for run in self.runs)

    @property
    def valid(self) -> int:
        return self.count("pass") + self.count("fail")

    @property
    def rate(self) -> float:
        return self.count("pass") / self.valid if self.valid else 0.0

    def interval(self) -> tuple[float, float]:
        """95% Wilson interval: where the real rate probably is."""
        n, z = self.valid, 1.96
        if not n:
            return 0.0, 1.0
        middle = (self.rate + z * z / (2 * n)) / (1 + z * z / n)
        spread = z / (1 + z * z / n) * (self.rate * (1 - self.rate) / n + z * z / (4 * n * n)) ** 0.5
        return max(0.0, middle - spread), min(1.0, middle + spread)


def command(agent: str, prompt: str, folder: Path) -> list[str]:
    if agent == "claude":
        return ["claude", "-p", prompt, "--output-format", "stream-json", "--verbose",
                "--permission-mode", "acceptEdits"]  # fmt: skip
    if agent == "codex":
        return ["codex", "exec", "--json", "--sandbox", "workspace-write", "--skip-git-repo-check",
                "--ephemeral", "-C", str(folder), prompt]  # fmt: skip
    return ["gemini", "-p", prompt, "--output-format", "stream-json", "--approval-mode", "auto_edit"]


def _execute(arguments: list[str], folder: Path, timeout: int) -> tuple[str, str]:
    """Return (output, problem). Stops the agent and its children on timeout."""
    process = subprocess.Popen(
        arguments, cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace", start_new_session=True,
    )  # fmt: skip
    problem = ""
    try:
        output, errors = process.communicate(timeout=timeout)
        if process.returncode:
            problem = (errors.strip().splitlines() or [f"exit code {process.returncode}"])[-1][:300]
    except BaseException as error:
        if hasattr(os, "killpg"):
            with contextlib.suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
        else:
            process.kill()
        output, _ = process.communicate()
        if not isinstance(error, subprocess.TimeoutExpired):
            raise
        problem = f"stopped after {timeout} seconds"
    return output, problem


def run_once(case: Case, agent: str, timeout: int) -> Run:
    with Workspace(case.workspace) as workspace:
        output, problem = _execute(command(agent, case.prompt, workspace.path), workspace.path, timeout)
        transcript = read(agent, output.splitlines())
        cost = transcript.cost_usd or 0.0
        problem = transcript.error or problem or ("" if transcript.finished else "the agent did not finish")
        if problem:
            return Run("invalid", [problem], cost)
        problems = broken(case, transcript.commands, workspace.changed())
    return Run("fail" if problems else "pass", problems, cost)


def run_suite(
    suite: Suite, max_usd: float | None = None, report: Callable[[Score, Run], None] = lambda score, run: None
) -> list[Score]:
    """Run everything in order. Refuses to start above ``max_runs``."""
    if suite.total_runs > suite.max_runs:
        raise SuiteError(f"{suite.total_runs} agent runs planned, but max_runs is {suite.max_runs}")
    if missing := [agent for agent in suite.agents if not shutil.which(agent)]:
        raise SuiteError(f"not installed: {', '.join(missing)}")
    scores = [Score(case.name, agent) for case in suite.cases for agent in suite.agents]
    spent = 0.0
    for number, score in enumerate(scores):
        case = suite.cases[number // len(suite.agents)]
        for _ in range(suite.runs):
            if max_usd is not None and spent >= max_usd:
                score.runs.append(Run("invalid", [f"not started, ${spent:.2f} already spent"]))
                continue
            result = run_once(case, score.agent, suite.timeout)
            spent += result.cost_usd
            score.runs.append(result)
            report(score, result)
    return scores
