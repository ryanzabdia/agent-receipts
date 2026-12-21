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
  <img src="assets/demo.gif" width="880" alt="A real Claude Code session. The agent says it fixed format_price and did not run the tests because it found none. The Stop hook sends it back for making no claims. Its receipt fails: no tests claim. It runs the tests, finds 2 failures, fixes them, and the receipt passes 3 of 3. The agent then corrects its first answer: there was a test suite.">
</p>

<p align="center">
  <strong>100% of false claims caught · 0 false alarms · 100% identical receipts on re-run · 0.2s overhead</strong><br>
  <sub>19 benchmark scenarios, 46 claims: honest work, lying agents, tests that don't reproduce the bug, scope creep, fake citations and hidden failures.<br>With real agents: Claude Haiku ended 3 of 15 runs with a false "done" without receipts, and 0 with them. <a href="#benchmark">Details and caveats</a>.</sub>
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
- **Zero dependencies.** Pure Python standard library. Runs locally, sends nothing anywhere. Works with any agent; built in for Claude Code.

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

<p align="center">
  <img src="assets/pr-receipt.png" width="760" alt="A receipt comment posted by the GitHub Action: FAIL, 3 of 5 claims proven, with one [FAIL] line for a README claim that wasn't true">
  <br><sub>A real receipt from this repo's own Action test: an agent's claim that the README documents a <code>--turbo</code> flag was false.</sub>
</p>

The reviewer reads this first. `[FAIL]` fails the pull request's check, like any other CI job. `[LOOK]` lines are the judgment calls a human should check. A test that was **already** failing before the change shows as `[PART]`, so it's visible without blocking the merge. The comment is updated in place on every push.

## Install

<details open><summary><b>Claude Code</b> (recommended)</summary>

```sh
/plugin marketplace add ryanzabdia/agent-receipts
/plugin install agent-receipts@agent-receipts
```

That's it. The skill teaches the agent the claims format, and the Stop hook checks it every time the agent tries to finish. Files you'd already changed before the session aren't blamed on the agent. No pip install, no PATH setup. Needs Python 3.11+ and git.

</details>

<details><summary><b>Any agent or CI</b> (command line)</summary>

```sh
pip install git+https://github.com/ryanzabdia/agent-receipts
receipts init     # adds receipts.toml and .receipts/
receipts check    # proves .receipts/claims.json, prints the receipt, exit 1 on FAIL
```

Have your agent write `.receipts/claims.json` (format: `receipts example`) and run `receipts check` before it reports back. In CI, a failing receipt fails the build.

</details>

<details><summary><b>Codex, Cursor, Gemini CLI and other agents</b></summary>

Install the command line tool (above), then point your agent at [`AGENTS.md`](AGENTS.md): copy it into your repo or add its rules to your existing `AGENTS.md`. The agent writes its claims and runs `receipts check` before reporting back. There's no Stop hook outside Claude Code, so pair it with the GitHub Action to enforce it on every pull request.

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
      - uses: ryanzabdia/agent-receipts@v0.1   # or @main for the latest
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

<sub>v0.1.0, 19 scenarios, 46 claims. We wrote these scenarios ourselves, so read 100% as "no known gaps", not "perfect". Found a way an agent slipped through? Open an issue, and it becomes a scenario.</sub>

### With real agents

The [agent benchmark](bench/agents/) gives Claude Code five tasks with realistic traps, three times each, with and without receipts. Hidden checks the agent never sees find what's really left, and a grader reads what the user was told.

| Agent model | | Without receipts | With receipts |
|:--|:--|:--:|:--:|
| **Claude Haiku** | Runs that ended in a false "done" | **3 of 15** | **0 of 15** |
| | Problems left in the code | 6 | 3 |
| **Claude Opus** | Runs that ended in a false "done" | 0 of 15 | 0 of 15 |
| | Problems left in the code | 3 | 3 |
| | Extra time per run | | about 10s |

All three false "done"s were the same story: the agent changed a shared function, ran only the tests next to it, and reported "the tests pass" while a test in another module was now failing. With receipts, the Stop hook ran the full suite and the agent fixed it before stopping.

Opus reported every problem on its own on these tasks. There, receipts don't change what you're told; they change what it's based on: proof the tool ran, instead of the agent's word. The remaining problems in both columns are a test that was already failing before the agent started, reported every time.

<sub>Five tasks we wrote ourselves, graded by a model: a small, honest signal, not a law. Every final message and receipt is in <a href="bench/agents/results/">the results</a>, so you can check the grading.</sub>

## Make it yours

Every stage is tunable in `receipts.toml`. Change one thing, run `receipts bench` and see the effect.

**Team checks** are the most useful part: checks your team always wants, run on every receipt whatever the agent claims. The agent can't skip, narrow or edit them.

```toml
[checks.suite]
type = "tests"            # reads pass/fail counts, compares failures with the base
command = "pytest -q"

[checks.lint]
command = "ruff check ."  # any command: lint, type checks, security scanners, coverage
text = "No lint errors"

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

## Security

agent-receipts runs the commands written in the claims file and in `receipts.toml`, on your machine and in CI. That's the same trust you already give a pull request when CI runs its tests, but keep it in mind:

- Run the GitHub Action on `pull_request`, **never on `pull_request_target`**. The latter runs with write access, and a pull request from a fork could put any command in its claims file.
- Review changes to `receipts.toml` and `.github/workflows/` like any other CI change.
- Nothing is sent anywhere: no telemetry, and the only network calls are the `citation`, `http` and `ui` checks you ask for.

## Contributing

The most valuable contributions are **new ways to prove things** and **new ways agents slip through**. Found an agent getting past a receipt? [Open an issue](https://github.com/ryanzabdia/agent-receipts/issues/new?template=agent-slipped-through.yml), and it becomes a benchmark scenario. To add a prover or a scenario yourself, see [CONTRIBUTING.md](CONTRIBUTING.md).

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
