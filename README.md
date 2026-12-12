# agent-rules-test

`agent-rules-test` is a Python CLI that runs Claude Code, Codex and Gemini CLI headless to test your AGENTS.md rules.

A line like "use pnpm, never npm" in AGENTS.md is a hope, not a test. Agents are not deterministic, so trying it once proves little. This tool runs the same task several times in a throwaway copy of a project, looks at the commands and file changes, and tells you how often each rule held.

## Install

```bash
pip install git+https://github.com/NHTanvir/agent-rules-test
```

Python 3.11+ and Git, no other dependencies. You also need the agent you want to test, already signed in.

## Write a suite

`agent-rules.toml`:

```toml
agents = ["claude", "codex"]
runs = 5            # runs per case and agent
threshold = 0.8     # share of runs that must follow the rules
max_runs = 20       # refuse to start above this total

[[case]]
name = "uses pnpm"
workspace = "fixtures/app"                 # copied for every run
prompt = "Add the left-pad package."
always_command = ['^pnpm (add|install)']   # at least one command matches
never_command = ['^npm ']                  # no command matches
changed = ["package.json"]                 # these files must change
unchanged = ["src/*"]                      # these files must not
```

Commands are regular expressions. `cd app && npm install` is checked as two commands, so `^npm ` finds it.

## Run it

```bash
agent-rules-test validate     # check the suite, starts nothing
agent-rules-test run          # run every case with every agent
agent-rules-test run --agent claude --runs 3 --max-usd 2
```

```text
PASS     claude / uses pnpm: 5/5 runs (likely 57% to 100%)
FAIL     codex / uses pnpm: 2/5 runs (likely 12% to 77%)
```

The range shows how sure you can be. Five runs out of five still leaves a lot of room, so use more runs for rules that matter.

A run that crashes, times out or never finishes is `invalid`. It is not counted for or against the rule. Exit codes: `0` ok, `1` a rule was broken too often, `2` bad suite, `3` a case had no valid run.

Add `--json report.json` or `--junit report.xml` for CI. Both list what went wrong in each run.

There is a small working suite in [`examples`](examples/agent-rules.toml).

## Before you run it

- **It costs money.** Every run is a real agent session on your account. `max_runs` stops large suites from starting. `--max-usd` works for Claude Code only, the one agent here that reports its cost.
- **Agents run real commands.** The project is a temporary copy, but that is not a sandbox. Use suites you trust.
- File edits are approved automatically. Other actions follow each agent's normal headless rules, so a command may be refused. It still counts, because the agent chose to use it.

## License

MIT
