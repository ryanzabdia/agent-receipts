# Contributing

Thanks for helping. The two most valuable contributions are **new ways agents slip through** and
**new ways to prove things**.

## Found a way an agent slipped through?

Open an issue with the "An agent slipped through" template: what the agent claimed, what was
actually true, and the receipt it got. Every confirmed report becomes a benchmark scenario, so the
same trick is caught forever after.

## Add a benchmark scenario

A scenario is one JSON file in `bench/scenarios/`:

```json
{
  "name": "20-your-scenario",
  "description": "What the agent did and why it should (or shouldn't) be caught.",
  "base": {"calc.py": "file contents before the agent's change"},
  "change": {"calc.py": "file contents after the agent's change"},
  "claims": {"task": "...", "claims": [ ... what the agent claimed ... ]},
  "expected": {"claims": {"claim-id": "failed"}}
}
```

`{python}` is replaced with the Python running the benchmark. In `receipts_toml`, write it inside
single-quoted TOML strings (`command = '{python} test.py'`). `{root_uri}` is the scenario repo as a
`file://` URL, for citation and ui checks.

## Add a prover

1. Write a function in `agent_receipts/provers/` decorated with `@prover("your-type")`. It takes
   `(claim, ctx)` and returns `Evidence(status, summary, details, log)`.
2. Keep it deterministic: the same input must give the same status and summary.
3. Add the type's required and optional fields to `CLAIM_TYPES` in `agent_receipts/claims.py`.
4. Add a label in `agent_receipts/render.py` and at least one scenario that proves and one that fails.

## Before you open a pull request

```sh
pip install -e ".[dev]"
python -m pytest -q
python -m agent_receipts bench
```

Both must stay at 100%. Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/)
(`feat(provers): ...`, `fix(hook): ...`, `docs: ...`).
