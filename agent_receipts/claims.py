"""Stage 2 and 3: load the agent's claims file and validate it against the fixed schema.

The agent never writes the receipt. It only writes claims.json, and that file must
match this schema exactly or the pipeline refuses to run.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .models import Claim, ClaimsFile

ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")

# type -> (required params, optional params). Params outside these lists are rejected.
CLAIM_TYPES: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "tests": (("command",), ("expect_exit", "timeout")),
    "command": (("command",), ("expect_exit", "contains", "timeout")),
    "bugfix": (("command",), ("test_files", "timeout")),
    "scope": (("allow",), ("max_files",)),
    "file": (("path",), ("contains", "regex", "not_contains")),
    "citation": (("url", "quote"), ()),
    "http": (("url",), ("status", "contains")),
    "ui": (("url", "selector"), ("screenshot",)),
    "judgment": ((), ()),
}

TOP_LEVEL = {"task", "base", "claims"}
CLAIM_COMMON = {"id", "type", "text"}


class ClaimsError(Exception):
    def __init__(self, errors: list[str]):
        super().__init__("\n".join(errors))
        self.errors = errors


def validate(data: object) -> list[str]:
    """Return a sorted, deterministic list of schema errors (empty means valid)."""
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["claims file must be a JSON object"]
    for key in sorted(set(data) - TOP_LEVEL):
        errors.append(f"unknown top-level field '{key}'")
    task = data.get("task")
    if not isinstance(task, str) or not task.strip():
        errors.append("'task' must be a non-empty string")
    elif len(task) > 200:
        errors.append("'task' must be 200 characters or fewer (the receipt shows the first 80)")
    if "base" in data and not isinstance(data["base"], str):
        errors.append("'base' must be a string (a git ref)")
    claims = data.get("claims")
    if not isinstance(claims, list) or not claims:
        errors.append("'claims' must be a non-empty list")
        return errors
    seen: set[str] = set()
    for i, c in enumerate(claims):
        where = f"claims[{i}]"
        if not isinstance(c, dict):
            errors.append(f"{where}: must be an object")
            continue
        cid = c.get("id")
        if not isinstance(cid, str) or not ID_RE.match(cid):
            errors.append(f"{where}: 'id' must be lowercase letters, digits and dashes (max 40)")
        elif cid in seen:
            errors.append(f"{where}: duplicate id '{cid}'")
        else:
            seen.add(cid)
            where = f"claims[{i}] ({cid})"
        text = c.get("text")
        if not isinstance(text, str) or not text.strip():
            errors.append(f"{where}: 'text' must be a non-empty string")
        elif len(text) > 120:
            errors.append(f"{where}: 'text' must be 120 characters or fewer")
        ctype = c.get("type")
        if ctype not in CLAIM_TYPES:
            errors.append(f"{where}: unknown type '{ctype}' (allowed: {', '.join(sorted(CLAIM_TYPES))})")
            continue
        required, optional = CLAIM_TYPES[ctype]
        for key in required:
            if key not in c:
                errors.append(f"{where}: type '{ctype}' requires '{key}'")
        for key in sorted(set(c) - CLAIM_COMMON - set(required) - set(optional)):
            errors.append(f"{where}: field '{key}' is not allowed for type '{ctype}'")
        errors.extend(_check_param_types(where, ctype, c))
    return errors


def _check_param_types(where: str, ctype: str, c: dict) -> list[str]:
    errs = []
    str_fields = ("command", "path", "contains", "regex", "not_contains", "url", "quote", "selector")
    for key in str_fields:
        if key in c and (not isinstance(c[key], str) or not c[key]):
            errs.append(f"{where}: '{key}' must be a non-empty string")
    for key in ("expect_exit", "status", "max_files", "timeout"):
        if key in c and (not isinstance(c[key], int) or isinstance(c[key], bool)):
            errs.append(f"{where}: '{key}' must be an integer")
    for key in ("allow", "test_files"):
        if key in c and (not isinstance(c[key], list) or not all(isinstance(x, str) and x for x in c[key])):
            errs.append(f"{where}: '{key}' must be a list of non-empty strings")
    if ctype == "file" and not any(k in c for k in ("contains", "regex", "not_contains")):
        pass  # existence-only file claims are allowed
    if "screenshot" in c and not isinstance(c["screenshot"], bool):
        errs.append(f"{where}: 'screenshot' must be true or false")
    if "regex" in c and isinstance(c["regex"], str):
        try:
            re.compile(c["regex"])
        except re.error as e:
            errs.append(f"{where}: 'regex' is invalid ({e})")
    return errs


def parse(data: dict) -> ClaimsFile:
    errors = validate(data)
    if errors:
        raise ClaimsError(errors)
    claims = []
    for c in data["claims"]:
        params = {k: v for k, v in c.items() if k not in CLAIM_COMMON}
        claims.append(Claim(id=c["id"], type=c["type"], text=c["text"].strip(), params=params))
    return ClaimsFile(task=data["task"].strip(), base=data.get("base", "HEAD"), claims=claims, raw=data)


def load(path: Path) -> ClaimsFile:
    if not path.exists():
        raise ClaimsError([f"claims file not found: {path}"])
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as e:
        raise ClaimsError([f"claims file is not valid JSON: {e}"]) from e
    return parse(data)


def json_schema() -> dict:
    """The schema as JSON Schema, for agents and editors. Generated from CLAIM_TYPES."""
    variants = []
    for ctype, (required, optional) in sorted(CLAIM_TYPES.items()):
        props: dict = {
            "id": {"type": "string", "pattern": ID_RE.pattern},
            "type": {"const": ctype},
            "text": {"type": "string", "minLength": 1, "maxLength": 120},
        }
        for key in required + optional:
            if key in ("allow", "test_files"):
                props[key] = {"type": "array", "items": {"type": "string"}}
            elif key in ("expect_exit", "status", "max_files", "timeout"):
                props[key] = {"type": "integer"}
            elif key == "screenshot":
                props[key] = {"type": "boolean"}
            else:
                props[key] = {"type": "string", "minLength": 1}
        variants.append({
            "type": "object",
            "required": ["id", "type", "text", *required],
            "properties": props,
            "additionalProperties": False,
        })
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "agent-receipts claims file",
        "type": "object",
        "required": ["task", "claims"],
        "additionalProperties": False,
        "properties": {
            "task": {"type": "string", "minLength": 1, "maxLength": 200},
            "base": {"type": "string", "description": "git ref the change is compared against (default HEAD)"},
            "claims": {"type": "array", "minItems": 1, "items": {"oneOf": variants}},
        },
    }
