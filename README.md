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

## License

MIT
