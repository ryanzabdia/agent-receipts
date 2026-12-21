"""Provers for code: tests, commands, bug fixes and change scope."""
from __future__ import annotations

import fnmatch
import shutil
import tempfile
from pathlib import Path

from .. import gitutil
from ..models import Claim, Evidence, Status
from . import Context, RunResult, excluded_counts, failing_tests, prover, run_command, tail, test_counts


def _timeout(claim: Claim, ctx: Context) -> int:
    return int(claim.params.get("timeout", ctx.config.command_timeout))


def run_on_base(ctx: Context, cmd: str, timeout: int, copy_files: list[str] = ()) -> RunResult | str:
    """Run `cmd` on a clean checkout of the base, optionally with some current files copied in.

    Returns the result, or a short reason why the base couldn't be used.
    """
    if not gitutil.is_repo(ctx.root):
        return "not a git repo"
    if not gitutil.ref_exists(ctx.root, ctx.base):
        return f"base '{ctx.base}' not found"
    tmp = Path(tempfile.mkdtemp(prefix="receipts-base-"))
    wt = tmp / "base"
    try:
        if not gitutil.add_worktree(ctx.root, wt, ctx.base):
            return "couldn't check out the base"
        for rel in copy_files:
            src = ctx.root / rel
            if src.is_file():
                (wt / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, wt / rel)
        return run_command(cmd, wt, timeout)
    finally:
        gitutil.remove_worktree(ctx.root, wt)
        shutil.rmtree(tmp, ignore_errors=True)


def _more(items: list[str]) -> str:
    return items[0] + (f" +{len(items) - 1} more" if len(items) > 1 else "")


@prover("tests")
def prove_tests(claim: Claim, ctx: Context) -> Evidence:
    cmd = claim.params["command"]
    expect = int(claim.params.get("expect_exit", 0))
    timeout = _timeout(claim, ctx)
    r = run_command(cmd, ctx.root, timeout)
    log = tail(r.output, ctx.config.log_tail_lines)
    details = {"command": cmd, "exit_code": r.exit_code, "expect_exit": expect}
    if r.exit_code is None:
        return Evidence(Status.FAILED, f"timed out after {timeout}s", details, log, r.duration_s)
    counts = test_counts(r.output)
    if counts:
        details["passed"], details["failed"] = counts
        summary = f"{counts[0]} passed, {counts[1]} failed"
    else:
        summary = f"exit {r.exit_code}"
    if r.exit_code != expect or (counts and counts[1] > 0):
        return _compare_with_base(claim, ctx, r, summary, details, log)
    if counts and counts[0] == 0:
        return Evidence(Status.PARTIAL, "exit ok but 0 tests ran", details, log, r.duration_s)
    excluded = excluded_counts(r.output)
    if excluded:
        details["excluded"] = excluded
        left_out = ", ".join(f"{n} {kind}" for kind, n in excluded.items())
        return Evidence(Status.PARTIAL, f"{summary}, but {left_out}", details, log, r.duration_s)
    if not counts:
        return Evidence(Status.PROVEN, f"exit {r.exit_code}, no test counts found", details, log, r.duration_s)
    return Evidence(Status.PROVEN, summary, details, log, r.duration_s)


def _compare_with_base(claim: Claim, ctx: Context, r: RunResult, summary: str, details: dict, log: str) -> Evidence:
    """Some tests fail. Were they already failing before the change (baseline), or did the change break them?"""
    if r.exit_code != int(claim.params.get("expect_exit", 0)) and not details.get("failed"):
        summary = f"{summary} (exit {r.exit_code})"
    now = failing_tests(r.output)
    details["failing_now"] = sorted(now)
    if not now:
        return Evidence(Status.FAILED, summary, details, log, r.duration_s)
    base = run_on_base(ctx, claim.params["command"], _timeout(claim, ctx))
    if isinstance(base, str):
        details["baseline"] = base
        return Evidence(Status.FAILED, f"{summary}; no baseline ({base})", details, log, r.duration_s)
    before = failing_tests(base.output)
    new = sorted(now - before)
    details["failing_before"] = sorted(before)
    details["new_failures"] = new
    n = ctx.config.log_tail_lines
    log = f"{log}\n--- BASELINE (same command on base {ctx.base}) ---\n{tail(base.output, n)}"
    dur = r.duration_s + base.duration_s
    if new:
        return Evidence(Status.FAILED, f"{summary}: new failure {_more(new)}", details, log, dur)
    already = "all already failing" if len(now) > 1 else "already failing"
    return Evidence(Status.PARTIAL, f"{summary}, {already} before this change", details, log, dur)


@prover("command")
def prove_command(claim: Claim, ctx: Context) -> Evidence:
    cmd = claim.params["command"]
    expect = int(claim.params.get("expect_exit", 0))
    needle = claim.params.get("contains")
    r = run_command(cmd, ctx.root, _timeout(claim, ctx))
    log = tail(r.output, ctx.config.log_tail_lines)
    details = {"command": cmd, "exit_code": r.exit_code, "expect_exit": expect}
    if r.exit_code is None:
        return Evidence(Status.FAILED, f"timed out after {_timeout(claim, ctx)}s", details, log, r.duration_s)
    if r.exit_code != expect:
        return Evidence(Status.FAILED, f"exit {r.exit_code}, expected {expect}", details, log, r.duration_s)
    if needle is not None:
        found = needle in r.output
        details["contains_found"] = found
        if not found:
            return Evidence(Status.FAILED, "expected text missing from output", details, log, r.duration_s)
        return Evidence(Status.PROVEN, f"exit {r.exit_code}, expected text found", details, log, r.duration_s)
    return Evidence(Status.PROVEN, f"exit {r.exit_code}", details, log, r.duration_s)


@prover("bugfix")
def prove_bugfix(claim: Claim, ctx: Context) -> Evidence:
    """A fix is proven only if the repro fails on the base and passes on the change."""
    cmd = claim.params["command"]
    test_files = claim.params.get("test_files", [])
    timeout = _timeout(claim, ctx)
    details: dict = {"command": cmd, "base": ctx.base, "test_files": test_files}
    before = run_on_base(ctx, cmd, timeout, test_files)
    if isinstance(before, str):
        return Evidence(Status.SKIPPED, f"can't check the base: {before}", details)
    after = run_command(cmd, ctx.root, timeout)

    details["before_exit"] = before.exit_code
    details["after_exit"] = after.exit_code
    n = ctx.config.log_tail_lines
    log = f"--- BEFORE (base {ctx.base}) ---\n{tail(before.output, n)}\n--- AFTER (working tree) ---\n{tail(after.output, n)}"
    dur = before.duration_s + after.duration_s
    if after.exit_code != 0:
        return Evidence(Status.FAILED, "repro still fails after the change", details, log, dur)
    if before.exit_code == 0:
        return Evidence(Status.PARTIAL, "repro passes even without the fix", details, log, dur)
    return Evidence(Status.PROVEN, "fails before change, passes after", details, log, dur)


def _n(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


def _matches(path: str, patterns: list[str]) -> bool:
    for pat in patterns:
        pat = pat.replace("\\", "/")
        if fnmatch.fnmatchcase(path, pat) or fnmatch.fnmatchcase(path, pat.replace("**/", "")):
            return True
        if pat.endswith("/**") and path.startswith(pat[:-3] + "/"):
            return True
    return False


@prover("scope")
def prove_scope(claim: Claim, ctx: Context) -> Evidence:
    allow = claim.params["allow"]
    max_files = claim.params.get("max_files")
    details: dict = {"allow": allow, "base": ctx.base}
    if not gitutil.is_repo(ctx.root):
        return Evidence(Status.SKIPPED, "not a git repo", details)
    changed = gitutil.agent_changed_files(ctx.root, ctx.base, ctx.config.receipts_dir)
    outside = [f for f in changed if not _matches(f, allow)]
    details["changed"] = changed
    details["outside"] = outside
    log = "\n".join(("  " if f not in outside else "! ") + f for f in changed) or "(no changes)"
    n = len(changed)
    if outside:
        shown = ", ".join(outside[:3]) + (f" +{len(outside) - 3} more" if len(outside) > 3 else "")
        return Evidence(Status.FAILED, f"{_n(len(outside), 'file')} outside scope: {shown}", details, log)
    if max_files is not None and n > max_files:
        return Evidence(Status.FAILED, f"{n} files changed, limit {max_files}", details, log)
    if n == 0:
        return Evidence(Status.PARTIAL, "no changed files found", details, log)
    return Evidence(Status.PROVEN, f"{_n(n, 'file')} changed, all in scope", details, log)
