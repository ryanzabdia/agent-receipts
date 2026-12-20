"""Command line: receipts <command>."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__, claims, config as config_mod, ledger, pipeline, render

EXAMPLE = {
    "task": "Fix login timeout",
    "base": "HEAD",
    "claims": [
        {"id": "bug-fixed", "type": "bugfix", "text": "Login no longer times out after 5s",
         "command": "pytest tests/test_login.py::test_timeout -q", "test_files": ["tests/test_login.py"]},
        {"id": "tests-pass", "type": "tests", "text": "Full test suite passes", "command": "pytest -q"},
        {"id": "scope", "type": "scope", "text": "Only auth code and its tests changed",
         "allow": ["src/auth/**", "tests/**", "README.md"]},
        {"id": "docs", "type": "file", "text": "README documents the new timeout setting",
         "path": "README.md", "contains": "LOGIN_TIMEOUT"},
        {"id": "default-ok", "type": "judgment", "text": "30s is a sensible default timeout"},
    ],
}


def _out(text: str) -> None:
    try:
        sys.stdout.write(text)
    except UnicodeEncodeError:
        sys.stdout.buffer.write(text.encode("utf-8"))
    sys.stdout.flush()


def cmd_check(a) -> int:
    run = pipeline.run(Path(a.root), Path(a.claims) if a.claims else None, record=not a.no_record, ascii_only=not a.emoji)
    if a.json:
        _out(json.dumps(pipeline.to_json(run), indent=2) + "\n")
    elif run.errors:
        _out("Claims file does not match the schema:\n" + "".join(f"  - {e}\n" for e in run.errors))
    else:
        _out(run.receipt)
    if run.errors:
        return 3
    return 1 if run.verdict and run.verdict.value == "FAIL" else 0


def cmd_validate(a) -> int:
    cfg = config_mod.load(Path(a.root))
    path = Path(a.claims) if a.claims else Path(a.root) / cfg.claims_file
    try:
        cf = claims.load(path)
    except claims.ClaimsError as e:
        _out("".join(f"- {x}\n" for x in e.errors))
        return 3
    _out(f"valid: {len(cf.claims)} claim(s)\n")
    return 0


def cmd_lint(a) -> int:
    text = Path(a.file).read_text(encoding="utf-8")
    errs = render.lint(text)
    _out("".join(f"- {e}\n" for e in errs) if errs else "receipt format ok\n")
    return 1 if errs else 0


def cmd_verify(a) -> int:
    cfg = config_mod.load(Path(a.root))
    path = Path(a.root) / cfg.receipts_dir / "ledger.jsonl"
    entries = ledger.read(path)
    errs = ledger.verify(path)
    if errs:
        _out("LEDGER BROKEN\n" + "".join(f"- {e}\n" for e in errs))
        return 1
    _out(f"ledger ok: {len(entries)} receipt(s), chain intact\n")
    return 0


def cmd_init(a) -> int:
    root = Path(a.root)
    toml = root / "receipts.toml"
    if not toml.exists():
        toml.write_text(config_mod.DEFAULT_TOML, encoding="utf-8")
        _out("created receipts.toml\n")
    (root / ".receipts").mkdir(exist_ok=True)
    gi = root / ".receipts" / ".gitignore"
    if not gi.exists():
        gi.write_text("# receipts are build output; keep only the ledger under version control if you want history\n"
                      "*\n!.gitignore\n!ledger.jsonl\n", encoding="utf-8")
    _out("created .receipts/\n\nNext: install the Claude Code plugin (see README) so the agent must prove its work.\n")
    return 0


def cmd_bench(a) -> int:
    from . import bench
    return bench.main(Path(a.scenarios) if a.scenarios else None, a.json)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="receipts", description="Make your AI agent prove what it did.")
    p.add_argument("--version", action="version", version=f"agent-receipts {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("check", help="prove the claims and print the receipt")
    c.add_argument("--root", default=".")
    c.add_argument("--claims", help="claims file (default from receipts.toml)")
    c.add_argument("--json", action="store_true", help="machine-readable output")
    c.add_argument("--emoji", action="store_true", help="use emoji instead of [ OK ] tags")
    c.add_argument("--no-record", action="store_true", help="don't write evidence or ledger")
    c.set_defaults(fn=cmd_check)

    v = sub.add_parser("validate", help="check the claims file against the schema only")
    v.add_argument("--root", default=".")
    v.add_argument("--claims")
    v.set_defaults(fn=cmd_validate)

    sub.add_parser("schema", help="print the claims JSON schema").set_defaults(
        fn=lambda a: (_out(json.dumps(claims.json_schema(), indent=2) + "\n"), 0)[1])
    sub.add_parser("example", help="print an example claims file").set_defaults(
        fn=lambda a: (_out(json.dumps(EXAMPLE, indent=2) + "\n"), 0)[1])

    li = sub.add_parser("lint", help="check that a receipt follows the fixed format")
    li.add_argument("file")
    li.set_defaults(fn=cmd_lint)

    ve = sub.add_parser("verify", help="verify the ledger's hash chain")
    ve.add_argument("--root", default=".")
    ve.set_defaults(fn=cmd_verify)

    i = sub.add_parser("init", help="set up receipts.toml and .receipts/")
    i.add_argument("--root", default=".")
    i.set_defaults(fn=cmd_init)

    b = sub.add_parser("bench", help="run the benchmark suite")
    b.add_argument("--scenarios", help="folder of scenario files")
    b.add_argument("--json", action="store_true")
    b.set_defaults(fn=cmd_bench)

    h = sub.add_parser("hook", help="entry points for agent hooks")
    h.add_argument("event", choices=["stop"])
    h.set_defaults(fn=lambda a: __import__("agent_receipts.hook", fromlist=["main_stop"]).main_stop())

    a = p.parse_args(argv)
    return a.fn(a)
