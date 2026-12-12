"""Write results as JSON or JUnit XML."""

import json
import re
from pathlib import Path
from xml.etree import ElementTree

from .runner import Score

# XML 1.0 can't hold these, and agent output may contain them
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f￾￿]")


def verdict(score: Score, threshold: float) -> str:
    if not score.valid:
        return "invalid"
    return "pass" if score.rate >= threshold else "fail"


def write_json(path: Path, scores: list[Score], threshold: float) -> None:
    results = []
    for score in scores:
        low, high = score.interval()
        results.append({
            "case": score.case,
            "agent": score.agent,
            "verdict": verdict(score, threshold),
            "passed": score.count("pass"),
            "valid": score.valid,
            "interval": [round(low, 3), round(high, 3)],
            "runs": [vars(run) for run in score.runs],
        })  # fmt: skip
    data = {"schema_version": 1, "threshold": threshold, "results": results}
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", "utf-8")


def write_junit(path: Path, scores: list[Score], threshold: float) -> None:
    """One test case per rule case and agent. Invalid ones are errors."""
    verdicts = [verdict(score, threshold) for score in scores]
    suite = ElementTree.Element(
        "testsuite",
        name="agent-rules-test",
        tests=str(len(scores)),
        failures=str(verdicts.count("fail")),
        errors=str(verdicts.count("invalid")),
    )
    for score, result in zip(scores, verdicts, strict=True):
        case = ElementTree.SubElement(
            suite, "testcase", classname=score.agent, name=_CONTROL.sub("", score.case)
        )
        if result == "pass":
            continue
        problems = [f"run {n}: {'; '.join(run.problems)}" for n, run in enumerate(score.runs, 1) if run.problems]
        element = ElementTree.SubElement(
            case,
            "failure" if result == "fail" else "error",
            message=f"{score.count('pass')} of {score.valid} runs followed the rules",
        )
        element.text = _CONTROL.sub("", "\n".join(problems))
    ElementTree.ElementTree(suite).write(path, encoding="utf-8", xml_declaration=True)
