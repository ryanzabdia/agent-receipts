"""Stage 1: load receipts.toml. Every tunable piece of the process lives here."""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_TOML = """\
# agent-receipts configuration. Every value here tunes one step of the fixed pipeline.

[pipeline]
claims_file = ".receipts/claims.json"   # where the agent writes its claims
receipts_dir = ".receipts"              # where receipts, evidence and the ledger go
command_timeout = 600                   # seconds, per command a prover runs
log_tail_lines = 200                    # lines of raw output kept per claim in the evidence file

[policy]
# Claim types that must be present whenever the working tree has changes.
# A missing type is added to the receipt as a failed claim.
require_when_changed = ["tests", "scope"]
# Claim types the agent may not use (for example ["judgment"] to forbid unprovable claims).
forbid = []

[hook]
max_blocks = 5          # how many times the Stop hook may send the agent back before giving up
block_on_review = false # also send the agent back when the verdict is REVIEW

[provers]
# Turn individual provers off, for example: disabled = ["ui", "http"]
disabled = []
"""


@dataclass
class Config:
    claims_file: str = ".receipts/claims.json"
    receipts_dir: str = ".receipts"
    command_timeout: int = 600
    log_tail_lines: int = 200
    require_when_changed: list[str] = field(default_factory=lambda: ["tests", "scope"])
    forbid: list[str] = field(default_factory=list)
    max_blocks: int = 5
    block_on_review: bool = False
    disabled_provers: list[str] = field(default_factory=list)
    source: str = "defaults"


def load(root: Path) -> Config:
    path = root / "receipts.toml"
    cfg = Config()
    if not path.exists():
        return cfg
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    p = data.get("pipeline", {})
    pol = data.get("policy", {})
    hook = data.get("hook", {})
    prov = data.get("provers", {})
    cfg.claims_file = p.get("claims_file", cfg.claims_file)
    cfg.receipts_dir = p.get("receipts_dir", cfg.receipts_dir)
    cfg.command_timeout = int(p.get("command_timeout", cfg.command_timeout))
    cfg.log_tail_lines = int(p.get("log_tail_lines", cfg.log_tail_lines))
    cfg.require_when_changed = list(pol.get("require_when_changed", cfg.require_when_changed))
    cfg.forbid = list(pol.get("forbid", cfg.forbid))
    cfg.max_blocks = int(hook.get("max_blocks", cfg.max_blocks))
    cfg.block_on_review = bool(hook.get("block_on_review", cfg.block_on_review))
    cfg.disabled_provers = list(prov.get("disabled", cfg.disabled_provers))
    cfg.source = "receipts.toml"
    return cfg
