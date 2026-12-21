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

# Team checks run on every receipt, whatever the agent claims. The agent can't skip or edit them.
# type = "tests" reads pass/fail counts and compares failures with the base; "command" checks the exit code.
# [checks.suite]
# type = "tests"
# command = "pytest -q"
#
# [checks.lint]
# type = "command"
# command = "ruff check ."
# text = "No lint errors"
"""


class ConfigError(Exception):
    def __init__(self, errors: list[str]):
        super().__init__("\n".join(errors))
        self.errors = errors


CHECK_TYPES = ("tests", "command")
CHECK_FIELDS = {"type", "command", "text", "expect_exit", "timeout", "contains"}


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
    checks: list[dict] = field(default_factory=list)  # team checks: {name, type, command, text, ...}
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
    cfg.checks = _load_checks(data.get("checks", {}))
    cfg.source = "receipts.toml"
    return cfg


def _load_checks(raw: dict) -> list[dict]:
    import re
    errors, checks = [], []
    for name in sorted(raw):
        c = raw[name]
        where = f"receipts.toml [checks.{name}]"
        if not re.match(r"^[a-z0-9][a-z0-9-]{0,29}$", name):
            errors.append(f"{where}: name must be lowercase letters, digits and dashes")
            continue
        if not isinstance(c, dict):
            errors.append(f"{where}: must be a table")
            continue
        for key in sorted(set(c) - CHECK_FIELDS):
            errors.append(f"{where}: unknown field '{key}'")
        if c.get("type", "command") not in CHECK_TYPES:
            errors.append(f"{where}: type must be one of {', '.join(CHECK_TYPES)}")
        if not isinstance(c.get("command"), str) or not c["command"].strip():
            errors.append(f"{where}: 'command' must be a non-empty string")
        for key in ("expect_exit", "timeout"):
            if key in c and (not isinstance(c[key], int) or isinstance(c[key], bool)):
                errors.append(f"{where}: '{key}' must be an integer")
        checks.append({"name": name, "type": c.get("type", "command"), **{k: v for k, v in c.items() if k != "type"}})
    if errors:
        raise ConfigError(errors)
    return checks
