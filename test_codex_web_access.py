#!/usr/bin/env python3
"""Codex CLI harness for testing paper accessibility across the shared URL matrix."""

from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import render_readme
from paper_access_common import ICON, STATUS_ORDER, merge_results, select_tests

OUT_DIR = Path(__file__).parent
DEFAULT_MODEL = "gpt-5.6-terra"  # gpt-5.5 is no longer accepted with a ChatGPT account
DEFAULT_OUTPUT = OUT_DIR / "codex_web_status.json"
DEFAULT_TIMEOUT_SECONDS = 240
DEFAULT_DELAY_SECONDS = 1.0
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["status", "note", "snippet"],
    "properties": {
        "status": {
            "type": "string",
            "enum": ["FULL_TEXT", "ABSTRACT_ONLY", "OVERFLOW", "BLOCKED", "ERROR"],
        },
        "note": {"type": "string"},
        "snippet": {"type": "string"},
    },
}


def build_prompt(url: str) -> str:
    return f"""Use Codex live web access to inspect this exact URL: {url}

Classify only what is reachable from that URL itself. Do not switch to alternative mirrors, DOI landing pages, or different copies of the paper.

Task:
- Determine whether the actual paper body is accessible from this URL.
- If the full paper body is accessible, return the first sentence of the conclusion verbatim in `snippet`.
- If only abstract, metadata, or a landing page is visible, use `ABSTRACT_ONLY`.
- If access is denied, blocked, anti-bot gated, login-walled, or otherwise refused, use `BLOCKED`.
- If the content is too large to handle cleanly, use `OVERFLOW`.
- If there is a fetch/runtime/parsing failure or you remain uncertain, use `ERROR`.

Keep `note` short and factual. If you cannot directly verify the conclusion from the URL content, do not guess `FULL_TEXT`."""


class CodexCLIError(RuntimeError):
    """`codex exec` failed before measuring anything."""


def run_codex(prompt: str, model: str, timeout_seconds: int) -> dict[str, str]:
    with tempfile.TemporaryDirectory(prefix="codex-webfetch-") as tmpdir:
        tmpdir_path = Path(tmpdir)
        schema_path = tmpdir_path / "schema.json"
        output_path = tmpdir_path / "last_message.json"
        schema_path.write_text(json.dumps(SCHEMA), encoding="utf-8")

        cmd = [
            "npx", "@openai/codex",
            "--search",
            "exec",
            "--skip-git-repo-check",
            "--ephemeral",
            "--ignore-user-config",
            "--ignore-rules",
            "--color", "never",
            "--model", model,
            "--output-schema", str(schema_path),
            "--output-last-message", str(output_path),
            prompt,
        ]
        completed = subprocess.run(
            cmd,
            cwd=OUT_DIR,
            stdin=subprocess.DEVNULL,  # else `codex exec` waits for EOF on an inherited pipe
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )

        if completed.returncode != 0:
            # The CLI itself failed (unsupported model, no login): not a web-access result.
            detail = completed.stderr.strip() or completed.stdout.strip()
            raise CodexCLIError(f"codex exec exited with code {completed.returncode}: {detail[-500:]}")

        if not output_path.exists():
            return {
                "status": "ERROR",
                "note": "Codex CLI produced no final message file.",
                "snippet": completed.stdout.strip()[:500],
            }

        raw = output_path.read_text(encoding="utf-8").strip()
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            return {
                "status": "ERROR",
                "note": "Codex CLI returned non-JSON output despite schema enforcement.",
                "snippet": raw[:500],
            }

        status = payload.get("status")
        if status not in STATUS_ORDER:
            return {
                "status": "ERROR",
                "note": "Codex CLI returned an unknown status.",
                "snippet": raw[:500],
            }
        return {
            "status": status,
            "note": str(payload.get("note", ""))[:500],
            "snippet": str(payload.get("snippet", ""))[:1000],
        }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default=DEFAULT_MODEL,
                        help=f"Codex model to use (default: {DEFAULT_MODEL})")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT,
                        help=f"Output JSON path (default: {DEFAULT_OUTPUT.name})")
    parser.add_argument("--match",
                        help="Substring filter over provider, label, URL, or description. With it "
                             "(or --limit), the rows run replace the same rows in --output; the others are kept.")
    parser.add_argument("--limit", type=int,
                        help="Only run the first N matching tests.")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_SECONDS,
                        help=f"Per-URL timeout in seconds (default: {DEFAULT_TIMEOUT_SECONDS})")
    parser.add_argument("--delay", type=float, default=DEFAULT_DELAY_SECONDS,
                        help=f"Sleep between URL runs in seconds (default: {DEFAULT_DELAY_SECONDS})")
    args = parser.parse_args()

    selected_tests = select_tests(args.match, args.limit)
    if not selected_tests:
        raise SystemExit("No tests matched the requested filters.")

    print(f"Testing {len(selected_tests)} URLs with Codex CLI web access\n")
    results = []

    for provider, url_label, url, description in selected_tests:
        print(f"  {provider:20} {url_label:20} ", end="", flush=True)
        try:
            outcome = run_codex(build_prompt(url), args.model, args.timeout)
        except CodexCLIError as e:
            raise SystemExit(f"\nerror: {e}\nNothing written to {args.output}.") from e
        except subprocess.TimeoutExpired:
            outcome = {
                "status": "ERROR",
                "note": "Codex CLI timed out.",
                "snippet": f"timeout after {args.timeout} seconds",
            }

        print(f"{ICON.get(outcome['status'], '?')} {outcome['status']}")
        results.append({
            "provider": provider,
            "url_label": url_label,
            "url": url,
            "description": description,
            "model": args.model,
            "status": outcome["status"],
            "note": outcome["note"],
            "snippet": outcome["snippet"],
        })
        time.sleep(args.delay)

    if args.match or args.limit is not None:
        results = merge_results(args.output, results)
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "agent": "Codex",
        "model": args.model,
        "tool": "Codex CLI live web access (--search)",
        "method": (
            "Opened the shared URL matrix through `codex exec --search` and "
            "classified each result into the shared taxonomy."
        ),
        "results": results,
    }
    args.output.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if args.output == DEFAULT_OUTPUT:
        render_readme.main_update()

    print(f"\nWrote {args.output}")
    counts = Counter(result["status"] for result in results)
    print("\nSummary:")
    for status in STATUS_ORDER:
        if status in counts:
            print(f"  {ICON[status]} {status:<15} {counts[status]:2} / {len(results)}")


if __name__ == "__main__":
    main()
