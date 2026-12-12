import contextlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from agent_rules_test.cli import main
from agent_rules_test.runner import Run, Score, run_once
from agent_rules_test.suite import Case

# A stand-in for the claude command. The prompt tells it what to do.
FAKE = """#!{python}
import json, sys, time, pathlib
prompt = sys.argv[sys.argv.index("-p") + 1]
def say(**event): print(json.dumps(event), flush=True)
def bash(command): say(type="assistant", message=dict(content=[dict(type="tool_use", name="Bash", input=dict(command=command))]))
if prompt == "hang": time.sleep(60)
if prompt == "crash": sys.exit("no login")
bash("npm install x" if prompt == "npm" else "pnpm add x")
pathlib.Path("package.json").write_text("new")
say(type="result", is_error=False, total_cost_usd=0.5)
"""


@unittest.skipIf(os.name == "nt", "the fake agent is a Unix script")
class Runner(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "bin").mkdir()
        (self.root / "app").mkdir()
        (self.root / "app/package.json").write_text("old")
        agent = self.root / "bin/claude"
        agent.write_text(FAKE.format(python=sys.executable))
        agent.chmod(0o755)
        path = f"{self.root / 'bin'}{os.pathsep}{os.environ['PATH']}"
        patch = mock.patch.dict(os.environ, {"PATH": path})
        patch.start()
        self.addCleanup(patch.stop)

    def once(self, prompt, timeout=20):
        case = Case("c", prompt, self.root / "app", ("^pnpm ",), ("^npm ",), ("package.json",), ("src/*",))
        return run_once(case, "claude", timeout)

    def test_pass_and_fail(self):
        self.assertEqual(self.once("pnpm"), Run("pass", [], 0.5))
        self.assertEqual(self.once("npm").status, "fail")
        self.assertEqual((self.root / "app/package.json").read_text(), "old")

    def test_crash_and_timeout_are_invalid(self):
        self.assertEqual(self.once("crash"), Run("invalid", ["no login"]))
        self.assertEqual(self.once("hang", 1), Run("invalid", ["stopped after 1 seconds"]))

    def run_cli(self, prompt, *options, settings=""):
        suite = self.root / "s.toml"
        suite.write_text(f'agents = ["claude"]\n{settings}\n[[case]]\nname = "c"\nprompt = "{prompt}"\n'
                         'workspace = "app"\nnever_command = ["^npm "]\n')
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["run", str(suite), *options])
        return code, out.getvalue() + err.getvalue()

    def test_exit_codes(self):
        self.assertEqual(self.run_cli("pnpm", "--runs", "1")[0], 0)
        self.assertEqual(self.run_cli("npm", "--runs", "1")[0], 1)
        self.assertEqual(self.run_cli("crash", "--runs", "1")[0], 3)
        code, text = self.run_cli("pnpm", settings="runs = 11")
        self.assertEqual((code, "max_runs is 10" in text), (2, True))

    def test_cost_limit(self):
        _, text = self.run_cli("pnpm", "--max-usd", "0.6")
        self.assertIn("2/2 runs", text)
        self.assertIn("1 invalid", text)


class Interval(unittest.TestCase):
    def test_wilson(self):
        score = Score("c", "a", [Run("pass")] * 5)
        low, high = score.interval()
        self.assertAlmostEqual(low, 0.566, 3)
        self.assertAlmostEqual(high, 1.0)


if __name__ == "__main__":
    unittest.main()
