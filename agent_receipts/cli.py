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
    fmt = "json" if a.json else a.format
    run = pipeline.run(Path(a.root), Path(a.claims) if a.claims else None, record=not a.no_record,
                       ascii_only=not a.emoji, base=a.base)
    if fmt == "json":
        text = json.dumps(pipeline.to_json(run), indent=2) + "\n"
    elif run.errors:
        text = "Claims file does not match the schema:\n" + "".join(f"  - {e}\n" for e in run.errors)
        if fmt == "markdown":
            text = render.MARKER + "\n### Receipt: claims file is invalid\n\n" + "".join(f"- {e}\n" for e in run.errors)
    elif fmt == "markdown":
        text = render.render_markdown(run.claims_file.task, run.results, run.receipt_id)
    else:
        text = run.receipt
    if a.output:
        Path(a.output).write_text(text, encoding="utf-8")
    else:
        _out(text)
    if run.errors:
        return 3
    failing = {"FAIL"} if a.fail_on == "fail" else {"FAIL", "REVIEW"}
    return 1 if run.verdict and run.verdict.value in failing else 0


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
        gi.write_text("# Commit claims.json with each change so CI can re-check it. The rest is local output.\n"
                      "*\n!.gitignore\n!claims.json\n", encoding="utf-8")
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
    c.add_argument("--format", choices=["text", "markdown", "json"], default="text",
                   help="text (terminal), markdown (pull requests) or json")
    c.add_argument("--json", action="store_true", help="same as --format json")
    c.add_argument("--base", help="git ref to compare against, overriding the claims file (for CI)")
    c.add_argument("--output", help="write the receipt to this file instead of printing it")
    c.add_argument("--fail-on", choices=["fail", "review"], default="fail",
                   help="exit 1 on FAIL only (default), or on REVIEW too")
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
    h.add_argument("event", choices=["stop", "session-start"])
    h.set_defaults(fn=lambda a: getattr(__import__("agent_receipts.hook", fromlist=["hook"]),
                                        "main_stop" if a.event == "stop" else "main_session_start")())

    a = p.parse_args(argv)
    try:
        return a.fn(a)
    except config_mod.ConfigError as e:
        _out("receipts.toml is invalid:\n" + "".join(f"  - {x}\n" for x in e.errors))
        return 3
