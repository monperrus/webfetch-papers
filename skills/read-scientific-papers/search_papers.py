#!/usr/bin/env python3
"""Search scholarly indexes for papers; print one line per paper with its identifiers.

Sources: OpenAlex (default: every field, 250M+ works, abstracts and open-access links), Semantic
Scholar (`s2`: relevance ranking tuned for papers; with --snippets, passages of the paper text that match,
which finds a paper by what it says, not by its title), arXiv (preprints, newest first with --sort date),
Europe PMC (life sciences). DBLP and Google Scholar challenge scripts, so they are not used.

Semantic Scholar answers 429 to anonymous clients under load, and its snippet search needs a key. The key
is read from S2_API_KEY, else from the keyring: S2_KEYRING="service:name" (default: semanticscholar:api_key,
then login2:semanticscholar_key).

Usage:
  search_papers.py "QUERY" [-n 10] [--source openalex|s2|arxiv|europepmc] [--snippets] [--from-year 2020]
                   [--oa] [--sort relevance|date|cited] [--json]

Each result gives the title, year, venue, citation count, DOI, arXiv id and an open-access URL when
known: pass the DOI or arXiv id to fetch_paper.py.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # `python -I` leaves the script's dir out

from _papers import UA_TOOL, get, get_json

ATOM = "{http://www.w3.org/2005/Atom}"


def openalex(q: str, n: int, from_year: int | None, oa: bool, sort: str) -> list[dict]:
    filters = [f"from_publication_date:{from_year}-01-01"] if from_year else []
    if oa:
        filters.append("is_oa:true")
    params = {"search": q, "per_page": str(n),
              "select": "doi,title,publication_year,primary_location,cited_by_count,open_access,ids,locations"}
    if filters:
        params["filter"] = ",".join(filters)
    if sort == "date":
        params["sort"] = "publication_date:desc"
    elif sort == "cited":
        params["sort"] = "cited_by_count:desc"
    d = get_json("https://api.openalex.org/works?" + urllib.parse.urlencode(params)) or {}
    out = []
    for w in d.get("results", []):
        arxiv = next((m.group(1) for loc in w.get("locations") or []
                      if (m := re.search(r"arxiv\.org/(?:abs|pdf)/([\w.\-/]+?)(?:v\d+)?(?:\.pdf)?$",
                                         loc.get("landing_page_url") or ""))), "")
        src = ((w.get("primary_location") or {}).get("source") or {})
        out.append({"title": w.get("title"), "year": w.get("publication_year"), "venue": src.get("display_name"),
                    "cited_by": w.get("cited_by_count"), "doi": (w.get("doi") or "").removeprefix("https://doi.org/"),
                    "arxiv": arxiv, "oa_url": (w.get("open_access") or {}).get("oa_url"), "source": "openalex"})
    return out


def arxiv(q: str, n: int, from_year: int | None, oa: bool, sort: str) -> list[dict]:
    terms = re.findall(r'"[^"]+"|\S+', q)  # every word or "quoted phrase" must match
    params = {"search_query": " AND ".join(f"all:{t}" for t in terms), "max_results": str(n)}
    if sort == "date":
        params |= {"sortBy": "submittedDate", "sortOrder": "descending"}
    r = get("https://export.arxiv.org/api/query?" + urllib.parse.urlencode(params))[-1]
    if not r.ok:
        return []
    out = []
    for e in ET.fromstring(r.body).iter(f"{ATOM}entry"):
        year = int((e.findtext(f"{ATOM}published") or "0")[:4])
        if from_year and year < from_year:
            continue
        aid = re.sub(r"v\d+$", "", (e.findtext(f"{ATOM}id") or "").rsplit("/abs/", 1)[-1])
        out.append({"title": " ".join((e.findtext(f"{ATOM}title") or "").split()), "year": year, "venue": "arXiv",
                    "cited_by": None, "doi": e.findtext("{http://arxiv.org/schemas/atom}doi") or "",
                    "arxiv": aid, "oa_url": f"https://arxiv.org/abs/{aid}", "source": "arxiv"})
    return out


def europepmc(q: str, n: int, from_year: int | None, oa: bool, sort: str) -> list[dict]:
    query = q + (f" AND PUB_YEAR:[{from_year} TO 3000]" if from_year else "") + (" AND OPEN_ACCESS:y" if oa else "")
    params = {"query": query, "format": "json", "pageSize": str(n), "resultType": "lite"}
    if sort == "date":
        params["sort"] = "P_PDATE_D desc"
    elif sort == "cited":
        params["sort"] = "CITED desc"
    d = get_json("https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + urllib.parse.urlencode(params)) or {}
    return [{"title": r.get("title"), "year": int(r["pubYear"]) if r.get("pubYear") else None,
             "venue": r.get("journalTitle") or r.get("bookOrReportDetails", {}).get("publisher"),
             "cited_by": r.get("citedByCount"), "doi": r.get("doi", ""), "arxiv": "",
             "oa_url": f"https://europepmc.org/article/PMC/{r['pmcid']}" if r.get("pmcid") else None,
             "pmcid": r.get("pmcid", ""), "source": "europepmc"}
            for r in ((d.get("resultList") or {}).get("result") or [])]


def s2_key() -> str:
    if key := os.environ.get("S2_API_KEY"):
        return key
    os.environ.setdefault("DBUS_SESSION_BUS_ADDRESS", f"unix:path=/run/user/{os.getuid()}/bus")  # cron, sched
    try:
        import keyring
    except ImportError:
        return ""
    wanted = [os.environ["S2_KEYRING"]] if os.environ.get("S2_KEYRING") else \
        ["semanticscholar:api_key", "login2:semanticscholar_key"]
    for pair in wanted:
        service, _, name = pair.partition(":")
        try:
            if key := keyring.get_password(service, name):
                return key
        except Exception:   # noqa: BLE001, S112  no keyring backend: try the next, then go anonymous
            continue
    return ""


def _s2(path: str, params: dict | None = None, body: dict | None = None) -> dict | list | None:
    url = "https://api.semanticscholar.org/graph/v1/" + path + ("?" + urllib.parse.urlencode(params) if params else "")
    headers = {"User-Agent": UA_TOOL, "Content-Type": "application/json"}
    if key := s2_key():
        headers["x-api-key"] = key
    data = json.dumps(body).encode() if body else None
    for wait in (0, 3, 10):  # 429 under load, even with a key
        if wait:
            import time
            time.sleep(wait)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers), timeout=40) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code != 429:
                print(f"semantic scholar: HTTP {e.code}", file=sys.stderr)
                return None
        except (OSError, ValueError):
            return None
    print("semantic scholar: HTTP 429 (rate limited; set S2_API_KEY)", file=sys.stderr)
    return None


S2_FIELDS = "title,year,venue,citationCount,externalIds,openAccessPdf"


def _s2_hit(p: dict, snippet: dict | None = None) -> dict:
    ext = p.get("externalIds") or {}
    hit = {"title": p.get("title"), "year": p.get("year"), "venue": p.get("venue") or None,
           "cited_by": p.get("citationCount"), "doi": ext.get("DOI") or "", "arxiv": ext.get("ArXiv") or "",
           "oa_url": (p.get("openAccessPdf") or {}).get("url") or None, "corpus_id": ext.get("CorpusId"),
           "source": "s2"}
    if snippet:
        hit["section"] = snippet.get("section")
        hit["snippet"] = " ".join((snippet.get("text") or "").split())
    return hit


def s2(q: str, n: int, from_year: int | None, oa: bool, sort: str) -> list[dict]:
    params: dict = {"query": q, "limit": min(n, 100), "fields": S2_FIELDS}
    if from_year:
        params["year"] = f"{from_year}-"
    if oa:
        params["openAccessPdf"] = ""
    d = _s2("paper/search", params)
    hits = [_s2_hit(p) for p in (d or {}).get("data", [])] if isinstance(d, dict) else []
    if sort == "date":
        hits.sort(key=lambda h: h["year"] or 0, reverse=True)
    elif sort == "cited":
        hits.sort(key=lambda h: h["cited_by"] or 0, reverse=True)
    return hits


def s2_snippets(q: str, n: int, from_year: int | None, oa: bool, sort: str) -> list[dict]:
    """Passages of paper text (body or abstract) that match the query, with their paper's identifiers."""
    params: dict = {"query": q, "limit": min(n, 100)}
    if from_year:
        params["year"] = f"{from_year}-"
    d = _s2("snippet/search", params)
    rows = (d or {}).get("data", []) if isinstance(d, dict) else []
    ids = [f"CorpusId:{r['paper']['corpusId']}" for r in rows]
    papers = _s2("paper/batch", {"fields": S2_FIELDS}, {"ids": ids}) if ids else []
    by_id = {str(((p or {}).get("externalIds") or {}).get("CorpusId")): p for p in (papers or []) if p}
    return [_s2_hit(by_id.get(str(r["paper"]["corpusId"]), {"title": r["paper"].get("title")}), r.get("snippet"))
            for r in rows]


SOURCES = {"openalex": openalex, "s2": s2, "arxiv": arxiv, "europepmc": europepmc}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("query")
    ap.add_argument("-n", type=int, default=10, help="number of results (default 10)")
    ap.add_argument("--source", choices=sorted(SOURCES), default="openalex")
    ap.add_argument("--snippets", action="store_true", help="Semantic Scholar: match passages of the paper text")
    ap.add_argument("--from-year", type=int)
    ap.add_argument("--oa", action="store_true", help="open-access papers only")
    ap.add_argument("--sort", choices=["relevance", "date", "cited"], default="relevance")
    ap.add_argument("--json", action="store_true", help="one JSON object per line")
    a = ap.parse_args(argv)
    search = s2_snippets if a.snippets else SOURCES[a.source]
    hits = search(a.query, a.n, a.from_year, a.oa, a.sort)
    for h in hits:
        if a.json:
            print(json.dumps(h))
        else:
            ident = h["doi"] or (f"arXiv:{h['arxiv']}" if h["arxiv"] else h.get("pmcid", ""))
            cites = f" [{h['cited_by']} cit.]" if h["cited_by"] is not None else ""
            oa = " OA" if h["oa_url"] else ""
            print(f"{h['year']}  {h['title']} | {h['venue'] or '-'}{cites}{oa} | {ident}")
            if h.get("snippet"):
                print(f"      [{h.get('section') or '-'}] {h['snippet'][:400]}")
    return 0 if hits else 4


if __name__ == "__main__":
    sys.exit(main())
