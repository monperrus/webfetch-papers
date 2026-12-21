"""The Agent+Skill measurement counts only text read on the URL's provider (agent_skill_test.py, render_readme.py)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import agent_skill_test as ast
import render_readme

URL = "https://philarchive.org/archive/DUSWLH"
CONCLUSION = "We conclude that world models in large language models represent causes and principles."


def test_snippet_in_reference_is_verified(tmp_path: Path) -> None:
    ref = tmp_path / "ref.txt"
    ref.write_text("Body. " + CONCLUSION + " References.")
    assert ast.verify("FULL_TEXT", CONCLUSION, URL, URL, ref, tmp_path) == "VERIFIED"


def test_source_on_another_host_is_another_copy(tmp_path: Path) -> None:
    ref = tmp_path / "ref.txt"
    ref.write_text("A different paper entirely, nothing in common with the snippet at all.")
    assert ast.verify("FULL_TEXT", CONCLUSION, "https://arxiv.org/pdf/2401.00001", URL, ref, tmp_path) == "OTHER_COPY"
    assert ast.verify("FULL_TEXT", CONCLUSION, "https://arxiv.org/pdf/2401.00001", URL, None, tmp_path) == "OTHER_COPY"


def test_wayback_copy_of_the_provider_is_not_another_copy() -> None:
    assert ast.same_provider("https://web.archive.org/web/2024id_/" + URL, URL)
    assert not ast.same_provider("https://web.archive.org/web/2024id_/https://arxiv.org/abs/1", URL)


def test_wrong_snippet_with_reference_is_wrong(tmp_path: Path) -> None:
    ref = tmp_path / "ref.txt"
    ref.write_text("Body. " + CONCLUSION)
    assert ast.verify("FULL_TEXT", "An invented sentence that the paper never says anywhere.", URL, URL, ref,
                      tmp_path) == "WRONG"


def test_non_full_text_is_not_checked(tmp_path: Path) -> None:
    assert ast.verify("BLOCKED", "", "", URL, None, tmp_path) == ""


def row(claude: tuple[str, str], codex: tuple[str, str]) -> dict:
    return {"claude": {"status": claude[0], "check": claude[1]}, "codex": {"status": codex[0], "check": codex[1]}}


def test_skill_column_is_the_worse_agent_and_another_copy_is_an_error() -> None:
    assert render_readme.skill_status(row(("FULL_TEXT", "VERIFIED"), ("FULL_TEXT", "VERIFIED_SOURCE"))) == "FULL_TEXT"
    assert render_readme.skill_status(row(("FULL_TEXT", "VERIFIED"), ("ABSTRACT_ONLY", ""))) == "ABSTRACT_ONLY"
    assert render_readme.skill_status(row(("FULL_TEXT", "VERIFIED"), ("FULL_TEXT", "OTHER_COPY"))) == "ERROR"
    assert render_readme.skill_status({"claude": {"status": "FULL_TEXT", "check": "VERIFIED"}}) is None


def test_abstract_page_without_full_reference_falls_back_to_the_same_papers_full_text(tmp_path: Path) -> None:
    """OpenReview's forum page gives 33 words in strict mode; its PDF, the same paper, is the reference."""
    def stub(url: str, base: Path) -> Path | None:
        return tmp_path / "pdf.txt" if "pdf?id=" in url else None
    ast.fetch_text, real = stub, ast.fetch_text
    try:
        ref = ast.reference("OpenReview", "abstract page (forum)", "https://openreview.net/forum?id=3Sv9wfwXPW",
                            tmp_path)
    finally:
        ast.fetch_text = real
    assert ref == tmp_path / "pdf.txt"


def test_soft_hyphen_at_line_end_joins_the_word(tmp_path: Path) -> None:
    """ACM's PDF text: 'sys\u00ad\\ntems can often be dramatically im\u00ad\\nproved by simply scaling them up.'"""
    ref = tmp_path / "ref.txt"
    ref.write_text("The performance of deep learning sys\u00ad\ntems can often be dramatically im\u00ad\n"
                   "proved by simply scaling them up.")
    snippet = "The performance of deep learning systems can often be dramatically improved by simply scaling them up."
    assert ast.verify("FULL_TEXT", snippet, URL, URL, ref, tmp_path) == "VERIFIED"
