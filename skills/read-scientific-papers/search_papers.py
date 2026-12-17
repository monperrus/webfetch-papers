#!/usr/bin/env python3
"""Search scholarly indexes for papers; print one line per paper with its identifiers.

Sources: OpenAlex (default: every field, 250M+ works, abstracts and open-access links), arXiv
(preprints, newest first with --sort date), Europe PMC (life sciences). DBLP and Google Scholar
challenge scripts, and Semantic Scholar rate-limits them without an API key, so they are not used.

Usage:
  search_papers.py "QUERY" [-n 10] [--source openalex|arxiv|europepmc] [--from-year 2020] [--oa] [--json]

Each result gives the title, year, venue, citation count, DOI, arXiv id and an open-access URL when
known: pass the DOI or arXiv id to fetch_paper.py.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET

from _papers import get, get_json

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


SOURCES = {"openalex": openalex, "arxiv": arxiv, "europepmc": europepmc}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("query")
    ap.add_argument("-n", type=int, default=10, help="number of results (default 10)")
    ap.add_argument("--source", choices=sorted(SOURCES), default="openalex")
    ap.add_argument("--from-year", type=int)
    ap.add_argument("--oa", action="store_true", help="open-access papers only")
    ap.add_argument("--sort", choices=["relevance", "date", "cited"], default="relevance")
    ap.add_argument("--json", action="store_true", help="one JSON object per line")
    a = ap.parse_args(argv)
    hits = SOURCES[a.source](a.query, a.n, a.from_year, a.oa, a.sort)
    for h in hits:
        if a.json:
            print(json.dumps(h))
        else:
            ident = h["doi"] or (f"arXiv:{h['arxiv']}" if h["arxiv"] else h.get("pmcid", ""))
            cites = f" [{h['cited_by']} cit.]" if h["cited_by"] is not None else ""
            oa = " OA" if h["oa_url"] else ""
            print(f"{h['year']}  {h['title']} | {h['venue'] or '-'}{cites}{oa} | {ident}")
    return 0 if hits else 4


if __name__ == "__main__":
    sys.exit(main())
