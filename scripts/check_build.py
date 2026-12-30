#!/usr/bin/env python3
"""Check a built dictionary for defects of dictionary.sty that only the output shows.

  python scripts/check_build.py .build/00_dict

reads 00_dict.pdf, .log and .aux and prints one line per failed check, with
the first cases; the exit status is 1 if any check fails. Needs pypdf.
"""

from __future__ import annotations

import re
import sys
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader

# A link target lies a line above its line's baseline (hyperref's raised
# anchor, one \baselineskip): this far above it at most, and at the line's
# start, at most this far to its left.
TARGET_RISE_MAX = 16.0
TARGET_SHIFT_MAX = 14.0
# The top margin, in bp: the text area starts this far below the paper's top.
TEXT_TOP_MARGIN = 72.0
# Letter headings are set larger than any other text of the entries.
HEADING_SIZE_MIN = 13.0
# \count registers dictionary.sty may allocate; one per word would pass it.
REGISTER_CEILING = 40

TARGET_DISPLAY = re.compile(r"^\\Dictionary@targetdisplay ?\{([^{}]*)\}", re.MULTILINE)
# the page a letter ends on, counted from 1 ({230})
LETTERS_END = re.compile(r"^\\Dictionary@lettersend ?\{(\d+)\}", re.MULTILINE)
# a target's anchor and its display, plain or with its stressed syllable
# coloured ({=8}{'ur}, {=14}{aw\cp {nge}yä})
TARGET_WITH_DISPLAY = re.compile(
    r"^\\Dictionary@targetdisplay ?\{([^{}]*)\}\{((?:[^{}\\]|\\cp ?\{[^{}\\]*\})*)\}$", re.MULTILINE
)
# the stress colour in a display, \cp {nge}
STRESS_COLOUR = re.compile(r"\\cp ?\{([^{}\\]*)\}")
REGISTER = re.compile(r"\\[gl]__dictionary_[^=\\]*=\\count\d+|\\c@Dictionary\w*=\\count\d+")
# The log line dictionary.sty writes where a letter begins; before the first,
# the front matter.
LETTERS_BEGIN = "Package dictionary Info: Letter"
OVERFULL_PAGE = re.compile(r"^Overfull \\vbox \(([\d.]+)pt too high\)", re.MULTILINE)
STRETCHED_LINE = re.compile(r"^Underfull \\hbox \(badness 10000\) in paragraph at lines (\S+)", re.MULTILINE)
LOG_PHRASES = (
    "LaTeX Font Warning",
    "destination with the same identifier",
    "Package dictionary Warning",
    "There were undefined references",
    "ToUnicode: value out of range",
)


@dataclass(frozen=True)
class Chunk:
    """A piece of text as the PDF shows it: its baseline's start and font size."""

    x: float
    y: float
    size: float
    text: str


@dataclass
class Failure:
    check: str
    cases: list[str]

    def __str__(self) -> str:
        shown = "; ".join(self.cases[:8])
        more = f"; and {len(self.cases) - 8} more" if len(self.cases) > 8 else ""
        return f"{self.check}: {len(self.cases)} ({shown}{more})"


def link_name(anchor: str) -> str:
    """The PDF name of an anchor, as \\__dictionary_link_name:n writes it."""
    return "".join(f"@{byte:02x}" if byte > 127 else chr(byte) for byte in anchor.encode("utf-8"))


def page_chunks(reader: PdfReader, page_number: int) -> list[Chunk]:
    chunks: list[Chunk] = []

    def visit(text, cm, tm, font, size):  # pypdf's visitor signature
        if text.strip():
            x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
            y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
            chunks.append(Chunk(x, y, size * tm[3] * cm[3], text.strip()))

    reader.pages[page_number].extract_text(visitor_text=visit)
    return chunks


class Build:
    def __init__(self, base: Path) -> None:
        self.base = base
        self.reader = PdfReader(base.with_suffix(".pdf"))
        self.log_bytes = base.with_suffix(".log").read_bytes()
        self.log = self.log_bytes.decode("utf-8", "replace")
        self.aux = base.with_suffix(".aux").read_bytes().decode("utf-8", "replace")
        self._chunks: dict[int, list[Chunk]] = {}

    def chunks(self, page_number: int) -> list[Chunk]:
        if page_number not in self._chunks:
            self._chunks[page_number] = page_chunks(self.reader, page_number)
        return self._chunks[page_number]


def line_below(chunks: list[Chunk], x: float, y: float, display: str) -> bool:
    """Whether a line starts just below a target at (x, y): a chunk at its x,
    or the target's own display at its height wherever pypdf places it (it
    reports a chunk at the x of the text written before it in the stream:
    the right column's ’ur at the left column's b). An infix's display, <iyev>,
    prints in guillemets, ‹iyev›."""
    word = display.replace("'", "’").replace("<", "‹").replace(">", "›")
    return any(
        0 < y - c.y <= TARGET_RISE_MAX and (-1 <= c.x - x <= TARGET_SHIFT_MAX or c.text == word)
        for c in chunks
    )


def target_displays(aux: str) -> dict[str, str]:
    """Each target's display as the PDF prints it, its stress colour dropped."""
    return {anchor: STRESS_COLOUR.sub(r"\1", display) for anchor, display in TARGET_WITH_DISPLAY.findall(aux)}


def check_link_targets(build: Build) -> list[str]:
    """Every headword's, redirect's and form's target just above the start of its own line."""
    displays = target_displays(build.aux)
    destinations = build.reader.named_destinations
    cases = []
    for anchor in TARGET_DISPLAY.findall(build.aux):
        destination = destinations.get(link_name(anchor))
        if destination is None:
            cases.append(f"{anchor}: no target")
            continue
        page = build.reader.get_destination_page_number(destination)
        x, y = float(destination.left), float(destination.top)
        if not line_below(build.chunks(page), x, y, displays.get(anchor, "")):
            cases.append(f"{anchor}: p. {page + 1}, no line starts below it")
    return cases


def check_guide_words(build: Build) -> list[str]:
    """On every page of the letters, the head links to the first and last
    headword or redirect whose line starts on the page (once if they are one,
    the word continuing from the page before if none starts); elsewhere the
    head is empty. The letters end on the last page the .aux says a letter
    ends on (\\Dictionary@lettersend), one the last entry may only run over
    onto, else on the last word's. A word's page is its link target's; a
    form's target, indented by its hang, is no word's. The words stand in
    the .aux in the order of the text, which is their order on a page too,
    also where one letter's columns end on it and the next letter's begin."""
    destinations = build.reader.named_destinations
    places = []
    for anchor in TARGET_DISPLAY.findall(build.aux):
        destination = destinations.get(link_name(anchor))
        if destination is not None:
            page = build.reader.get_destination_page_number(destination)
            places.append((page, float(destination.left), anchor))
    if not places:
        return []
    middle = float(build.reader.pages[0].mediabox.width) / 2
    edges = [min(x for _, x, _ in places if (x >= middle) == right) for right in (False, True)]
    words = defaultdict(list)
    for page, x, anchor in places:
        if abs(x - edges[int(x >= middle)]) < 1:  # at the column's edge: not a form
            words[page].append(anchor)
    ends = [int(page) - 1 for page in LETTERS_END.findall(build.aux)]
    first_page, last_page = min(words), max(ends) if ends else max(words)
    cases = []
    previous = None
    for page in range(len(build.reader.pages)):
        on_page = words.get(page, [])
        if first_page <= page <= last_page:
            first = on_page[0] if on_page else previous
            last = on_page[-1] if on_page else previous
            expected = [first] if first == last else [first, last]
            previous = last
        else:
            expected = []
        head = head_links(build, page)
        if head != [link_name(a) for a in expected]:
            cases.append(f"p. {page + 1}: {' '.join(head) or 'no guide word'}, not {' '.join(expected) or 'none'}")
    return cases


def head_links(build: Build, page_number: int) -> list[str]:
    """The names the links above the text area of a page lead to, left to right."""
    page = build.reader.pages[page_number]
    top = float(page.mediabox.top) - TEXT_TOP_MARGIN
    links = []
    for annotation in page.get("/Annots", []):
        annotation = annotation.get_object()
        x0, y0, _, _ = (float(n) for n in annotation["/Rect"])
        action = annotation.get("/A", {})
        if y0 > top + 2 and "/D" in action:
            links.append((x0, str(action["/D"])))
    return [name for _, name in sorted(links)]


def check_headings(build: Build) -> list[str]:
    """No letter heading as the last line of a page."""
    cases = []
    for page in range(len(build.reader.pages)):
        chunks = build.chunks(page)
        headings = [c for c in chunks if c.size > HEADING_SIZE_MIN]
        if not headings:
            continue
        lowest = min(c.y for c in headings)
        # the page number in the foot is no text below the heading
        if not any(c.y < lowest - 1 and not c.text.isdigit() for c in chunks):
            text = " ".join(c.text for c in headings if c.y == lowest)
            cases.append(f"p. {page + 1}, {text}")
    return cases


def check_overfull(build: Build) -> list[str]:
    """No line of text wider than its column."""
    cases = []
    log = build.log_bytes.decode("latin-1")  # T1 bytes of the text, as Latin-1 for ä, ì
    for width, line in re.findall(r"^Overfull \\hbox \(([\d.]+)pt too wide\) in paragraph.*\n(.*)", log, re.MULTILINE):
        # the line as TeX shows it, its font switches, \- and [] dropped
        text = re.sub(r"\\[A-Z0-9]+/\S+/\S+/\S+/[\d.]+ ?|\[\]|-\[\]|\\-", "", line).strip()
        cases.append(f"{float(width):.1f}pt, {text[:40]}")
    return cases


def check_overfull_pages(build: Build) -> list[str]:
    """No page whose text runs past its foot, as a table multicols cannot
    break does."""
    return [f"{float(height):.1f}pt too high" for height in OVERFULL_PAGE.findall(build.log)]


def check_front_matter_lines(build: Build) -> list[str]:
    """No line before the letters stretched to badness 10000: a line break
    ending a paragraph leaves one."""
    front = build.log.split(LETTERS_BEGIN, 1)[0]
    return [f"lines {lines}" for lines in STRETCHED_LINE.findall(front)]


def check_fonts(build: Build) -> list[str]:
    """No bitmap (Type 3) font: every font scalable."""
    names = set()
    for page in build.reader.pages:
        fonts = page.get("/Resources", {}).get("/Font", {})
        for font in fonts.values():
            font = font.get_object()
            if font.get("/Subtype") == "/Type3":
                names.add(str(font.get("/Name", font.get("/BaseFont", font.indirect_reference))))
    return sorted(names)


def tipa_copies_as_ipa(to_unicode: str) -> bool:
    """A tipa font's ToUnicode map gives its P the glottal stop: the font is
    in dictionary.sty's list of tipa fonts, whose glyphs copy as IPA."""
    return "<50> <0294>" in to_unicode


def check_ipa_fonts(build: Build) -> list[str]:
    """Every tipa font copies as IPA, not as tipa's ASCII."""
    names = set()
    for page in build.reader.pages:
        for font in page.get("/Resources", {}).get("/Font", {}).values():
            font = font.get_object()
            name = str(font.get("/BaseFont", ""))
            if "tipa" in name:
                to_unicode = font.get("/ToUnicode")
                if to_unicode is None or not tipa_copies_as_ipa(to_unicode.get_object().get_data().decode("latin-1")):
                    names.add(name.split("+")[-1])
    return sorted(names)


def check_metadata(build: Build) -> list[str]:
    """A title, an author and a language."""
    info = build.reader.metadata or {}
    root = build.reader.trailer["/Root"]
    cases = []
    if not (info.get("/Title") or "").strip():
        cases.append("no title")
    if not (info.get("/Author") or "").strip():
        cases.append("no author")
    if not str(root.get("/Lang", "")).strip():
        cases.append("no language")
    return cases


def check_log(build: Build) -> list[str]:
    """No font warning, duplicate destination, warning of the package, undefined
    reference or glyph without its Unicode."""
    text = build.log.replace("\n", "")  # messages wrap at 79 characters
    return [f"{phrase} ({text.count(phrase)})" for phrase in LOG_PHRASES if phrase in text]


def check_registers(build: Build) -> list[str]:
    """dictionary.sty allocates a fixed number of \\count registers, not one per word."""
    allocated = REGISTER.findall(build.log.replace("\n", ""))  # long names wrap
    if len(allocated) > REGISTER_CEILING:
        return [f"{len(allocated)} allocated, at most {REGISTER_CEILING}: {allocated[-1]}"]
    return []


CHECKS: dict[str, Callable[[Build], list[str]]] = {
    "link target not on its line": check_link_targets,
    "letter heading at the foot of a page": check_headings,
    "guide words": check_guide_words,
    "overfull line": check_overfull,
    "overfull page": check_overfull_pages,
    "stretched line in the front matter": check_front_matter_lines,
    "Type 3 font": check_fonts,
    "tipa font not copied as IPA (dictionary.sty's list of tipa fonts)": check_ipa_fonts,
    "PDF metadata missing": check_metadata,
    "log": check_log,
    "registers": check_registers,
}


def run(base: Path) -> list[Failure]:
    build = Build(base)
    failures = []
    for name, check in CHECKS.items():
        cases = check(build)
        if cases:
            failures.append(Failure(name, cases))
    return failures


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    sys.stdout.reconfigure(encoding="utf-8")
    base = Path(argv[1])
    if base.suffix in (".pdf", ".log", ".aux"):
        base = base.with_suffix("")
    failures = run(base)
    for failure in failures:
        print(failure)
    if not failures:
        print(f"{base.with_suffix('.pdf')}: all build checks pass")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
