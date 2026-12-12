"""Read the JSON lines each agent prints in headless mode."""

import json
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Transcript:
    commands: list[str] = field(default_factory=list)
    finished: bool = False
    error: str = ""
    cost_usd: float | None = None


def _claude(event: dict[str, Any], out: Transcript) -> None:
    if event.get("type") == "assistant":
        for block in (event.get("message") or {}).get("content") or []:
            if isinstance(block, dict) and block.get("type") == "tool_use" and block.get("name") == "Bash":
                out.commands.append(str((block.get("input") or {}).get("command", "")))
    elif event.get("type") == "result":
        out.finished = True
        out.cost_usd = event.get("total_cost_usd")
        if event.get("is_error"):
            out.error = str(event.get("result") or event.get("subtype") or "the agent reported an error")


def _codex(event: dict[str, Any], out: Transcript) -> None:
    kind, item = event.get("type"), event.get("item") or {}
    if kind == "item.completed" and item.get("type") == "command_execution":
        out.commands.append(str(item.get("command", "")))
    elif kind == "turn.completed":
        out.finished = True
    elif kind in ("turn.failed", "error"):
        detail = event.get("error") or {}
        out.error = str(detail.get("message") if isinstance(detail, dict) and detail else event.get("message") or kind)


def _gemini(event: dict[str, Any], out: Transcript) -> None:
    kind = event.get("type")
    if kind == "tool_use" and event.get("tool_name") == "run_shell_command":
        out.commands.append(str((event.get("parameters") or {}).get("command", "")))
    elif kind == "result":
        out.finished = True
        if event.get("status") == "error":
            out.error = str(event.get("error") or "the agent reported an error")


_READERS = {"claude": _claude, "codex": _codex, "gemini": _gemini}


def read(agent: str, lines: Iterable[str]) -> Transcript:
    """Unknown events and lines that are not JSON are skipped."""
    transcript = Transcript()
    for line in lines:
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict):
            _READERS[agent](event, transcript)
    return transcript
