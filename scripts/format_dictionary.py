#!/usr/bin/env python3
"""Lay out the entries as validate_dictionary's check_source_layout wants
them: each part on a line of its own, a closing brace of a part's body
begun on an earlier line alone (an argument of text stays whole), two spaces of indent per open brace, single spaces,
one blank line round each entry, one newline at the end. Nothing of it prints.

The data file (dictionary.xml) is laid out so in the TeX of its elements,
line for line (dictionary_xml), and written back, its entries in the order
the build sets them; a tag closing a part's body begun on an earlier line
stands alone, as the brace did. A .tex file with a Chapter is laid out as it
stands.

usage: format_dictionary.py [--check] [file ...]   (default: dictionary.xml
and every .tex file); --check changes nothing and fails if a file would
change.
"""

from __future__ import annotations

import sys
from pathlib import Path

from dictionary_xml import DATA_FILE, DataError, entries_to_xml, to_tex
from validate_dictionary import (
    BLOCK_MACRO_PATTERN,
    BRACE_SPACE_PATTERN,
    CHAPTER_PATTERN,
    body_closes,
    entry_keys,
    strip_comments,
    walk,
)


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
                        out.append(piece.rstrip())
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
        if depth == 0 and out and out[-1] != "" and not out[-1].lstrip().startswith("%"):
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


def format_data(xml: str) -> str:
    """The data file laid out: its entries as their TeX is laid out, in the
    order the build sets them (entry_keys); the sources and the lines round
    <Entries> as they stand."""
    lines = xml.split("\n")
    try:
        start = lines.index("<Entries>")
        end = lines.index("</Entries>")
    except ValueError:
        raise DataError(f"{DATA_FILE}: <Entries> and </Entries> each stand on a line of their own") from None
    tex = format_source(to_tex(xml)).split("\n")
    begin = tex.index("\\begin{Chapter}{}{}")
    chapter = "\n".join(tex[begin + 1:tex.index("\\end{Chapter}")])
    entries = entries_to_xml(chapter, begin + 2)
    clean = strip_comments(chapter)
    heads = [
        macro for macro in walk(clean, Path(DATA_FILE), 0, len(clean))
        if macro.name == "Headword" and macro.parent is None
    ]
    keys = entry_keys(heads, [])
    order = sorted(range(len(entries)), key=lambda index: keys[heads[index]][0])
    body = "\n\n".join(entries[index] for index in order)
    return "\n".join(lines[:start + 1] + ["", body, ""] + lines[end:])


def main(arguments: list[str]) -> int:
    """Lay out the files given, or the data file and every .tex file of the
    repository, each written back with the line endings it had; names the
    files changed. With --check, changes none and fails if one would."""
    check = "--check" in arguments
    arguments = [argument for argument in arguments if argument != "--check"]
    repository = Path(__file__).resolve().parents[1]
    paths = [Path(argument) for argument in arguments] or [
        path for path in [repository / DATA_FILE, *sorted(repository.glob("*.tex"))] if path.exists()
    ]
    changed = []
    for path in paths:
        raw = path.read_bytes().decode("utf-8")
        newline = "\r\n" if "\r\n" in raw else "\n"
        source = raw.replace("\r\n", "\n")
        try:
            formatted = format_data(source) if path.suffix == ".xml" else format_source(source)
        except DataError as error:
            print(f"{error}")
            return 1
        if formatted != source:
            changed.append(path.name)
            if not check:
                path.write_bytes(formatted.replace("\n", newline).encode("utf-8"))
                print(f"laid out {path.name}")
    if check and changed:
        for name in changed:
            print(f"{name}: not laid out; run python scripts/format_dictionary.py")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
