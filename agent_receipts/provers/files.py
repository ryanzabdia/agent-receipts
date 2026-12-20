"""Provers for files and documentation."""
from __future__ import annotations

import hashlib
import re

from ..models import Claim, Evidence, Status
from . import Context, prover


@prover("file")
def prove_file(claim: Claim, ctx: Context) -> Evidence:
    rel = claim.params["path"]
    path = (ctx.root / rel).resolve()
    details: dict = {"path": rel}
    try:
        path.relative_to(ctx.root.resolve())
    except ValueError:
        return Evidence(Status.FAILED, "path is outside the project", details)
    if not path.is_file():
        return Evidence(Status.FAILED, f"{rel} does not exist", details)
    data = path.read_bytes()
    details["sha256"] = hashlib.sha256(data).hexdigest()
    text = data.decode("utf-8", "replace")
    checks = []
    if "contains" in claim.params:
        ok = claim.params["contains"] in text
        details["contains_found"] = ok
        checks.append((ok, "expected text"))
    if "regex" in claim.params:
        m = re.search(claim.params["regex"], text, re.MULTILINE)
        details["regex_found"] = bool(m)
        checks.append((bool(m), "regex"))
    if "not_contains" in claim.params:
        ok = claim.params["not_contains"] not in text
        details["not_contains_ok"] = ok
        checks.append((ok, "forbidden text absent"))
    missing = [label for ok, label in checks if not ok]
    if missing:
        return Evidence(Status.FAILED, f"{rel}: {', '.join(missing)} check failed", details)
    if not checks:
        return Evidence(Status.PROVEN, f"{rel} exists", details)
    return Evidence(Status.PROVEN, f"{rel}: {len(checks)} content check{'' if len(checks) == 1 else 's'} passed", details)
