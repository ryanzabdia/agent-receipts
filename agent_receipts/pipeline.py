"""The fixed pipeline. Every run goes through the same seven stages, in the same order.

    1 config    load receipts.toml (or defaults)
    2 load      read the agent's claims file
    3 validate  check it against the fixed schema; stop if it doesn't match
    4 policy    add required claims that are missing, reject forbidden ones
    5 prove     run each claim's prover, in file order
    6 render    build the receipt from the results (agent text never reaches it except claim text)
    7 record    write the evidence file and append to the hash-chained ledger

Each stage is a plain function, so any one of them can be tuned or swapped and
benchmarked on its own.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

from . import __version__, claims, config as config_mod, gitutil, ledger, render
from .models import Claim, ClaimsFile, Evidence, Result, Status, Verdict
from .provers import REGISTRY, Context

STAGES = ["config", "load", "validate", "policy", "prove", "render", "record"]


@dataclass
class Run:
    root: Path
    config: config_mod.Config | None = None
    claims_file: ClaimsFile | None = None
    results: list[Result] = field(default_factory=list)
    verdict: Verdict | None = None
    receipt: str = ""
    receipt_id: str = ""
    errors: list[str] = field(default_factory=list)  # schema errors; a run with errors has no receipt
    trace: list[tuple[str, str]] = field(default_factory=list)
    evidence_path: Path | None = None
    ledger_entry: dict | None = None


# ---- stages ---------------------------------------------------------------

def stage_policy(cf: ClaimsFile, cfg: config_mod.Config, root: Path) -> list[tuple[Claim, Evidence | None]]:
    """Return (claim, preset evidence or None). Preset evidence skips the prover."""
    out: list[tuple[Claim, Evidence | None]] = []
    for c in cf.claims:
        if c.type in cfg.forbid:
            out.append((c, Evidence(Status.FAILED, f"'{c.type}' claims are forbidden by policy")))
        elif c.type in cfg.disabled_provers:
            out.append((c, Evidence(Status.SKIPPED, "prover disabled in receipts.toml")))
        else:
            out.append((c, None))
    for check in cfg.checks:
        params = {k: v for k, v in check.items() if k in ("command", "expect_exit", "timeout", "contains")}
        text = check.get("text") or f"{check['name']}: {check['command']}"
        c = Claim(id=f"team-{check['name']}", type=check["type"], text=text, params=params, team=True)
        out.append((c, Evidence(Status.SKIPPED, "prover disabled in receipts.toml")
                    if c.type in cfg.disabled_provers else None))
    has_changes = gitutil.is_repo(root) and bool(gitutil.agent_changed_files(root, cf.base, cfg.receipts_dir))
    if has_changes:
        present = {c.type for c in cf.claims} | {ch["type"] for ch in cfg.checks}
        for t in cfg.require_when_changed:
            if t not in present:
                c = Claim(id=f"missing-{t}", type=t, text=f"No '{t}' claim, but files changed", synthetic=True)
                out.append((c, Evidence(Status.FAILED, f"policy requires a '{t}' claim when files change")))
    return out


def stage_prove(planned: list[tuple[Claim, Evidence | None]], ctx: Context) -> list[Result]:
    results = []
    for claim, preset in planned:
        if preset is not None:
            results.append(Result(claim, preset))
            continue
        fn = REGISTRY.get(claim.type)
        if fn is None:
            ev = Evidence(Status.FAILED, f"no prover for type '{claim.type}'")
        else:
            try:
                ev = fn(claim, ctx)
            except Exception as e:  # a crashing prover is a failed proof, never a silent pass
                ev = Evidence(Status.FAILED, f"prover crashed ({type(e).__name__})", log=repr(e))
        results.append(Result(claim, ev))
    return results


def receipt_id_of(cf: ClaimsFile, results: list[Result]) -> str:
    """Hash of everything deterministic about the run: claims, statuses, summaries, facts."""
    payload = {
        "version": __version__,
        "task": cf.task,
        "base": cf.base,
        "claims": cf.raw.get("claims", []),
        "results": [
            {"id": r.claim.id, "status": r.evidence.status.value, "summary": r.evidence.summary,
             "details": r.evidence.details, "team": r.claim.team, "params": r.claim.params if r.claim.team else None}
            for r in results
        ],
    }
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(blob.encode()).hexdigest()[:12]


def write_evidence(run: Run, rdir: Path) -> Path:
    assert run.claims_file and run.config
    lines = [
        f"# Evidence for receipt {run.receipt_id}",
        "",
        "```",
        run.receipt.rstrip("\n"),
        "```",
        "",
        "## Process trace",
        "",
        "| # | Stage | Result |",
        "|---|---|---|",
    ]
    for i, (stage, note) in enumerate(run.trace, start=1):
        lines.append(f"| {i} | {stage} | {note} |")
    lines += ["", f"agent-receipts {__version__} · config: {run.config.source} · base: `{run.claims_file.base}`", ""]
    for r in run.results:
        lines += [
            f"## {r.claim.id} · {r.evidence.status.value}",
            "",
            f"**Claim** ({r.claim.type}{', added by policy' if r.claim.synthetic else ''}"
            f"{', team check from receipts.toml' if r.claim.team else ''}): {r.claim.text}",
            "",
            f"**Result:** {r.evidence.summary}",
            "",
        ]
        if r.claim.params:
            lines += ["**Claim parameters**", "", "```json", json.dumps(r.claim.params, indent=2, sort_keys=True), "```", ""]
        if r.evidence.details:
            lines += ["**Facts recorded**", "", "```json",
                      json.dumps(r.evidence.details, indent=2, sort_keys=True, default=str), "```", ""]
        if r.evidence.log:
            lines += ["**Raw output**", "", "```text", r.evidence.log.replace("```", "``\u200b`"), "```", ""]
        if r.evidence.duration_s:
            lines += [f"_Took {r.evidence.duration_s:.2f}s_", ""]
    path = rdir / f"{run.receipt_id}.md"
    path.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    return path


# ---- driver ---------------------------------------------------------------

def run(root: Path, claims_path: Path | None = None, record: bool = True, ascii_only: bool = True,
        base: str | None = None) -> Run:
    """Run the pipeline. `base` overrides the claims file's base ref (CI passes the pull request's base)."""
    root = root.resolve()
    r = Run(root=root)

    try:
        cfg = config_mod.load(root)
    except config_mod.ConfigError as e:
        r.errors = e.errors
        r.trace.append(("config", f"stopped: {len(e.errors)} error(s)"))
        return r
    r.config = cfg
    r.trace.append(("config", cfg.source))

    path = claims_path or (root / cfg.claims_file)
    try:
        cf = claims.load(path)
    except claims.ClaimsError as e:
        r.errors = e.errors
        stage = "load" if any(x.startswith(("claims file not found", "claims file is not valid")) for x in e.errors) else "validate"
        if stage == "validate":
            r.trace.append(("load", "ok"))
        r.trace.append((stage, f"stopped: {len(e.errors)} error(s)"))
        return r
    if base:
        cf.base = base
    r.claims_file = cf
    r.trace.append(("load", f"{len(cf.claims)} claim(s) from {path.name}"))
    r.trace.append(("validate", "ok"))

    planned = stage_policy(cf, cfg, root)
    added = sum(1 for c, _ in planned if c.synthetic)
    r.trace.append(("policy", f"{added} required claim(s) missing" if added else "ok"))

    rdir = root / cfg.receipts_dir
    ctx = Context(root=root, base=cf.base, config=cfg, evidence_dir=rdir / "evidence")
    r.results = stage_prove(planned, ctx)
    counts = {s: sum(1 for x in r.results if x.evidence.status == s) for s in Status}
    r.trace.append(("prove", ", ".join(f"{n} {s.value}" for s, n in counts.items() if n)))

    r.verdict = render.verdict_of(r.results)
    r.receipt_id = receipt_id_of(cf, r.results)
    r.receipt = render.render(cf.task, r.results, r.receipt_id, cfg.receipts_dir, ascii_only=ascii_only)
    r.trace.append(("render", f"verdict {r.verdict.value}"))

    if record:
        rdir.mkdir(parents=True, exist_ok=True)
        r.trace.append(("record", f"evidence + ledger in {cfg.receipts_dir}/"))
        r.evidence_path = write_evidence(r, rdir)
        (rdir / "latest.md").write_text(r.receipt, encoding="utf-8", newline="\n")
        (rdir / "latest.json").write_text(json.dumps(to_json(r), indent=2, sort_keys=True), encoding="utf-8", newline="\n")
        r.ledger_entry = ledger.append(rdir / "ledger.jsonl", {
            "time": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
            "receipt": r.receipt_id,
            "task": cf.task,
            "verdict": r.verdict.value,
            "evidence_sha256": hashlib.sha256(r.evidence_path.read_bytes()).hexdigest(),
            "version": __version__,
        })
    return r


def to_json(r: Run) -> dict:
    return {
        "receipt_id": r.receipt_id,
        "verdict": r.verdict.value if r.verdict else None,
        "task": r.claims_file.task if r.claims_file else None,
        "errors": r.errors,
        "claims": [
            {"id": x.claim.id, "type": x.claim.type, "text": x.claim.text, "synthetic": x.claim.synthetic,
             "team": x.claim.team,
             "status": x.evidence.status.value, "summary": x.evidence.summary}
            for x in r.results
        ],
        "trace": [{"stage": s, "result": n} for s, n in r.trace],
    }
