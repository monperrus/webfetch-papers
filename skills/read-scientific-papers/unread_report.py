#!/usr/bin/env python3
"""Summarize the fetch log: which papers could not be read, why, and which routes worked.

fetch_paper.py appends every run to ~/.local/state/read-scientific-papers/fetch-log.jsonl. This report
turns it into the list to give the user (papers not read) and the list to improve the skill with
(hosts that fail, and the tier that last worked on each host).

Usage:
  unread_report.py                  # papers not read in full, newest first, with the reason
  unread_report.py --since 2026-12-01
  unread_report.py --hosts          # per host: runs, full-text reads, failures, routes that worked
  unread_report.py --json
Prints nothing when every paper was read.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # `python -I` leaves the script's dir out

from _papers import LOG_FILE


def load(since: str | None) -> list[dict]:
    if not LOG_FILE.exists():
        return []
    rows = []
    for line in LOG_FILE.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if not since or r.get("ts", "") >= since:
            rows.append(r)
    return rows


def reason(r: dict) -> str:
    outs = [a for a in r.get("attempts", []) if a.get("outcome") in ("BLOCKED", "ERROR")]
    if not outs:
        return "only the abstract or a short page" if r["status"] in ("PARTIAL", "ABSTRACT") else "no route applied"
    seen = []
    for a in outs:
        s = f"{a['route']}: {a['outcome']} {a.get('note', '')}".strip()
        if s not in seen:
            seen.append(s)
    return "; ".join(seen[-3:])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--since", help="ISO date, e.g. 2026-12-01")
    ap.add_argument("--hosts", action="store_true", help="per-host summary, to improve the skill")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    rows = load(a.since)
    # the latest run per (input, mode) decides: a paper read on a retry is not unread
    latest: dict[tuple[str, str], dict] = {}
    for r in rows:
        latest[(r["input"], r.get("mode", "full_text"))] = r
    if a.hosts:
        agg: dict[str, dict] = defaultdict(lambda: {"runs": 0, "read": 0, "failed": 0, "worked": defaultdict(int)})
        for r in rows:
            h = agg[r.get("host", "unknown")]
            h["runs"] += 1
            wanted = "ABSTRACT" if r.get("mode") == "abstract" else "FULL_TEXT"
            if r["status"] == wanted:
                h["read"] += 1
                h["worked"][f"{r['route']} ({r.get('via', '')})"] += 1
            else:
                h["failed"] += 1
        items = sorted(agg.items(), key=lambda kv: (-kv[1]["failed"], kv[0]))
        if a.json:
            print(json.dumps({k: {**v, "worked": dict(v["worked"])} for k, v in items}, indent=2))
        else:
            for host, v in items:
                worked = ", ".join(f"{k} x{n}" for k, n in sorted(v["worked"].items(), key=lambda kv: -kv[1]))
                print(f"{host:32} runs {v['runs']:3}  read {v['read']:3}  failed {v['failed']:3}  {worked}")
        return 0
    unread = [r for r in latest.values()
              if r["status"] != ("ABSTRACT" if r.get("mode") == "abstract" else "FULL_TEXT")]
    unread.sort(key=lambda r: r.get("ts", ""), reverse=True)
    if a.json:
        print(json.dumps([{"input": r["input"], "host": r.get("host"), "mode": r.get("mode"), "status": r["status"],
                           "ts": r.get("ts"), "reason": reason(r)} for r in unread], indent=2))
    else:
        for r in unread:
            print(f"{r.get('ts', '')[:10]}  {r['status']:8}  {r['input']}\n            {reason(r)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
