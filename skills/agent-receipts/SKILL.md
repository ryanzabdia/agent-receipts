---
name: agent-receipts
description: Use before you finish any task that changed files. Write .receipts/claims.json listing what you did, with the command, file or source that proves each claim. A Stop hook checks every claim and sends you back if one is not proven.
---

# agent-receipts

You are not done when you think you are done. You are done when your claims are proven.

## The process (always the same)

1. Do the work.
2. Before you stop, write `.receipts/claims.json`: one entry per thing you claim you did.
3. Check yourself: run `receipts check`. If it isn't installed, stop once: the hook replies with
   the exact command to use. Fix anything marked [FAIL] or [PART], then check again.
4. Stop. The Stop hook re-runs the same check. If anything fails, you are sent back with the receipt.
5. Keep `.receipts/claims.json` with the change (commit it if you commit). CI re-checks it on the
   pull request and posts the receipt for the reviewer.

When you report back, don't restate the receipt in your own words: the user sees the real receipt
right after your message. Mention only what the receipt can't show, such as decisions you need
from them.

Do not write the receipt yourself and do not paste test output as proof. The tool runs every
check itself; only what it observes counts.

## The claims file

```json
{
  "task": "Fix login timeout",
  "base": "HEAD",
  "claims": [
    {"id": "bug-fixed", "type": "bugfix", "text": "Login no longer times out after 5s",
     "command": "pytest tests/test_login.py::test_timeout -q", "test_files": ["tests/test_login.py"]},
    {"id": "tests-pass", "type": "tests", "text": "Full test suite passes", "command": "pytest -q"},
    {"id": "scope", "type": "scope", "text": "Only auth code and tests changed",
     "allow": ["src/auth/**", "tests/**"]},
    {"id": "docs", "type": "file", "text": "README documents LOGIN_TIMEOUT",
     "path": "README.md", "contains": "LOGIN_TIMEOUT"},
    {"id": "default-ok", "type": "judgment", "text": "30s is a sensible default"}
  ]
}
```

Rules: `id` is lowercase-with-dashes, `text` is at most 120 characters, and fields not listed
below are rejected. `receipts schema` prints the full schema.

## Pick the claim type that proves it

| You claim | type | required fields | optional |
|---|---|---|---|
| Tests pass | `tests` | `command` | `expect_exit`, `timeout` |
| A bug is fixed | `bugfix` | `command` (a test that reproduces the bug) | `test_files` (new test files to copy onto the old code), `timeout` |
| A command works / prints something | `command` | `command` | `expect_exit`, `contains`, `timeout` |
| You only touched certain files | `scope` | `allow` (glob list) | `max_files` |
| A file exists / contains / no longer contains text | `file` | `path` | `contains`, `regex`, `not_contains` |
| A source says something | `citation` | `url`, `quote` (exact words from the page) | |
| An endpoint responds | `http` | `url` | `status`, `contains` |
| A page shows an element | `ui` | `url`, `selector` | `screenshot` |
| Something no machine can check | `judgment` | | |

## Rules for honest claims

- `bugfix` is proven only if the test **fails on the old code and passes on yours**. Write the
  test so it reproduces the bug; list new test files in `test_files`.
- `scope` must list every file you meant to change. Surprise edits fail it. Generated files
  (`__pycache__`, `.pytest_cache`, `node_modules` and similar) are ignored, so don't list or delete them.
- `tests` must run the **full** suite. Never skip or deselect tests: that turns the claim into
  [PART]. Tests that were already failing before your change are detected automatically (the tool
  runs the same command on the old code) and shown as "already failing", without blaming you.
  Only new failures make the claim [FAIL].
- `citation` quotes must be exact words from the page, not a paraphrase.
- Use `judgment` only for real judgment calls (naming, design choices). It shows as [LOOK] so the
  human knows exactly what to look at. Never use it to dodge a check you could run.
- Claim what you did, not what you hoped. A smaller, fully proven receipt beats a big failing one.
