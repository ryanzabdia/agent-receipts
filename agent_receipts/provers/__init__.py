"""Prover registry.

A prover is a function (claim, ctx) -> Evidence registered for one claim type.
To add proof for a new field, add a module here with a function decorated by
@prover("your-type") and add the type's fields to claims.CLAIM_TYPES.
"""
from __future__ import annotations

import os
import re
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from ..config import Config
from ..models import Claim, Evidence

ProverFn = Callable[[Claim, "Context"], Evidence]
REGISTRY: dict[str, ProverFn] = {}


def prover(claim_type: str):
    def wrap(fn: ProverFn) -> ProverFn:
        REGISTRY[claim_type] = fn
        return fn
    return wrap


@dataclass
class Context:
    root: Path
    base: str
    config: Config
    evidence_dir: Path


@dataclass
class RunResult:
    exit_code: int | None  # None means timed out
    output: str
    duration_s: float


def run_command(command: str, cwd: Path, timeout: int) -> RunResult:
    env = dict(os.environ, PYTHONIOENCODING="utf-8", NO_COLOR="1", FORCE_COLOR="0", PYTHONDONTWRITEBYTECODE="1")
    start = time.monotonic()
    kwargs: dict = {}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    p = subprocess.Popen(
        command, shell=True, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace", env=env, **kwargs,
    )
    try:
        out, _ = p.communicate(timeout=timeout)
        return RunResult(p.returncode, out or "", time.monotonic() - start)
    except subprocess.TimeoutExpired:
        _kill_tree(p)
        try:
            out, _ = p.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            out = ""
        return RunResult(None, out or "", time.monotonic() - start)


def _kill_tree(p: subprocess.Popen) -> None:
    """Kill the shell and everything it started, so a timeout really ends the command."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
    else:
        import signal
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    p.kill()


def tail(text: str, lines: int) -> str:
    parts = text.splitlines()
    if len(parts) <= lines:
        return text
    return f"... ({len(parts) - lines} earlier lines omitted)\n" + "\n".join(parts[-lines:])


_PATTERNS = [
    # pytest: "3 failed, 139 passed in 8.21s"
    (re.compile(r"(\d+) passed"), re.compile(r"(\d+) failed")),
    # jest / vitest: "Tests:       2 failed, 140 passed, 142 total"
    (re.compile(r"Tests:.*?(\d+) passed"), re.compile(r"Tests:.*?(\d+) failed")),
    # cargo: "test result: ok. 12 passed; 0 failed"
    (re.compile(r"test result: \w+\. (\d+) passed"), re.compile(r"(\d+) failed;")),
]


def test_counts(output: str) -> tuple[int, int] | None:
    """Best-effort (passed, failed) counts from common test runners, else None."""
    clean = re.sub(r"\x1b\[[0-9;]*m", "", output)
    for passed_re, failed_re in _PATTERNS:
        passed = passed_re.findall(clean)
        if passed:
            failed = failed_re.findall(clean)
            return int(passed[-1]), int(failed[-1]) if failed else 0
    return None


# Tests that were left out of the run. Leaving out a failing test must never look like a pass.
_EXCLUDED = re.compile(r"(\d+) (skipped|deselected|xfailed|ignored|filtered out|todo)\b")


def excluded_counts(output: str) -> dict[str, int]:
    """Counts of tests the runner skipped or left out, e.g. {"deselected": 1}. Zero counts dropped."""
    clean = re.sub(r"\x1b\[[0-9;]*m", "", output)
    found: dict[str, int] = {}
    for n, kind in _EXCLUDED.findall(clean):
        found[kind] = int(n)  # the last summary line wins
    return {k: v for k, v in sorted(found.items()) if v}



# Names of failing tests, so a run can be compared with the same run on the base.
_FAILING = [
    re.compile(r"^(?:FAILED|ERROR) (\S+)", re.M),          # pytest short summary
    re.compile(r"^test (\S+) \.\.\. FAILED", re.M),       # cargo
    re.compile(r"^--- FAIL: (\S+)", re.M),                  # go
    re.compile(r"^\s*(?:✕|×) (.+?)(?: \(\d+ ?m?s\))?$", re.M),  # jest / vitest
]


def failing_tests(output: str) -> set[str]:
    clean = re.sub(r"\x1b\[[0-9;]*m", "", output)
    names: set[str] = set()
    for pat in _FAILING:
        names.update(m.strip() for m in pat.findall(clean))
    return names

# Import prover modules so they register themselves.
from . import code, files, web, human  # noqa: E402,F401
