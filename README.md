<div align="center">

<img src="assets/banner.svg" alt="agent-receipts: your AI agent says it's done. Make it show the receipts." width="100%">

<br>

[![GitHub stars](https://img.shields.io/github/stars/ryanzabdia/agent-receipts?style=for-the-badge&logo=github&color=yellow)](https://github.com/ryanzabdia/agent-receipts/stargazers)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue?style=for-the-badge)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](pyproject.toml)
[![Dependencies: 0](https://img.shields.io/badge/dependencies-0-brightgreen?style=for-the-badge)](pyproject.toml)
[![Works with Claude Code](https://img.shields.io/badge/Claude_Code-plugin-D97757?style=for-the-badge)](#install)

**Your agent can't say "done" without proof.**<br>
Every claim it makes is checked by a fixed, deterministic process and summed up in a receipt you can read in 5 seconds.

[Install](#install) · [How it works](#how-it-works) · [Benchmark](#benchmark) · [Claim types](#what-it-can-prove) · [Contributing](#contributing)

</div>

---

## The problem

AI agents say *"Fixed it! All tests pass ✅"* when they didn't run the tests, the test doesn't reproduce the bug, or they quietly edited five other files. So you end up re-checking everything yourself, which defeats the point.

## The fix

Before the agent can finish, it has to list what it claims it did. **agent-receipts checks each claim itself** (it runs the tests, replays the bug on the old code, diffs the files, fetches the cited page) and hands you this:

<div align="center">
<img src="assets/receipt.svg" alt="Example receipt: bug fixed, tests pass, scope and file checks proven, one judgment call marked for review" width="92%">
</div>

<br>

- ✅ **proven** by a check the tool ran itself &nbsp;·&nbsp; ❌ **failed**, the agent is sent back to fix it
- ⚠️ **partly proven** &nbsp;·&nbsp; 👀 **needs your eyes**, the only lines you have to read &nbsp;·&nbsp; ⏭️ **skipped**, with the reason

You stop reading every line your agent wrote. **You check the receipt instead.**

## Install

**Claude Code plugin** (recommended): the agent is checked automatically every time it tries to finish.

```bash
/plugin marketplace add ryanzabdia/agent-receipts
/plugin install agent-receipts@agent-receipts
```

No pip install, no PATH setup: the hook runs straight from the plugin folder. Needs Python 3.11+ and git.

**Command line**, for any agent or CI:

```bash
pip install git+https://github.com/ryanzabdia/agent-receipts
receipts init       # adds receipts.toml and .receipts/
receipts check      # proves .receipts/claims.json and prints the receipt
```

## How it works

<div align="center">
<img src="assets/pipeline.svg" alt="Seven fixed stages: config, load, validate, policy, prove, render, record" width="100%">
</div>

<br>

1. **The agent writes claims, never the receipt.** It lists what it did in `.receipts/claims.json`, which must match a strict schema. Anything else is rejected with exact errors.
2. **The tool proves each claim itself.** Pasted output counts for nothing: tests are re-run, bug fixes are replayed against the old code in a clean git worktree, and citations are fetched.
3. **The receipt is generated, not written.** Same input gives a byte-identical receipt, every time. `receipts lint` checks the format.
4. **Everything is traceable.** Raw output, exit codes and file hashes go to an evidence file. Every run is appended to a hash-chained ledger, so `receipts verify` detects any edited or deleted entry.

**It doesn't slow you down.** The Stop hook runs only when the agent tries to finish, never mid-work. It skips the re-check if nothing changed since the last passing receipt, and it gives up after 5 attempts (configurable) so it can never trap the agent in a loop.

## What it can prove

| The agent claims | Type | How it's proven |
|---|---|---|
| "Tests pass" | `tests` | Runs the command, reads the real pass/fail counts (pytest, jest, vitest, cargo). Exit 0 with failures still fails. |
| "I fixed the bug" | `bugfix` | The repro test must **fail on the old code** and **pass on the new code**. A test that passes either way proves nothing and is flagged ⚠️. |
| "I only touched X" | `scope` | Diffs the change against the base, including new files. Surprise edits fail. |
| "Docs are updated" / "debug code removed" | `file` | File exists, contains, matches or no longer contains the text. |
| "The source says…" | `citation` | Fetches the page and checks the quote is really there. Fabricated quotes and dead links fail. |
| "It prints / exits with…" | `command` | Runs it, checks the exit code and output. Hung commands time out and fail. |
| "The endpoint works" | `http` | Calls it, checks the status code and body. |
| "The button shows up" | `ui` | Opens the page in a headless browser, finds the element, saves a screenshot. Needs the optional `[ui]` extra. |
| "This design is cleaner" | `judgment` | Can't be proven by a machine, so it's marked 👀 for you instead of pretending. |

Need proof for your own field? A prover is one small function. See [Contributing](#contributing).

## Benchmark

The tool is measured on a fixed suite of scenarios: honest work, lying agents, tests that don't reproduce the bug, scope creep, fake citations, dead links, hidden failures and hung commands. Run it yourself with `receipts bench`.

| Metric | Result | Meaning |
|---|:---:|---|
| Catch rate | **100%** | False or unprovable claims never marked proven |
| False alarms | **0%** | True claims never flagged |
| Exact match | **100%** | Every claim got exactly the expected status |
| Determinism | **100%** | Same scenario, byte-identical receipt on a second run |
| Format | **100%** | Every receipt passes the format linter |
| Speed | **0.2s** median | Pipeline overhead per check, excluding your own test suite's runtime |

<sub>14 scenarios, 33 claims, v0.1.0. These are scenarios we wrote, so treat 100% as "no known gaps", not "perfect". Every bug report becomes a new scenario. Next up: an agent-level benchmark measuring how often real agents falsely claim "done" with and without receipts.</sub>

## Make it yours

Every step of the process is tunable in `receipts.toml`, so you can tweak one piece and re-run the benchmark to see the effect:

```toml
[policy]
require_when_changed = ["tests", "scope"]  # code changed? these claims are mandatory
forbid = ["judgment"]                      # strict mode: no unprovable claims allowed

[hook]
max_blocks = 5          # attempts before the hook gives up
block_on_review = false # also send the agent back for 👀 items

[provers]
disabled = ["ui"]
```

## Commands

| Command | What it does |
|---|---|
| `receipts check` | Prove the claims, print the receipt (exit 1 on FAIL) |
| `receipts validate` | Check the claims file against the schema only |
| `receipts schema` / `example` | Print the JSON schema or a sample claims file |
| `receipts lint <file>` | Check a receipt follows the fixed format |
| `receipts verify` | Verify the ledger's hash chain |
| `receipts bench` | Run the benchmark suite |

## Contributing

The best contributions are **new provers** (proof for a new field) and **new benchmark scenarios** (a way an agent lied that we didn't catch).

- **Add a prover:** write a function with `@prover("your-type")` in `agent_receipts/provers/`, add its fields to `CLAIM_TYPES` in `claims.py`, and add a scenario.
- **Add a scenario:** drop a JSON file in `bench/scenarios/` with the repo files, the agent's claims and the correct status for each claim.
- Run `pytest` and `receipts bench` before opening a PR. Both must stay at 100%.

<a href="https://github.com/ryanzabdia/agent-receipts/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=ryanzabdia/agent-receipts" alt="Contributors">
</a>

## Star history

<a href="https://star-history.com/#ryanzabdia/agent-receipts&Date">
  <img src="https://api.star-history.com/svg?repos=ryanzabdia/agent-receipts&type=Date" alt="Star history chart" width="70%">
</a>

---

<div align="center">

**If agent-receipts saved you from one "it works, trust me", give it a ⭐**

MIT License

</div>
