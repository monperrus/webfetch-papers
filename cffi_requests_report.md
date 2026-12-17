# Is `curl_cffi.requests` a valid workaround for HTTP 403?

## Setup

`curl_cffi` wraps libcurl with browser-impersonation patches: it reproduces
a real browser's JA3/JA4 TLS ClientHello and HTTP/2 frame/header ordering,
not just the `User-Agent` string. That's the plausible reason it might
defeat 403s that plain `curl -A "Mozilla/5.0"` (the baseline used elsewhere
in this repo) triggers.

Three scripts, three questions:

- `cffi_requests_test.py` — of the 12 URLs that were HTTP 403 under the
  naive-curl baseline, how many does `curl_cffi` (impersonate=`chrome124`)
  turn into a non-403?
- `cffi_isolation_test.py` — for each of those 12, compare bare-UA
  `requests`, `requests` with a full realistic Chrome header set (but
  stock Python TLS), and `curl_cffi`. This isolates *why* it works: headers
  alone, or the TLS/JA3 layer.
- follow-up: for the URLs that stayed 403, and for one URL with a
  profile-dependent result (Zenodo), try multiple `curl_cffi` impersonation
  profiles (`chrome124`, `chrome131`, `firefox133`, `safari184`).

## Results

12 baseline-403 URLs:

| Site | bare-UA | full headers, stock TLS | curl_cffi chrome124 | verdict |
|---|---|---|---|---|
| medRxiv | 403 | 403 | **200** | fingerprint bypass works |
| PREPRINTS.org | 403 | 403 | **200** | fingerprint bypass works |
| PeerJ | 403 | 403 | **200** | fingerprint bypass works |
| ACM DL (abstract) | 403 | 403 | intermittent: 403 in the isolation run, **200** in the full-matrix run (both 2026-11-28) | site-wide Cloudflare challenge (`cf-mitigated: challenge`) that passes some requests only |
| ACM DL (PDF) | 403 | 403 | intermittent: 403 in the isolation run, **200** (894,069-byte PDF) in the full-matrix run | same; see "ACM DL is intermittent" below |
| TechRxiv | 403 | 403 | **200** | fingerprint bypass retrieves the live landing page and its full-text PDF |
| ChemRxiv | 403 | 403 | **200** | fingerprint bypass retrieves the live landing page and its full-text PDF |
| Zenodo (both records) | 403 | **200** | 403 (chrome124) / **200** (firefox133) | profile-specific: chrome124's fingerprint is itself blocklisted; other profiles or plain headers pass |
| SSRN | 403 | 403 | 403 (all 4 profiles tried) | not TLS fingerprinting — resistant to impersonation |
| PhilArchive | 403 | 403 | 403 (all 4 profiles tried) | same |
| ResearchGate | 403 | 403 | 403 / 429 (all profiles) | same |

Full-matrix run (all URLs, `chrome124`) is in `cffi_requests_status.json`;
the isolation run is `cffi_isolation_test.py`'s stdout (not persisted to JSON,
rerun to reproduce — it's cheap, ~12 URLs × 3 requests).

## Findings

**curl_cffi genuinely bypasses 5 of 12 (42%) baseline-403s** by changing the
HTTP status code, and all 5 (medRxiv, PREPRINTS.org, PeerJ, TechRxiv, and
ChemRxiv) are bypassed *only* by TLS/JA3 impersonation — a realistic header
set on the stock Python TLS stack is not enough. That confirms these sites
are fingerprinting the TLS layer, not just inspecting headers, and that
curl_cffi's impersonation is doing real, non-cosmetic work for them.

**It is not a universal fix.** 7 of 12 stayed 403 (or 429) in the isolation
run across every impersonation profile tried (SSRN, PhilArchive, ResearchGate,
ACM DL abstract and PDF; ACM passed in the full-matrix run, see below) or flipped
in a profile-dependent way that argues against relying on any single
profile (Zenodo: blocked under `chrome124`, passed under `firefox133` and
under plain headers). The 4 fully-resistant sites are consistent with
JS-challenge/Cloudflare-managed-challenge gates rather than pure TLS
fingerprinting — curl_cffi doesn't execute JavaScript, so it can't solve
those regardless of which browser it impersonates.

**ACM DL is intermittent, not closed.** Cloudflare scores each request: on
2026-12-17, 36 requests over 3 rounds 20 s apart (3 papers, `/doi/pdf/` and
`/doi/epdf/`, 2 profiles) passed 6 of 18 times with `safari184` and 0 of 18
with `chrome131`: none in the first round, then 3 per round, with no
pattern in the path or the paper. A curl_cffi session that passed
once kept passing for 3 of the next 5 ACM PDFs. A browser HAR shows how a
human gets the PDF: the reader page `/doi/epdf/<doi>` embeds a signed link
`/doi/pdfdirect/<doi>?hmac=<time>-<signature>`, fetched with the reader page
as `Referer`; that link is also challenged unless the session already
passed. The root cause of which requests pass is not known yet.
`skills/read-scientific-papers/fetch_paper.py` retries `safari184` in rounds,
keeps its session, and follows the `epdf` route.

**The replacement TechRxiv and ChemRxiv records are live.** With the
normal curl baseline they return 403, but `curl_cffi` with `chrome124`
returns 200 and follows each record to its canonical DOI landing page. The
returned HTML includes the record title, authors, date, abstract, and PDF
download links. Following those links with the same fingerprint returns real
PDFs: TechRxiv is a 5-page, 216,616-byte PDF (27,803 extracted text
characters) and ChemRxiv is a 22-page, 6,101,176-byte PDF (57,911 extracted
text characters). Naive curl receives 403 for both PDF links. This confirms
that the former 404s were invalid test IDs, not evidence that either platform
had removed the content.

**Fingerprint choice matters, and default profiles can be pre-blocklisted.**
Zenodo's WAF appears to specifically block curl_cffi's `chrome124`
signature (reproducible across 3 repeated calls) while accepting
`firefox133` and even a plain `requests` call with full browser headers and
stock TLS. This is the opposite of the naive assumption that "more
sophisticated impersonation is strictly better" — a widely-used scraping
library's default profile can become a known-bad signature precisely
because it's popular with scrapers, while an unremarkable plain-`requests`
request with a decent header set flies under the radar.

## Practical takeaway

For this repo's use case (agent-readable paper access), `curl_cffi` is a
useful but partial workaround:

- Worth trying as a first-line probe for 403s before concluding a source is
  inaccessible — it recovers a majority of the naive-curl 403s tested here.
- Not a substitute for a real headless browser against sites with
  JS/managed challenges (SSRN, PhilArchive, ResearchGate here).
- Don't hardcode one impersonation profile; rotate a few (`chrome1xx`,
  `firefox1xx`) since specific profiles can be independently blocklisted
  and a "worse" fingerprint (or none at all — plain `requests` with decent
  headers) sometimes outperforms a "better" one.

## Reproduce

```bash
python3 cffi_requests_test.py      # full URL matrix vs curl_cffi chrome124
python3 cffi_isolation_test.py     # bare-UA vs full-headers vs curl_cffi, on the 12 baseline-403 URLs
```
