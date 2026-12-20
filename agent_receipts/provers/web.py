"""Provers that reach the network: citations, HTTP endpoints and UI checks."""
from __future__ import annotations

import hashlib
import html
import re
import urllib.error
import urllib.request

from ..models import Claim, Evidence, Status
from . import Context, prover

USER_AGENT = "agent-receipts/0.1 (+https://github.com/ryanzabdia/agent-receipts)"
TIMEOUT = 20


def _fetch(url: str) -> tuple[int | None, bytes, str]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return getattr(resp, "status", 200) or 200, resp.read(5_000_000), ""
    except urllib.error.HTTPError as e:
        return e.code, e.read(1_000_000) if e.fp else b"", f"HTTP {e.code}"
    except Exception as e:  # network errors, bad schemes, missing files
        return None, b"", type(e).__name__


def normalize(text: str) -> str:
    """Strip tags and entities, fold quotes and whitespace, lowercase. Deterministic."""
    text = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = html.unescape(text)
    for a, b in (("“", '"'), ("”", '"'), ("‘", "'"), ("’", "'"), ("—", "-"), ("–", "-"), ("\u00a0", " ")):
        text = text.replace(a, b)
    return re.sub(r"\s+", " ", text).strip().lower()


@prover("citation")
def prove_citation(claim: Claim, ctx: Context) -> Evidence:
    url, quote = claim.params["url"], claim.params["quote"]
    status, body, err = _fetch(url)
    details: dict = {"url": url, "http_status": status, "sha256": hashlib.sha256(body).hexdigest()}
    if status is None or status >= 400:
        return Evidence(Status.FAILED, f"source unreachable ({err or status})", details)
    page = normalize(body.decode("utf-8", "replace"))
    found = normalize(quote) in page
    details["quote_found"] = found
    if not found:
        return Evidence(Status.FAILED, "quote not found on the cited page", details)
    return Evidence(Status.PROVEN, "quote found on the cited page", details)


@prover("http")
def prove_http(claim: Claim, ctx: Context) -> Evidence:
    url = claim.params["url"]
    expect = int(claim.params.get("status", 200))
    needle = claim.params.get("contains")
    status, body, err = _fetch(url)
    details: dict = {"url": url, "http_status": status, "expect_status": expect}
    if status is None:
        return Evidence(Status.FAILED, f"no response ({err})", details)
    if status != expect:
        return Evidence(Status.FAILED, f"HTTP {status}, expected {expect}", details)
    if needle is not None:
        found = needle in body.decode("utf-8", "replace")
        details["contains_found"] = found
        if not found:
            return Evidence(Status.FAILED, f"HTTP {status} but expected text missing", details)
    return Evidence(Status.PROVEN, f"HTTP {status}" + (", expected text found" if needle else ""), details)


@prover("ui")
def prove_ui(claim: Claim, ctx: Context) -> Evidence:
    url, selector = claim.params["url"], claim.params["selector"]
    details: dict = {"url": url, "selector": selector}
    try:
        from playwright.sync_api import sync_playwright  # optional dependency
    except ImportError:
        return Evidence(Status.SKIPPED, "playwright not installed (pip install agent-receipts[ui])", details)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page()
            page.goto(url, timeout=TIMEOUT * 1000)
            count = page.locator(selector).count()
            details["matches"] = count
            if claim.params.get("screenshot", True):
                ctx.evidence_dir.mkdir(parents=True, exist_ok=True)
                shot = ctx.evidence_dir / f"{claim.id}.png"
                page.screenshot(path=str(shot), full_page=True)
                details["screenshot"] = shot.name
            browser.close()
    except Exception as e:
        return Evidence(Status.FAILED, f"browser check failed ({type(e).__name__})", details)
    if count == 0:
        return Evidence(Status.FAILED, "element not found on the page", details)
    return Evidence(Status.PROVEN, f"element found ({count} match{'es' if count != 1 else ''})", details)
