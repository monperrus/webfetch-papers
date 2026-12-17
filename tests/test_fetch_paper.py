"""Checks of skills/read-scientific-papers/fetch_paper.py.

Offline tests always run. The network tests fetch real papers of the matrix and run only
with WEBFETCH_NETWORK=1: `WEBFETCH_NETWORK=1 pytest tests/test_fetch_paper.py`.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "skills" / "read-scientific-papers"))

from fetch_paper import (
    citation_meta,
    classify,
    fetch_paper,
    parse_ids,
    xml_to_text,
)


@pytest.mark.parametrize("raw, field, value", [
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


def test_classify_boundaries() -> None:
    assert classify("word " * 1500) == "FULL_TEXT"
    assert classify("word " * 1499) == "PARTIAL"
    assert classify("Just a moment... Enable JavaScript and cookies to continue") == "BLOCKED"


def test_citation_meta_both_attribute_orders() -> None:
    html = ('<meta name="citation_pdf_url" content="/x.pdf">'
            '<meta content="10.1/abc" name="citation_doi">')
    assert citation_meta(html) == {"citation_pdf_url": "/x.pdf", "citation_doi": "10.1/abc"}


def test_xml_to_text_drops_references() -> None:
    xml = (b"<article><front><article-title>T</article-title></front><body><p>Body text.</p></body>"
           b"<back><ref-list><p>Ref entry</p></ref-list></back></article>")
    text = xml_to_text(xml)
    assert "Body text." in text and "Ref entry" not in text


network = pytest.mark.skipif(os.environ.get("WEBFETCH_NETWORK") != "1", reason="set WEBFETCH_NETWORK=1")


# Papers of the matrix whose host the agents' web-fetch tools could not read in full,
# and that a plain HTTP client reaches through the route named here (measured 2026-12-17).
@network
@pytest.mark.parametrize("paper, route", [
    ("https://arxiv.org/abs/1706.03762", "arxiv-html"),
    ("hep-th/9711200", "arxiv-pdf"),  # boundary: no HTML rendering, falls back to the PDF
    ("https://www.biorxiv.org/content/10.1101/2020.02.07.937862v1.full", "biorxiv-jats"),
    ("https://www.medrxiv.org/content/10.1101/2020.04.09.20059360v1.full", "medrxiv-jats"),
    ("https://zenodo.org/records/8355191", "zenodo-api"),
    ("https://osf.io/preprints/socarxiv/hcnfg", "osf-download"),
    ("https://psyarxiv.com/tgzdk/", "osf-download"),
    ("https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7386622/", ("europepmc-xml", "ncbi-efetch")),
    ("https://peerj.com/articles/13500/", ("europepmc-xml", "ncbi-efetch")),
    ("https://eartharxiv.org/repository/view/5000/", "direct"),
    ("https://kth.diva-portal.org/smash/get/diva2:1953484/FULLTEXT01.pdf", "direct"),
])
def test_full_text_routes(paper: str, route: str | tuple[str, ...]) -> None:
    res = fetch_paper(paper)
    assert res.status == "FULL_TEXT", res.attempts
    assert res.route in ((route,) if isinstance(route, str) else route)


# Known negatives: blocked hosts with no open copy elsewhere. The tool must say so, not invent text.
@network
@pytest.mark.parametrize("paper", [
    "https://dl.acm.org/doi/10.1145/1294261.1294281",
    "https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4573321",
])
def test_blocked_hosts_report_nothing(paper: str) -> None:
    res = fetch_paper(paper)
    assert res.status == "NOTHING" and not res.text
    assert any(a.outcome == "BLOCKED" for a in res.attempts)
