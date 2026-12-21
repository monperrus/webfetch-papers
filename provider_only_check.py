#!/usr/bin/env python3
"""
Is the paper of each matrix provider available only on that provider?

The matrix measures whether an agent can read a provider, so its paper must
not have another copy an agent could read instead (a published version, an
arXiv version, a deposit elsewhere). For a paper title, this collects every
host that OpenAlex lists for every work with that title (each location's
landing page and PDF, the DOI's registrant) and every arXiv paper with that
title, then removes the provider's own hosts and DOI prefixes (PROVIDERS).
Hosts of aggregators that mirror papers by design (MIRRORS) are reported but
accepted.

  provider_only_check.py check [--match M]   the matrix papers (PAPER_TITLES); exit 1 if one has a copy elsewhere
  provider_only_check.py find PROVIDER [-n N] the most cited works of PROVIDER that pass, as replacement candidates
  --json                                     machine-readable output

Titles match after lowercasing and keeping letters and digits only. OpenAlex requests carry the API key
stored in the Secret Service as `openalex` / `api_key` (`keyring set openalex api_key`); without one, a warning
says the free daily budget shared by the IP address applies.
"""

from __future__ import annotations

import argparse
import functools
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from paper_access_common import MIRROR_PROVIDERS, PAPER_TITLES

UA = "webfetch-papers-provider-only-check/1.0"
OPENALEX = "https://api.openalex.org"

# provider -> (host suffixes it owns, DOI prefixes it registers, OpenAlex source search for `find`)
PROVIDERS: dict[str, tuple[tuple[str, ...], tuple[str, ...], str]] = {
    "arXiv": (("arxiv.org",), ("10.48550",), "arXiv"),
    "bioRxiv": (("biorxiv.org",), ("10.1101",), "bioRxiv"),
    "medRxiv": (("medrxiv.org",), ("10.1101",), "medRxiv"),
    "SSRN": (("ssrn.com",), ("10.2139",), "SSRN Electronic Journal"),
    "TechRxiv": (("techrxiv.org",), ("10.36227",), "TechRxiv"),
    "ChemRxiv": (("chemrxiv.org",), ("10.26434",), "ChemRxiv"),
    "PsyArXiv": (("psyarxiv.com", "osf.io"), ("10.31234",), "PsyArXiv"),
    "EarthArXiv": (("eartharxiv.org",), ("10.31223",), "EarthArXiv"),
    "OSF Preprints": (("osf.io",), ("10.31219", "10.31235"), "SocArXiv (OSF Preprints)"),
    "PhilArchive": (("philarchive.org", "philpapers.org"), (), "PhilArchive"),
    "PREPRINTS.org": (("preprints.org",), ("10.20944",), "Preprints.org"),
    "Zenodo": (("zenodo.org",), ("10.5281",), "Zenodo (CERN European Organization for Nuclear Research)"),
    "figshare": (("figshare.com",), ("10.6084",), "Figshare"),
    "HAL": (("hal.science", "archives-ouvertes.fr", "hal.archives-ouvertes.fr"), (), "HAL (Le Centre pour la Communication Scientifique Directe)"),
    "DIVA Portal": (("diva-portal.org", "urn.kb.se"), (), "DiVA (Digitala Vetenskapliga Arkivet)"),
    "PLOS ONE": (("plos.org", "plosone.org"), ("10.1371",), "PLoS ONE"),
    "eLife": (("elifesciences.org",), ("10.7554",), "eLife"),
    "F1000Research": (("f1000research.com",), ("10.12688",), "F1000Research"),
    "PeerJ": (("peerj.com",), ("10.7717",), "PeerJ"),
    "OpenReview": (("openreview.net",), (), "OpenReview"),
    "IEEE Xplore": (("ieeexplore.ieee.org", "ieee.org"), ("10.1109",), "IEEE Access"),
    "ACM DL": (("dl.acm.org", "acm.org"), ("10.1145",), "ACM"),
    "ACL Anthology": (("aclanthology.org",), ("10.18653",), "ACL Anthology"),
    "NeurIPS": (("neurips.cc", "nips.cc"), (), "Neural Information Processing Systems"),
}
# Aggregators that copy papers by design: reported, not counted as another provider.
MIRRORS = ("core.ac.uk", "europepmc.org", "ncbi.nlm.nih.gov", "semanticscholar.org", "researchgate.net",
           "doaj.org", "pubmed", "scholar.archive.org", "archive.org", "base-search.net", "openalex.org",
           "datacite.org", "crossref.org", "orcid.org")


def norm(title: str) -> str:
    return re.sub(r"[^a-z0-9]", "", title.lower())


@functools.cache
def api_key() -> str | None:
    """The OpenAlex API key from the Secret Service; None, with a warning, when there is none."""
    if "DBUS_SESSION_BUS_ADDRESS" not in os.environ:  # cron gives no session bus
        os.environ.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
        os.environ["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path=/run/user/{os.getuid()}/bus"
    try:
        import keyring
        key = keyring.get_password("openalex", "api_key")
    except Exception as e:  # noqa: BLE001  ImportError, NoKeyringError, a locked keyring
        print(f"warning: no OpenAlex API key ({type(e).__name__}: {e}); using the shared free budget",
              file=sys.stderr)
        return None
    if not key:
        print("warning: no OpenAlex API key (keyring set openalex api_key); using the shared free budget",
              file=sys.stderr)
    return key or None


def get_json(url: str) -> dict:
    if url.startswith(OPENALEX) and (key := api_key()):
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode({"api_key": key})
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for i in range(8):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                time.sleep(1)  # anonymous OpenAlex search is rate-limited under load
                return json.load(r)
        except urllib.error.HTTPError as e:
            time.sleep(45 if e.code == 429 else 5 * (i + 1))
        except (urllib.error.URLError, TimeoutError):
            time.sleep(5 * (i + 1))
    raise SystemExit(f"OpenAlex unreachable: {url.split('api_key=')[0].rstrip('&?')}")


def openalex_works(title: str) -> list[dict]:
    q = urllib.parse.urlencode({"filter": f"title.search:{title.replace(',', ' ')}", "per-page": "25"})
    return [w for w in get_json(f"{OPENALEX}/works?{q}")["results"] if norm(w.get("display_name") or "") == norm(title)]


def arxiv_has(title: str) -> bool:
    words = " AND ".join(f"ti:{w}" for w in re.findall(r"[A-Za-z0-9]{4,}", title)[:8])
    if not words:
        raise SystemExit(f"no searchable word in title {title!r}")
    q = urllib.parse.urlencode({"search_query": words, "max_results": "20"})
    req = urllib.request.Request(f"https://export.arxiv.org/api/query?{q}", headers={"User-Agent": UA})
    time.sleep(3)  # arXiv API terms: one request every 3 seconds
    for i in range(6):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                root = ET.fromstring(r.read())
            break
        except urllib.error.HTTPError as e:
            if e.code == 400:  # a malformed query is not transient
                raise SystemExit(f"arXiv API refused the query for {title!r}: {e!r}") from e
            error = e
            time.sleep(30 * (i + 1))
        except (urllib.error.URLError, TimeoutError, ET.ParseError) as e:
            error = e
            time.sleep(30 * (i + 1))  # arXiv answers 429/503 for minutes under load
    else:
        raise SystemExit(f"arXiv API unreachable: {error!r}")
    ns = {"a": "http://www.w3.org/2005/Atom"}
    return any(norm(e.findtext("a:title", "", ns)) == norm(title) for e in root.findall("a:entry", ns))


def hosts_of(work: dict) -> set[str]:
    hosts = set()
    if doi := (work.get("doi") or "").removeprefix("https://doi.org/"):
        hosts.add("doi:" + doi.split("/")[0])
    for loc in work.get("locations") or []:
        for key in ("landing_page_url", "pdf_url"):
            if url := loc.get(key):
                host = urllib.parse.urlsplit(url).netloc.lower()
                if host in ("doi.org", "dx.doi.org"):
                    hosts.add("doi:" + urllib.parse.urlsplit(url).path.lstrip("/").split("/")[0])
                elif host:
                    hosts.add(host)
    return hosts


def owned(provider: str, host: str) -> bool:
    suffixes, prefixes, _ = PROVIDERS[provider]
    if host.startswith("doi:"):
        return host[4:] in prefixes
    return any(host == s or host.endswith("." + s) for s in suffixes)


def check(provider: str, title: str, works: list[dict] | None = None) -> dict:
    works = openalex_works(title) if works is None else works
    hosts = set().union(*(hosts_of(w) for w in works)) if works else set()
    if arxiv_has(title):
        hosts.add("arxiv.org")
    other = sorted(h for h in hosts if not owned(provider, h) and not any(m in h for m in MIRRORS))
    mirrors = sorted(h for h in hosts if not owned(provider, h) and any(m in h for m in MIRRORS))
    return {"provider": provider, "title": title, "openalex_works": len(works), "other_hosts": other,
            "mirror_hosts": mirrors, "provider_only": not other and bool(works)}


def find(provider: str, n: int) -> list[dict]:
    _, _, source_name = PROVIDERS[provider]
    src = get_json(f"{OPENALEX}/sources?" + urllib.parse.urlencode({"search": source_name}))["results"]
    if not src:
        raise SystemExit(f"no OpenAlex source for {source_name!r}")
    sid = src[0]["id"].rsplit("/", 1)[-1]
    q = urllib.parse.urlencode({"filter": f"primary_location.source.id:{sid},is_oa:true,type:article|preprint,"
                                          "publication_year:2019-2025",
                                "sort": "cited_by_count:desc", "per-page": "50"})
    found = []
    for w in get_json(f"{OPENALEX}/works?{q}")["results"]:
        title = w.get("display_name") or ""
        if len(title) < 20:
            continue
        r = check(provider, title) | {"doi": w.get("doi"), "cited_by": w.get("cited_by_count"),
                                       "landing": (w.get("primary_location") or {}).get("landing_page_url"),
                                       "pdf": (w.get("primary_location") or {}).get("pdf_url"),
                                       "source": src[0]["display_name"]}
        if r["provider_only"]:
            found.append(r)
            if len(found) >= n:
                break
    return found


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0].strip())
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--match")
    f = sub.add_parser("find")
    f.add_argument("provider", choices=sorted(PROVIDERS))
    f.add_argument("-n", type=int, default=3)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    if args.cmd == "find":
        rows = find(args.provider, args.n)
    else:
        rows = [check(p, t) for p, t in PAPER_TITLES.items()
                if p not in MIRROR_PROVIDERS and (not args.match or args.match.lower() in p.lower())]
    if args.json:
        print(json.dumps(rows, indent=2, ensure_ascii=False))
    else:
        for r in rows:
            mark = "✅" if r["provider_only"] else "❌"
            extra = f" cited={r['cited_by']} {r['doi']}" if "cited_by" in r else ""
            print(f"{mark} {r['provider']:15} {r['title'][:70]:70} other={','.join(r['other_hosts']) or '-'}{extra}")
    if args.cmd == "check" and not all(r["provider_only"] for r in rows):
        sys.exit(1)


if __name__ == "__main__":
    main()
