"""Stage 7: an append-only, hash-chained ledger of every receipt.

Each line records one run and the hash of the line before it, so editing or
deleting any past entry breaks the chain and `receipts verify` reports it.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

GENESIS = "0" * 64


def _entry_hash(entry: dict) -> str:
    body = {k: v for k, v in entry.items() if k != "hash"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def read(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def append(path: Path, record: dict) -> dict:
    entries = read(path)
    entry = dict(record)
    entry["seq"] = len(entries) + 1
    entry["prev"] = entries[-1]["hash"] if entries else GENESIS
    entry["hash"] = _entry_hash(entry)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(entry, sort_keys=True, separators=(",", ":")) + "\n")
    return entry


def verify(path: Path) -> list[str]:
    errs = []
    prev = GENESIS
    for i, entry in enumerate(read(path), start=1):
        if entry.get("seq") != i:
            errs.append(f"entry {i}: sequence number is {entry.get('seq')}")
        if entry.get("prev") != prev:
            errs.append(f"entry {i}: chain broken (prev hash does not match entry {i - 1})")
        if entry.get("hash") != _entry_hash(entry):
            errs.append(f"entry {i}: contents were changed after it was written")
        prev = entry.get("hash", "")
    return errs
