#!/usr/bin/env python3
"""
Does the read-scientific-papers skill (skills/read-scientific-papers/fetch_paper.py)
get the paper body of the full-text URLs that the agents' own web tools miss?

For every full-text URL of the shared matrix where Claude or Codex did not get
FULL_TEXT (webfetch_preprint_status.json, codex_web_status.json), runs
`fetch_paper.py --json` twice: with `--no-bypass` (open routes, then the
Wayback Machine) and without it (then also browser User-Agent, curl_cffi and a
FlareSolverr-compatible solver, if one runs). Records the status, the route
that gave the text, and its word count. Writes `skill_status.json`; with
`--texts DIR`, also the text of each bypass run.

`--all` runs every full-text URL, not only those the agents miss. `--strict`
passes `--strict-do-not-use` to fetch_paper.py: it reads only from the URL's
own provider or the Wayback copy of such a URL, never from another copy of the
paper, so a FULL_TEXT measures the provider (measurement only, not advice).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from paper_access_common import expected_status, merge_results, select_tests

HERE = Path(__file__).parent
OUT_FILE = HERE / "skill_status.json"
FETCH = HERE / "skills" / "read-scientific-papers" / "fetch_paper.py"
MODES = {"no_bypass": ["--no-bypass"], "bypass": []}
SLOW_HOSTS = ("zenodo.org",)  # rate-limits this machine ("unusual traffic" 403)


def agent_status(path: str) -> dict[tuple[str, str], str]:
    rows = json.loads((HERE / path).read_text())["results"]
    return {(r["provider"], r["url_label"]): r["status"] for r in rows}


def text_name(provider: str, label: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", f"{provider}_{label}") + ".txt"


def run(url: str, flags: list[str], text_file: Path | None = None) -> dict:
    cmd = [sys.executable, str(FETCH), url, "--json", *flags, *(["-o", str(text_file)] if text_file else [])]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=900, check=False,
                           env=os.environ | {"PAPER_LOG": "0"})
        report = json.loads(p.stdout)
    except (subprocess.TimeoutExpired, json.JSONDecodeError) as e:
        return {"status": "ERROR", "note": str(e)[:200]}
    return {"status": report.get("status"), "route": report.get("route"),
            "source_url": report.get("source_url"), "words": report.get("words")}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--match", help="Only URLs whose provider/label/URL/description contains this")
    ap.add_argument("--texts", type=Path, help="Write each text of the bypass run here (reference for agent_skill_test.py)")
    ap.add_argument("--all", action="store_true", help="Every full-text URL, not only those an agent misses")
    ap.add_argument("--strict", action="store_true", help="Read only from the URL's provider (fetch_paper.py --strict-do-not-use)")
    args = ap.parse_args()
    modes = {m: [*f, "--strict-do-not-use"] if args.strict else f for m, f in MODES.items()}
    if args.texts:
        args.texts.mkdir(parents=True, exist_ok=True)
    claude, codex = agent_status("webfetch_preprint_status.json"), agent_status("codex_web_status.json")
    tests = [t for t in select_tests(args.match) if expected_status(t[1]) == "FULL_TEXT"
             and (args.all or claude.get(t[:2]) != "FULL_TEXT" or codex.get(t[:2]) != "FULL_TEXT")]
    results = []
    for provider, label, url, _ in tests:
        row = {"provider": provider, "url_label": label, "url": url,
               "claude": claude.get((provider, label)), "codex": codex.get((provider, label))}
        for mode, flags in modes.items():
            if any(h in url for h in SLOW_HOSTS):
                time.sleep(60)
            text_file = args.texts / text_name(provider, label) if args.texts and mode == "bypass" else None
            row[mode] = run(url, flags, text_file)
        print(f"  {provider:18} {label:22} no_bypass={row['no_bypass']['status']:9} "
              f"{row['no_bypass'].get('route') or '':28} bypass={row['bypass']['status']:9} "
              f"{row['bypass'].get('route') or ''}", flush=True)
        results.append(row)
    if args.match:
        results = merge_results(OUT_FILE, results)
    OUT_FILE.write_text(json.dumps({"generated_at": datetime.now(timezone.utc).isoformat(),
                                    "strict": args.strict, "all": args.all, "results": results}, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
