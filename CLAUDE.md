# webfetch-papers

- README.md's Per-URL Comparison and Summary Counts tables are generated: never edit them by hand.
  The per-URL table is ordered by availability (most available first). After changing
  `webfetch_preprint_status.json` or `codex_web_status.json`, run `python3 render_readme.py`
  (the harnesses do it themselves); `python3 render_readme.py --check` exits 1 if a table is stale.
- A URL label in `paper_access_common.TESTS` says what the page holds: `abstract page…` (only
  metadata and abstract by design, so `ABSTRACT_ONLY` is the complete result, shown ✅),
  `full-text page|HTML|reader`, or a `PDF…` label. Never use an ambiguous label such as "article page".
- The matrix holds only scholarly paper hosts, each URL pointing to a real paper. Every provider has at
  least one full-text URL (PDF and/or HTML); `pytest tests` enforces it, with the documented exceptions in
  `tests/test_matrix.py` `FULL_TEXT_GAPS`.

## No silent failure

A missing optional dependency or a failed subprocess shows in the output, as an error or a warning,
never as empty data. Two bugs (2026-12-19, `bc17668`) cost hours of chasing symptoms. Without
`curl_cffi`, the bypass tier was skipped silently. A crashed `pdftotext` gave empty text, which the
fetcher reported as a "PARTIAL" paper of 0 words.
- `subprocess.run(..., check=False)` is followed by a check of `returncode`.
- `except ImportError` warns on stderr once (see `_papers._cffi`), or raises.
- A test makes the dependency fail (a broken stub first on PATH, a missing module) and asserts the
  error, as `tests/test_fetch_paper.py::test_failed_pdftotext_is_an_error` does.
