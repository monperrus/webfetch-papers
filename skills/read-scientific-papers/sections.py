#!/usr/bin/env python3
"""List the sections of a paper's text file, or print one of them.

Works on the text that fetch_paper.py writes (from HTML, JATS XML or pdftotext). A heading is a
short line that is numbered ("3.2 Results", "IV. EVALUATION") or a usual section name
("Abstract", "Threats to Validity", "Conclusion").

Usage:
  sections.py paper.txt                 # list: line, words, heading
  sections.py paper.txt -s conclusion   # print the first section whose heading contains the text
  sections.py paper.txt -s 3.2          # by number
  sections.py paper.txt --json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass

NAMES = (
    "abstract", "introduction", "background", "related work", "preliminaries", "motivation", "overview",
    "approach", "method", "methods", "methodology", "materials and methods", "design", "implementation",
    "experimental setup", "experiments", "evaluation", "study design", "results", "findings", "analysis",
    "discussion", "limitations", "threats to validity", "future work", "conclusion", "conclusions",
    "concluding remarks", "summary", "acknowledgments", "acknowledgements", "references", "bibliography",
    "appendix", "data availability", "supplementary material",
)
NUMBERED = re.compile(r"^((?:\d+(?:\.\d+)*|[IVX]+|[A-Z])\.?)\s+([A-Z][^.!?]{1,80})$")


@dataclass
class Section:
    line: int
    number: str
    title: str
    words: int = 0


MARKDOWN = re.compile(r"^(#{1,6})\s+(.+)$")
ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9, "X": 10, "XI": 11, "XII": 12}


def _top(num: str) -> int | None:
    head = num.split(".")[0]
    return int(head) if head.isdigit() else ROMAN.get(head)


def find_sections(lines: list[str]) -> list[Section]:
    out = _markdown(lines)
    if len(out) < 3:  # text from a PDF: no markup, guess from numbering and usual names
        out = _guess(lines)
    for k, sec in enumerate(out):
        end = out[k + 1].line - 1 if k + 1 < len(out) else len(lines)
        sec.words = sum(len(x.split()) for x in lines[sec.line:end])
    return out


def _markdown(lines: list[str]) -> list[Section]:
    """Headings that fetch_paper.py wrote as markdown, from HTML or JATS XML."""
    out = []
    for i, raw in enumerate(lines):
        if m := MARKDOWN.match(raw.strip()):
            title = m.group(2).strip()
            num = n.group(1).rstrip(".") if (n := NUMBERED.match(title)) else ""
            out.append(Section(i + 1, num or "#" * len(m.group(1)), n.group(2).strip() if n else title))
    return out


def _guess(lines: list[str]) -> list[Section]:
    out: list[Section] = []
    current = 0  # numbered top-level sections must increase: 1, 2, 3 (a list item "4 Foo" after "1" is not one)
    for i, raw in enumerate(lines):
        s = raw.strip()
        if not s or len(s) > 90:
            continue
        bare = re.sub(r"^[\d.IVX]+\s+", "", s).rstrip(":").strip().lower()
        if m := NUMBERED.match(s):
            num, title = m.group(1).rstrip("."), m.group(2).strip()
            top = _top(num)
            if top is None or len(title.split()) > 10 or re.search(r"[,(:\-]$|\(", title):
                continue
            if "." not in num and top == current + 1:
                current = top
                out.append(Section(i + 1, num, title))
            elif "." in num and top == current:
                out.append(Section(i + 1, num, title))
        elif bare in NAMES:
            out.append(Section(i + 1, "", s.rstrip(":")))
    return out


def _level(num: str) -> int:
    """1 for "3", "III" or "##"... deeper for "3.2" or "###"; an unnumbered name counts as top level."""
    if num.startswith("#"):
        return len(num) - 1
    return num.count(".") + 1 if num else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("file")
    ap.add_argument("-s", "--section", help="heading text or number to print")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    with open(a.file, encoding="utf-8") as f:
        lines = f.read().splitlines()
    secs = find_sections(lines)
    if a.section:
        key = a.section.lower()
        hits = [k for k, s in enumerate(secs) if s.number.lower() == key] or \
               [k for k, s in enumerate(secs) if key in s.title.lower()]
        if not hits:
            print(f"no section matches {a.section!r}; run without -s to list them", file=sys.stderr)
            return 4
        k = hits[0]
        start = secs[k].line - 1
        end = len(lines)
        for nxt in secs[k + 1:]:  # stop at the next heading of the same or a higher level
            if _level(nxt.number) <= _level(secs[k].number):
                end = nxt.line - 1
                break
        print("\n".join(lines[start:end]).rstrip())
        return 0
    if a.json:
        print(json.dumps([asdict(s) for s in secs], indent=2))
    else:
        for s in secs:
            print(f"{s.line:6}  {s.words:6}w  {(s.number + ' ') if s.number else ''}{s.title}")
    return 0 if secs else 4


if __name__ == "__main__":
    sys.exit(main())
