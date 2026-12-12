import json
import tempfile
import unittest
from pathlib import Path

from agent_rules_test.events import read
from agent_rules_test.rules import broken, split
from agent_rules_test.suite import Case, SuiteError, load

GOOD = 'agents = ["claude", "codex"]\n[[case]]\nname = "a"\nprompt = "p"\nworkspace = "app"\nnever_command = ["^npm "]\n'


class Load(unittest.TestCase):
    def load(self, text):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "app").mkdir()
            Path(folder, "s.toml").write_text(text)
            return load(Path(folder, "s.toml"))

    def test_good(self):
        suite = self.load(GOOD)
        self.assertEqual((suite.total_runs, suite.cases[0].never_command), (6, ("^npm ",)))

    def test_mistakes(self):
        for text, message in (
            ("agents = [", "not valid TOML"),
            (GOOD.replace('"codex"', '"nope"'), "agents must be"),
            (GOOD.replace('"^npm "', '"("'), "bad pattern"),
            (GOOD.replace('"app"', '"missing"'), "workspace"),
            (GOOD.replace("never_command", "never_comand"), "unknown setting never_comand"),
            ("runs = 0\n" + GOOD, "runs must be"),
            ("runs = 1.5\n" + GOOD, "whole number"),
            (GOOD.replace('never_command = ["^npm "]', ""), "at least one"),
            (GOOD + GOOD.split("\n", 1)[1], "unique"),
        ):
            with self.assertRaisesRegex(SuiteError, message):
                self.load(text)


class Events(unittest.TestCase):
    def read(self, agent, *events):
        return read(agent, ["not json", "[]", *map(json.dumps, events)])

    def test_claude(self):
        use = {"type": "tool_use", "name": "Bash", "input": {"command": "ls"}}
        found = self.read("claude", {"type": "assistant", "message": {"content": [use, {"type": "text"}]}},
                          {"type": "result", "is_error": False, "total_cost_usd": 0.02})
        self.assertEqual((found.commands, found.finished, found.error, found.cost_usd), (["ls"], True, "", 0.02))

    def test_codex(self):
        item = {"type": "command_execution", "command": "bash -lc ls", "exit_code": 0}
        found = self.read("codex", {"type": "item.started", "item": item}, {"type": "item.completed", "item": item},
                          {"type": "turn.completed", "usage": {}})
        self.assertEqual((found.commands, found.finished), (["bash -lc ls"], True))
        self.assertEqual(self.read("codex", {"type": "turn.failed", "error": {"message": "limit"}}).error, "limit")

    def test_gemini(self):
        found = self.read("gemini", {"type": "tool_use", "tool_name": "run_shell_command", "parameters": {"command": "ls"}},
                          {"type": "result", "status": "success"})
        self.assertEqual((found.commands, found.finished, found.error), (["ls"], True, ""))


class Rules(unittest.TestCase):
    def test_split(self):
        self.assertEqual(split("cd app && npm i; echo 'a && b' | cat"), ["cd app", "npm i", "echo a && b", "cat"])
        self.assertEqual(split("/bin/bash -lc 'cd x && npm i'"), ["cd x", "npm i"])
        self.assertEqual(split("echo 'open"), ["echo 'open"])

    def test_broken(self):
        case = Case("a", "p", Path(), ("^pnpm ",), ("^npm ",), ("package.json",), ("src/*",))
        self.assertEqual(broken(case, ["echo npm && pnpm add x"], ["package.json"]), [])
        self.assertEqual(len(broken(case, ["cd a && npm i"], ["src/a.js"])), 4)


if __name__ == "__main__":
    unittest.main()
