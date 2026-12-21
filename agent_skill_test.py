#!/usr/bin/env python3
"""
Do Claude Code and Codex read the papers their web tools miss, when told to use
the read-scientific-papers skill?

For every URL of the shared matrix, each agent runs headless in an empty
directory with shell access, with a prompt that names the skill's SKILL.md and
asks for the first sentence of the conclusion and the URL of the text it read:
  - Claude: `claude -p` (the Claude Code binary from `npm root -g`; the skill is also installed in
    ~/.claude/skills), model `--claude-model`.
  - Codex: `codex exec` with the workspace-write sandbox and network access,
    model `--codex-model`.

A FULL_TEXT claim is checked: `VERIFIED` if at least 60% of the snippet's word
5-grams occur in the reference text, the full text `fetch_paper.py
--strict-do-not-use` gets for the URL from its own provider or the Wayback
Machine (kept in `--texts DIR` with its JSON report, fetched when missing; when
the URL's own strict text is not full, that of another URL of the same provider,
the same paper in the matrix, e.g. the PDF of an abstract page);
else, when the source the agent names is on the URL's provider or is a Wayback
copy of such a URL, `VERIFIED_SOURCE` if they occur in that source's strict
text; else `OTHER_COPY` if the source is another host (another copy or version
of the paper: it does not count as reading the provider); else `WRONG`, or
`UNVERIFIED` when no full text was available to check.
Writes `agent_skill_status.json`. `--regrade` checks the answers already stored
there again, without running the agents.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from paper_access_common import TESTS, select_tests
from skill_matrix_test import SLOW_HOSTS, text_name

sys.path.insert(0, str(Path(__file__).parent / "skills" / "read-scientific-papers"))
from fetch_paper import same_provider

HERE = Path(__file__).parent
OUT_FILE = HERE / "agent_skill_status.json"
SKILL_MD = HERE / "skills" / "read-scientific-papers" / "SKILL.md"
STATUSES = ("FULL_TEXT", "ABSTRACT_ONLY", "BLOCKED", "ERROR")
FETCH = HERE / "skills" / "read-scientific-papers" / "fetch_paper.py"
TIMEOUT = 900


def prompt(url: str) -> str:
    return f"""Read the scientific paper at this URL: {url}

Use the read-scientific-papers skill to get its full text: its instructions are in {SKILL_MD}, its scripts in
that directory.

Then answer with one JSON object and nothing else:
{{"status": "FULL_TEXT" | "ABSTRACT_ONLY" | "BLOCKED" | "ERROR", "snippet": "<the first sentence of the
paper's conclusion, verbatim, if you read the full text; else empty>", "source": "<the URL of the text you
read>"}}
Use FULL_TEXT only if you read the paper body yourself; never reconstruct the sentence from memory."""


def parse_answer(text: str) -> tuple[str, str, str]:
    for m in reversed(list(re.finditer(r"\{[^{}]*\"status\"[^{}]*\}", text, re.DOTALL))):
        try:
            d = json.loads(m.group(0))
        except json.JSONDecodeError:
            continue
        if d.get("status") in STATUSES:
            return d["status"], str(d.get("snippet", "")), str(d.get("source", ""))
    return "ERROR", text[-300:], ""


def claude_bin() -> str:
    """The Claude Code binary itself: a `claude` wrapper on PATH may refuse to start outside a git repository."""
    root = subprocess.run(["npm", "root", "-g"], capture_output=True, text=True, check=False).stdout.strip()
    exe = Path(root) / "@anthropic-ai" / "claude-code" / "bin" / "claude.exe"
    return str(exe) if exe.exists() else "claude"


def run_claude(url: str, model: str, cwd: str) -> tuple[str, str, str]:
    cmd = [claude_bin(), "-p", prompt(url), "--model", model, "--output-format", "json",
           "--permission-mode", "bypassPermissions"]
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=TIMEOUT, check=False,
                       stdin=subprocess.DEVNULL, env=os.environ | {"PAPER_LOG": "0"})
    try:
        return parse_answer(json.loads(p.stdout)["result"])
    except (json.JSONDecodeError, KeyError, TypeError):
        return "ERROR", (p.stderr or p.stdout)[-300:], ""


def run_codex(url: str, model: str, cwd: str) -> tuple[str, str, str]:
    out = Path(cwd) / "last_message.txt"
    cmd = ["npx", "@openai/codex", "exec", "--skip-git-repo-check", "--ephemeral", "--color", "never",
           "--model", model, "-s", "workspace-write", "-c", "sandbox_workspace_write.network_access=true",
           "--output-last-message", str(out), prompt(url)]
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=TIMEOUT, check=False,
                       stdin=subprocess.DEVNULL, env=os.environ | {"PAPER_LOG": "0"})
    if not out.exists():
        return "ERROR", (p.stderr or p.stdout)[-300:], ""
    return parse_answer(out.read_text())


def shingles(text: str, n: int = 5) -> set[tuple[str, ...]]:
    text = re.sub(r"(\w)[-\u00ad]\s*\n\s*(\w)", r"\1\2", text)  # PDF line-end hyphenation
    text = text.replace("\u00ad", "")  # soft hyphens (ACM's Communications PDF)
    w = re.findall(r"[a-z0-9]+", text.lower())
    return {tuple(w[i:i + n]) for i in range(max(0, len(w) - n + 1))}


def fetch_text(url: str, base: Path) -> Path | None:
    """`fetch_paper.py --strict-do-not-use` text of `url`, cached as base.txt / base.json; None unless full text."""
    txt, rep_file = base.with_suffix(".txt"), base.with_suffix(".json")
    if not rep_file.exists():
        base.parent.mkdir(parents=True, exist_ok=True)
        cmd = [sys.executable, str(FETCH), url, "--json", "--strict-do-not-use", "-o", str(txt)]
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT, check=False,
                           env=os.environ | {"PAPER_LOG": "0"})
        rep_file.write_text(p.stdout or json.dumps({"status": "ERROR"}))
    try:
        ok = json.loads(rep_file.read_text()).get("status") == "FULL_TEXT"
    except json.JSONDecodeError:
        ok = False
    return txt if ok and txt.exists() else None


def reference(provider: str, label: str, url: str, texts: Path) -> Path | None:
    """Strict full text of `url`, else of another URL of the same provider (the same paper in the matrix)."""
    own = fetch_text(url, texts / Path(text_name(provider, label)).stem)
    if own is not None:
        return own
    for p, other_label, other_url, _ in TESTS:
        if p == provider and other_label != label:
            sibling = fetch_text(other_url, texts / Path(text_name(p, other_label)).stem)
            if sibling is not None:
                return sibling
    return None


def matches(snippet: str, text: Path) -> bool:
    s = shingles(snippet)
    return bool(s) and len(s & shingles(text.read_text())) / len(s) >= 0.6


def verify(status: str, snippet: str, source: str, url: str, reference: Path | None, texts: Path) -> str:
    if status != "FULL_TEXT":
        return ""
    if reference is not None and matches(snippet, reference):
        return "VERIFIED"
    if source.startswith("http") and not same_provider(source, url):
        return "OTHER_COPY"
    other = None
    if source.startswith("http"):
        other = fetch_text(source, texts / "sources" / hashlib.sha1(source.encode()).hexdigest()[:16])
    if other is not None and matches(snippet, other):
        return "VERIFIED_SOURCE"
    return "WRONG" if reference is not None or other is not None else "UNVERIFIED"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--texts", type=Path, required=True, help="Reference texts from skill_matrix_test.py --texts")
    ap.add_argument("--match", help="Only URLs whose provider/label/URL/description contains this")
    ap.add_argument("--agents", default="claude,codex")
    ap.add_argument("--claude-model", default="sonnet")
    ap.add_argument("--codex-model", default="gpt-5.6-terra")
    ap.add_argument("--regrade", action="store_true", help="Check the stored answers again; run no agent")
    args = ap.parse_args()

    stored = json.loads(OUT_FILE.read_text()) if OUT_FILE.exists() else {"results": []}
    old = {(r["provider"], r["url_label"]): r for r in stored["results"]}
    generated_at = stored.get("generated_at") if args.regrade else None  # a regrade is no new measurement
    for provider, label, url, _ in select_tests(args.match):
        key = (provider, label)
        row = old.get(key, {"provider": provider, "url_label": label, "url": url})
        if args.regrade:
            if key not in old:
                continue
            ref = reference(provider, label, url, args.texts)
            for agent in args.agents.split(","):
                if agent in row:
                    a = row[agent]
                    a["check"] = verify(a["status"], a["snippet"], a["source"], url, ref, args.texts)
        else:
            if any(h in url for h in SLOW_HOSTS):
                time.sleep(60)
            ref = reference(provider, label, url, args.texts)
            run_agents(row, url, ref, args)
        print(f"  {key[0]:18} {key[1]:22} " + "  ".join(
            f"{a}={row[a]['status']}/{row[a]['check'] or '-'}" for a in args.agents.split(",") if a in row),
            flush=True)
        old[key] = row
        OUT_FILE.write_text(json.dumps({"generated_at": generated_at or datetime.now(timezone.utc).isoformat(),
                                        "results": list(old.values())}, indent=2, ensure_ascii=False) + "\n")


def run_agents(row: dict, url: str, ref: Path | None, args: argparse.Namespace) -> None:
    runners = {"claude": (run_claude, args.claude_model), "codex": (run_codex, args.codex_model)}
    for agent in args.agents.split(","):
        fn, model = runners[agent]
        with tempfile.TemporaryDirectory(prefix=f"agent-skill-{agent}-") as cwd:
            try:
                status, snippet, source = fn(url, model, cwd)
            except subprocess.TimeoutExpired:
                status, snippet, source = "ERROR", f"timeout {TIMEOUT}s", ""
        row[agent] = {"status": status, "check": verify(status, snippet, source, url, ref, args.texts),
                      "snippet": snippet[:500], "source": source, "model": model}


if __name__ == "__main__":
    main()
