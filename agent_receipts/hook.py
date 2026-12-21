"""Claude Code Stop hook: the agent can't finish until its claims are proven.

Decision table (deterministic):
  no git repo, or no changes and no claims file  -> allow
  changes but no claims file                     -> block: write claims
  claims file invalid                            -> block: fix the listed schema errors
  verdict FAIL (or REVIEW when block_on_review)  -> block: here is the receipt, fix it
  changes unchanged since last passing receipt   -> allow
  blocked max_blocks times this session          -> allow, but say the receipt failed
  otherwise                                      -> allow and show the receipt
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from . import config as config_mod, gitutil, pipeline
from .models import Verdict

STATE_FILE = ".state.json"


def self_check_command() -> str:
    """The exact command the agent can run to check itself, installed or not."""
    import shutil
    if shutil.which("receipts"):
        return "receipts check"
    script = (Path(__file__).resolve().parent.parent / "scripts" / "receipts.py").as_posix()
    return f'python "{script}" check'

HOW_TO = (
    "Write {claims} listing what you claim you did, then stop again. "
    "The skill shows the exact format. "
    "Every claim must be provable: give the command that proves it (tests, bugfix, command), "
    "the files it touched (scope, file), or the source it cites (citation). "
    "Use type 'judgment' only for things a machine cannot check."
)


def _load_state(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2, sort_keys=True), encoding="utf-8")


def decide(event: dict, root: Path) -> dict:
    """Return the hook's JSON answer: {} allows, {"decision": "block", "reason": ...} blocks."""
    cfg = config_mod.load(root)
    if not gitutil.is_repo(root):
        return {}
    rdir = root / cfg.receipts_dir
    state_path = rdir / STATE_FILE
    state = _load_state(state_path)
    session = str(event.get("session_id", "default"))
    claims_path = root / cfg.claims_file
    changed = gitutil.agent_changed_files(root, "HEAD", cfg.receipts_dir)
    if not changed and not claims_path.exists():
        return {}

    fingerprint = gitutil.change_fingerprint(root)
    claims_hash = hashlib.sha256(claims_path.read_bytes()).hexdigest() if claims_path.exists() else None
    last = state.get("last_pass", {})
    if last.get("fingerprint") == fingerprint and last.get("claims") == claims_hash:
        return {}  # nothing changed since the last passing receipt

    blocks = state.setdefault("blocks", {})
    used = int(blocks.get(session, 0))

    def block(reason: str) -> dict:
        if used >= cfg.max_blocks:
            return {"systemMessage": f"agent-receipts: gave up after {cfg.max_blocks} attempts. "
                                     f"Work is NOT proven.\n{reason}"}
        blocks[session] = used + 1
        _save_state(state_path, state)
        tip = f"\n\nCheck yourself before stopping again: {self_check_command()}"
        return {"decision": "block",
                "reason": f"[agent-receipts, attempt {used + 1}/{cfg.max_blocks}] {reason}{tip}"}

    if claims_path.exists() and last.get("claims") == claims_hash and last.get("fingerprint") != fingerprint:
        return block("Files changed since your last receipt, but claims.json did not. "
                     "Update it to describe the new work. " + HOW_TO.format(claims=cfg.claims_file))
    if not claims_path.exists():
        return block("You changed files but made no claims. " + HOW_TO.format(claims=cfg.claims_file))

    run = pipeline.run(root)
    if run.errors:
        return block("Your claims file does not match the schema:\n- " + "\n- ".join(run.errors)
                     )
    if run.verdict == Verdict.FAIL or (run.verdict == Verdict.REVIEW and cfg.block_on_review):
        return block("Some claims are not proven. Fix the work (or correct the claims) and stop again.\n\n"
                     + run.receipt)

    state["last_pass"] = {"fingerprint": fingerprint, "claims": claims_hash, "receipt": run.receipt_id}
    blocks.pop(session, None)
    _save_state(state_path, state)
    return {"systemMessage": run.receipt}


def main_session_start() -> int:
    """SessionStart: remember files that were already changed, so the agent isn't blamed for them."""
    try:
        event = json.loads(sys.stdin.read() or "{}")
        # On resume or after compaction, the changes since startup may be the agent's own: keep the old snapshot.
        if event.get("source", "startup") in ("startup", "clear"):
            root = Path(event.get("cwd") or ".").resolve()
            if gitutil.is_repo(root):
                gitutil.snapshot_preexisting(root, config_mod.load(root).receipts_dir)
    except Exception:
        pass  # a snapshot is a nicety: never get in the agent's way
    return 0


def main_stop() -> int:
    try:
        event = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError:
        event = {}
    root = Path(event.get("cwd") or ".").resolve()
    try:
        answer = decide(event, root)
    except Exception as e:  # never trap the agent because of our own bug
        answer = {"systemMessage": f"agent-receipts hook error ({type(e).__name__}: {e}); work was not checked."}
    if answer:
        # ASCII-escaped JSON is safe on every console encoding (Windows cp1252 included).
        sys.stdout.write(json.dumps(answer, ensure_ascii=True))
    return 0
