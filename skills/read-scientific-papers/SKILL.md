---
name: read-scientific-papers
description: Read the full text of a scientific paper from its URL, DOI, arXiv id or PMCID, when an agent's built-in web fetch returns an error, a bot challenge, or only the abstract. Use it before summarizing, citing, quoting or reviewing a paper, for literature search and related work, and whenever a fetch of arXiv, bioRxiv, medRxiv, Zenodo, OSF, PsyArXiv, PubMed Central, Europe PMC, PeerJ, HAL, SSRN, ACM DL, IEEE Xplore or another scholarly host fails.
---

# Read scientific papers

A built-in web fetch tool reads the full text of a paper on few hosts. On the
[webfetch-papers](https://github.com/monperrus/webfetch-papers) matrix (52 URLs, 31 platforms, December 2026),
Claude's and Codex's web tools each got the paper body for only 10 URLs. Most failures come from
bot protection and JavaScript delivery, not from paywalls. A coding agent with a shell does better:
the same papers are reachable through the hosts' own APIs and file endpoints, with a plain HTTP client.

## Rules

1. **Read the body, not the abstract.** Never summarize, quote or judge a paper from its abstract or
   landing page as if you had read it. If you only got the abstract, say so.
2. **Use the helper first.** It tries the routes below in order and stops at the first full text:
   ```bash
   python3 <this skill's dir>/fetch_paper.py "<url | doi | arXiv id | PMCID>" -o /tmp/paper.txt --json
   ```
   Exit 0 = full text in the file, 3 = only partial text (abstract), 4 = nothing readable.
   The JSON report lists every route tried and its outcome (`FULL_TEXT`, `PARTIAL`, `BLOCKED`, `ERROR`).
   It needs Python 3.10+ and `pdftotext` (poppler-utils) for PDFs.
3. **Read the file in parts.** A paper is 5k to 20k words: `grep -n` for section headings
   (Introduction, Method, Results, Discussion, Conclusion), then read the sections you need. This also
   avoids the context overflow that a single fetch of a long PDF causes.
4. **Never get past a block.** No CAPTCHA solvers, no headless browsers to pass a Cloudflare challenge,
   no TLS fingerprint impersonation, no login cookies. A block is the host's decision; look for another
   open copy instead.
5. **Report coverage.** When a paper stays unreadable, name it and the reason (blocked host, no open copy)
   in your answer. In a literature review, list the papers you could not read: the review is incomplete
   without them.

## Routes, by host

Measured with a plain HTTP client on 2026-12-17 (`tests/test_fetch_paper.py` in the repository rechecks them).

- **arXiv**: `https://arxiv.org/html/<id>` (structured HTML, best), else `https://arxiv.org/pdf/<id>`.
  Old papers have no HTML. The DOI `10.48550/arXiv.<id>` is an arXiv id.
- **bioRxiv, medRxiv**: the landing page is blocked; `https://api.biorxiv.org/details/{biorxiv|medrxiv}/<doi>`
  gives a `jatsxml` URL with the full text as XML.
- **PubMed Central, PeerJ and other journals deposited in PMC**: find the PMCID (from the URL, or
  the DOI through `https://pmc.ncbi.nlm.nih.gov/tools/idconv/api/v1/articles/?ids=<doi>&format=json`), then
  `https://www.ebi.ac.uk/europepmc/webservices/rest/<PMCID>/fullTextXML`, else
  `https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pmc&id=<number>`. The PMC web page itself
  serves a CAPTCHA to scripts.
- **Zenodo**: `https://zenodo.org/api/records/<id>` lists the files; fetch `links.self` (`.../content`).
  The `?download=1` link fails.
- **OSF, PsyArXiv, SocArXiv**: `https://osf.io/download/<5-char id>/` returns the PDF.
- **figshare**: `https://api.figshare.com/v2/articles/<id>` gives `files[].download_url`.
- **Any landing page that loads**: its `<meta name="citation_pdf_url">` and `citation_doi` tags point
  to the PDF and the DOI.
- **Any DOI**: `https://api.openalex.org/works/doi:<doi>` lists open-access copies (`best_oa_location`,
  `locations[].pdf_url`), often on arXiv or an institutional repository.
- **Direct PDFs that work**: ACL Anthology, NeurIPS proceedings, EarthArXiv, DIVA, Internet Archive,
  PREPRINTS.org, F1000Research pages.

## Hosts that block scripts

ACM Digital Library, IEEE Xplore, SSRN, ChemRxiv, TechRxiv, PhilArchive, OpenReview PDFs, HAL documents,
ResearchGate and Semantic Scholar's reader answer 403, 418 or a JavaScript challenge. For a paper there:

1. Look for another copy: OpenAlex locations for the DOI, an arXiv search by title
   (`https://export.arxiv.org/api/query?search_query=ti:"<title>"`), the authors' home page.
2. If there is none, report the paper as unread. Do not fall back to the abstract silently.

## Pitfalls

- HTTP 200 does not mean full text. It can be a challenge page, a JavaScript shell or the abstract page.
  Check the word count and look for a Methods or Conclusion section.
- A landing page is not the paper. Follow its PDF link or full-text XML.
- A figshare or Zenodo record can hold several files. Pick the paper, not the supplementary material.
