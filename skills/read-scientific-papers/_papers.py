"""Shared layer of the read-scientific-papers scripts: HTTP with escalation, text extraction, identifiers, log."""
from __future__ import annotations

import datetime as dt
import gzip
import json
import os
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
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import ClassVar

# A tool User-Agent first: some hosts (eLife, the APIs) serve it and refuse browser strings.
UA_TOOL = "read-scientific-papers/1.0 (+https://github.com/monperrus/webfetch-papers)"
UA_BROWSER = "Mozilla/5.0 (X11; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0"
# Measured 2026-12-19: safari184 gets the ACM DL and medRxiv PDFs; 2026-12-17: firefox133 Zenodo.
CFFI_PROFILES = ("safari184", "chrome131", "firefox133")
# Hosts where only some profiles ever pass: the others would only spend the rounds. dl.acm.org lets
# safari184 through about 1 in 3 times and never chrome124 or chrome131 (2026-12-17, 2026-12-19).
HOST_PROFILES = {"dl.acm.org": ("safari184",)}


def cffi_profiles(url: str) -> tuple[str, ...]:
    return HOST_PROFILES.get(urllib.parse.urlparse(url).netloc.lower(), CFFI_PROFILES)

# FlareSolverr-compatible solvers (Byparr first: it passes more challenges). Override with PAPER_SOLVERS.
SOLVERS = os.environ.get("PAPER_SOLVERS", "http://localhost:8192/v1,http://localhost:8191/v1").split(",")
TIMEOUT = 40
FULL_TEXT_WORDS = 1500  # below this, a page is an abstract, a stub or a challenge
CHALLENGE_RE = re.compile(
    r"just a moment\.\.\.|checking your browser|enable javascript and cookies|verify you are human|"
    r"making sure you('|&#39;)re not a bot|attention required! \| cloudflare|sorry, you have been blocked|"
    r"pardon our interruption|recaptcha|are you a robot|unusual traffic|access to this resource has been restricted",
    re.IGNORECASE,
)
LOG_FILE = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state")) \
    / "read-scientific-papers" / "fetch-log.jsonl"


@dataclass
class Response:
    code: int
    ctype: str
    body: bytes
    via: str  # urllib:tool, urllib:browser, cffi:<profile>, solver:<url>, solver-cookies:<profile>

    @property
    def ok(self) -> bool:
        return self.code == 200 and not is_challenge(self.body[:6000].decode("utf-8", "replace"))


def is_challenge(text: str) -> bool:
    return bool(CHALLENGE_RE.search(text[:6000]))


# ---------------------------------------------------------------- HTTP tiers

def _urllib(url: str, ua: str, accept: str, retries: int = 1) -> Response:
    req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept": accept, "Accept-Encoding": "gzip"})
    via = "urllib:tool" if ua == UA_TOOL else "urllib:browser"
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            body = resp.read()
            if resp.headers.get("Content-Encoding") == "gzip":
                body = gzip.decompress(body)
            return Response(resp.status, resp.headers.get("Content-Type", ""), body, via)
    except urllib.error.HTTPError as e:
        if (e.code >= 500 or e.code == 429) and retries:  # the scholarly APIs and the Wayback CDX fail transiently
            time.sleep(15 if e.code == 429 else 3)
            return _urllib(url, ua, accept, retries - 1)
        return Response(e.code, e.headers.get("Content-Type", "") if e.headers else "", e.read() or b"", via)
    except (TimeoutError, urllib.error.URLError, ConnectionError) as e:
        if retries:
            time.sleep(3)
            return _urllib(url, ua, accept, retries - 1)
        return Response(0, "", str(e).encode(), via)


# One curl_cffi session per (host, profile), kept for the whole run: once Cloudflare lets a session through,
# its cookies get the next pages of the same host more often (ACM DL, 2026-12-17: 3 of 5 PDFs in a row,
# against about 1 in 3 for fresh clients).
_SESSIONS: dict[tuple[str, str], object] = {}


_WARNED: set[str] = set()


def _cffi(url: str, profile: str, cookies: dict | None = None, ua: str | None = None,
          referer: str | None = None) -> Response | None:
    try:
        from curl_cffi import requests as cffi_requests
    except ImportError:
        if "cffi" not in _WARNED:  # said once: without it the bypass tier silently did nothing
            _WARNED.add("cffi")
            print("warning: curl_cffi is not installed: browser impersonation skipped "
                  "(run the script with `uv run`, which installs it)", file=sys.stderr)
        return None
    host = urllib.parse.urlparse(url).netloc
    sess = _SESSIONS.get((host, profile))
    if sess is None:
        sess = _SESSIONS[(host, profile)] = cffi_requests.Session(impersonate=profile)  # type: ignore[arg-type]
    for name, value in (cookies or {}).items():
        sess.cookies.set(name, value, domain=host)  # type: ignore[attr-defined]
    headers = {k: v for k, v in (("User-Agent", ua), ("Referer", referer)) if v}
    try:
        r = sess.get(url, timeout=TIMEOUT, allow_redirects=True, headers=headers or None)  # type: ignore[attr-defined]
    except Exception as e:  # noqa: BLE001  a TLS or network error is one failed tier, not a crash
        return Response(0, "", str(e).encode(), f"cffi:{profile}")
    return Response(r.status_code, r.headers.get("content-type", ""), r.content,
                    f"{'solver-cookies' if cookies else 'cffi'}:{profile}")


def _solver(url: str) -> list[Response]:
    """Ask a FlareSolverr-compatible solver; then replay its cookies with curl_cffi to get the file bytes."""
    out: list[Response] = []
    for endpoint in SOLVERS:
        req = urllib.request.Request(endpoint, method="POST", headers={"Content-Type": "application/json"},
                                     data=json.dumps({"cmd": "request.get", "url": url, "maxTimeout": 60000}).encode())
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                sol = (json.loads(resp.read()).get("solution")) or {}
        except (OSError, ValueError):
            continue  # this solver is not running
        cookies = {c["name"]: c["value"] for c in sol.get("cookies", [])}
        final = sol.get("url") or url
        for profile in cffi_profiles(final):
            r = _cffi(final, profile, cookies, sol.get("userAgent"))
            if r is None:
                break
            out.append(r)
            if r.ok:
                return out
        html = (sol.get("response") or "").encode()
        out.append(Response(int(sol.get("status") or 0), "text/html", html, f"solver:{endpoint}"))
        if out[-1].ok:
            return out
    return out


CFFI_ROUNDS = int(os.environ.get("PAPER_CFFI_ROUNDS", "3"))  # Cloudflare scores each request: retrying pays


def get(url: str, accept: str = "*/*", bypass: bool = False, referer: str | None = None) -> list[Response]:
    """Fetch through the tiers until one answers 200 without a challenge. Returns every tier tried.

    Always: the tool User-Agent, then a browser User-Agent (DIVA refuses the first, eLife the second).
    With bypass: then curl_cffi browser impersonation, and a Cloudflare solver whose cookies are
    replayed with curl_cffi.
    """
    tries = [_urllib(url, UA_TOOL, accept)]
    if tries[-1].ok or tries[-1].code == 404:
        return tries
    tries.append(_urllib(url, UA_BROWSER, accept))
    if tries[-1].ok or not bypass:
        return tries
    for rnd in range(CFFI_ROUNDS):
        if rnd:
            time.sleep(6)
        for profile in cffi_profiles(url):
            r = _cffi(url, profile, referer=referer)
            if r is None:
                break
            tries.append(r)
            if r.ok:
                return tries
            if r.code not in (403, 429, 503):  # not a challenge: retrying will not help
                return tries
    tries.extend(_solver(url))
    return tries


def get_json(url: str) -> dict | list | None:
    r = get(url, "application/json")[-1]
    if r.code != 200:
        return None
    try:
        return json.loads(r.body)
    except ValueError:
        return None


# ---------------------------------------------------------------- text

class _HTMLText(HTMLParser):
    SKIP: ClassVar[set[str]] = {"script", "style", "nav", "header", "footer", "noscript", "svg", "button", "form"}
    BLOCK: ClassVar[set[str]] = {"p", "div", "br", "h1", "h2", "h3", "h4", "h5", "li", "section", "tr", "figcaption"}

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.depth = 0

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag in self.SKIP:
            self.depth += 1
        elif tag in {"h1", "h2", "h3", "h4", "h5"}:  # headings become markdown, for sections.py
            self.parts.append("\n\n" + "#" * int(tag[1]) + " ")
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.SKIP and self.depth:
            self.depth -= 1
        elif tag in {"h1", "h2", "h3", "h4", "h5"}:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.depth:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    p = _HTMLText()
    p.feed(html)
    return tidy("".join(p.parts))


class _ArticleBody(_HTMLText):
    """Text of the elements a publisher marks as the article body (schema.org `articleBody`, as Atypon
    sites like ACM DL do) and of its bibliography (`role="doc-bibliography"`); nothing else of the page."""

    def __init__(self) -> None:
        super().__init__()
        self.open: list[list] = []  # [tag, nesting depth of that tag] of each marked element we are in

    def handle_starttag(self, tag: str, attrs: list) -> None:
        a = dict(attrs)
        for frame in self.open:
            if frame[0] == tag:
                frame[1] += 1
        if "articleBody" in (a.get("property"), a.get("itemprop")) or a.get("role") == "doc-bibliography":
            self.open.append([tag, 1])
        if self.open:
            super().handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        if self.open:
            super().handle_endtag(tag)
        for frame in self.open:
            if frame[0] == tag:
                frame[1] -= 1
        self.open = [f for f in self.open if f[1] > 0]

    def handle_data(self, data: str) -> None:
        if self.open:
            super().handle_data(data)


ARTICLE_BODY_WORDS = 500  # a declared article body this long is the paper, even a short column


def article_text(html: str) -> str:
    """The declared article body of an HTML page (and its bibliography), titled; '' if it declares none."""
    p = _ArticleBody()
    p.feed(html)
    body = tidy("".join(p.parts))
    if not body:
        return ""
    title = page_meta(html).get("citation_title") or page_meta(html).get("dc.title") or ""
    return f"# {title}\n\n{body}" if title else body


def xml_to_text(data: bytes) -> str:
    """JATS / Europe PMC XML: title, abstract and sections as markdown headings, without the reference list."""
    root = ET.fromstring(data)
    for parent in list(root.iter()):
        for child in list(parent):
            if child.tag.split("}")[-1] in {"ref-list", "back"}:
                parent.remove(child)
    out: list[str] = []

    def walk(elem: ET.Element, depth: int) -> None:
        name = elem.tag.split("}")[-1]
        if name == "article-title":
            out.append("# " + " ".join("".join(elem.itertext()).split()))
            return
        if name == "abstract" and not any(c.tag.split("}")[-1] == "title" for c in elem):
            out.append("## Abstract")
        if name == "title" and depth:
            out.append("#" * min(depth + 1, 5) + " " + " ".join("".join(elem.itertext()).split()))
            return
        if name == "p":
            out.append(" ".join("".join(elem.itertext()).split()))
            return
        if name in {"fig", "table-wrap", "boxed-text"}:  # a caption, not a section heading
            out.append(f"[{name}] " + " ".join(" ".join(elem.itertext()).split())[:2000])
            return
        for child in elem:
            walk(child, depth + (1 if name in {"sec", "abstract", "app"} else 0))

    walk(root, 0)
    return tidy("\n\n".join(x for x in out if x.strip(" #")))


def pdf_to_text(data: bytes) -> str:
    exe = shutil.which("pdftotext")
    if not exe:
        raise RuntimeError("pdftotext not found: install poppler-utils")
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(data)
        f.flush()
        out = subprocess.run([exe, "-layout", f.name, "-"], capture_output=True, timeout=120, check=False)
    if out.returncode:  # a crashed pdftotext prints nothing: an error, not an empty paper
        raise RuntimeError(f"{exe} exit {out.returncode}: {out.stderr.decode('utf-8', 'replace')[-300:]}")
    return tidy(out.stdout.decode("utf-8", "replace"))


def tidy(s: str) -> str:
    s = re.sub(r"[ \t\r\f\v]+\n", "\n", s)
    return re.sub(r"\n{3,}", "\n\n", s).strip()


def to_text(r: Response) -> str:
    if r.body[:5] == b"%PDF-":
        return pdf_to_text(r.body)
    if "xml" in r.ctype and b"<html" not in r.body[:2000].lower():
        return xml_to_text(r.body)
    return html_to_text(r.body.decode("utf-8", "replace"))


META_RE = re.compile(r"<meta\s+([^>]+)>", re.IGNORECASE)
ATTR_RE = re.compile(r'(name|property|content)\s*=\s*"([^"]*)"', re.IGNORECASE)


def page_meta(html: str) -> dict[str, str]:
    """`citation_*` (Highwire, for Google Scholar), `dc.*` and `og:*` meta tags of a landing page."""
    meta: dict[str, str] = {}
    for m in META_RE.finditer(html):
        attrs = {k.lower(): v for k, v in ATTR_RE.findall(m.group(1))}
        key = (attrs.get("name") or attrs.get("property") or "").lower()
        if key and "content" in attrs and key not in meta:
            meta[key] = attrs["content"]
    return meta


def words(text: str) -> int:
    return len(text.split())


# A paper body has a section after the introduction; a landing page (ResearchGate, ACM, SSRN) can be
# long, with recommendations and references, but has none. Measured on the matrix 2026-12-17.
BODY_HEADING_RE = re.compile(
    r"^[#\s]*(?:[\dIVX]+(?:\.\d+)*\.?\s+)?(?:materials and )?(?:methods?|methodology|approach|results?|findings|"
    r"evaluation|experiments?|discussion|conclusions?|concluding remarks|summary and conclusions?)\b.{0,80}$",
    re.IGNORECASE | re.MULTILINE,
)
LANDING_RE = re.compile(r"no full-text available|request full-text|to read the full-text of this research|"
                        r"purchase this article|access through your institution", re.IGNORECASE)


def is_full_text(text: str, html: bool = True) -> bool:
    """1500+ words; an HTML page also needs an English body heading, since long landing pages are HTML.

    A PDF or JATS file is the paper itself, in any language (a German thesis has "Ergebnisse", not "Results").
    """
    if words(text) < FULL_TEXT_WORDS or LANDING_RE.search(text[:20000]):
        return False
    return not html or BODY_HEADING_RE.search(text) is not None


# ---------------------------------------------------------------- identifiers

ARXIV_RE = re.compile(r"(?:arxiv\.org/(?:abs|pdf|html)/|ar5iv(?:\.labs)?\.arxiv\.org/html/|arxiv:)"
                      r"([a-z\-]+/\d{7}|\d{4}\.\d{4,5})(v\d+)?", re.IGNORECASE)
BARE_ARXIV_RE = re.compile(r"^(\d{4}\.\d{4,5}|[a-z\-]+/\d{7})(v\d+)?$", re.IGNORECASE)
DOI_RE = re.compile(r"(10\.\d{4,9}/[^\s?#\"<>]+)")
PMC_RE = re.compile(r"(PMC\d+)", re.IGNORECASE)
# Publishers whose pages block clients but whose URL carries the DOI.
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
        if doi.startswith("10.1101/"):
            doi = re.sub(r"(v\d+)?(\.full(\.pdf)?)?$", "", doi)
        ids.doi = doi
    if ids.doi.lower().startswith("10.48550/arxiv."):
        ids.arxiv = ids.arxiv or ids.doi[len("10.48550/arxiv."):]
    return ids


def host_of(s: str) -> str:
    ids = parse_ids(s)
    if ids.url:
        return urllib.parse.urlparse(ids.url).netloc.removeprefix("www.")
    if ids.arxiv:
        return "arxiv.org"
    return f"doi:{ids.doi.split('/')[0]}" if ids.doi else "unknown"


# ---------------------------------------------------------------- log

def log_run(entry: dict) -> None:
    """Append one run to the fetch log that unread_report.py reads. PAPER_LOG=0 turns it off."""
    if os.environ.get("PAPER_LOG") == "0":
        return
    entry = {"ts": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"), **entry}
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with LOG_FILE.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
    except OSError:
        pass  # a read-only home must not stop the reading
