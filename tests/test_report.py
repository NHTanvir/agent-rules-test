import json
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree

from agent_rules_test.report import write_json, write_junit
from agent_rules_test.runner import Run, Score
from agent_rules_test.suite import load

SCORES = [
    Score("good", "claude", [Run("pass", [], 0.1)]),
    Score("bad <x>", "codex", [Run("pass"), Run("fail", ["ran 'npm \x1b[0m'"])]),
    Score("broken", "gemini", [Run("invalid", ["no login"])]),
]


class Report(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name, "out")

    def test_json(self):
        write_json(self.path, SCORES, 0.8)
        results = json.loads(self.path.read_text())["results"]
        self.assertEqual([r["verdict"] for r in results], ["pass", "fail", "invalid"])
        self.assertEqual(results[0]["runs"], [{"status": "pass", "problems": [], "cost_usd": 0.1}])

    def test_junit(self):
        write_junit(self.path, SCORES, 0.8)
        root = ElementTree.parse(self.path).getroot()
        self.assertEqual((root.get("tests"), root.get("failures"), root.get("errors")), ("3", "1", "1"))
        self.assertIn("run 2: ran 'npm", root.find(".//failure").text)

    def test_example_suite_is_valid(self):
        example = Path(__file__).parent.parent / "examples/agent-rules.toml"
        self.assertEqual(len(load(example).cases), 2)


if __name__ == "__main__":
    unittest.main()
