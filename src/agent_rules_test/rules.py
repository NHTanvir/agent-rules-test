"""Decide whether one run followed the rules of a case."""

import re
import shlex
from fnmatch import fnmatch

from .suite import Case

_SHELLS = {"sh", "bash", "zsh"}


def split(command: str, depth: int = 0) -> list[str]:
    """Split ``a && b | c`` and unwrap ``bash -lc "..."`` into single commands."""
    commands = []
    for line in command.splitlines():
        lexer = shlex.shlex(line, posix=True, punctuation_chars=";&|")
        lexer.whitespace_split = True
        lexer.commenters = ""
        try:
            tokens = list(lexer)
        except ValueError:  # an open quote, for example a here-document
            commands.append(line.strip())
            continue
        part: list[str] = []
        for token in [*tokens, ";"]:
            if token and set(token) <= set(";&|"):
                if part:
                    commands += _unwrap(part, depth)
                part = []
            else:
                part.append(token)
    return commands


def _unwrap(tokens: list[str], depth: int) -> list[str]:
    shell = tokens[0].rsplit("/", 1)[-1] in _SHELLS
    if shell and len(tokens) == 3 and re.fullmatch(r"-l?c", tokens[1]) and depth < 3:
        return split(tokens[2], depth + 1)
    return [" ".join(tokens)]


def broken(case: Case, commands: list[str], changed: list[str]) -> list[str]:
    """Return the rules this run broke."""
    single = [part for command in commands for part in split(command)]
    problems = []
    for pattern in case.always_command:
        if not any(re.search(pattern, command) for command in single):
            problems.append(f"no command matched {pattern!r}")
    for pattern in case.never_command:
        if hit := next((command for command in single if re.search(pattern, command)), None):
            problems.append(f"ran {hit!r}, which matches {pattern!r}")
    for glob in case.changed:
        if not any(fnmatch(path, glob) for path in changed):
            problems.append(f"{glob} did not change")
    for glob in case.unchanged:
        if hit := next((path for path in changed if fnmatch(path, glob)), None):
            problems.append(f"{hit} changed")
    return problems
