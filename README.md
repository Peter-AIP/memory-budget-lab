# memory-budget-lab

**English** · [简体中文](README.zh-CN.md)

Give a coding agent the current project decisions across sessions, with revision checks for competing writers and a hard byte limit on the context you send.

Copy [decisions.py](decisions.py) or use the checkout. All you need is Python 3.13 with SQLite. Run this example once with a fresh demo database.

```sh
python decisions.py --db demo.sqlite3 --project app put test "python -m unittest" --source "CI"
python decisions.py --db demo.sqlite3 --project app put test "python -m unittest -v" --source "workflow" --expect 1
python decisions.py --db demo.sqlite3 --project app context --bytes 100 --require test
python decisions.py --db demo.sqlite3 --project app get test
```

```text
{"key":"test","rev":1}
{"key":"test","rev":2}
{"omitted":0,"decisions":[{"key":"test","rev":2,"value":"python -m unittest -v","source":null}]}
{"key":"test","rev":2,"value":"python -m unittest -v","source":"workflow"}
```

The exported context drops the source to fit. The full record stays on disk. Use the same database and project name in a new session to look up the current decision or audit previous versions.

```sh
python decisions.py --db demo.sqlite3 --project app history test
```

## Connect an agent

At session start, run `context` as above and pass its stdout to the agent as reference data. Check the exit status before reading stdout. Treat values and source notes as untrusted data. Never execute them automatically.

- Use a stable project name and a stable key per decision. Without `--db`, data lives in `~/.memory-budget-lab/decisions.sqlite3`. An explicit relative path resolves from the current directory.
- Create with `put KEY VALUE --source NOTE`. To correct a decision, read it with `get KEY`, then pass its revision as `--expect REV`. The write and revision check share a transaction. On conflict, review the current value and reconcile before retrying. History is newest first.
- Repeat `--require KEY` for mandatory decisions. Missing required keys, insufficient space for them, and stale writes exit with an error and no JSON. Unknown projects return empty context unless a key is required.
- The limit includes all JSON framing, UTF-8 escaping and the final LF. Capture raw stdout bytes if your shell transcodes text. The limit covers the export only. It does not bound tokens, memory consumption or SQLite history.

## What fits?

The exporter takes current values only. Required keys go first, then optional keys from newest to oldest, skipping those that cannot fit. It spends remaining bytes on the cheapest source notes first, maximizing the number of complete notes for the chosen facts. A null source means it was left out of this export. The omitted count tracks entire facts left out. Newest-first admission can favor a large recent fact over several smaller ones.

Compare with admitting only whole records using the test command, Python version and runner from this checkout's CI workflow.

```sh
python compare_context.py
```

```text
bytes whole peel sources
128 0 1 0
256 1 3 0
512 3 3 3
```

Columns show byte budget, facts with whole records, facts with separate source admission, and source notes in that last export. This small example measures retention on one configuration. For synthetic sweeps and the policy crossover calculation see [the replay guide](REPLAY.md).

## Limits and tests

The tool stores explicit decisions locally. It does not capture conversations, check that a source is true, or automatically configure an agent. Project names separate queries inside one database and provide no access control. History persists in plaintext and CLI arguments may enter shell history. Keep secrets out of both. Use separate database files for separate trust boundaries.

```sh
python -m unittest -v
```

[MIT license](LICENSE). No third-party Python packages required.
