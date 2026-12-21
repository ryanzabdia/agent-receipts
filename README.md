<h1 align="center">
  <img src="assets/banner.svg" alt="agent-receipts: your AI agent says it's done. Make it show the receipts." width="100%">
</h1>

<p align="center">
  <img src="https://img.shields.io/github/stars/ryanzabdia/agent-receipts?style=flat-square&color=2b2620&label=stars" alt="Stars">
  <img src="https://img.shields.io/badge/dependencies-0-2b2620?style=flat-square" alt="Zero dependencies">
  <img src="https://img.shields.io/badge/python-3.11%2B-2b2620?style=flat-square" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/Claude%20Code-plugin-2b2620?style=flat-square" alt="Claude Code plugin">
  <img src="https://img.shields.io/badge/license-MIT-2b2620?style=flat-square" alt="MIT license">
</p>

<p align="center">
  <a href="#install"><b>Install</b></a>
  &nbsp;·&nbsp;
  <a href="#how-you-use-it">How you use it</a>
  &nbsp;·&nbsp;
  <a href="#how-it-works">How it works</a>
  &nbsp;·&nbsp;
  <a href="#what-it-catches">What it catches</a>
  &nbsp;·&nbsp;
  <a href="#benchmark"><b>Benchmark</b></a>
  &nbsp;·&nbsp;
  <a href="#contributing">Contributing</a>
</p>

<p align="center">
  <em>Agents say "done." Receipts say whether it's true.</em>
</p>

<p align="center">
  <img src="assets/hero.svg" width="880" alt="Before and after. What the agent said: Done! I fixed the login bug, all tests pass, and I updated the docs. What the receipt proved: bug fixed failed, the repro still fails after the change; tests pass failed, 139 passed and 3 failed; docs updated failed, README.md is missing the expected text; scope OK. Verdict FAIL: the agent is sent back.">
</p>

<p align="center">
  <strong>100% of false claims caught · 0 false alarms · 100% identical receipts on re-run · 0.2s overhead</strong><br>
  <sub>18 benchmark scenarios, 43 claims: honest work, lying agents, tests that don't reproduce the bug, scope creep, fake citations and hidden failures. <a href="#benchmark">Details and caveats</a>.</sub>
</p>

---

## Why

Your agent tells you it fixed the bug and the tests pass. Sometimes it didn't run them. Sometimes the test doesn't reproduce the bug. Sometimes it quietly edited five other files. So you re-check everything, and the agent saved you nothing.

**agent-receipts makes the agent prove every claim before it can finish.** You read a 5-second receipt instead of every line.

- **The agent can't fake it.** The agent only *lists* its claims. The tool re-runs the tests, replays the bug on the old code and fetches the cited pages itself.
- **The same process every time.** Seven fixed stages, a strict claims schema and a fixed receipt format. Same input, byte-identical receipt.
- **Traceable.** Raw output, exit codes and hashes go into an evidence file. Every run is logged in a hash-chained ledger that shows any edit.
- **Doesn't slow you down.** It checks only when the agent tries to finish, never mid-work. If nothing changed, it skips the check. It never traps the agent in a loop.
- **Tells you where to look.** Things a machine can't prove are marked `[LOOK]` instead of hidden, so you review 1 line, not 400.
- **Zero dependencies.** Pure Python standard library. Runs locally, sends nothing anywhere.

## Review the receipt, not the diff

AI writes more code than anyone can review line by line. Code review was built for humans writing a few hundred lines a day; it doesn't scale to agents writing thousands.

Receipts move the reviewer's job from *"read everything and hope you spot the problem"* to *"check what wasn't proven"*:

| | Line-by-line review | Receipt review |
|---|---|---|
| **Does it work?** | Read the code, maybe run it | `[ OK ] Tests pass`, run by the tool |
| **Is the bug fixed?** | Trust the description | `[ OK ] Bug fixed`: fails before, passes after |
| **Anything unexpected?** | Scroll the whole diff | `[ OK ] Scope`: or the exact files that weren't supposed to change |
| **Where should I look?** | Everywhere | Only the `[LOOK]` lines |

Be honest with your team about what's left: a receipt proves the tests passed, not that they test the right thing, and it can't judge design or intent. So read the `[LOOK]` lines and skim the tests behind the `[ OK ]`s. That's minutes, not hours, and it's the part a human actually needs to do.

## How you use it

**1. While you work.** You give your agent a task as usual. When it says it's done, the Stop hook checks every claim. False claims send the agent back on its own, so you never see a fake "done". You get the receipt, read the 1 or 2 lines that aren't `[ OK ]`, and commit.

**2. On every pull request.** The agent commits `.receipts/claims.json` with its change. The GitHub Action re-runs every check on GitHub's servers, so nobody can fake a receipt locally, and posts it on the pull request:

> ### Receipt: Fix percentage discount charging the discount amount instead of the discounted total
>
> **REVIEW** · 3 of 4 claims proven · Nothing failed. Check the `[LOOK]` and `[PART]` lines before merging.
>
> | Result | Claim | Proof |
> |:--|:--|:--|
> | `[ OK ]` Bug fixed | A 10% discount on $100 now returns 90, not 10 | fails before change, passes after |
> | `[PART]` Tests pass | Full test suite passes | 3 passed, 1 failed, already failing before this change |
> | `[ OK ]` File | README has a Discounts section with the $100 / 10% example | README.md: 1 content check passed |
> | `[ OK ]` Scope | Only pricing code, its tests, the README and the receipt changed | 3 files changed, all in scope |

The reviewer reads this first. Here it says: the fix is proven, nothing unexpected changed, and one test was **already** failing before this change, so it's worth a ticket but not a reason to block. A `[FAIL]` fails the check, like any other CI job.

## Install

<details open><summary><b>Claude Code</b> (recommended)</summary>

```sh
/plugin marketplace add ryanzabdia/agent-receipts
/plugin install agent-receipts@agent-receipts
```

That's it. The skill teaches the agent the claims format, and the Stop hook checks it every time the agent tries to finish. No pip install, no PATH setup. Needs Python 3.11+ and git.

</details>

<details><summary><b>Any agent or CI</b> (command line)</summary>

```sh
pip install git+https://github.com/ryanzabdia/agent-receipts
receipts init     # adds receipts.toml and .receipts/
receipts check    # proves .receipts/claims.json, prints the receipt, exit 1 on FAIL
```

Have your agent write `.receipts/claims.json` (format: `receipts example`) and run `receipts check` before it reports back. In CI, a failing receipt fails the build.

</details>

<details><summary><b>GitHub Action</b> (receipt on every pull request)</summary>

```yaml
# .github/workflows/receipts.yml
name: receipts
on: pull_request
permissions:
  contents: read
  pull-requests: write
jobs:
  receipt:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0          # the bug-fix and baseline checks need the base commit
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install -r requirements.txt   # whatever your tests need
      - uses: ryanzabdia/agent-receipts@main
```

Pull requests without a claims file are skipped, so human-only changes aren't affected (set `require-claims: true` to change that). Options: `fail-on: review` also fails on `[LOOK]` and `[PART]`, and `comment: false` puts the receipt only in the job summary.

</details>

## How it works

<p align="center">
  <img src="assets/pipeline.svg" width="880" alt="Seven fixed stages, in order: 1 config reads receipts.toml, 2 load reads claims.json, 3 validate checks the fixed schema, 4 policy adds required claims, 5 prove runs every check, 6 render builds the fixed-format receipt, 7 record writes the evidence file and the ledger.">
</p>

**1. The agent lists what it claims**, in a strict format. Anything off-schema is rejected with exact errors.

```json
{"id": "bug-fixed", "type": "bugfix", "text": "Login no longer times out",
 "command": "pytest tests/test_login.py -q", "test_files": ["tests/test_login.py"]}
```

**2. The tool proves each claim itself.** For this one, it checks out the old code in a clean git worktree, copies in the new test and runs it. Then it runs the test again on the new code. *Fails before, passes after* is proven. Anything else isn't.

**3. You get the receipt.** One line per claim, five possible results: `[ OK ]` proven, `[FAIL]` failed and sent back, `[PART]` partly proven, `[LOOK]` needs your eyes, `[SKIP]` skipped with the reason.

## What it catches

| The agent says | What actually happened | Receipt |
|---|---|:---:|
| "Fixed the bug" | The code never changed | `[FAIL]` |
| "Fixed the bug, here's the test" | The test passes even on the old code, so it proves nothing | `[PART]` |
| "All tests pass" | The runner printed `3 failed` but exited 0 | `[FAIL]` |
| "All tests pass" | Zero tests actually ran | `[PART]` |
| "All tests pass" | The failing test was skipped or deselected | `[PART]` |
| "All tests pass" | One test fails, but it was already failing before the change | `[PART]` |
| "All tests pass" | A new failure, hidden next to one that was already failing | `[FAIL]` |
| "I only touched calc.py" | It also flipped `DEBUG = True` in settings | `[FAIL]` |
| "Updated the docs" | The README doesn't mention it | `[FAIL]` |
| "The study says caching cut latency 42%" | The quote isn't on the cited page, or the link is dead | `[FAIL]` |
| "The job finishes" | It hangs forever | `[FAIL]` (timeout) |
| *Changed code, claimed nothing about tests* | Policy requires a tests claim | `[FAIL]` |
| "The naming is clear" | A machine can't judge that | `[LOOK]` |

<details><summary><b>All claim types</b></summary>

| Type | Proves | How |
|---|---|---|
| `tests` | Tests pass | Runs them, reads real pass/fail counts (pytest, jest, vitest, cargo, go). Failures are compared with the same run on the old code, so pre-existing failures aren't blamed on the agent |
| `bugfix` | A bug is fixed | Repro fails on the old code, passes on the new |
| `scope` | Only the intended files changed | Diffs against the base, new files included |
| `file` | A file exists, contains or no longer contains text | Reads it, records its hash |
| `command` | A command works or prints something | Runs it, checks exit code and output |
| `citation` | A source says what you quoted | Fetches the page, finds the exact words |
| `http` | An endpoint responds | Calls it, checks status and body |
| `ui` | A page shows an element | Headless browser and a screenshot (optional `[ui]` extra) |
| `judgment` | Taste, design, naming | Nothing: it's marked `[LOOK]` for you |

`receipts schema` prints the full JSON schema.

</details>

## Benchmark

`receipts bench` builds a real git repo for each scenario, runs the full pipeline twice and scores the result:

| Metric | Result | |
|---|:---:|---|
| Catch rate | **100%** | False or unprovable claims never marked proven |
| False alarms | **0%** | True claims never flagged |
| Exact match | **100%** | Every claim got exactly the expected result |
| Determinism | **100%** | Byte-identical receipt on the second run |
| Format | **100%** | Every receipt passes `receipts lint` |
| Speed | **0.2s** | Median pipeline overhead per check, excluding your own test suite |

<sub>v0.1.0, 18 scenarios, 43 claims. We wrote these scenarios ourselves, so read 100% as "no known gaps", not "perfect". Found a way an agent slipped through? Open an issue, and it becomes a scenario. Next: an agent-level benchmark measuring how often real agents falsely claim "done", with and without receipts.</sub>

## Make it yours

Every stage is tunable in `receipts.toml`. Change one thing, run `receipts bench` and see the effect.

```toml
[policy]
require_when_changed = ["tests", "scope"]  # code changed? these claims are mandatory
forbid = ["judgment"]                      # strict mode: no unprovable claims

[hook]
max_blocks = 5           # attempts before the hook gives up
block_on_review = false  # also send the agent back for [LOOK] items
```

<details><summary><b>All commands</b></summary>

| Command | What it does |
|---|---|
| `receipts check` | Prove the claims and print the receipt (exit 1 on FAIL) |
| `receipts check --format markdown` | The receipt as a Markdown table, for pull requests (`--base <ref>` compares against a branch) |
| `receipts validate` | Check the claims file against the schema only |
| `receipts schema` / `example` | Print the JSON schema or a sample claims file |
| `receipts lint <file>` | Check a receipt follows the fixed format |
| `receipts verify` | Verify the ledger's hash chain |
| `receipts bench` | Run the benchmark |

</details>

## Contributing

The most valuable contributions are **new ways to prove things** and **new ways agents lie**:

- **New prover:** one function with `@prover("your-type")` in `agent_receipts/provers/`, its fields in `claims.py`, and a scenario.
- **New scenario:** one JSON file in `bench/scenarios/` with the repo, the agent's claims and the correct result for each.
- `pytest` and `receipts bench` must both stay at 100%.

<a href="https://github.com/ryanzabdia/agent-receipts/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=ryanzabdia/agent-receipts" alt="Contributors">
</a>

## Star history

<a href="https://star-history.com/#ryanzabdia/agent-receipts&Date">
  <img src="https://api.star-history.com/svg?repos=ryanzabdia/agent-receipts&type=Date" alt="Star history of agent-receipts" width="100%">
</a>

---

<p align="center">
  <sub>If a receipt ever saved you from "it works, trust me", a ⭐ helps others find it. · MIT License</sub>
</p>
