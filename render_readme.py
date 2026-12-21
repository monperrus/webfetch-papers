#!/usr/bin/env python3
"""
Regenerate README.md's Per-URL Comparison and Summary Counts tables from the agent datasets.

A status that is the complete result for its URL (FULL_TEXT, or
ABSTRACT_ONLY on an "abstract page", see paper_access_common.expected_status)
shows as ✅. Rows are ordered by availability, most available first: the sum
of both agents' scores (complete result 3, ABSTRACT_ONLY elsewhere 2,
OVERFLOW 1, BLOCKED/ERROR/missing 0), then the better of the two, then the
order of the shared TESTS matrix. The Agent+Skill column
(agent_skill_status.json) is Claude and Codex told to use the
read-scientific-papers skill: per URL the worse of the two agents' statuses,
where a FULL_TEXT whose conclusion sentence was not verified in text read
on the URL's provider (agent_skill_test.py check VERIFIED or
VERIFIED_SOURCE) counts as ERROR; FULL_TEXT is complete on an abstract page too. It does
not change the order, and is absent while agent_skill_status.json has no row. The tables sit between the PER_URL_TABLE
and SUMMARY_TABLE markers in README.md; everything else is left as is.

  render_readme.py           rewrite the tables (silent if unchanged)
  render_readme.py --check   exit 1 if a README table is stale
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from paper_access_common import ICON, TESTS, expected_status

ROOT = Path(__file__).parent
README = ROOT / "README.md"
DATASETS = {
    "Claude": ROOT / "webfetch_preprint_status.json",
    "Codex": ROOT / "codex_web_status.json",
}
AGENT_SKILL = ROOT / "agent_skill_status.json"
SKILL_COLUMN = "Agent+Skill"
SKILL_AGENTS = ("claude", "codex")
VERIFIED = ("VERIFIED", "VERIFIED_SOURCE")
SCORE = {"FULL_TEXT": 3, "ABSTRACT_ONLY": 2, "OVERFLOW": 1, "BLOCKED": 0, "ERROR": 0}


def score(key: tuple[str, str], status: str | None) -> int:
    if status is not None and status == expected_status(key[1]):
        return 3
    return SCORE.get(status or "", 0)


def complete(key: tuple[str, str], status: str | None, agent: str) -> bool:
    return status == expected_status(key[1]) or (agent == SKILL_COLUMN and status == "FULL_TEXT")


def cell(key: tuple[str, str], status: str | None, agent: str = "") -> str:
    if status is None:
        return "—"
    icon = "✅" if complete(key, status, agent) else ICON[status]
    return f"{icon} `{status}`"
STATUSES = ["FULL_TEXT", "ABSTRACT_ONLY", "OVERFLOW", "BLOCKED", "ERROR"]


def skill_status(row: dict) -> str | None:
    """The worse of the agents' statuses; an unverified FULL_TEXT counts as ERROR."""
    worst = None
    for agent in SKILL_AGENTS:
        r = row.get(agent)
        if r is None:
            return None
        status = r["status"]
        if status == "FULL_TEXT" and r.get("check") not in VERIFIED:
            status = "ERROR"
        worst = status if worst is None or STATUSES.index(status) > STATUSES.index(worst) else worst
    return worst


def load_statuses() -> dict[str, dict[tuple[str, str], str]]:
    statuses = {
        agent: {(r["provider"], r["url_label"]): r["status"]
                for r in json.loads(path.read_text())["results"]}
        for agent, path in DATASETS.items()
    }
    rows = json.loads(AGENT_SKILL.read_text())["results"] if AGENT_SKILL.exists() else []
    skill = {k: s for r in rows if (s := skill_status(r)) is not None for k in [(r["provider"], r["url_label"])]}
    if skill:  # no column until agent_skill_test.py has measured something
        statuses[SKILL_COLUMN] = skill
    return statuses


def render_table(statuses: dict[str, dict[tuple[str, str], str]]) -> str:
    order = {(t[0], t[1]): i for i, t in enumerate(TESTS)}
    keys = {k for per_agent in statuses.values() for k in per_agent}

    def rank(key: tuple[str, str]) -> tuple[int, int, int]:
        scores = [score(key, s.get(key)) for a, s in statuses.items() if a != SKILL_COLUMN]
        return (-sum(scores), -max(scores), order.get(key, len(order)))

    agents = list(statuses)
    lines = [
        "| Provider | URL type | " + " | ".join(agents) + " |",
        "|----------|----------|" + "|".join(":" + "-" * max(len(a) - 2, 1) + ":" for a in agents) + "|",
    ]
    for key in sorted(keys, key=rank):
        cells = [cell(key, statuses[agent].get(key), agent) for agent in agents]
        lines.append(f"| {key[0]} | {key[1]} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def render_summary(statuses: dict[str, dict[tuple[str, str], str]]) -> str:
    lines = [
        "| Agent | ✅ complete | " + " | ".join(STATUSES) + " | Total |",
        "|------|-----------:|" + "|".join("-" * (len(s) + 1) + ":" for s in STATUSES) + "|------:|",
    ]
    for agent, per_url in statuses.items():
        n_complete = sum(complete(key, status, agent) for key, status in per_url.items())
        counts = [sum(status == s for status in per_url.values()) for s in STATUSES]
        lines.append(f"| {agent} | {n_complete} | " + " | ".join(map(str, counts)) + f" | {len(per_url)} |")
    return "\n".join(lines)


def replace_block(text: str, name: str, body: str) -> str:
    start = f"<!-- {name}:START (generated by render_readme.py, do not edit) -->"
    end = f"<!-- {name}:END -->"
    if start not in text or end not in text:
        raise SystemExit(f"{README.name}: missing {start!r} / {end!r} markers")
    head, rest = text.split(start, 1)
    _, tail = rest.split(end, 1)
    return f"{head}{start}\n{body}\n{end}{tail}"


def render_readme(text: str) -> str:
    statuses = load_statuses()
    text = replace_block(text, "PER_URL_TABLE", render_table(statuses))
    return replace_block(text, "SUMMARY_TABLE", render_summary(statuses))


def main_update() -> None:
    """Rewrite the README tables from the datasets; called by the harnesses."""
    text = README.read_text()
    new = render_readme(text)
    if new != text:
        README.write_text(new)
        print(f"Updated generated tables in {README.name}")


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0].strip())
    ap.add_argument("--check", action="store_true", help="exit 1 if the README table is stale")
    args = ap.parse_args()
    text = README.read_text()
    new = render_readme(text)
    if new == text:
        return
    if args.check:
        sys.exit(f"{README.name}: generated tables are stale; run render_readme.py")
    main_update()


if __name__ == "__main__":
    main()
