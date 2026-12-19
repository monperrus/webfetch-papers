#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["curl_cffi", "pymupdf"]  # pymupdf: for ~/bin/pdftotext, the column-aware shim
# ///
"""Fetch the full text, or the abstract, of a scientific paper as plain text.

Give it a URL, a DOI, an arXiv id or a PMCID.

Full text (default): a first pass tries the open routes, which answer a plain HTTP client (arXiv
HTML, bioRxiv/medRxiv JATS, Europe PMC and NCBI XML, the Zenodo, OSF and figshare file APIs,
OpenAlex open-access copies, the landing page's citation_pdf_url, the URL itself). If none gives
the body, the URLs that refused are looked up in the Wayback Machine (raw `id_` capture), and then
retried with curl_cffi browser impersonation and a Cloudflare solver (FlareSolverr/Byparr) if one
runs (--no-bypass skips this last pass). Every request tries a tool User-Agent, then a browser one.

Abstract (--abstract): arXiv API, Europe PMC, OpenAlex, Crossref, then the landing page's meta tags.

Usage:
  fetch_paper.py ID_OR_URL [-o paper.txt] [--abstract] [--no-bypass] [--json]

Run it with `uv run fetch_paper.py ...`: uv installs curl_cffi from the header above.

Exit codes: 0 got what was asked; 3 got only part (an abstract when the full text was asked); 4 nothing.
Every run is appended to ~/.local/state/read-scientific-papers/fetch-log.jsonl (PAPER_LOG=0 to skip),
which unread_report.py summarizes. PDFs need `pdftotext` (poppler-utils); bypass uses `curl_cffi` if installed.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.parse
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # `python -I` leaves the script's dir out

from _papers import (
    ARTICLE_BODY_WORDS,
    Ids,
    article_text,
    get,
    get_json,
    host_of,
    html_to_text,
    is_full_text,
    log_run,
    page_meta,
    parse_ids,
    tidy,
    to_text,
    words,
    xml_to_text,
)

ABSTRACT_WORDS = 40


@dataclass
class Attempt:
    route: str
    url: str
    outcome: str  # FULL_TEXT | ABSTRACT | PARTIAL | BLOCKED | ERROR | SKIPPED (strict mode)
    via: str = ""
    words: int = 0
    note: str = ""


@dataclass
class Result:
    status: str = "NOTHING"  # FULL_TEXT | ABSTRACT | PARTIAL | NOTHING
    text: str = ""
    source_url: str = ""
    route: str = ""
    via: str = ""
    attempts: list[Attempt] = field(default_factory=list)


# ---------------------------------------------------------------- full-text routes
# Each route yields (route name, url) candidates for the ids it understands.

Route = Callable[[Ids], Iterator[tuple[str, str]]]


def r_arxiv(ids: Ids) -> Iterator[tuple[str, str]]:
    if ids.arxiv:
        yield "arxiv-html", f"https://arxiv.org/html/{ids.arxiv}"
        yield "arxiv-pdf", f"https://arxiv.org/pdf/{ids.arxiv}"


def pmcid_from_doi(doi: str) -> str:
    q = urllib.parse.quote(doi)
    d = get_json(f"https://pmc.ncbi.nlm.nih.gov/tools/idconv/api/v1/articles/?ids={q}&format=json")
    for rec in (d or {}).get("records", []):
        if rec.get("pmcid"):
            return rec["pmcid"]
    return ""


def r_europepmc(ids: Ids) -> Iterator[tuple[str, str]]:
    pmcid = ids.pmcid or (pmcid_from_doi(ids.doi) if ids.doi and not ids.arxiv else "")
    if pmcid:
        yield "europepmc-xml", f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/fullTextXML"
        yield "ncbi-efetch", f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pmc&id={pmcid[3:]}"


def r_biorxiv(ids: Ids) -> Iterator[tuple[str, str]]:
    if not ids.doi.startswith("10.1101/"):
        return
    for server in ("biorxiv", "medrxiv"):
        coll = (get_json(f"https://api.biorxiv.org/details/{server}/{ids.doi}") or {}).get("collection") or []
        if coll and coll[-1].get("jatsxml"):
            yield f"{server}-jats", coll[-1]["jatsxml"]
            yield f"{server}-pdf", f"https://www.{server}.org/content/{ids.doi}v{coll[-1].get('version', 1)}.full.pdf"
            return


def r_zenodo(ids: Ids) -> Iterator[tuple[str, str]]:
    m = re.search(r"zenodo\.org/(?:records?|api/records)/(\d+)", ids.raw) or re.match(r"10\.5281/zenodo\.(\d+)", ids.doi)
    if m:
        for f in (get_json(f"https://zenodo.org/api/records/{m.group(1)}") or {}).get("files", []):
            if f.get("key", "").lower().endswith(".pdf"):
                yield "zenodo-api", f["links"]["self"]


def r_osf(ids: Ids) -> Iterator[tuple[str, str]]:
    m = (re.search(r"(?:osf\.io/(?:preprints/\w+/|download/)?|psyarxiv\.com/|socarxiv\.org/)([a-z0-9]{5})\b", ids.raw)
         or re.match(r"10\.31(?:234|219|235|222)/(?:osf\.io/)?([a-z0-9]{5})", ids.doi, re.IGNORECASE))
    if m:
        yield "osf-download", f"https://osf.io/download/{m.group(1)}/"


def r_figshare(ids: Ids) -> Iterator[tuple[str, str]]:
    m = re.search(r"figshare\.com/(?:ndownloader/)?articles/(?:[^/]+/)*?(\d{6,})", ids.raw)
    if m:
        for f in (get_json(f"https://api.figshare.com/v2/articles/{m.group(1)}") or {}).get("files", []):
            if f.get("name", "").lower().endswith(".pdf"):
                yield "figshare-api", f["download_url"]


def r_openalex(ids: Ids) -> Iterator[tuple[str, str]]:
    if not ids.doi or ids.arxiv:
        return
    d = get_json(f"https://api.openalex.org/works/doi:{urllib.parse.quote(ids.doi)}")
    if not d:
        return
    seen = set()
    for loc in [d.get("best_oa_location") or {}, *(d.get("locations") or [])]:
        for key in ("pdf_url", "landing_page_url"):
            u = loc.get(key)
            if not u or u in seen:
                continue
            seen.add(u)
            if a := parse_ids(u).arxiv:  # an arXiv copy: its HTML first
                yield from r_arxiv(Ids(raw=u, arxiv=a))
            elif key == "pdf_url" or loc.get("is_oa"):
                yield "openalex-oa", u


def r_philarchive(ids: Ids) -> Iterator[tuple[str, str]]:
    if m := re.search(r"philarchive\.org/(?:rec|archive)/([A-Z0-9\-]+)", ids.raw):
        yield "philarchive-pdf", f"https://philarchive.org/archive/{m.group(1)}"


def r_acm(ids: Ids) -> Iterator[tuple[str, str]]:
    """ACM DL: the PDF, and the reader page, whose `epubUrl` is a signed `pdfdirect?hmac=` PDF link (from
    a browser HAR, 2026-12-17). Both sit behind a Cloudflare challenge that passes some requests only."""
    if ids.doi.startswith("10.1145/"):
        yield "acm-pdf", f"https://dl.acm.org/doi/pdf/{ids.doi}"
        yield "acm-epdf", f"https://dl.acm.org/doi/epdf/{ids.doi}"


EPUB_URL_RE = re.compile(rb'"epubUrl":"(/doi/pdfdirect/[^"]+)"')


def wayback_url(url: str) -> str:
    """The latest raw capture (`id_`: original bytes, no replay toolbar) of a URL that answered 200, or ''.

    Uses the CDX API, which filters on status more reliably than the availability API. archive.org's
    own URLs are not indexed (CDX answers 403): skipped.
    """
    host = urllib.parse.urlparse(url).netloc.lower()
    if host == "archive.org" or host.endswith(".archive.org"):  # not philarchive.org
        return ""
    q = urllib.parse.urlencode({"url": url, "output": "json", "fl": "timestamp", "filter": "statuscode:200",
                                "limit": "-1", "fastLatest": "true"})
    d = get_json(f"https://web.archive.org/cdx/search/cdx?{q}")
    rows = d[1:] if isinstance(d, list) else []  # first row is the header
    return f"https://web.archive.org/web/{rows[-1][0]}id_/{url}" if rows else ""


def r_direct(ids: Ids) -> Iterator[tuple[str, str]]:
    if ids.url:
        yield "direct", ids.url
    elif ids.doi:
        yield "doi-resolver", f"https://doi.org/{ids.doi}"


ROUTES: list[Route] = [r_arxiv, r_biorxiv, r_europepmc, r_zenodo, r_osf, r_figshare, r_philarchive, r_openalex,
                       r_acm, r_direct]


def _candidates(ids: Ids, res: Result) -> Iterator[tuple[str, str]]:
    for route in ROUTES:
        try:
            yield from list(route(ids))
        except Exception as e:  # noqa: BLE001  a metadata API down must not stop the other routes
            res.attempts.append(Attempt(route.__name__[2:], "", "ERROR", note=str(e)[:200]))


def _try(name: str, url: str, bypass: bool, res: Result) -> tuple[str, str, dict[str, str]]:
    """Fetch one candidate; record the attempt. Returns (outcome, text, page meta)."""
    tries = get(url, bypass=bypass)
    if tries[-1].ok and (m := EPUB_URL_RE.search(tries[-1].body)):  # ACM reader page: fetch its signed PDF
        pdf = urllib.parse.urljoin(url, m.group(1).decode().replace("\\u003d", "="))
        tries += get(pdf, bypass=bypass, referer=url)
    last = tries[-1]
    via = " > ".join(t.via for t in tries)
    if not last.ok:
        outcome = "BLOCKED" if last.code in (0, 202, 401, 403, 418, 429, 503) or last.code == 200 else "ERROR"
        res.attempts.append(Attempt(name, url, outcome, via, note=f"HTTP {last.code}"))
        return outcome, "", {}
    try:
        text = to_text(last)
    except Exception as e:  # noqa: BLE001  a broken PDF or XML is one failed attempt
        res.attempts.append(Attempt(name, url, "ERROR", via, note=str(e)[:200]))
        return "ERROR", "", {}
    meta = page_meta(last.body.decode("utf-8", "replace")) if b"<html" in last.body[:3000].lower() else {}
    is_html = last.body[:5] != b"%PDF-" and not ("xml" in last.ctype and b"<html" not in last.body[:2000].lower())
    outcome = "FULL_TEXT" if is_full_text(text, html=is_html) else "PARTIAL"
    # A page that marks its article body (ACM DL's HTML full text, also where /doi/pdf redirects when the
    # paper has no PDF) is the paper, even when shorter than FULL_TEXT_WORDS or without a "Results" heading.
    if is_html and words(body := article_text(last.body.decode("utf-8", "replace"))) >= ARTICLE_BODY_WORDS:
        text, outcome = body, "FULL_TEXT"
    res.attempts.append(Attempt(name, url, outcome, via, words(text)))
    return outcome, text, meta


# Strict mode (--strict-do-not-use) is for the webfetch-papers measurement only: it reads a URL from its own
# provider, never from another copy of the paper, which is what a reader wants. Domains of one provider:
SAME_PROVIDER = ({"psyarxiv.com", "osf.io"}, {"europepmc.org", "ebi.ac.uk"})
WAYBACK_RE = re.compile(r"^https?://web\.archive\.org/web/\d+(?:id_)?/(.+)$")


def _site(url: str) -> str:
    labels = urllib.parse.urlsplit(url).netloc.lower().split(":")[0].split(".")
    n = 3 if len(labels) >= 3 and len(labels[-1]) == 2 and labels[-2] in ("ac", "co", "gov", "edu", "org") else 2
    return ".".join(labels[-n:])  # core.ac.uk and ebi.ac.uk are two providers


def same_provider(url: str, origin: str) -> bool:
    """`url` is on `origin`'s provider (its domain or an alias), or is a Wayback copy of such a URL."""
    if m := WAYBACK_RE.match(url):
        url = m.group(1)
    a, b = _site(url), _site(origin)
    return a == b or any({a, b} <= group for group in SAME_PROVIDER)


def fetch_full_text(s: str, bypass: bool = True, strict: bool = False) -> Result:
    res = Result()
    if strict and not s.startswith("http"):
        raise ValueError("strict mode needs a URL: it reads only from that URL's provider")
    best: list[tuple[str, str, str]] = []  # partial texts: (text, url, route)
    tried: set[str] = set()
    blocked: list[tuple[str, str]] = []

    def attempt(name: str, url: str, escalate: bool) -> tuple[str, str, dict[str, str]]:
        """Fetch one URL. A landing page that names its PDF counts only if the PDF does not read."""
        tried.add(url)
        if strict and not same_provider(url, s):
            res.attempts.append(Attempt(name, url, "SKIPPED", note="strict: another provider"))
            return "SKIPPED", "", {}
        outcome, text, meta = _try(name, url, escalate, res)
        if outcome == "BLOCKED" and not escalate:
            blocked.append((name, url))
        pdf = urllib.parse.urljoin(url, meta["citation_pdf_url"]) if meta.get("citation_pdf_url") else ""
        if pdf and pdf not in tried:
            p_out, p_text, _ = attempt(f"{name}>citation-pdf", pdf, escalate)
            if p_out == "FULL_TEXT":
                return p_out, p_text, {"_url": pdf, "_route": f"{name}>citation-pdf"}
        if outcome in ("FULL_TEXT", "PARTIAL"):
            best.append((text, url, name))
        return outcome, text, {**meta, "_url": url, "_route": name}

    queue = [parse_ids(s)]
    while queue:
        ids = queue.pop(0)
        for name, url in _candidates(ids, res):
            if url in tried:
                continue
            outcome, text, meta = attempt(name, url, False)
            if outcome == "FULL_TEXT":
                return _done(res, "FULL_TEXT", text, meta["_url"], meta["_route"])
            # A landing page names its identifiers: follow them.
            found = parse_ids(" ".join(filter(None, [meta.get("citation_doi"),
                                                     meta.get("citation_arxiv_id") and f"arxiv:{meta['citation_arxiv_id']}"])))
            if (found.doi and found.doi != ids.doi) or (found.arxiv and found.arxiv != ids.arxiv):
                queue.append(found)
    # The Wayback Machine holds the body of many pages that refuse clients (bioRxiv, medRxiv, Zenodo, PeerJ).
    for name, url in blocked:
        if not (archived := wayback_url(url)) or archived in tried:
            continue
        outcome, text, meta = attempt(f"{name}>wayback", archived, False)
        if outcome == "FULL_TEXT":
            return _done(res, "FULL_TEXT", text, meta["_url"], meta["_route"])
    if bypass:  # last pass: only the URLs that refused a plain client
        for name, url in [b for b in blocked if "web.archive.org" not in b[1]]:
            outcome, text, meta = attempt(name + "+bypass", url, True)
            if outcome == "FULL_TEXT":
                return _done(res, "FULL_TEXT", text, meta["_url"], meta["_route"])
    if best:
        text, url, name = max(best, key=lambda b: len(b[0]))
        _done(res, "PARTIAL", text, url, name)
    return res


def _done(res: Result, status: str, text: str, url: str, route: str) -> Result:
    res.status, res.text, res.source_url, res.route = status, text, url, route
    res.via = next((a.via for a in reversed(res.attempts) if a.url == url), "")
    return res


# ---------------------------------------------------------------- abstract

def _openalex_abstract(inv: dict[str, list[int]] | None) -> str:
    if not inv:
        return ""
    pos = sorted((i, w) for w, idx in inv.items() for i in idx)
    return " ".join(w for _, w in pos)


def fetch_abstract(s: str, bypass: bool = True) -> Result:
    res = Result()
    ids = parse_ids(s)
    sources: list[tuple[str, str, Callable[[], str]]] = []
    if ids.arxiv:
        url = f"https://export.arxiv.org/api/query?id_list={ids.arxiv}"

        def arxiv() -> str:
            r = get(url)[-1]
            m = re.search(rb"<summary>(.*?)</summary>", r.body, re.DOTALL)
            return " ".join(m.group(1).decode().split()) if r.ok and m else ""
        sources.append(("arxiv-api", url, arxiv))
    if ids.doi or ids.pmcid:
        q = f'DOI:"{ids.doi}"' if ids.doi else f"PMCID:{ids.pmcid}"
        url = ("https://www.ebi.ac.uk/europepmc/webservices/rest/search?format=json&resultType=core&query="
               + urllib.parse.quote(q))

        def epmc() -> str:
            hits = ((get_json(url) or {}).get("resultList") or {}).get("result") or []
            return tidy(re.sub(r"<[^>]+>", " ", hits[0].get("abstractText", ""))) if hits else ""
        sources.append(("europepmc", url, epmc))
    if ids.doi:
        oa = f"https://api.openalex.org/works/doi:{urllib.parse.quote(ids.doi)}?select=abstract_inverted_index"
        sources.append(("openalex", oa, lambda: _openalex_abstract((get_json(oa) or {}).get("abstract_inverted_index"))))
        cr = f"https://api.crossref.org/works/{urllib.parse.quote(ids.doi)}"

        def crossref() -> str:
            a = ((get_json(cr) or {}).get("message") or {}).get("abstract", "")
            return xml_to_text(f"<r>{a}</r>".encode()) if a else ""
        sources.append(("crossref", cr, crossref))
    page = ids.url or (f"https://doi.org/{ids.doi}" if ids.doi else "")
    if page:
        def landing() -> str:
            r = get(page, bypass=bypass)[-1]
            if not r.ok:
                return ""
            html = r.body.decode("utf-8", "replace")
            m = page_meta(html)
            found = next((tidy(m[k]) for k in ("citation_abstract", "dc.description", "description",
                                              "og:description") if words(m.get(k, "")) >= ABSTRACT_WORDS), "")
            if found:
                return found
            # no usable meta tag: the paragraph under an "Abstract" heading of the page text
            hit = re.search(r"^\s*abstract[:.]?\s*$\s*(.+?)(?:\n\s*\n|$)", html_to_text(html),
                            re.IGNORECASE | re.MULTILINE | re.DOTALL)
            return " ".join(hit.group(1).split()) if hit else ""
        sources.append(("landing-page", page, landing))
    for name, url, fn in sources:
        try:
            text = fn()
        except Exception as e:  # noqa: BLE001  one source down must not stop the others
            res.attempts.append(Attempt(name, url, "ERROR", note=str(e)[:200]))
            continue
        if words(text) >= ABSTRACT_WORDS:
            res.attempts.append(Attempt(name, url, "ABSTRACT", words=words(text)))
            return _done(res, "ABSTRACT", text, url, name)
        res.attempts.append(Attempt(name, url, "ERROR", words=words(text), note="no abstract"))
    return res


# ---------------------------------------------------------------- CLI

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("paper", help="URL, DOI, arXiv id or PMCID")
    ap.add_argument("-o", "--output", help="write the text here (default: stdout)")
    ap.add_argument("--abstract", action="store_true", help="fetch only the abstract")
    ap.add_argument("--no-bypass", action="store_true", help="no browser User-Agent, curl_cffi or solver")
    ap.add_argument("--json", action="store_true", help="print a JSON report (with -o, the text goes to the file)")
    # Measurement only (webfetch-papers): skips every copy of the paper outside the URL's provider. Hidden from
    # --help on purpose: a reader always wants the other copies.
    ap.add_argument("--strict-do-not-use", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    bypass = not a.no_bypass
    res = fetch_abstract(a.paper, bypass) if a.abstract else fetch_full_text(a.paper, bypass, a.strict_do_not_use)
    wanted = "ABSTRACT" if a.abstract else "FULL_TEXT"
    log_run({"input": a.paper, "host": host_of(a.paper), "mode": "abstract" if a.abstract else "full_text",
             "status": res.status, "route": res.route, "via": res.via, "source_url": res.source_url,
             "attempts": [{"route": x.route, "outcome": x.outcome, "via": x.via, "note": x.note}
                          for x in res.attempts]})
    if a.output and res.text:
        with open(a.output, "w", encoding="utf-8") as f:
            f.write(res.text + "\n")
    if a.json:
        report = {"status": res.status, "route": res.route, "via": res.via, "source_url": res.source_url,
                  "words": words(res.text), "output": a.output or None, "attempts": [vars(x) for x in res.attempts]}
        if not a.output:
            report["text"] = res.text
        print(json.dumps(report, indent=2))
    else:
        if not a.output and res.text:
            print(res.text)
        print(f"{res.status} via {res.route or '-'} {res.source_url}".rstrip(), file=sys.stderr)
        if res.status != wanted:
            for x in res.attempts:
                print(f"  {x.outcome:9} {x.route:22} {x.url} {x.note}".rstrip(), file=sys.stderr)
    if res.status == wanted:
        return 0
    return 3 if res.status in ("PARTIAL", "ABSTRACT") else 4


if __name__ == "__main__":
    sys.exit(main())
