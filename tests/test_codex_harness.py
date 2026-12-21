"""A failing Codex CLI stops test_codex_web_access.py instead of becoming ERROR rows."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_failed_codex_cli_writes_nothing(tmp_path: Path) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    npx = bin_dir / "npx"
    npx.write_text("#!/bin/sh\necho \"ERROR: The 'x' model is not supported\" >&2\nexit 1\n")
    npx.chmod(0o755)
    out = tmp_path / "codex.json"
    p = subprocess.run(
        [sys.executable, str(ROOT / "test_codex_web_access.py"), "--match", "arXiv", "--limit", "1",
         "--delay", "0", "--output", str(out)],
        capture_output=True, text=True, check=False, cwd=ROOT,
        env=os.environ | {"PATH": f"{bin_dir}:{os.environ['PATH']}"},
    )
    assert p.returncode != 0
    assert "not supported" in p.stderr
    assert not out.exists()
