---
name: read-scientific-papers
description: Search for scientific papers, read their abstracts, get their full text past fetch failures and bot protection, read them section by section, and report the papers that could not be read. Use for literature search, related work, systematic reviews, and before summarizing, citing, quoting or judging any paper; and whenever a fetch of arXiv, bioRxiv, medRxiv, PubMed Central, Zenodo, OSF, SSRN, PhilArchive, ChemRxiv, HAL, ACM DL, IEEE Xplore or another scholarly host returns an error, a challenge page or only the abstract.
license: MIT
metadata:
  requires: uv, python3
---

# Read scientific papers

An agent's built-in web fetch reads few paper hosts. On the
[webfetch-papers](https://github.com/monperrus/webfetch-papers) matrix (52 URLs, 31 platforms, December 2026),
Claude's and Codex's web tools each got the paper body for only 10 URLs. The failures come from bot
protection and JavaScript delivery, not from paywalls. With a shell, use the scripts of this skill
instead: they call the hosts' APIs, and escalate past blocks when needed.

The scripts are in this skill's directory (`$SKILL` below). Python 3.10+; `pdftotext` (poppler-utils)
for PDFs; optionally a Cloudflare solver. Run `fetch_paper.py` with `uv run`: its inline header installs
`curl_cffi` (browser impersonation) and `pymupdf`. Under plain `python3` without `curl_cffi` the bypass
tier is skipped, with a warning. The scripts also run under `python3 -I`.

The five steps, in order:

## 1. Search for papers

```bash
python3 $SKILL/search_papers.py "automated program repair" -n 20 [--from-year 2020] [--oa] [--sort cited|date] [--json]
python3 $SKILL/search_papers.py "large language model repair" --source arxiv --sort date   # newest preprints
python3 $SKILL/search_papers.py "second stage of labour" --source europepmc               # life sciences
python3 $SKILL/search_papers.py "automated program repair" --source s2                      # Semantic Scholar ranking
python3 $SKILL/search_papers.py "patches that pass the tests but are incorrect" --snippets  # passages of paper text
```

- OpenAlex (default) covers every field, with venue, citation count, DOI, arXiv id and an open-access
  link. Search with several phrasings: the index matches words, not meaning.
- Follow citations both ways for a review: the references of a key paper (OpenAlex `referenced_works`)
  and the papers citing it (`https://api.openalex.org/works?filter=cites:<OpenAlex id>`).
- Semantic Scholar (`--source s2`) ranks for relevance to papers, and `--snippets` searches the paper
  text itself (body and abstract passages, with their section): it finds a paper by what it claims,
  when you do not know its title or vocabulary. It needs an API key (free on request) in `S2_API_KEY` or
  the keyring (`S2_KEYRING=service:name`); anonymous calls get 429 under load and no snippets.
- DBLP and Google Scholar challenge scripts (Anubis, CAPTCHA): do not rely on them.
- Keep the DOI or arXiv id of every hit: the next steps take it.

## 2. Read the abstract

```bash
uv run $SKILL/fetch_paper.py --abstract <doi | arXiv id | PMCID | URL>
```

Sources, in order: arXiv API, Europe PMC, OpenAlex (it has the abstract even for closed papers, e.g.
ACM DL), Crossref, then the landing page's `citation_abstract`/`description` meta or its "Abstract" paragraph.
Use abstracts to triage search hits. An abstract is not the paper: never present a claim from it as a
finding you read in the body.

## 3. Read the full text

```bash
uv run $SKILL/fetch_paper.py <doi | arXiv id | PMCID | URL> -o /tmp/paper.txt --json
```

Exit 0 = full text in the file; 3 = only partial text (abstract, landing page); 4 = nothing.
The JSON lists every route and tier tried. Two passes:

**Open routes first**, with a plain client. Every request tries the tool User-Agent
`read-scientific-papers/1.0 (+url)` first (eLife and the APIs serve it, and refuse browser strings),
then a browser `User-Agent` (DIVA refuses the tool string).

- arXiv: `arxiv.org/html/<id>` (structured HTML), else `arxiv.org/pdf/<id>`; DOI `10.48550/arXiv.<id>` is an arXiv id.
- bioRxiv, medRxiv: `api.biorxiv.org/details/{biorxiv|medrxiv}/<doi>` gives the JATS XML of the full text.
- PubMed Central and journals deposited there (PeerJ, PLOS...): DOI to PMCID with the NCBI id converter, then
  Europe PMC `rest/<PMCID>/fullTextXML`, else NCBI `efetch.fcgi?db=pmc`. The PMC web page serves a CAPTCHA to scripts.
- Zenodo: `zenodo.org/api/records/<id>` then the file's `links.self` (the `?download=1` link fails).
- OSF, PsyArXiv, SocArXiv: `osf.io/download/<id>/`. figshare: `api.figshare.com/v2/articles/<id>`.
- Any DOI: OpenAlex open-access locations (often an arXiv or repository copy).
- Any landing page: its `citation_pdf_url` and `citation_doi` meta tags; a landing page counts only if its PDF does not read.
- **Wayback Machine**, for every URL that refused: the latest 200 capture from the CDX API
  (`web.archive.org/cdx/search/cdx?url=<url>&filter=statuscode:200`), fetched raw as
  `web.archive.org/web/<timestamp>id_/<url>`. It holds the body for bioRxiv and medRxiv pages, Zenodo
  PDFs, figshare and PeerJ. Agents' own fetch tools cannot open web.archive.org; a script can. Captures
  can be JavaScript shells (IEEE Xplore), so the full-text check still applies.

**Then escalate on the URLs that refused**, one tier at a time, stopping at the first that answers:

1. **curl_cffi browser impersonation** (TLS and HTTP/2 fingerprint, not only the User-Agent), profiles
   `safari184`, `chrome131`, `firefox133`, in up to 3 rounds 6 s apart, each profile keeping one
   session per host. Measured 2026-12-17: `safari184` gets the medRxiv PDF, which refuses a plain client.
   **ACM DL** scores each request: `safari184` passes about 1 in 3, `chrome124` and `chrome131` never
   (2026-12-19), so the script tries only `safari184` on `dl.acm.org`; a session that
   passed once keeps passing more often. Besides `/doi/pdf/<doi>` the script follows the reader route a
   browser uses: `/doi/epdf/<doi>` embeds a signed `/doi/pdfdirect/<doi>?hmac=...` link, fetched with the
   reader page as `Referer`. On 6 ACM papers, all 6 were read: 3 through an open copy (arXiv, OpenAlex,
   Wayback), 3 through these tiers.
2. **Cloudflare solver.** A headless browser behind a FlareSolverr-compatible API solves the JavaScript
   challenge; the script then replays its `cf_clearance` cookie and User-Agent with curl_cffi to get the
   PDF bytes (the solver alone returns the browser's PDF viewer, not the file). This gets PhilArchive's
   PDF, and SSRN's and ChemRxiv's landing pages (abstract, not the PDF). Start a solver (Byparr passes more challenges than FlareSolverr):
   ```bash
   docker run -d --rm --name byparr -p 8192:8191 ghcr.io/thephaseless/byparr:latest
   docker run -d --rm --name flaresolverr -p 8191:8191 ghcr.io/flaresolverr/flaresolverr:latest
   ```
   The script tries `localhost:8192` then `localhost:8191` (`PAPER_SOLVERS` overrides). Solvers are
   flaky: the same URL can pass and time out on successive runs, so retry once.

`--no-bypass` stops after the open routes. Fetch one paper at a time: the bypass tiers are for reading
a paper, not for crawling a site. Still blocked after all tiers (measured: IEEE Xplore,
the ChemRxiv and SSRN PDFs, ResearchGate's PDFs, DBLP's Anubis): search an open copy by title (step 1, `--oa`, or
`--source arxiv`), then the authors' home pages.

Check what you got: HTTP 200 can still be a challenge page, a JavaScript shell or the abstract page.
The script counts full text only with 1500+ words, and for an HTML page also a section heading
after the introduction (Method, Results, Evaluation, Discussion or Conclusion), so a long landing page (ResearchGate's "No
full-text available" page has 11k words of recommendations) is not mistaken for the paper. An HTML page
that marks its article body (schema.org `articleBody`, as ACM DL does) is the paper from 500 words: the
script keeps that body and its bibliography only. ACM's `/doi/pdf/<doi>` redirects to this HTML full text
(`/doi/full/<doi>`) when a paper has no PDF, as CACM columns do.

## 4. Read the text one section at a time

```bash
python3 $SKILL/sections.py /tmp/paper.txt              # line, words, heading
python3 $SKILL/sections.py /tmp/paper.txt -s conclusion
python3 $SKILL/sections.py /tmp/paper.txt -s 3.2
```

A paper is 5k to 20k words; reading it whole floods the context and drowns the part you need.
List the sections, then read the ones the question needs: Abstract and Introduction for the claim,
Method or Evaluation for how it was shown, Results for the numbers, Threats to Validity or Limitations
for the caveats, Conclusion for the summary. Text from HTML and XML carries markdown headings; text
from a PDF is split by numbered headings and usual section names. If the list looks wrong (a PDF with
an odd layout), fall back to `grep -n` on the heading words and `sed -n 'A,Bp'`.

## 5. Report the papers that could not be read

Every `fetch_paper.py` run is logged to `~/.local/state/read-scientific-papers/fetch-log.jsonl`
(`PAPER_LOG=0` to skip).

```bash
python3 $SKILL/unread_report.py --since 2026-12-17   # papers not read in full, with the reason
python3 $SKILL/unread_report.py --hosts              # per host: runs, reads, failures, the route that worked
```

1. **To the user.** End any answer that rests on papers with the list of the papers you could not read
   in full, and why (blocked host, no open copy, abstract only). Say which claims rest on abstracts
   only. A literature review is incomplete without that list.
2. **To improve this skill.** The log is the skill's feedback loop. When a host keeps failing, or you read
   a paper by hand through a route the script did not try, add that route to `fetch_paper.py` (a new
   `r_<host>` function in `ROUTES`), with a network test in the repository's `tests/test_fetch_paper.py`
   that reads a real paper through it, and update this file. When a host's measured tier changes (a
   profile stops working), update the numbers above in the same change.
