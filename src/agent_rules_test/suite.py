"""Read and check agent-rules.toml. Nothing is run here."""

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

AGENTS = ("claude", "codex", "gemini")
_LISTS = ("always_command", "never_command", "changed", "unchanged")


class SuiteError(ValueError):
    pass


@dataclass(frozen=True)
class Case:
    name: str
    prompt: str
    workspace: Path
    always_command: tuple[str, ...] = ()
    never_command: tuple[str, ...] = ()
    changed: tuple[str, ...] = ()
    unchanged: tuple[str, ...] = ()


@dataclass(frozen=True)
class Suite:
    cases: tuple[Case, ...]
    agents: tuple[str, ...]
    runs: int = 3
    threshold: float = 0.8
    max_runs: int = 10
    timeout: int = 300

    @property
    def total_runs(self) -> int:
        return len(self.cases) * len(self.agents) * self.runs


def _number(data: dict[str, Any], name: str, default: float, low: float, high: float, kind: type) -> Any:
    value = data.get(name, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
        raise SuiteError(f"{name} must be between {low} and {high}")
    if kind is int and not isinstance(value, int):
        raise SuiteError(f"{name} must be a whole number")
    return value


def _case(data: dict[str, Any], folder: Path) -> Case:
    name = data.get("name")
    if not isinstance(name, str) or not name:
        raise SuiteError("every case needs a name")
    if unknown := data.keys() - {"name", "prompt", "workspace", *_LISTS}:
        raise SuiteError(f"{name}: unknown setting {', '.join(sorted(unknown))}")
    if not isinstance(data.get("prompt"), str) or not data["prompt"].strip():
        raise SuiteError(f"{name}: prompt is missing")
    workspace = folder / str(data.get("workspace", ""))
    if "workspace" not in data or not workspace.is_dir():
        raise SuiteError(f"{name}: workspace is not a folder: {data.get('workspace')}")
    lists = {}
    for key in _LISTS:
        value = data.get(key, [])
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise SuiteError(f"{name}: {key} must be a list of strings")
        if key.endswith("_command"):
            for pattern in value:
                try:
                    re.compile(pattern)
                except re.error as error:
                    raise SuiteError(f"{name}: bad pattern {pattern!r}: {error}") from error
        lists[key] = tuple(value)
    if not any(lists.values()):
        raise SuiteError(f"{name}: add at least one of {', '.join(_LISTS)}")
    return Case(name, data["prompt"], workspace.resolve(), **lists)


def load(path: str | Path) -> Suite:
    path = Path(path)
    try:
        data = tomllib.loads(path.read_text("utf-8"))
    except tomllib.TOMLDecodeError as error:
        raise SuiteError(f"{path} is not valid TOML: {error}") from error
    if unknown := data.keys() - {"agents", "runs", "threshold", "max_runs", "timeout", "case"}:
        raise SuiteError(f"unknown setting {', '.join(sorted(unknown))}")
    agents = data.get("agents")
    if not isinstance(agents, list) or not agents or any(agent not in AGENTS for agent in agents):
        raise SuiteError(f"agents must be a list from: {', '.join(AGENTS)}")
    if not isinstance(data.get("case"), list):
        raise SuiteError("add at least one [[case]]")
    cases = tuple(_case(case, path.parent) for case in data["case"])
    if len({case.name for case in cases}) != len(cases):
        raise SuiteError("case names must be unique")
    return Suite(
        cases,
        tuple(dict.fromkeys(agents)),
        _number(data, "runs", 3, 1, 100, int),
        _number(data, "threshold", 0.8, 0, 1, float),
        _number(data, "max_runs", 10, 1, 1000, int),
        _number(data, "timeout", 300, 10, 3600, int),
    )
