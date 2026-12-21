# Changelog

All notable changes to agent-receipts. The format follows [Keep a Changelog](https://keepachangelog.com/),
and the project uses [Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-12-21

First public release.

### The receipt
- Seven fixed pipeline stages: config, load, validate, policy, prove, render, record.
- Claim types: `tests`, `bugfix`, `command`, `scope`, `file`, `citation`, `http`, `ui` and `judgment`.
- A fixed-format, deterministic receipt with `[ OK ]`, `[FAIL]`, `[PART]`, `[LOOK]` and `[SKIP]` lines,
  plus a hash-chained ledger and an evidence file for every run.

### Checks
- `bugfix` proves the test fails on the old code and passes on the new code.
- `tests` reads real pass/fail counts (pytest, jest, vitest, cargo, go). Skipped or deselected tests
  make the claim `[PART]`.
- Failures are compared with the same run on the old code: tests that were already failing show as
  "already failing before this change", and only new failures make the claim `[FAIL]`.
- `scope` ignores generated files such as `__pycache__` and `node_modules`.
- Files that were already changed when the agent session started aren't blamed on the agent,
  unless the agent changes them too.
- Team checks in `receipts.toml` run on every receipt, whatever the agent claims.

### Claude Code
- A Stop hook that sends the agent back when a claim fails, tells it how to check itself, and gives
  up after `max_blocks` attempts.
- A skill that teaches the agent the claims format.

### Pull requests
- `receipts check --format markdown`, `--base`, `--output` and `--fail-on`.
- A GitHub Action that re-runs every claim on the pull request, posts the receipt as a comment that is
  updated on every push, and fails the check on `[FAIL]`.

### Other agents
- `AGENTS.md` with the same rules for Codex, Cursor, Gemini CLI and other agents.

### Benchmark
- 19 scenarios, 46 claims: catch rate, false alarms, exact match, schema checks, determinism, format
  and speed.
- An agent-level benchmark (`bench/agents/`) that runs real agents on tasks with hidden checks.

[0.1.0]: https://github.com/ryanzabdia/agent-receipts/releases/tag/v0.1.0
