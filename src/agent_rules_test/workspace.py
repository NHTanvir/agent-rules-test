"""A throwaway Git copy of a project for one run."""

import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from types import TracebackType

_IDENTITY = {
    "GIT_AUTHOR_NAME": "agent-rules-test", "GIT_AUTHOR_EMAIL": "test@example.invalid",
    "GIT_COMMITTER_NAME": "agent-rules-test", "GIT_COMMITTER_EMAIL": "test@example.invalid",
}  # fmt: skip


class Workspace:
    def __init__(self, source: Path) -> None:
        self._folder = tempfile.TemporaryDirectory(prefix="agent-rules-", ignore_cleanup_errors=True)
        self.path = Path(self._folder.name, "project")
        shutil.copytree(source, self.path, symlinks=True, ignore=shutil.ignore_patterns(".git"))
        self._git("init", "-q")
        self._git("add", "-A")
        self._git("-c", "commit.gpgsign=false", "commit", "-q", "--no-verify", "--allow-empty", "-m", "start")
        self._start = self._git("rev-parse", "HEAD").strip()

    def _git(self, *arguments: str) -> str:
        # GIT_DIR and friends would point Git at another repository
        environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        done = subprocess.run(
            ["git", *arguments], cwd=self.path, env=environment | _IDENTITY, capture_output=True, text=True
        )
        if done.returncode:
            raise RuntimeError(f"git {arguments[0]} failed: {done.stderr.strip()}")
        return done.stdout

    def changed(self) -> list[str]:
        """Files that differ from the start, including new and committed ones."""
        self._git("add", "-A")
        names = self._git("diff", "--cached", "--name-only", "--no-renames", "-z", self._start)
        return [name for name in names.split("\0") if name]

    def __enter__(self) -> "Workspace":
        return self

    def __exit__(
        self, kind: type[BaseException] | None, error: BaseException | None, trace: TracebackType | None
    ) -> None:
        self._folder.cleanup()
