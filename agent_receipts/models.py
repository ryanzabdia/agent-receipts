"""Core data types. Everything the pipeline passes around is one of these."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Status(str, Enum):
    PROVEN = "proven"
    FAILED = "failed"
    PARTIAL = "partial"
    NEEDS_HUMAN = "needs_human"
    SKIPPED = "skipped"


# The receipt uses exactly these five symbols, never anything else.
SYMBOLS = {
    Status.PROVEN: "✅",
    Status.FAILED: "❌",
    Status.PARTIAL: "⚠️",
    Status.NEEDS_HUMAN: "👀",
    Status.SKIPPED: "⏭️",
}

ASCII_SYMBOLS = {
    Status.PROVEN: "[ OK ]",
    Status.FAILED: "[FAIL]",
    Status.PARTIAL: "[PART]",
    Status.NEEDS_HUMAN: "[LOOK]",
    Status.SKIPPED: "[SKIP]",
}


class Verdict(str, Enum):
    PASS = "PASS"      # every claim proven (skips allowed)
    REVIEW = "REVIEW"  # nothing failed, but some claims need a human or are only partly proven
    FAIL = "FAIL"      # at least one claim failed


@dataclass
class Claim:
    id: str
    type: str
    text: str
    params: dict = field(default_factory=dict)
    synthetic: bool = False  # added by the policy stage, not by the agent
    team: bool = False       # a team check from receipts.toml: always runs, the agent can't change it


@dataclass
class Evidence:
    status: Status
    summary: str                         # short, deterministic, shown on the receipt
    details: dict = field(default_factory=dict)  # deterministic facts (exit codes, counts, hashes)
    log: str = ""                        # raw output, kept in the evidence file only
    duration_s: float = 0.0              # evidence file only, never on the receipt


@dataclass
class Result:
    claim: Claim
    evidence: Evidence


@dataclass
class ClaimsFile:
    task: str
    base: str
    claims: list[Claim]
    raw: dict
