"""Small, deterministic git helpers."""
from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

IGNORED_PREFIXES = (".receipts/",)
# Files that tools generate while running (test runs included). They are never "changes"
# an agent made, so counting them would fail scope checks for no reason.
GENERATED_DIRS = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox", ".nox",
                  "node_modules", ".next", ".turbo", ".parcel-cache", "coverage", "htmlcov", ".hypothesis"}
GENERATED_FILES = {".DS_Store", "Thumbs.db", ".coverage"}
GENERATED_SUFFIXES = (".pyc", ".pyo")


def is_generated(path: str) -> bool:
    parts = path.split("/")
    return (any(p in GENERATED_DIRS for p in parts[:-1]) or parts[-1] in GENERATED_FILES
            or parts[-1].endswith(GENERATED_SUFFIXES))


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args], cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace"
    )


def is_repo(root: Path) -> bool:
    r = _git(root, "rev-parse", "--is-inside-work-tree")
    return r.returncode == 0 and r.stdout.strip() == "true"


def ref_exists(root: Path, ref: str) -> bool:
    return _git(root, "rev-parse", "--verify", "--quiet", ref + "^{commit}").returncode == 0


def changed_files(root: Path, base: str = "HEAD") -> list[str]:
    """Files that differ from `base`, including untracked ones. Sorted, posix paths."""
    files: set[str] = set()
    if ref_exists(root, base):
        r = _git(root, "diff", "--name-only", base)
        files.update(line.strip() for line in r.stdout.splitlines() if line.strip())
    r = _git(root, "ls-files", "--others", "--exclude-standard")
    files.update(line.strip() for line in r.stdout.splitlines() if line.strip())
    return sorted(f for f in files
                  if not f.startswith(IGNORED_PREFIXES) and f != "receipts.toml" and not is_generated(f))


PREEXISTING_FILE = "preexisting.json"


def _file_hash(p: Path) -> str | None:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None


def snapshot_preexisting(root: Path, receipts_dir: str = ".receipts") -> list[str]:
    """Remember the files that are already changed when an agent session starts.

    Those changes aren't the agent's, so `agent_changed_files` leaves them out until the agent
    touches them. Nothing is written when the tree is clean, so clean repos get no .receipts folder.
    """
    path = root / receipts_dir / PREEXISTING_FILE
    files = changed_files(root, "HEAD")
    if not files:
        path.unlink(missing_ok=True)
        return []
    path.parent.mkdir(parents=True, exist_ok=True)
    gi = path.parent / ".gitignore"
    if not gi.exists():
        gi.write_text("*\n!.gitignore\n!claims.json\n", encoding="utf-8")
    path.write_text(json.dumps({f: _file_hash(root / f) for f in files}, indent=1), encoding="utf-8")
    return files


def agent_changed_files(root: Path, base: str = "HEAD", receipts_dir: str = ".receipts") -> list[str]:
    """`changed_files`, minus files that were already changed at session start and are untouched since."""
    files = changed_files(root, base)
    try:
        before = json.loads((root / receipts_dir / PREEXISTING_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return files
    return [f for f in files if f not in before or before[f] != _file_hash(root / f)]


def change_fingerprint(root: Path, base: str = "HEAD") -> str:
    """A hash of the current change set, used to tell whether anything changed since the last receipt."""
    h = hashlib.sha256()
    if ref_exists(root, base):
        h.update(_git(root, "diff", base, "--", ".", ":(exclude).receipts").stdout.encode())
    for f in changed_files(root, base):
        p = root / f
        h.update(f.encode())
        if p.is_file():
            h.update(hashlib.sha256(p.read_bytes()).digest())
    return h.hexdigest()


def add_worktree(root: Path, path: Path, ref: str) -> bool:
    return _git(root, "worktree", "add", "--detach", "--force", str(path), ref).returncode == 0


def remove_worktree(root: Path, path: Path) -> None:
    _git(root, "worktree", "remove", "--force", str(path))
    _git(root, "worktree", "prune")
