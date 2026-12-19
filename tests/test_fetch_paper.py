"""Checks of the read-scientific-papers skill scripts (skills/read-scientific-papers/).

Offline tests always run. Network tests read real papers of the matrix and run only with
WEBFETCH_NETWORK=1; the bypass tests also need curl_cffi, and the solver tests a running
FlareSolverr-compatible solver (see the skill's SKILL.md):
  WEBFETCH_NETWORK=1 pytest tests/test_fetch_paper.py
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parent.parent / "skills" / "read-scientific-papers"
sys.path.insert(0, str(SKILL))

import _papers  # noqa: E402
import fetch_paper  # noqa: E402
import search_papers  # noqa: E402
import sections  # noqa: E402
import unread_report  # noqa: E402
from _papers import is_challenge, page_meta, parse_ids, xml_to_text  # noqa: E402

os.environ["PAPER_LOG"] = "0"


# ---------------------------------------------------------------- offline

@pytest.mark.parametrize(("raw", "field", "value"), [
    ("https://arxiv.org/abs/1706.03762v7", "arxiv", "1706.03762"),
    ("https://arxiv.org/pdf/1706.03762", "arxiv", "1706.03762"),
    ("hep-th/9711200", "arxiv", "hep-th/9711200"),
    ("10.48550/arXiv.1706.03762", "arxiv", "1706.03762"),
    ("https://www.biorxiv.org/content/10.1101/2020.02.07.937862v1.full.pdf", "doi", "10.1101/2020.02.07.937862"),
    ("https://dl.acm.org/doi/pdf/10.1145/1294261.1294281", "doi", "10.1145/1294261.1294281"),
    ("https://peerj.com/articles/13500/", "doi", "10.7717/peerj.13500"),
    ("https://elifesciences.org/articles/84478", "doi", "10.7554/eLife.84478"),
    ("https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0230068", "doi",
     "10.1371/journal.pone.0230068"),
    ("https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7386622/", "pmcid", "PMC7386622"),
])
def test_parse_ids(raw: str, field: str, value: str) -> None:
    assert getattr(parse_ids(raw), field) == value


def test_challenge_pages_are_recognized() -> None:
    assert is_challenge("<title>Just a moment...</title>")
    assert is_challenge("<title>Making sure you&#39;re not a bot!</title>")  # Anubis (DBLP, HAL)
    assert not is_challenge("<h1>Results</h1><p>The challenge of program repair is ...</p>")


def test_full_text_needs_a_body_section() -> None:
    body = "word " * 1600
    assert _papers.is_full_text(f"# T\n\n## 1 Introduction\n\n{body}\n\n## 5 Conclusion\n\nend")
    assert _papers.is_full_text(f"Abstract\n{body}\n3 Results\nmore")  # pdftotext layout
    assert not _papers.is_full_text(f"## Abstract\n\n{body}\n\n## Recommended publications")  # landing page
    assert not _papers.is_full_text(f"## Abstract\n\nNo full-text available\n\n## Results\n\n{body}")
    assert not _papers.is_full_text("## Introduction\n\nshort\n\n## Conclusion")
    assert _papers.is_full_text(f"1 EINLEITUNG\n{body}\n4 ERGEBNISSE", html=False)  # a PDF in German


ATYPON_PAGE = """<html><head><meta name="citation_title" content="A Column"></head><body>
<nav>ACM is now Open Access</nav><section class="citation-preview">Export Citations</section>
<section id="bodymatter" property="articleBody"><section id="sec-1"><h2>Costs</h2><p>{body}</p></section>
<section id="sec-2"><h2>Where to from Here?</h2><p>The end.</p></section></section>
<section id="sec-recommendations"><h3>Recommendations</h3><p>Another paper</p></section>
<section role="doc-bibliography"><h2>References</h2><p>1. Ref.</p></section></body></html>"""


def test_article_text_keeps_only_the_declared_body() -> None:
    text = _papers.article_text(ATYPON_PAGE.format(body="word " * 600))
    assert text.startswith("# A Column") and "## Where to from Here?" in text and "1. Ref." in text
    assert "Open Access" not in text and "Export Citations" not in text and "Another paper" not in text
    assert _papers.article_text("<html><p>landing page, no declared body</p></html>") == ""


def test_short_declared_body_is_full_text(monkeypatch: pytest.MonkeyPatch) -> None:
    # a CACM column: about 1800 words in all, no "Results" heading, served as HTML by /doi/pdf
    page = ATYPON_PAGE.format(body="word " * 600).encode()
    monkeypatch.setattr(fetch_paper, "get", lambda *a, **k: [_papers.Response(200, "text/html", page, "t")])
    res = fetch_paper.Result()
    assert fetch_paper._try("acm-pdf", "https://dl.acm.org/doi/pdf/10.1145/x", True, res)[0] == "FULL_TEXT"
    page = ATYPON_PAGE.format(body="word " * 100).encode()  # boundary: too short to be a paper
    assert fetch_paper._try("acm-pdf", "https://dl.acm.org/doi/pdf/10.1145/y", True, res)[0] == "PARTIAL"


def test_failed_pdftotext_is_an_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    broken = tmp_path / "pdftotext"
    broken.write_text("#!/bin/sh\necho 'ModuleNotFoundError' >&2\nexit 1\n")
    broken.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    with pytest.raises(RuntimeError, match="ModuleNotFoundError"):
        _papers.pdf_to_text(b"%PDF-1.4")


def test_acm_uses_only_safari184() -> None:
    assert _papers.cffi_profiles("https://dl.acm.org/doi/pdf/10.1145/x") == ("safari184",)
    assert "chrome131" in _papers.cffi_profiles("https://www.medrxiv.org/content/x.full.pdf")


@pytest.mark.parametrize("script", ["fetch_paper.py", "search_papers.py", "unread_report.py", "sections.py"])
def test_scripts_run_isolated(script: str) -> None:
    # `python -I` (no script dir on sys.path) is how agents run scripts next to downloaded files
    out = subprocess.run([sys.executable, "-I", str(SKILL / script), "--help"],
                         check=False, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr


def test_page_meta_both_attribute_orders() -> None:
    html = '<meta name="citation_pdf_url" content="/x.pdf"><meta content="10.1/abc" name="citation_doi">'
    assert page_meta(html) == {"citation_pdf_url": "/x.pdf", "citation_doi": "10.1/abc"}


def test_xml_to_text_headings_and_no_references() -> None:
    xml = (b"<article><front><article-title>T</article-title><abstract><p>Abs.</p></abstract></front>"
           b"<body><sec><title>Results</title><p>Body text.</p>"
           b"<fig><label>Fig 1</label><caption><title>A chart</title></caption></fig></sec></body>"
           b"<back><ref-list><p>Ref entry</p></ref-list></back></article>")
    text = xml_to_text(xml)
    assert "# T" in text and "## Abstract" in text and "## Results" in text and "Body text." in text
    assert "Ref entry" not in text and "## A chart" not in text and "[fig] Fig 1 A chart" in text


def test_html_headings_become_markdown() -> None:
    text = _papers.html_to_text("<h2>2 Background</h2><p>Text.</p><script>x()</script>")
    assert "## 2 Background" in text and "x()" not in text


def test_sections_markdown(tmp_path: Path) -> None:
    f = tmp_path / "p.txt"
    f.write_text("# Title\n\n## 1 Introduction\n\nintro words\n\n### 1.1 Scope\n\nscope\n\n## 2 Method\n\nmethod\n")
    secs = sections.find_sections(f.read_text().splitlines())
    assert [s.title for s in secs] == ["Title", "Introduction", "Scope", "Method"]
    assert [s.number for s in secs][1:] == ["1", "1.1", "2"]


def test_sections_pdf_numbering_must_increase(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    f = tmp_path / "p.txt"
    f.write_text("Abstract\nabs\n1 Introduction\nintro\n4 Transfer defect learning (Nam)\nlist item\n"
                 "2 Approach\nmore\n2.1 Design\nd\n3 Conclusion\nend\nReferences\n[1] x\n")
    assert [s.title for s in sections.find_sections(f.read_text().splitlines())] == \
        ["Abstract", "Introduction", "Approach", "Design", "Conclusion", "References"]
    assert sections.main([str(f), "-s", "2"]) == 0
    assert capsys.readouterr().out.splitlines() == ["2 Approach", "more", "2.1 Design", "d"]


def test_unread_report(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    log = tmp_path / "log.jsonl"
    rows = [
        {"ts": "2026-12-17T10:00:00+00:00", "input": "a", "host": "h1", "mode": "full_text", "status": "NOTHING",
         "route": "", "attempts": [{"route": "direct", "outcome": "BLOCKED", "note": "HTTP 403"}]},
        {"ts": "2026-12-17T10:01:00+00:00", "input": "b", "host": "h2", "mode": "full_text", "status": "PARTIAL",
         "route": "direct", "attempts": []},
        {"ts": "2026-12-17T10:02:00+00:00", "input": "b", "host": "h2", "mode": "full_text", "status": "FULL_TEXT",
         "route": "x", "via": "cffi:safari184", "attempts": []},
    ]
    log.write_text("".join(json.dumps(r) + "\n" for r in rows))
    monkeypatch.setattr(unread_report, "LOG_FILE", log)
    unread_report.main(["--json"])
    out = json.loads(capsys.readouterr().out)
    assert [r["input"] for r in out] == ["a"]  # b was read on its retry
    assert "BLOCKED HTTP 403" in out[0]["reason"]
    unread_report.main(["--hosts", "--json"])
    hosts = json.loads(capsys.readouterr().out)
    assert hosts["h2"]["worked"] == {"x (cffi:safari184)": 1} and hosts["h1"]["failed"] == 1


def test_unread_report_silent_without_failures(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                               capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(unread_report, "LOG_FILE", tmp_path / "none.jsonl")
    assert unread_report.main([]) == 0
    assert capsys.readouterr().out == ""


# ---------------------------------------------------------------- network

@pytest.mark.parametrize(("url", "origin", "same"), [
    ("https://api.biorxiv.org/details/biorxiv/10.1101/x", "https://www.biorxiv.org/content/10.1101/x.full", True),
    ("https://osf.io/download/tgzdk/", "https://psyarxiv.com/tgzdk/", True),  # PsyArXiv is served by OSF
    ("https://ndownloader.figshare.com/files/1", "https://figshare.com/articles/x/1", True),
    ("https://web.archive.org/web/2026id_/https://openreview.net/pdf?id=x", "https://openreview.net/pdf?id=x", True),
    ("https://www.ebi.ac.uk/europepmc/webservices/rest/PMC1/fullTextXML", "https://europepmc.org/article/PMC/PMC1", True),
    ("https://www.ebi.ac.uk/europepmc/webservices/rest/PMC1/fullTextXML", "https://peerj.com/articles/13500/", False),
    ("https://core.ac.uk/download/1.pdf", "https://www.ebi.ac.uk/x", False),  # boundary: both end in ac.uk
    ("https://web.archive.org/web/2026id_/https://doi.org/10.1287/x", "https://papers.ssrn.com/x", False),
    ("https://arxiv.org/pdf/2401.00001", "https://chemrxiv.org/doi/pdf/10.26434/x", False),
])
def test_strict_mode_keeps_only_the_urls_provider(url: str, origin: str, same: bool) -> None:
    assert fetch_paper.same_provider(url, origin) is same


def test_strict_mode_needs_a_url() -> None:
    with pytest.raises(ValueError):
        fetch_paper.fetch_full_text("10.1145/1294261.1294281", strict=True)


network = pytest.mark.skipif(os.environ.get("WEBFETCH_NETWORK") != "1", reason="set WEBFETCH_NETWORK=1")
needs_cffi = pytest.mark.skipif(importlib.util.find_spec("curl_cffi") is None, reason="curl_cffi not installed")


def _solver_up() -> bool:
    for endpoint in _papers.SOLVERS:
        try:
            urllib.request.urlopen(endpoint.removesuffix("/v1"), timeout=3)
            return True
        except OSError:
            continue
    return False


needs_solver = pytest.mark.skipif(not _solver_up(), reason="no FlareSolverr-compatible solver running")


# Papers whose host the agents' web-fetch tools could not read in full, read here through the open
# route named (measured 2026-12-17).
@network
@pytest.mark.parametrize(("paper", "route"), [
    ("https://arxiv.org/abs/1706.03762", "arxiv-html"),
    ("hep-th/9711200", "arxiv-pdf"),  # boundary: no HTML rendering, falls back to the PDF
    ("https://www.biorxiv.org/content/10.1101/2020.02.07.937862v1.full", "biorxiv-jats"),
    ("https://www.medrxiv.org/content/10.1101/2020.04.09.20059360v1.full", "medrxiv-jats"),
    # Zenodo rate-limits a machine after many requests ("unusual traffic"): the Wayback copy then serves
    ("https://zenodo.org/records/8355191", ("zenodo-api", "zenodo-api>wayback")),
    ("https://osf.io/preprints/socarxiv/hcnfg", "osf-download"),
    ("https://psyarxiv.com/tgzdk/", "osf-download"),
    ("https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7386622/", ("europepmc-xml", "ncbi-efetch")),
    ("https://peerj.com/articles/13500/", ("europepmc-xml", "ncbi-efetch")),
    ("https://eartharxiv.org/repository/view/5000/", "direct>citation-pdf"),
    ("https://kth.diva-portal.org/smash/get/diva2:1953484/FULLTEXT01.pdf", "direct"),
])
def test_full_text_open_routes(paper: str, route: str | tuple[str, ...]) -> None:
    res = fetch_paper.fetch_full_text(paper, bypass=False)
    assert res.status == "FULL_TEXT", res.attempts
    assert res.route in ((route,) if isinstance(route, str) else route)


@network
@needs_cffi
def test_curl_cffi_gets_the_medrxiv_pdf() -> None:
    tries = _papers.get("https://www.medrxiv.org/content/10.1101/2020.04.09.20059360v1.full.pdf", bypass=True)
    assert tries[0].code == 403  # a plain client is refused
    assert tries[-1].ok and tries[-1].via.startswith("cffi:") and tries[-1].body[:5] == b"%PDF-"


@network
@needs_cffi
@needs_solver
def test_full_text_solver_cookies_get_the_philarchive_pdf() -> None:
    res = fetch_paper.fetch_full_text("https://philarchive.org/rec/DUSWLH")
    assert res.status == "FULL_TEXT", res.attempts
    assert res.via.split(" > ")[-1].startswith("solver-cookies:")


@network
def test_wayback_raw_capture_of_a_blocked_pdf() -> None:
    url = "https://www.biorxiv.org/content/10.1101/2020.02.07.937862v1.full.pdf"
    archived = fetch_paper.wayback_url(url)
    assert archived.startswith("https://web.archive.org/web/") and archived.endswith("id_/" + url)
    r = _papers.get(archived)[-1]  # served gzip-encoded even unasked: get() decompresses it
    assert r.ok and r.body[:5] == b"%PDF-" and _papers.is_full_text(_papers.to_text(r))
    assert fetch_paper.wayback_url("https://archive.org/download/x/y.pdf") == ""  # not indexed by CDX


# Full-text URLs of the matrix that block Claude's or Codex's web tool and whose Wayback capture holds the
# paper body (wayback_status.json, 2026-12-17). Other routes usually read them first; this checks that the
# Wayback route alone would. Not covered: figshare (the capture is a zip of the files, which to_text does
# not open) and the bioRxiv PDF (test above).
@network
@pytest.mark.parametrize("url", [
    "https://www.biorxiv.org/content/10.1101/2020.02.07.937862v1.full",
    "https://www.medrxiv.org/content/10.1101/2020.04.09.20059360v1.full",
    "https://eartharxiv.org/repository/object/5000/download/9912/",
    "https://www.preprints.org/frontend/manuscript/c739e254736f5f604c2a4686fca1fe46/download_pub",
    "https://zenodo.org/records/8355191/files/2023_masa_Noser.pdf?download=1",  # a German thesis: PDF rule
    "https://kth.diva-portal.org/smash/get/diva2:1953484/FULLTEXT01.pdf",
    "https://f1000research.com/articles/9-58",
    "https://peerj.com/articles/13500/",
    "https://openreview.net/pdf?id=rJ4km2R5t7",
])
def test_wayback_capture_holds_the_full_text(url: str) -> None:
    archived = fetch_paper.wayback_url(url)
    assert archived, f"no 200 capture of {url}"
    res = fetch_paper.Result()
    outcome, _, _ = fetch_paper._try("wayback", archived, False, res)
    assert outcome == "FULL_TEXT", res.attempts


@network
@pytest.mark.parametrize("url", [  # hosts that also block the archive's crawler: Save Page Now captured nothing
    "https://papers.ssrn.com/sol3/Delivery.cfm?abstractid=4573321&mirid=1",
    "https://hal.science/hal-04582397/document",
])
def test_wayback_has_no_capture_of_crawler_blocking_hosts(url: str) -> None:
    assert fetch_paper.wayback_url(url) == ""


@network
@needs_cffi
def test_acm_dl_pdf_through_the_challenge() -> None:
    # Dynamo's PDF, read from ACM itself: safari184 rounds, then the epdf reader's signed link. (Since
    # 2026-12-19 the Wayback Machine also holds this PDF, so fetch_full_text reads it there first.)
    res = fetch_paper.Result()
    for name, url in fetch_paper.r_acm(parse_ids("10.1145/1294261.1294281")):
        if fetch_paper._try(name, url, True, res)[0] == "FULL_TEXT":
            assert res.attempts[-1].via.split(" > ")[-1] == "cffi:safari184"
            return
    pytest.fail(str(res.attempts))


@network
@needs_cffi
def test_acm_html_full_text_without_pdf() -> None:
    # A CACM column with no PDF: /doi/pdf redirects to /doi/full, the HTML full text (2026-12-19).
    res = fetch_paper.fetch_full_text("10.1145/3862776")
    assert res.status == "FULL_TEXT", res.attempts
    assert "Where to from Here?" in res.text and "Export Citations" not in res.text


@network
def test_no_bypass_reports_blocked_without_text() -> None:
    res = fetch_paper.fetch_full_text("https://dl.acm.org/doi/10.1145/1294261.1294281", bypass=False)
    assert res.status != "FULL_TEXT"
    assert any(a.outcome == "BLOCKED" for a in res.attempts)


@network
@pytest.mark.parametrize(("paper", "route"), [
    ("1706.03762", "arxiv-api"),
    ("10.1145/1294261.1294281", ("europepmc", "openalex")),  # a closed ACM paper still has its abstract
    ("https://peerj.com/articles/13500/", ("europepmc", "openalex")),
])
def test_abstract(paper: str, route: str | tuple[str, ...]) -> None:
    res = fetch_paper.fetch_abstract(paper, bypass=False)
    assert res.status == "ABSTRACT", res.attempts
    assert res.route in ((route,) if isinstance(route, str) else route)
    assert 40 <= len(res.text.split()) < 1000


@network
def test_search_openalex_finds_a_known_paper() -> None:
    hits = search_papers.openalex("attention is all you need", 5, None, False, "relevance")
    assert any(h["arxiv"] == "1706.03762" or "attention is all you need" in (h["title"] or "").lower() for h in hits)


@network
def test_search_arxiv_requires_every_term() -> None:
    hits = search_papers.arxiv('"program repair"', 5, None, False, "relevance")
    assert hits and all(h["arxiv"] for h in hits)


needs_s2_key = pytest.mark.skipif(not search_papers.s2_key(), reason="no Semantic Scholar API key")


@network
@needs_s2_key
def test_search_s2_and_snippets_give_identifiers() -> None:
    hits = search_papers.s2("automated program repair", 5, None, False, "relevance")
    assert hits and all(h["corpus_id"] for h in hits)
    snips = search_papers.s2_snippets("overfitting patches in program repair", 3, None, False, "relevance")
    assert snips and all(h["snippet"] for h in snips) and any(h["doi"] or h["arxiv"] for h in snips)
