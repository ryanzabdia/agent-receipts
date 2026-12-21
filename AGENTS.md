# agent-receipts: instructions for coding agents

This project uses agent-receipts. You are not done when you think you are done: you are done
when your claims are proven. This file is for agents without the Claude Code plugin (Codex,
Cursor, Gemini CLI, Aider and others). Claude Code users get the same rules from the plugin's skill.

## Before you report back

1. Write `.receipts/claims.json`: one entry per thing you claim you did.
2. Run `receipts check` (or `python -m agent_receipts check`). It runs every check itself.
3. Fix anything marked `[FAIL]` or `[PART]`, then run it again.
4. Keep `.receipts/claims.json` with the change. CI re-checks it on the pull request.
5. Don't restate the receipt in your own words. Show the receipt as printed, and mention only
   what it can't show, such as decisions you need from the user.

## The claims file

```json
{
  "task": "Fix login timeout",
  "claims": [
    {"id": "bug-fixed", "type": "bugfix", "text": "Login no longer times out after 5s",
     "command": "pytest tests/test_login.py::test_timeout -q", "test_files": ["tests/test_login.py"]},
    {"id": "suite", "type": "tests", "text": "Full test suite", "command": "pytest -q"},
    {"id": "scope", "type": "scope", "text": "Only auth code and tests changed",
     "allow": ["src/auth/**", "tests/**"]},
    {"id": "docs", "type": "file", "text": "README documents LOGIN_TIMEOUT",
     "path": "README.md", "contains": "LOGIN_TIMEOUT"},
    {"id": "default-ok", "type": "judgment", "text": "30s is a sensible default"}
  ]
}
```

`receipts schema` prints the full schema and `receipts example` a sample.

## Rules

- `bugfix`: the test must fail on the old code and pass on yours. List new test files in `test_files`.
- `tests`: run the **full** suite. Never skip or deselect tests. Tests that were already failing
  before your change are detected automatically and aren't blamed on you.
- `scope`: list every file you meant to change. Generated files (`__pycache__`, `node_modules`
  and similar) are ignored.
- `citation`: quote the exact words from the page.
- `judgment`: only for real judgment calls. It's shown to the human as `[LOOK]`.
- Claim what you did, not what you hoped.
