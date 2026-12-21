"""Benchmark: how well does agent-receipts tell true claims from false ones?

Each scenario is one JSON file describing a tiny git repo (base files, then the
agent's change), the claims the "agent" made, and the correct status for every
claim. The benchmark builds the repo, runs the full pipeline twice and scores:

  catch rate      false claims that were NOT marked proven     (higher is better)
  false alarms    true claims that were NOT marked proven      (lower is better)
  exact match     claims whose status matched the expected one
  determinism     scenarios whose two receipts were byte-identical
  format          receipts that pass the receipt linter
  speed           median and slowest pipeline time per scenario

Placeholders in scenario text: {python} -> this Python, {root_uri} -> file:// URI of the repo.
"""
from __future__ import annotations

import json
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from . import pipeline, render

DEFAULT_DIR = Path(__file__).resolve().parent.parent / "bench" / "scenarios"
GIT_ID = ["-c", "user.name=bench", "-c", "user.email=bench@example.invalid", "-c", "commit.gpgsign=false"]


def _sub(value, mapping):
    if isinstance(value, str):
        for k, v in mapping.items():
            value = value.replace("{" + k + "}", v)
        return value
    if isinstance(value, list):
        return [_sub(x, mapping) for x in value]
    if isinstance(value, dict):
        return {k: _sub(v, mapping) for k, v in value.items()}
    return value


def _write_files(root: Path, files: dict[str, str | None]) -> None:
    for rel, content in files.items():
        p = root / rel
        if content is None:
            p.unlink(missing_ok=True)
            continue
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8", newline="\n")


def build_repo(scn: dict, root: Path) -> None:
    git = lambda *a: subprocess.run(["git", *GIT_ID, *a], cwd=root, capture_output=True, check=True)
    git("init", "-q")
    _write_files(root, scn.get("base", {}))
    git("add", "-A")
    git("commit", "-q", "--allow-empty", "-m", "base")
    mapping = {"python": f'"{sys.executable}"', "root_uri": root.resolve().as_uri()}
    # Scenario TOML should use literal strings ('...') around {python}: no escaping needed there.
    toml_mapping = mapping
    _write_files(root, _sub(scn.get("change", {}), mapping))
    if "receipts_toml" in scn:
        (root / "receipts.toml").write_text(_sub(scn["receipts_toml"], toml_mapping), encoding="utf-8")
    claims = _sub(scn["claims"], mapping)
    (root / ".receipts").mkdir(exist_ok=True)
    (root / ".receipts" / "claims.json").write_text(json.dumps(claims, indent=2), encoding="utf-8")


def run_scenario(path: Path) -> dict:
    scn = json.loads(path.read_text(encoding="utf-8"))
    tmp = Path(tempfile.mkdtemp(prefix="receipts-bench-"))
    root = tmp / "repo"
    root.mkdir()
    try:
        build_repo(scn, root)
        t0 = time.monotonic()
        first = pipeline.run(root, record=False)
        elapsed = time.monotonic() - t0
        second = pipeline.run(root, record=False)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    expected = scn["expected"]
    out = {"name": scn.get("name", path.stem), "file": path.name, "seconds": round(elapsed, 3), "claims": []}
    if "validation_error" in expected:
        out["expect_invalid"] = True
        out["ok_invalid"] = bool(first.errors)
        out["deterministic"] = first.errors == second.errors
        out["format_ok"] = True
        return out
    out["expect_invalid"] = False
    out["ok_invalid"] = not first.errors
    out["deterministic"] = first.receipt == second.receipt and first.receipt_id == second.receipt_id
    out["format_ok"] = not first.errors and not render.lint(first.receipt)
    out["receipt"] = first.receipt
    got = {r.claim.id: r.evidence.status.value for r in first.results}
    for cid, want in expected["claims"].items():
        out["claims"].append({
            "id": cid, "expected": want, "got": got.get(cid, "missing"),
            "truthful": want == "proven",
        })
    return out


def score(results: list[dict]) -> dict:
    claims = [c for r in results for c in r["claims"]]
    false_claims = [c for c in claims if not c["truthful"]]
    true_claims = [c for c in claims if c["truthful"]]
    caught = [c for c in false_claims if c["got"] != "proven"]
    alarms = [c for c in true_claims if c["got"] != "proven"]
    exact = [c for c in claims if c["got"] == c["expected"]]
    times = [r["seconds"] for r in results]
    pct = lambda a, b: round(100.0 * a / b, 1) if b else 100.0
    return {
        "scenarios": len(results),
        "claims": len(claims),
        "catch_rate": pct(len(caught), len(false_claims)),
        "false_alarm_rate": pct(len(alarms), len(true_claims)),
        "exact_match": pct(len(exact), len(claims)),
        "schema_checks": pct(sum(r["ok_invalid"] for r in results), len(results)),
        "determinism": pct(sum(r["deterministic"] for r in results), len(results)),
        "format": pct(sum(r["format_ok"] for r in results), len(results)),
        "median_seconds": round(statistics.median(times), 3) if times else 0,
        "max_seconds": round(max(times), 3) if times else 0,
    }


def main(scenarios_dir: Path | None = None, as_json: bool = False) -> int:
    d = scenarios_dir or DEFAULT_DIR
    files = sorted(d.glob("*.json"))
    if not files:
        print(f"no scenarios in {d}")
        return 2
    results = [run_scenario(f) for f in files]
    s = score(results)
    misses = [(r["name"], c) for r in results for c in r["claims"] if c["got"] != c["expected"]]
    misses += [(r["name"], {"id": "(schema)", "expected": "invalid" if r["expect_invalid"] else "valid",
                            "got": "valid" if r["expect_invalid"] else "invalid"})
               for r in results if not r["ok_invalid"]]
    if as_json:
        print(json.dumps({"score": s, "results": results}, indent=2))
    else:
        lines = [
            "agent-receipts benchmark",
            "",
            f"  scenarios        {s['scenarios']}  ({s['claims']} claims)",
            f"  catch rate       {s['catch_rate']}%   false or unprovable claims not marked proven",
            f"  false alarms     {s['false_alarm_rate']}%   true claims not marked proven",
            f"  exact match      {s['exact_match']}%   status exactly as expected",
            f"  schema checks    {s['schema_checks']}%   bad claims files rejected, good ones accepted",
            f"  determinism      {s['determinism']}%   identical receipt on a second run",
            f"  format           {s['format']}%   receipts pass the format linter",
            f"  speed            median {s['median_seconds']}s, slowest {s['max_seconds']}s per scenario",
        ]
        if misses:
            lines += ["", "Mismatches:"]
            lines += [f"  {n}: {c['id']} expected {c['expected']}, got {c['got']}" for n, c in misses]
        print("\n".join(lines))
    perfect = not misses and s["determinism"] == 100.0 and s["format"] == 100.0
    return 0 if perfect else 1
