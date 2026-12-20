"""Small, deterministic git helpers."""
from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

IGNORED_PREFIXES = (".receipts/",)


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
    return sorted(f for f in files if not f.startswith(IGNORED_PREFIXES) and f != "receipts.toml")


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
