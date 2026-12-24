#!/usr/bin/env python3
"""Lay out the letters' source as validate_dictionary's check_source_layout
wants it: each part on a line of its own, a closing brace of a part's body
begun on an earlier line alone (an argument of text stays whole), two spaces of indent per open brace, single spaces,
one blank line round each entry, one newline at the end. An \Id goes with
the part after it: alone on the line above where the part starts its line,
the line above a headword's \Id kept. Nothing of it prints.

usage: format_dictionary.py [file.tex ...]   (default: every letter)
"""

from __future__ import annotations

import sys
import re
from pathlib import Path

from validate_dictionary import (
    BLOCK_MACRO_PATTERN,
    BRACE_SPACE_PATTERN,
    CHAPTER_PATTERN,
    ID_PATTERN,
    body_closes,
    strip_comments,
)

# an \Id at the end of a piece, to go with the part after it
TRAILING_ID = re.compile(r"(?:^|[ \t])(\\Id\{[^{}\n]*\})[ \t]*$")


def split_id(piece: str) -> list[str]:
    """A piece as lines, an \\Id at its end on a line of its own, as it
    goes with the part starting the next line."""
    trailing = TRAILING_ID.search(piece)
    if trailing is None:
        return [piece.rstrip()]
    before = piece[:trailing.start()].rstrip()
    return ([before] if before.strip() else []) + [trailing.group(1)]


def break_parts(lines: list[str]) -> list[str]:
    """Each part starts its line and each brace closing a part's body begun on
    an earlier line stands alone; an argument of text stays whole; a comment
    stays with the line's last piece."""
    out: list[str] = []
    opened: list[int] = []  # the output line each open brace stands on
    in_chapter = False
    clean = strip_comments("\n".join(lines))
    closes = body_closes(clean, Path("letter.tex"))
    offset = 0  # where the line starts in clean
    for line, code in zip(lines, clean.split("\n")):
        line_start, offset = offset, offset + len(code) + 1
        text = line.strip()
        if text.startswith("\\begin{Chapter}") or text.startswith("\\end{Chapter}"):
            in_chapter = text.startswith("\\begin")
            out.append(line)
            continue
        if not in_chapter:
            out.append(line)
            continue
        comment = line[len(code):]
        start = len(opened)
        form_head = code.lstrip().startswith("\\Form")
        piece = ""  # the code of the output line being built
        index = 0
        while index < len(code):
            character = code[index]
            if character == "\\":
                match = BLOCK_MACRO_PATTERN.match(code, index)
                if match and piece.strip():
                    form_sense = match.group(1) == "Sense" and form_head and len(opened) == start + 1
                    if not form_sense:
                        out.extend(split_id(piece))
                        piece = ""
                piece += code[index:index + 2]
                index += 2
                continue
            if character == "{":
                opened.append(len(out))
            elif character == "}" and opened and opened.pop() < len(out) and line_start + index in closes:
                if piece.strip():
                    out.append(piece.rstrip())
                out.append("}")
                piece = ""
                index += 1
                continue
            piece += character
            index += 1
        if not comment:
            *before, piece = split_id(piece)
            out.extend(before)
        if piece.strip() or comment or not text:
            out.append(piece.rstrip() + (" " if piece.strip() and comment else "") + comment.lstrip())
    return out


def lay_out(lines: list[str]) -> list[str]:
    """Indent by depth, single spaces, none just inside a brace, blank lines
    between entries only."""
    out: list[str] = []
    depth = 0
    in_chapter = False
    for line in lines:
        text = " ".join(line.replace("\t", " ").split())
        if not text:
            if in_chapter and depth:
                continue
            if out and out[-1] != "":
                out.append("")
            continue
        if text.startswith("\\begin{Chapter}") or text.startswith("\\end{Chapter}"):
            in_chapter = text.startswith("\\begin")
            if not in_chapter and out and out[-1] != "":
                out.append("")
            out.append(text)
            continue
        if not in_chapter:
            out.append(line.rstrip())
            continue
        code = strip_comments(text)
        trimmed = BRACE_SPACE_PATTERN.sub(lambda space: space.group().strip(), code)
        text, code = trimmed + text[len(code):], trimmed
        last = out[-1].strip() if out else ""
        if depth == 0 and last and not last.startswith("%") and not ID_PATTERN.fullmatch(last):
            out.append("")
        out.append(" " * (2 * (depth + 1) - (2 if code.startswith("}") else 0)) + text)
        index = 0
        while index < len(code):
            if code[index] == "\\":
                index += 2
                continue
            depth += {"{": 1, "}": -1}.get(code[index], 0)
            index += 1
    while out and out[-1] == "":
        out.pop()
    return out


def format_source(source: str) -> str:
    """A letter laid out; any other file as it is."""
    if not CHAPTER_PATTERN.search(source):
        return source
    lines = source.split("\n")
    return "\n".join(lay_out(break_parts(lines))) + "\n"


def main(arguments: list[str]) -> int:
    """Lay out the files given, or every .tex file of the repository, each
    written back with the line endings it had; names the files changed."""
    paths = [Path(argument) for argument in arguments] or sorted(Path(__file__).resolve().parents[1].glob("*.tex"))
    for path in paths:
        raw = path.read_bytes().decode("utf-8")
        newline = "\r\n" if "\r\n" in raw else "\n"
        source = raw.replace("\r\n", "\n")
        formatted = format_source(source)
        if formatted != source:
            path.write_bytes(formatted.replace("\n", newline).encode("utf-8"))
            print(f"laid out {path.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
