import json
import subprocess
import sys
from pathlib import Path

import pytest

from agent_receipts import claims, hook, ledger, pipeline, render
from agent_receipts.bench import DEFAULT_DIR, run_scenario

GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]


def make_repo(tmp_path: Path, files: dict[str, str]) -> Path:
    subprocess.run([*GIT, "init", "-q"], cwd=tmp_path, check=True)
    for rel, text in files.items():
        (tmp_path / rel).write_text(text, encoding="utf-8")
    subprocess.run([*GIT, "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run([*GIT, "commit", "-q", "--allow-empty", "-m", "base"], cwd=tmp_path, check=True)
    return tmp_path


def write_claims(root: Path, data: dict) -> None:
    (root / ".receipts").mkdir(exist_ok=True)
    (root / ".receipts" / "claims.json").write_text(json.dumps(data), encoding="utf-8")


# ---- schema ---------------------------------------------------------------

def test_schema_accepts_example():
    from agent_receipts.cli import EXAMPLE
    assert claims.validate(EXAMPLE) == []


@pytest.mark.parametrize("bad, fragment", [
    ({"claims": [{"id": "a", "type": "judgment", "text": "x"}]}, "'task'"),
    ({"task": "t", "claims": []}, "non-empty list"),
    ({"task": "t", "claims": [{"id": "a", "type": "nope", "text": "x"}]}, "unknown type"),
    ({"task": "t", "claims": [{"id": "a", "type": "tests", "text": "x"}]}, "requires 'command'"),
    ({"task": "t", "claims": [{"id": "a", "type": "judgment", "text": "x", "extra": 1}]}, "not allowed"),
    ({"task": "t", "claims": [{"id": "A B", "type": "judgment", "text": "x"}]}, "'id'"),
    ({"task": "t", "extra": 1, "claims": [{"id": "a", "type": "judgment", "text": "x"}]}, "unknown top-level"),
    ({"task": "t", "claims": [{"id": "a", "type": "judgment", "text": "x"},
                              {"id": "a", "type": "judgment", "text": "y"}]}, "duplicate"),
])
def test_schema_rejects(bad, fragment):
    errs = claims.validate(bad)
    assert any(fragment in e for e in errs), errs


def test_json_schema_covers_every_type():
    schema = claims.json_schema()
    types = {v["properties"]["type"]["const"] for v in schema["properties"]["claims"]["items"]["oneOf"]}
    assert types == set(claims.CLAIM_TYPES)


# ---- receipt format -------------------------------------------------------

def test_receipt_is_deterministic_and_lints(tmp_path):
    root = make_repo(tmp_path, {"a.txt": "hello\n"})
    write_claims(root, {"task": "t", "claims": [
        {"id": "a", "type": "file", "text": "a.txt says hello", "path": "a.txt", "contains": "hello"},
        {"id": "b", "type": "judgment", "text": "Nice"}]})
    r1 = pipeline.run(root, record=False)
    r2 = pipeline.run(root, record=False)
    assert r1.receipt == r2.receipt
    assert render.lint(r1.receipt) == []
    assert r1.verdict.value == "REVIEW"


def test_lint_catches_free_form_text():
    assert render.lint("Everything works, trust me!\n")


def test_long_text_is_truncated_not_wrapped():
    assert len(render.fit("x" * 200, 44)) == 44


# ---- ledger ---------------------------------------------------------------

def test_ledger_detects_tampering(tmp_path):
    path = tmp_path / "ledger.jsonl"
    ledger.append(path, {"receipt": "a", "verdict": "PASS"})
    ledger.append(path, {"receipt": "b", "verdict": "FAIL"})
    assert ledger.verify(path) == []
    lines = path.read_text().splitlines()
    lines[1] = lines[1].replace('"FAIL"', '"PASS"')
    path.write_text("\n".join(lines) + "\n")
    assert ledger.verify(path)


def test_recorded_run_writes_evidence_and_ledger(tmp_path):
    root = make_repo(tmp_path, {"a.txt": "x\n"})
    write_claims(root, {"task": "t", "claims": [{"id": "a", "type": "file", "text": "a exists", "path": "a.txt"}]})
    r = pipeline.run(root)
    assert r.evidence_path and r.evidence_path.exists()
    assert (root / ".receipts" / "latest.md").read_text(encoding="utf-8") == r.receipt
    assert ledger.verify(root / ".receipts" / "ledger.jsonl") == []


# ---- provers --------------------------------------------------------------

def test_file_path_cannot_escape_project(tmp_path):
    root = make_repo(tmp_path, {"a.txt": "x\n"})
    write_claims(root, {"task": "t", "claims": [{"id": "a", "type": "file", "text": "x", "path": "../secret"}]})
    assert pipeline.run(root, record=False).results[0].evidence.status.value == "failed"


def test_crashing_prover_fails_not_passes(tmp_path, monkeypatch):
    from agent_receipts import provers
    root = make_repo(tmp_path, {"a.txt": "x\n"})
    write_claims(root, {"task": "t", "claims": [{"id": "a", "type": "file", "text": "x", "path": "a.txt"}]})
    monkeypatch.setitem(provers.REGISTRY, "file", lambda c, ctx: 1 / 0)
    assert pipeline.run(root, record=False).results[0].evidence.status.value == "failed"


def test_test_counts():
    from agent_receipts.provers import test_counts
    assert test_counts("==== 3 failed, 139 passed in 8.2s ====") == (139, 3)
    assert test_counts("Tests:       2 failed, 140 passed, 142 total") == (140, 2)
    assert test_counts("test result: ok. 12 passed; 0 failed; 0 ignored") == (12, 0)
    assert test_counts("nothing here") is None


def test_excluded_counts():
    from agent_receipts.provers import excluded_counts
    assert excluded_counts("3 passed, 1 deselected in 0.02s") == {"deselected": 1}
    assert excluded_counts("5 passed, 2 skipped, 1 xfailed in 1s") == {"skipped": 2, "xfailed": 1}
    assert excluded_counts("Tests:       1 skipped, 140 passed, 141 total") == {"skipped": 1}
    assert excluded_counts("test result: ok. 4 passed; 0 failed; 0 ignored; 0 filtered out") == {}
    assert excluded_counts("12 passed in 0.5s") == {}


def test_generated_files_are_not_changes():
    from agent_receipts.gitutil import is_generated
    assert is_generated("shop/__pycache__/pricing.cpython-312.pyc")
    assert is_generated(".pytest_cache/v/cache/nodeids")
    assert is_generated("web/node_modules/x/index.js")
    assert not is_generated("shop/pricing.py")
    assert not is_generated("docs/coverage.md")


def test_long_task_names_are_accepted():
    assert claims.validate({"task": "x" * 150, "claims": [{"id": "a", "type": "judgment", "text": "y"}]}) == []


def test_hook_block_tells_agent_how_to_self_check(tmp_path):
    root = make_repo(tmp_path, {"a.txt": "x\n"})
    (root / "a.txt").write_text("y\n")
    reason = hook.decide({"session_id": "s"}, root)["reason"]
    assert "Check yourself before stopping again:" in reason and " check" in reason


# ---- hook -----------------------------------------------------------------

def test_hook_allows_when_nothing_changed(tmp_path):
    root = make_repo(tmp_path, {"a.txt": "x\n"})
    assert hook.decide({"session_id": "s"}, root) == {}


def test_hook_blocks_changes_without_claims_then_gives_up(tmp_path):
    root = make_repo(tmp_path, {"a.txt": "x\n"})
    (root / "a.txt").write_text("y\n")
    answers = [hook.decide({"session_id": "s"}, root) for _ in range(6)]
    assert all(a.get("decision") == "block" for a in answers[:5])
    assert "decision" not in answers[5] and "NOT proven" in answers[5]["systemMessage"]


def test_hook_passes_proven_work_and_skips_rechecks(tmp_path):
    root = make_repo(tmp_path, {"a.txt": "x\n"})
    (root / "a.txt").write_text("y\n")
    (root / "receipts.toml").write_text("[policy]\nrequire_when_changed = []\n")
    write_claims(root, {"task": "t", "claims": [
        {"id": "a", "type": "file", "text": "a says y", "path": "a.txt", "contains": "y"}]})
    first = hook.decide({"session_id": "s"}, root)
    assert "decision" not in first and "RECEIPT" in first["systemMessage"]
    assert hook.decide({"session_id": "s"}, root) == {}  # unchanged: no re-run
    (root / "a.txt").write_text("z\n")
    assert hook.decide({"session_id": "s"}, root)["decision"] == "block"  # new work, stale claims


def test_hook_blocks_failed_claims(tmp_path):
    root = make_repo(tmp_path, {"a.txt": "x\n"})
    (root / "a.txt").write_text("y\n")
    (root / "receipts.toml").write_text("[policy]\nrequire_when_changed = []\n")
    write_claims(root, {"task": "t", "claims": [
        {"id": "a", "type": "file", "text": "a says hi", "path": "a.txt", "contains": "hi"}]})
    out = hook.decide({"session_id": "s"}, root)
    assert out["decision"] == "block" and "[FAIL]" in out["reason"]


# ---- benchmark ------------------------------------------------------------

@pytest.mark.parametrize("scenario", sorted(DEFAULT_DIR.glob("*.json")), ids=lambda p: p.stem)
def test_benchmark_scenario(scenario):
    r = run_scenario(scenario)
    assert r["ok_invalid"] and r["deterministic"] and r["format_ok"]
    for c in r["claims"]:
        assert c["got"] == c["expected"], c


def test_cli_runs_as_module(tmp_path):
    out = subprocess.run([sys.executable, "-m", "agent_receipts", "schema"], capture_output=True, text=True,
                         cwd=Path(__file__).resolve().parent.parent)
    assert out.returncode == 0 and '"claims"' in out.stdout


# ---- pull requests ----------------------------------------------------------

def test_failing_test_names():
    from agent_receipts.provers import failing_tests
    assert failing_tests("FAILED tests/t.py::test_a - assert 1 == 2\nERROR tests/t.py::test_b") == {
        "tests/t.py::test_a", "tests/t.py::test_b"}
    assert failing_tests("test calc::adds ... FAILED") == {"calc::adds"}
    assert failing_tests("--- FAIL: TestFoo (0.00s)") == {"TestFoo"}
    assert failing_tests("  ✕ adds numbers (3 ms)") == {"adds numbers"}
    assert failing_tests("12 passed") == set()


def test_markdown_receipt(tmp_path):
    root = make_repo(tmp_path, {"a.txt": "x | y\n"})
    write_claims(root, {"task": "t", "claims": [
        {"id": "a", "type": "file", "text": "a has a | pipe", "path": "a.txt", "contains": "|"},
        {"id": "b", "type": "judgment", "text": "Nice"}]})
    r = pipeline.run(root, record=False)
    md = render.render_markdown(r.claims_file.task, r.results, r.receipt_id)
    assert md.startswith(render.MARKER)
    assert "**REVIEW**" in md and "| `[ OK ]` File | a has a \\| pipe |" in md
    assert md == render.render_markdown(r.claims_file.task, r.results, r.receipt_id)


def test_base_override_checks_committed_changes(tmp_path):
    root = make_repo(tmp_path, {"a.txt": "x\n"})
    base = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True).stdout.strip()
    (root / "a.txt").write_text("y\n")
    (root / "b.txt").write_text("surprise\n")
    subprocess.run([*GIT, "add", "-A"], cwd=root, check=True)
    subprocess.run([*GIT, "commit", "-q", "-m", "change"], cwd=root, check=True)
    write_claims(root, {"task": "t", "claims": [{"id": "s", "type": "scope", "text": "Only a", "allow": ["a.txt"]}]})
    assert pipeline.run(root, record=False).results[0].evidence.status.value == "partial"  # vs HEAD: nothing changed
    r = pipeline.run(root, record=False, base=base)
    assert r.results[0].evidence.status.value == "failed" and "b.txt" in r.results[0].evidence.summary


def test_cli_fail_on_review(tmp_path):
    from agent_receipts.cli import main
    root = make_repo(tmp_path, {"a.txt": "x\n"})
    write_claims(root, {"task": "t", "claims": [{"id": "b", "type": "judgment", "text": "Nice"}]})
    out = tmp_path / "r.md"
    assert main(["check", "--root", str(root), "--no-record", "--format", "markdown", "--output", str(out)]) == 0
    assert out.read_text(encoding="utf-8").startswith(render.MARKER)
    assert main(["check", "--root", str(root), "--no-record", "--fail-on", "review", "--output", str(out)]) == 1


def test_shorten_cuts_at_word_boundary():
    assert render.shorten("Fix percentage discount charging the discount amount instead of the total", 40) == \
        "Fix percentage discount charging the..."


# ---- team checks ------------------------------------------------------------

def test_team_checks_always_run_and_are_labelled(tmp_path):
    root = make_repo(tmp_path, {"a.txt": "x\n"})
    (root / "receipts.toml").write_text(
        '[policy]\nrequire_when_changed = []\n\n[checks.hello]\ncommand = "echo hello"\ncontains = "hello"\n')
    write_claims(root, {"task": "t", "claims": [{"id": "b", "type": "judgment", "text": "Nice"}]})
    r = pipeline.run(root, record=False)
    team = [x for x in r.results if x.claim.team]
    assert len(team) == 1 and team[0].evidence.status.value == "proven"
    assert "Team check" in r.receipt


def test_invalid_team_check_is_reported(tmp_path):
    from agent_receipts.cli import main
    root = make_repo(tmp_path, {"a.txt": "x\n"})
    (root / "receipts.toml").write_text('[checks.Bad_Name]\ncommand = "x"\n\n[checks.ok]\ntype = "nope"\n')
    write_claims(root, {"task": "t", "claims": [{"id": "b", "type": "judgment", "text": "Nice"}]})
    r = pipeline.run(root, record=False)
    assert any("Bad_Name" in e for e in r.errors) and any("type must be" in e for e in r.errors)
    assert main(["check", "--root", str(root), "--no-record"]) == 3


# ---- ui (needs the optional playwright extra) --------------------------------

def test_ui_check_finds_element_and_saves_screenshot(tmp_path):
    pytest.importorskip("playwright")
    root = make_repo(tmp_path, {"page.html": '<html><body><button id="buy">Buy</button></body></html>\n'})
    url = (root / "page.html").resolve().as_uri()
    write_claims(root, {"task": "t", "claims": [
        {"id": "buy", "type": "ui", "text": "Buy button shows", "url": url, "selector": "#buy"},
        {"id": "gone", "type": "ui", "text": "Cart link shows", "url": url, "selector": "#cart", "screenshot": False}]})
    r = pipeline.run(root)
    by_id = {x.claim.id: x.evidence for x in r.results}
    assert by_id["buy"].status.value == "proven", by_id["buy"].summary
    assert by_id["gone"].status.value == "failed"
    assert (root / ".receipts" / "evidence" / "buy.png").is_file()


# ---- files changed before the session -----------------------------------------

def test_preexisting_changes_are_not_blamed_on_the_agent(tmp_path):
    import io, json as _json
    from agent_receipts import hook
    root = make_repo(tmp_path, {"a.txt": "x\n"})
    (root / "notes.txt").write_text("my own scratch file\n")         # untracked before the session
    (root / "a.txt").write_text("edited by the user\n")              # dirty before the session
    stdin = sys.stdin
    try:
        sys.stdin = io.StringIO(_json.dumps({"cwd": str(root), "source": "startup"}))
        hook.main_session_start()
    finally:
        sys.stdin = stdin
    (root / "b.txt").write_text("the agent's change\n")
    write_claims(root, {"task": "t", "claims": [{"id": "s", "type": "scope", "text": "Only b", "allow": ["b.txt"]}]})
    assert pipeline.run(root, record=False).results[0].evidence.status.value == "proven"
    (root / "notes.txt").write_text("the agent touched this too\n")  # now it is the agent's change
    r = pipeline.run(root, record=False).results[0].evidence
    assert r.status.value == "failed" and "notes.txt" in r.summary


def test_session_start_on_clean_repo_writes_nothing(tmp_path):
    root = make_repo(tmp_path, {"a.txt": "x\n"})
    from agent_receipts import gitutil
    assert gitutil.snapshot_preexisting(root) == [] and not (root / ".receipts").exists()
