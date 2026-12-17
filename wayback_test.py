#!/usr/bin/env python3
"""
Can the Wayback Machine (web.archive.org) stand in for a full-text URL that
agents cannot read on the original host?

For every full-text URL of the shared matrix (every label but `abstract page`):
  1. CDX lookup: how many captures, and the latest capture with HTTP 200.
  2. With `--save`, a URL that has no 200 capture is submitted to Save Page
     Now (anonymous `GET /save/<url>`) and looked up again.
  3. Raw replay check: the capture's original bytes
     (`/web/<ts>id_/<url>`) are classified as `PDF` (`%PDF` magic),
     `ZIP` (an archive of the files), `HTML` (paper-sized text),
     `CHALLENGE` (an archived anti-bot page) or `SMALL` (an archived stub: redirect page, error, viewer shell);
     `EXCLUDED` when the Wayback does not index the URL (archive.org itself).
  4. Agent check: with `--claude`, Claude (`web_fetch`, same prompt and classifier as
     `test_webfetch_providers.py`) and, with `--codex`, Codex (same prompt as
     `test_codex_web_access.py`) are given the replay URL
     `https://web.archive.org/web/<ts>/<url>`.

Writes `wayback_status.json`; `--match` reruns merge into it.
"""

from __future__ import annotations

import argparse
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

from paper_access_common import expected_status, merge_results, select_tests

OUT_FILE = Path(__file__).parent / "wayback_status.json"
CDX = "https://web.archive.org/cdx/search/cdx"
UA = {"User-Agent": "webfetch-papers-wayback-probe/1.0"}

CHALLENGE_RE = re.compile(
    r"<title>\s*(Just a moment\.\.\.|Verifying…|Attention Required)|Verify you are human|"
    r"Enable JavaScript and cookies to continue|Sorry, you have been blocked|"
    r"Pardon Our Interruption|Request unsuccessful\. Incapsula|Access Denied",
    re.IGNORECASE,
)
TAG_RE = re.compile(r"<script.*?</script>|<style.*?</style>|<[^>]+>", re.IGNORECASE | re.DOTALL)
MIN_PAPER_TEXT = 15000  # chars of visible text; a paper body is well above, an abstract page near it


def get_with_retry(url: str, tries: int = 6, **kw) -> requests.Response | None:
    for i in range(tries):
        try:
            r = requests.get(url, headers=UA, **kw)
            if r.status_code not in (429, 502, 503, 504):
                return r
        except requests.RequestException:
            pass
        time.sleep(5 * (i + 1))
    return None


def cdx_captures(url: str) -> list[list[str]] | str | None:
    """All CDX rows (timestamp, mimetype, statuscode, length) of `url`;
    "EXCLUDED" when the Wayback refuses to index the URL (403, e.g. archive.org
    itself); None if CDX fails."""
    r = get_with_retry(CDX, params={"url": url, "output": "json", "limit": "-500",
                                    "fl": "timestamp,mimetype,statuscode,length"}, timeout=90)
    if r is not None and r.status_code == 403:
        return "EXCLUDED"
    if r is None or r.status_code != 200:
        return None
    return r.json()[1:] if r.text.strip() else []


def save_page_now(url: str) -> int | None:
    r = get_with_retry(f"https://web.archive.org/save/{url}", tries=2, timeout=180)
    return r.status_code if r is not None else None


def classify_replay(ts: str, url: str) -> tuple[str, dict]:
    r = get_with_retry(f"https://web.archive.org/web/{ts}id_/{url}", timeout=120)
    if r is None:
        return "ERROR", {}
    body = r.content
    info = {"replay_http": r.status_code, "replay_type": r.headers.get("content-type", ""),
            "replay_bytes": len(body)}
    if body[:5] == b"%PDF-":
        return "PDF", info
    if body[:4] == b"PK\x03\x04":  # figshare's ndownloader serves a zip of the files
        return "ZIP", info
    html = body.decode("utf-8", "replace")
    if CHALLENGE_RE.search(html):
        return "CHALLENGE", info
    text = " ".join(TAG_RE.sub(" ", html).split())
    info["replay_text_chars"] = len(text)
    return ("HTML" if len(text) >= MIN_PAPER_TEXT else "SMALL"), info


def latest_200(rows: list[list[str]]) -> list[str] | None:
    ok = [r for r in rows if r[2] == "200"]
    return ok[-1] if ok else None


def probe(url: str, save: bool) -> dict:
    rows = cdx_captures(url)
    out: dict = {"cdx_ok": rows is not None}
    if rows is None:
        return out | {"archived": "CDX_ERROR"}
    if rows == "EXCLUDED":
        return out | {"archived": "EXCLUDED"}
    out["captures"] = len(rows)
    cap = latest_200(rows)
    if cap is None and save:
        out["spn_http"] = save_page_now(url)
        for _ in range(4):  # the capture reaches CDX after a delay
            time.sleep(20)
            rows = cdx_captures(url)
            if isinstance(rows, list) and (cap := latest_200(rows)):
                out["saved_now"] = True
                break
    if cap is None:
        return out | {"archived": "NOT_ARCHIVED"}
    ts, mime, _, length = cap
    out |= {"timestamp": ts, "mimetype": mime, "length": length,
            "wayback_url": f"https://web.archive.org/web/{ts}/{url}"}
    kind, info = classify_replay(ts, url)
    return out | {"archived": kind} | info


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--match", help="Only URLs whose provider/label/URL/description contains this")
    ap.add_argument("--save", action="store_true", help="Submit uncaptured URLs to Save Page Now")
    ap.add_argument("--claude", action="store_true", help="Ask Claude web_fetch to read the Wayback URL")
    ap.add_argument("--codex", action="store_true", help="Ask Codex to read the Wayback URL")
    ap.add_argument("--codex-model", default="gpt-5.6-terra")
    args = ap.parse_args()

    tests = [t for t in select_tests(args.match) if expected_status(t[1]) == "FULL_TEXT"]
    if not tests:
        raise SystemExit("No full-text URL matched.")
    client = None
    if args.claude:
        import anthropic

        from test_webfetch_providers import CREDENTIALS_FILE
        token = json.loads(CREDENTIALS_FILE.read_text())["claudeAiOauth"]["accessToken"]
        client = anthropic.Anthropic(auth_token=token)

    results = []
    for provider, url_label, url, _desc in tests:
        row = {"provider": provider, "url_label": url_label, "url": url} | probe(url, args.save)
        wb = row.get("wayback_url")
        if wb and client is not None:
            from test_webfetch_providers import fetch_one
            row["claude"], row["claude_snippet"] = fetch_one(client, wb)
        if wb and args.codex:
            from test_codex_web_access import build_prompt, run_codex
            out = run_codex(build_prompt(wb), args.codex_model, 240)
            row["codex"], row["codex_snippet"] = out["status"], out["snippet"]
        print(f"  {provider:18} {url_label:22} {row['archived']:13} "
              f"claude={row.get('claude', '-'):14} codex={row.get('codex', '-')}", flush=True)
        results.append(row)
        time.sleep(2)

    if args.match:
        results = merge_results(OUT_FILE, results)
    OUT_FILE.write_text(json.dumps({
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "claude_model": "claude-haiku-4-5-20251001" if args.claude else None,
        "codex_model": args.codex_model if args.codex else None,
        "results": results,
    }, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
