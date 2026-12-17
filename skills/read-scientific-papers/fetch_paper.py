#!/usr/bin/env python3
"""Fetch the full text of a scientific paper as plain text, through the route that works.

Give it a URL, a DOI, an arXiv id or a PMCID. It tries, in order, the routes measured to
return the paper body to a plain HTTP client (arXiv HTML, Europe PMC XML, bioRxiv/medRxiv
JATS, the Zenodo, OSF and figshare file APIs, OpenAlex open-access locations, the URL
itself), and stops at the first one that yields full text. It never solves a bot challenge.

Usage:
  fetch_paper.py ID_OR_URL [-o paper.txt] [--json]

Exit codes: 0 full text written; 3 only partial text (abstract); 4 nothing readable.
Standard library only; PDFs need `pdftotext` (poppler-utils) on PATH.
"""
from __future__ import annotations

import argparse
import gzip
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import ClassVar

UA = "Mozilla/5.0 (compatible; read-scientific-papers/1.0)"
TIMEOUT = 40
FULL_TEXT_WORDS = 1500  # below this, a page is an abstract, a stub or a challenge
CHALLENGE_MARKERS = (
    "just a moment...", "checking your browser", "enable javascript and cookies",
    "cf-chl", "captcha", "access denied", "are you a robot",
)


@dataclass
class Attempt:
    route: str
    url: str
    outcome: str  # FULL_TEXT | PARTIAL | BLOCKED | ERROR | SKIPPED
    words: int = 0
    note: str = ""


@dataclass
class Result:
    status: str = "NOTHING"
    text: str = ""
    source_url: str = ""
    route: str = ""
    attempts: list[Attempt] = field(default_factory=list)


# ---------------------------------------------------------------- HTTP and text

def http_get(url: str, accept: str = "*/*", retries: int = 1) -> tuple[int, str, bytes]:
    """GET with one retry on a timeout or a 5xx: the scholarly APIs fail transiently."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept,
                                               "Accept-Encoding": "gzip"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            body = resp.read()
            if resp.headers.get("Content-Encoding") == "gzip":
                body = gzip.decompress(body)
            return resp.status, resp.headers.get("Content-Type", ""), body
    except urllib.error.HTTPError as e:
        if e.code >= 500 and retries:
            time.sleep(3)
            return http_get(url, accept, retries - 1)
        return e.code, e.headers.get("Content-Type", "") if e.headers else "", e.read() or b""
    except (TimeoutError, urllib.error.URLError):
        if retries:
            time.sleep(3)
            return http_get(url, accept, retries - 1)
        raise


def get_json(url: str) -> dict | None:
    code, _ctype, body = http_get(url, "application/json")
    if code != 200:
        return None
    try:
        return json.loads(body)
    except ValueError:
        return None


class _HTMLText(HTMLParser):
    SKIP: ClassVar[set[str]] = {"script", "style", "nav", "header", "footer", "noscript", "svg", "button", "form"}

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.depth = 0

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag in self.SKIP:
            self.depth += 1
        elif tag in {"p", "div", "br", "h1", "h2", "h3", "h4", "li", "section", "tr"}:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.SKIP and self.depth:
            self.depth -= 1

    def handle_data(self, data: str) -> None:
        if not self.depth:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    p = _HTMLText()
    p.feed(html)
    return _tidy("".join(p.parts))


def xml_to_text(data: bytes) -> str:
    """JATS / Europe PMC XML: title, abstract and body, without references and tables of floats."""
    root = ET.fromstring(data)
    for tag in ("ref-list", "table-wrap-foot", "back"):
        for parent in root.iter():
            for child in list(parent):
                if child.tag.split("}")[-1] == tag:
                    parent.remove(child)
    out = []
    for elem in root.iter():
        name = elem.tag.split("}")[-1]
        if name in {"article-title", "title", "p"}:
            out.append("".join(elem.itertext()).strip())
    return _tidy("\n\n".join(x for x in out if x))


def pdf_to_text(data: bytes) -> str:
    exe = shutil.which("pdftotext")
    if not exe:
        raise RuntimeError("pdftotext not found: install poppler-utils")
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(data)
        f.flush()
        out = subprocess.run([exe, "-layout", f.name, "-"], capture_output=True, timeout=120, check=False)
    return _tidy(out.stdout.decode("utf-8", "replace"))


def _tidy(s: str) -> str:
    s = re.sub(r"[ \t\r\f\v]+\n", "\n", s)
    return re.sub(r"\n{3,}", "\n\n", s).strip()


def is_challenge(text: str) -> bool:
    head = text[:4000].lower()
    return any(m in head for m in CHALLENGE_MARKERS)


def classify(text: str) -> str:
    if is_challenge(text) and len(text.split()) < FULL_TEXT_WORDS:
        return "BLOCKED"
    return "FULL_TEXT" if len(text.split()) >= FULL_TEXT_WORDS else "PARTIAL"


META_RE = re.compile(r'<meta\s+[^>]*name="(citation_pdf_url|citation_doi|citation_arxiv_id)"[^>]*content="([^"]+)"', re.IGNORECASE)
META_REV_RE = re.compile(r'<meta\s+[^>]*content="([^"]+)"[^>]*name="(citation_pdf_url|citation_doi|citation_arxiv_id)"', re.IGNORECASE)


def citation_meta(html: str) -> dict[str, str]:
    """The Highwire `citation_*` tags that landing pages carry for Google Scholar."""
    meta = {k.lower(): v for k, v in META_RE.findall(html)}
    meta.update({k.lower(): v for v, k in META_REV_RE.findall(html) if k.lower() not in meta})
    return meta


def fetch_text(url: str) -> tuple[str, str, dict[str, str]]:
    """GET a URL and turn PDF, XML or HTML into text. Returns (outcome-or-'', text, citation meta)."""
    code, ctype, body = http_get(url)
    if code != 200:
        snippet = body[:4000].decode("utf-8", "replace")
        outcome = "BLOCKED" if code in (401, 403, 418, 429) or is_challenge(snippet) else "ERROR"
        return outcome, f"HTTP {code}", {}
    if body[:5] == b"%PDF-":
        return "", pdf_to_text(body), {}
    if "xml" in ctype and b"<html" not in body[:2000].lower():
        return "", xml_to_text(body), {}
    html = body.decode("utf-8", "replace")
    return "", html_to_text(html), citation_meta(html)


# ---------------------------------------------------------------- identifiers

ARXIV_RE = re.compile(r"(?:arxiv\.org/(?:abs|pdf|html)/|ar5iv(?:\.labs)?\.arxiv\.org/html/|arxiv:)"
                      r"([a-z\-]+/\d{7}|\d{4}\.\d{4,5})(v\d+)?", re.IGNORECASE)
BARE_ARXIV_RE = re.compile(r"^(\d{4}\.\d{4,5}|[a-z\-]+/\d{7})(v\d+)?$", re.IGNORECASE)
DOI_RE = re.compile(r"(10\.\d{4,9}/[^\s?#\"<>]+)")
PMC_RE = re.compile(r"(PMC\d+)", re.IGNORECASE)
# Publishers whose landing pages block clients but whose URL carries the DOI.
URL_DOI_PATTERNS = [
    (re.compile(r"peerj\.com/articles/(\d+)"), "10.7717/peerj.{}"),
    (re.compile(r"elifesciences\.org/articles/(\d+)"), "10.7554/eLife.{}"),
    (re.compile(r"journals\.plos\.org/\w+/article\?id=(10\.[^&]+)"), "{}"),
]


@dataclass
class Ids:
    raw: str
    url: str = ""
    arxiv: str = ""
    doi: str = ""
    pmcid: str = ""


def parse_ids(s: str) -> Ids:
    s = s.strip()
    ids = Ids(raw=s, url=s if s.startswith("http") else "")
    if m := ARXIV_RE.search(s) or BARE_ARXIV_RE.match(s):
        ids.arxiv = m.group(1)
    if m := PMC_RE.search(s):
        ids.pmcid = m.group(1).upper()
    for pat, tpl in URL_DOI_PATTERNS:
        if m := pat.search(s):
            ids.doi = tpl.format(urllib.parse.unquote(m.group(1)))
    if not ids.doi and (m := DOI_RE.search(urllib.parse.unquote(s))):
        doi = m.group(1).rstrip(".")
        doi = re.sub(r"(v\d+)?(\.full(\.pdf)?)?$", "", doi) if doi.startswith("10.1101/") else doi
        ids.doi = doi
    if ids.doi.lower().startswith("10.48550/arxiv."):
        ids.arxiv = ids.arxiv or ids.doi[len("10.48550/arxiv."):]
    return ids


# ---------------------------------------------------------------- routes
# Each route yields (route name, url to fetch) candidates, or raises nothing when it does not apply.

Route = Callable[[Ids], Iterator[tuple[str, str]]]


def r_arxiv(ids: Ids) -> Iterator[tuple[str, str]]:
    if ids.arxiv:
        yield "arxiv-html", f"https://arxiv.org/html/{ids.arxiv}"
        yield "arxiv-pdf", f"https://arxiv.org/pdf/{ids.arxiv}"


def _pmcid_from_doi(doi: str) -> str:
    q = urllib.parse.quote(doi)
    d = get_json(f"https://pmc.ncbi.nlm.nih.gov/tools/idconv/api/v1/articles/?ids={q}&format=json")
    for rec in (d or {}).get("records", []):
        if rec.get("pmcid"):
            return rec["pmcid"]
    d = get_json("https://www.ebi.ac.uk/europepmc/webservices/rest/search?format=json&resultType=lite&query="
                 + urllib.parse.quote(f'DOI:"{doi}"'))
    for rec in ((d or {}).get("resultList") or {}).get("result", []):
        if rec.get("pmcid"):
            return rec["pmcid"]
    return ""


def r_europepmc(ids: Ids) -> Iterator[tuple[str, str]]:
    pmcid = ids.pmcid or (_pmcid_from_doi(ids.doi) if ids.doi and not ids.arxiv else "")
    if pmcid:
        yield "europepmc-xml", f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/fullTextXML"
        yield "ncbi-efetch", f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pmc&id={pmcid[3:]}"


def r_biorxiv(ids: Ids) -> Iterator[tuple[str, str]]:
    if not ids.doi.startswith("10.1101/"):
        return
    for server in ("biorxiv", "medrxiv"):
        d = get_json(f"https://api.biorxiv.org/details/{server}/{ids.doi}")
        coll = (d or {}).get("collection") or []
        if coll and coll[-1].get("jatsxml"):
            yield f"{server}-jats", coll[-1]["jatsxml"]
            yield f"{server}-pdf", f"https://www.{server}.org/content/{ids.doi}v{coll[-1].get('version', 1)}.full.pdf"
            return


def r_zenodo(ids: Ids) -> Iterator[tuple[str, str]]:
    m = re.search(r"zenodo\.org/(?:records?|api/records)/(\d+)", ids.raw) or \
        re.match(r"10\.5281/zenodo\.(\d+)", ids.doi)
    if not m:
        return
    d = get_json(f"https://zenodo.org/api/records/{m.group(1)}")
    for f in (d or {}).get("files", []):
        if f.get("key", "").lower().endswith(".pdf"):
            yield "zenodo-api", f["links"]["self"]


def r_osf(ids: Ids) -> Iterator[tuple[str, str]]:
    m = re.search(r"(?:osf\.io/(?:preprints/\w+/|download/)?|psyarxiv\.com/|socarxiv\.org/)([a-z0-9]{5})\b", ids.raw)
    if not m and (dm := re.match(r"10\.31(?:234|219|235|222)/(?:osf\.io/)?([a-z0-9]{5})", ids.doi, re.IGNORECASE)):
        m = dm
    if m:
        yield "osf-download", f"https://osf.io/download/{m.group(1)}/"


def r_figshare(ids: Ids) -> Iterator[tuple[str, str]]:
    m = re.search(r"figshare\.com/(?:ndownloader/)?articles/(?:[^/]+/)*?(\d{6,})", ids.raw)
    if not m:
        return
    d = get_json(f"https://api.figshare.com/v2/articles/{m.group(1)}")
    for f in (d or {}).get("files", []):
        if f.get("name", "").lower().endswith(".pdf"):
            yield "figshare-api", f["download_url"]


def r_openalex(ids: Ids) -> Iterator[tuple[str, str]]:
    if not ids.doi or ids.arxiv:
        return
    d = get_json(f"https://api.openalex.org/works/doi:{urllib.parse.quote(ids.doi)}")
    if not d:
        return
    seen = set()
    for loc in [d.get("best_oa_location") or {}] + (d.get("locations") or []):
        for key in ("pdf_url", "landing_page_url"):
            u = loc.get(key)
            if not u or u in seen:
                continue
            seen.add(u)
            if (m := ARXIV_RE.search(u)):  # an arXiv copy: use its HTML first
                yield from r_arxiv(Ids(raw=u, arxiv=m.group(1)))
            elif key == "pdf_url" or loc.get("is_oa"):
                yield "openalex-oa", u


def r_direct(ids: Ids) -> Iterator[tuple[str, str]]:
    if ids.url:
        yield "direct", ids.url
    elif ids.doi:
        yield "doi-resolver", f"https://doi.org/{ids.doi}"


ROUTES: list[Route] = [r_arxiv, r_biorxiv, r_europepmc, r_zenodo, r_osf, r_figshare, r_openalex, r_direct]


def fetch_paper(s: str) -> Result:
    res = Result()
    best_partial: tuple[str, str, str] | None = None
    tried: set[str] = set()
    queue = [parse_ids(s)]
    while queue:
        ids = queue.pop(0)
        for route in ROUTES:
            try:
                candidates = list(route(ids))
            except Exception as e:  # noqa: BLE001  a metadata API down must not stop the other routes
                res.attempts.append(Attempt(route.__name__[2:], "", "ERROR", note=str(e)[:200]))
                continue
            for name, url in candidates:
                if url in tried:
                    continue
                tried.add(url)
                try:
                    outcome, text, meta = fetch_text(url)
                except Exception as e:  # noqa: BLE001  one bad URL must not stop the others
                    res.attempts.append(Attempt(name, url, "ERROR", note=str(e)[:200]))
                    continue
                if outcome:
                    res.attempts.append(Attempt(name, url, outcome, note=text))
                    continue
                outcome = classify(text)
                res.attempts.append(Attempt(name, url, outcome, words=len(text.split())))
                if outcome == "FULL_TEXT":
                    res.status, res.text, res.source_url, res.route = "FULL_TEXT", text, url, name
                    return res
                if outcome == "PARTIAL" and (best_partial is None or len(text) > len(best_partial[0])):
                    best_partial = (text, url, name)
                # A landing page names its PDF and its identifiers: follow them once.
                if meta and len(tried) < 25:
                    if pdf := meta.get("citation_pdf_url"):
                        queue.append(Ids(raw=pdf, url=urllib.parse.urljoin(url, pdf)))
                    found = parse_ids(" ".join(filter(None, [meta.get("citation_doi"), meta.get("citation_arxiv_id")
                                                             and f"arxiv:{meta['citation_arxiv_id']}"])))
                    if (found.doi and found.doi != ids.doi) or (found.arxiv and found.arxiv != ids.arxiv):
                        queue.append(found)
    if best_partial:
        res.status = "PARTIAL"
        res.text, res.source_url, res.route = best_partial
    return res


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("paper", help="URL, DOI, arXiv id or PMCID")
    ap.add_argument("-o", "--output", help="write the text here (default: stdout)")
    ap.add_argument("--json", action="store_true", help="print a JSON report (with -o, the text goes to the file)")
    a = ap.parse_args(argv)
    res = fetch_paper(a.paper)
    if a.output and res.text:
        with open(a.output, "w", encoding="utf-8") as f:
            f.write(res.text + "\n")
    if a.json:
        report = {"status": res.status, "route": res.route, "source_url": res.source_url,
                  "words": len(res.text.split()), "output": a.output or None,
                  "attempts": [vars(x) for x in res.attempts]}
        if not a.output:
            report["text"] = res.text
        print(json.dumps(report, indent=2))
    else:
        if not a.output and res.text:
            print(res.text)
        print(f"{res.status} via {res.route or '-'} {res.source_url}".rstrip(), file=sys.stderr)
        for x in res.attempts:
            if x.outcome != "FULL_TEXT":
                print(f"  {x.outcome:9} {x.route:15} {x.url} {x.note}".rstrip(), file=sys.stderr)
    return {"FULL_TEXT": 0, "PARTIAL": 3}.get(res.status, 4)


if __name__ == "__main__":
    sys.exit(main())
