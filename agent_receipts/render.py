"""Stage 6: render the receipt. Same input always gives byte-identical output.

Receipt grammar (enforced by `lint`):

    RECEIPT - <task> - <proven> of <total> proven      ([ OK ] tags by default, emoji with --emoji)
    <blank>
    <symbol> <label:16> <claim text:44>  (<evidence summary>)     one line per claim
    <blank>
    VERDICT: PASS|REVIEW|FAIL · id <12 hex>
    Evidence → <receipts_dir>/<id>.md
"""
from __future__ import annotations

import re

from .models import ASCII_SYMBOLS, SYMBOLS, Result, Status, Verdict

LABELS = {
    "tests": "Tests pass",
    "command": "Command",
    "bugfix": "Bug fixed",
    "scope": "Scope",
    "file": "File",
    "citation": "Citation",
    "http": "HTTP check",
    "ui": "UI check",
    "judgment": "Needs your eyes",
}
LABEL_W = 16
TEXT_W = 44
SUMMARY_W = 60


def fit(text: str, width: int) -> str:
    text = " ".join(text.split())
    if len(text) > width:
        text = text[: width - 3] + "..."
    return text.ljust(width)


def verdict_of(results: list[Result]) -> Verdict:
    statuses = {r.evidence.status for r in results}
    if Status.FAILED in statuses:
        return Verdict.FAIL
    if statuses & {Status.NEEDS_HUMAN, Status.PARTIAL}:
        return Verdict.REVIEW
    return Verdict.PASS


def render(task: str, results: list[Result], receipt_id: str, receipts_dir: str, ascii_only: bool = True) -> str:
    symbols = ASCII_SYMBOLS if ascii_only else SYMBOLS
    head = "RECEIPT" if ascii_only else "🧾 RECEIPT"
    dot = "-" if ascii_only else "·"
    arrow = "->" if ascii_only else "→"
    proven = sum(1 for r in results if r.evidence.status == Status.PROVEN)
    lines = [f"{head} {dot} {' '.join(task.split())[:80]} {dot} {proven} of {len(results)} proven", ""]
    for r in results:
        sym = symbols[r.evidence.status]
        label = "Missing claim" if r.claim.synthetic else LABELS.get(r.claim.type, r.claim.type)
        summary = " ".join(r.evidence.summary.split())[:SUMMARY_W]
        lines.append(f"{sym} {fit(label, LABEL_W)} {fit(r.claim.text, TEXT_W)}  ({summary})")
    lines += ["", f"VERDICT: {verdict_of(results).value} {dot} id {receipt_id}",
              f"Evidence {arrow} {receipts_dir}/{receipt_id}.md"]
    return "\n".join(lines) + "\n"


_SYM = "|".join(re.escape(s) for s in list(SYMBOLS.values()) + list(ASCII_SYMBOLS.values()))
_HEAD = re.compile(r"^(🧾 RECEIPT|RECEIPT) (·|-) .+ (·|-) \d+ of \d+ proven$")
_LINE = re.compile(rf"^({_SYM}) .{{{LABEL_W}}} .{{{TEXT_W}}}  \(.*\)$")
_VERDICT = re.compile(r"^VERDICT: (PASS|REVIEW|FAIL) (·|-) id [0-9a-f]{12}$")
_EVIDENCE = re.compile(r"^Evidence (→|->) \S+/[0-9a-f]{12}\.md$")


def lint(text: str) -> list[str]:
    """Check that a receipt follows the fixed grammar. Returns a list of problems."""
    lines = text.rstrip("\n").split("\n")
    errs = []
    if len(lines) < 6:
        return ["receipt is too short"]
    if not _HEAD.match(lines[0]):
        errs.append("line 1: header does not match the receipt format")
    if lines[1] != "":
        errs.append("line 2: must be blank")
    body = lines[2:-3]
    if not body:
        errs.append("receipt has no claim lines")
    for i, line in enumerate(body, start=3):
        if not _LINE.match(line):
            errs.append(f"line {i}: claim line does not match the format")
    if lines[-3] != "":
        errs.append(f"line {len(lines) - 2}: must be blank")
    if not _VERDICT.match(lines[-2]):
        errs.append(f"line {len(lines) - 1}: verdict line does not match the format")
    if not _EVIDENCE.match(lines[-1]):
        errs.append(f"line {len(lines)}: evidence line does not match the format")
    return errs
