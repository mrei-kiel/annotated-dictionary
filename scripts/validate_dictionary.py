#!/usr/bin/env python3
"""Validate the structure and internal links of the LaTeX dictionary sources."""

from __future__ import annotations

import os
import re
import sys
from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

from navi_collation import (
    CollationKey,
    braced_argument,
    collation_key,
    headword_word,
    main_ipa,
)


ANCHOR = "anchor"  # defines a hyperlink target
TARGET = "target"  # links to a hyperlink target
TEXT = "text"  # typeset text, walked for nested macros

# Every macro the validator reads, with the role of each braced argument.
SIGNATURES = {
    "HT": (ANCHOR, TEXT),
    "HL": (TARGET, TEXT),
    "Ref": (TARGET, TEXT),
    "Headword": (ANCHOR, TEXT, TEXT),
    "Redirect": (TEXT, TARGET, TEXT),
    "Derivatives": (TEXT,),
    "Derivative": (TARGET, TEXT, TEXT),
    "SeeAlso": (TEXT,),
    "Opposite": (TEXT,),
    "Pronunciation": (TEXT,),
    "DialectForm": (TEXT, TEXT, TEXT),
    "Dialect": (TEXT,),
    "Grammar": (TEXT,),
    "Category": (TEXT,),
    "InfixPositions": (TEXT,),
    "textsc": (TEXT,),
}

LISTS = ("SeeAlso", "Opposite")

UNSORTED = "unsorted"
FORM = "form"
COLLOQUIAL = "coll."
# Macros taking a [bracketed] option before their braced arguments, and the
# one option each accepts.
OPTIONS = {
    "Derivatives": UNSORTED,
    "Ref": FORM,
    "Derivative": FORM,
    "Pronunciation": COLLOQUIAL,
}

DIALECTS = ("rn", "fn")
# A body that reaches : before its word type is a pointer to another entry.
WORD_TYPE_PATTERN = re.compile(r"\\Grammar(?![A-Za-z])")
POINTER_END_PATTERN = re.compile(r"\\emph(?![A-Za-z])")
# An entry whose word types sit in its lettered senses, opened on the head's
# line by (\emph{a. vtr.}), has no \Grammar until those senses get a macro of
# their own.
LETTERED_LABEL_PATTERN = re.compile(r"\(\\emph\{a\.\s*[^}]")

# The word types \Grammar holds and the labels \Category holds, each list in
# the order its labels are written.
GRAMMAR = (
    "inter.", "num.", "ord. num.", "pn.", "dem. pn.",
    "n.", "countable n.", "uncountable n.", "rarely countable n.", "plural n.",
    "prop. n.", "adj.", "adv.", "v.", "vtr.", "vin.", "modal",
    "adp.", "adp.+", "conj.", "part.", "intj.", "onom.", "conv.",
    "pref.", "suf.", "inf.", "circumfix", "ph.", "idiom",
)
CATEGORIES = (
    "flora", "fauna", "funga", "astr.", "text.", "military",
    "name", "male name", "female name", "family name", "clan name", "loan",
    "coll.", "vulg.", "slang", "proverbial", "nfp.", "ofp.",
)
# How a label is written in the Abbreviations chapter, where it is not \emph.
ABBREVIATION_KEYS = {
    "adp.+": r"\emph{adp.}\texttt{+}",
    "flora": r"\ding{96}",
    "military": r"\ding{246}",
    "loan": r"\textsc{lw}",
}
ABBREVIATIONS_FILE = "05_abbr.tex"
ABBREVIATION_ROW_PATTERN = re.compile(r"^\s*(\S.*?)\s*&\s*=\s*&", re.MULTILINE)
LISTED_LABEL_PATTERN = re.compile(
    r"(?<![\w.])(?:"
    + "|".join(re.escape(label) for label in sorted(GRAMMAR + CATEGORIES, key=len, reverse=True))
    + r")(?=$|[\s,;])"
)
HAND_WRITTEN_LABEL_PATTERN = re.compile(r"[\s~]*\\emph\s*\{")
HAND_WRITTEN_SIGN_PATTERN = re.compile(
    r"[\s~,{]*(?P<sign>"
    + "|".join(re.escape(key) for key in ABBREVIATION_KEYS.values() if "emph" not in key)
    + ")"
)
# Infix positions: two syllable numbers, comma-separated so either may pass 9.
INFIX_POSITIONS_PATTERN = re.compile(r"(?P<first>[1-9]\d*),(?P<second>[1-9]\d*)")
INFIX_DOT = r"\cdot"

OPTION_PATTERN = re.compile(r"\s*\[(?P<option>[^\]{}]*)\]")
MACRO_PATTERN = re.compile(r"\\(?:(?P<name>[A-Za-z]+)|.)", re.DOTALL)
FINAL_PERIOD_PATTERN = re.compile(r"\.\}*$")

# Reference displays are compared with the target's headword without these.
SUPERSCRIPT_PATTERN = re.compile(r"\\textsuperscript\s*\{(?:[^{}]|\{[^{}]*\})*\}")
LINK_TARGET_PATTERN = re.compile(r"\\(?:HL|Ref)\s*(?:\[[^\]{}]*\])?\s*\{[^{}]*\}")
COMMAND_ARGUMENT_PATTERN = re.compile(r"\\[A-Za-z]+\*?\s*\{([^{}]*)\}")
COMMAND_PATTERN = re.compile(r"\\[A-Za-z]+\*?")
OPTIONAL_LETTERS_PATTERN = re.compile(r"\(([^()]*)\)")
AFFIX_MARKS = " ,+-"

# A bracket holding only these is a list and must be written as one.
REFERENCE_PATTERN = re.compile(
    r"\\Ref\s*(?:\[[^\]{}]*\])?\s*\{[^{}]*\}\s*"
    r"\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\}"
)
LIST_SYMBOL_PATTERN = re.compile(r"\\ding\s*\{(?:43|214)\}")
LIST_PUNCTUATION_PATTERN = re.compile(r"[\s,;~‹›]")
LIST_GAP_PATTERN = re.compile(r"[ \t]*(?:\r?\n[ \t]*)?")


@dataclass(frozen=True)
class Reference:
    command: str
    target: str
    defines: bool
    path: Path
    line: int


@dataclass(frozen=True, eq=False)
class Argument:
    role: str
    text: str
    start: int
    end: int


@dataclass(frozen=True, eq=False)
class Macro:
    name: str
    arguments: tuple[Argument, ...]
    source: str
    start: int
    end: int
    path: Path
    line: int
    parent: Macro | None
    container: Argument | None
    option: str | None = None

    @property
    def complete(self) -> bool:
        return len(self.arguments) == len(SIGNATURES[self.name])


@dataclass(frozen=True)
class Location:
    path: Path
    line: int


def strip_comments(source: str) -> str:
    """Remove unescaped LaTeX comments while preserving line numbers."""
    cleaned_lines: list[str] = []
    for line in source.splitlines(keepends=True):
        comment_at: int | None = None
        for index, character in enumerate(line):
            if character != "%":
                continue
            preceding_backslashes = 0
            cursor = index - 1
            while cursor >= 0 and line[cursor] == "\\":
                preceding_backslashes += 1
                cursor -= 1
            if preceding_backslashes % 2 == 0:
                comment_at = index
                break
        if comment_at is None:
            cleaned_lines.append(line)
        else:
            newline = "\n" if line.endswith("\n") else ""
            cleaned_lines.append(line[:comment_at] + newline)
    return "".join(cleaned_lines)


def walk(
    source: str,
    path: Path,
    start: int,
    end: int,
    parent: Macro | None = None,
    container: Argument | None = None,
) -> Iterator[Macro]:
    """Yield each macro in SIGNATURES, recursing into its text arguments."""
    position = start
    while match := MACRO_PATTERN.search(source, position, end):
        position = match.end()
        roles = SIGNATURES.get(match.group("name"))
        if roles is None:
            continue

        option = None
        if match.group("name") in OPTIONS:
            bracket = OPTION_PATTERN.match(source, position, end)
            if bracket is not None:
                option = bracket.group("option").strip()
                position = bracket.end()

        arguments: list[Argument] = []
        for role in roles:
            parsed = braced_argument(source, position)
            if parsed is None:
                break
            text, position = parsed
            arguments.append(
                Argument(role, text, position - 1 - len(text), position - 1)
            )

        macro = Macro(
            name=match.group("name"),
            arguments=tuple(arguments),
            source=source,
            start=match.start(),
            end=position,
            path=path,
            line=source.count("\n", 0, match.start()) + 1,
            parent=parent,
            container=container,
            option=option,
        )
        yield macro
        for argument in macro.arguments:
            if argument.role == TEXT:
                yield from walk(
                    source, path, argument.start, argument.end, macro, argument
                )


def find_macros(path: Path, repository: Path) -> list[Macro]:
    source = strip_comments(path.read_text(encoding="utf-8"))
    return list(walk(source, path.relative_to(repository), 0, len(source)))


def find_references(macros: Iterable[Macro]) -> Iterator[Reference]:
    for macro in macros:
        for argument in macro.arguments:
            if argument.role in (ANCHOR, TARGET):
                yield Reference(
                    command=macro.name,
                    target=argument.text.strip(),
                    defines=argument.role == ANCHOR,
                    path=macro.path,
                    line=macro.line,
                )


def enclosing_headword(macro: Macro) -> Macro | None:
    parent = macro.parent
    while parent is not None and parent.name != "Headword":
        parent = parent.parent
    return parent


def check_derivatives_list(
    macro: Macro, children: list[Macro]
) -> Iterator[tuple[Macro, str]]:
    entry = macro.parent
    if (
        entry is None
        or entry.name != "Headword"
        or macro.container is not entry.arguments[2]
    ):
        yield macro, "\\Derivatives must be inside a \\Headword body"
    elif macro.source[macro.end : entry.arguments[2].end].strip():
        yield macro, "\\Derivatives must be last in its entry"
    yield from check_items_only(macro, children, "Derivative")


def check_items_only(
    macro: Macro, children: list[Macro], item_name: str
) -> Iterator[tuple[Macro, str]]:
    """A list macro holds at least one item and nothing between its items."""
    argument = macro.arguments[0]
    items = [child for child in children if child.name == item_name]
    remainder = ""
    cursor = argument.start
    for item in items:
        remainder += macro.source[cursor : item.start]
        cursor = item.end
    remainder += macro.source[cursor : argument.end]
    if remainder.strip():
        yield macro, f"\\{macro.name} may hold only \\{item_name} items"
    if not items:
        yield macro, f"\\{macro.name} is empty"


def check_derivative_item(
    macro: Macro, headwords: set[str], seen: set[str]
) -> Iterator[tuple[Macro, str]]:
    anchor = macro.arguments[0].text.strip()
    display = macro.arguments[1].text.strip()
    gloss = macro.arguments[2].text.strip()

    if not display:
        yield macro, f"\\Derivative {anchor!r} has an empty display text"
    if not gloss:
        yield macro, f"\\Derivative {anchor!r} has an empty gloss"

    entry = enclosing_headword(macro)
    if anchor and anchor not in headwords:
        yield macro, f"\\Derivative target {anchor!r} has no \\Headword"
    if entry is not None and anchor == entry.arguments[0].text.strip():
        yield macro, f"\\Derivative target {anchor!r} is its own entry"
    if anchor in seen:
        yield macro, f"\\Derivative target {anchor!r} repeats within the list"
    seen.add(anchor)

    if FINAL_PERIOD_PATTERN.search(gloss):
        yield macro, f"\\Derivative {anchor!r} gloss must not end in a period"
    if "\\\\" in gloss:
        yield macro, f"\\Derivative {anchor!r} gloss must not contain \\\\"
    if "\\slash" in display or "\\slash" in gloss:
        yield macro, f"\\Derivative {anchor!r} must use / instead of \\slash"


def headword_keys(macros: Iterable[Macro]) -> dict[str, CollationKey]:
    """Each headword's anchor with the collation key of its word and IPA."""
    return {
        macro.arguments[0].text.strip(): collation_key(
            headword_word(macro.arguments[0].text, macro.arguments[1].text),
            main_ipa(macro.arguments[2].text),
        )
        for macro in macros
        if macro.name == "Headword"
    }


def check_derivatives_order(
    macro: Macro, items: list[Macro], headwords: dict[str, CollationKey]
) -> Iterator[tuple[Macro, str]]:
    if macro.option is not None and macro.option != UNSORTED:
        yield macro, f"\\Derivatives option {macro.option!r} must be [{UNSORTED}]"
        return

    anchors = [item.arguments[0].text.strip() for item in items]
    if not all(anchor in headwords for anchor in anchors):
        return  # check_derivative_item reports the missing headword
    if macro.option == UNSORTED:
        return
    for item, anchor, previous in zip(items[1:], anchors[1:], anchors):
        if headwords[anchor] >= headwords[previous]:
            continue
        yield item, (
            f"\\Derivative {anchor!r} is out of order; it belongs before "
            f"{previous!r}, or mark the list \\Derivatives[{UNSORTED}]"
        )


def optional_letter_forms(text: str) -> Iterator[str]:
    """The text with and without each bracketed group of optional letters."""
    match = OPTIONAL_LETTERS_PATTERN.search(text)
    if match is None:
        yield text
        return
    for rest in optional_letter_forms(text[match.end() :]):
        yield text[: match.start()] + match.group(1) + rest
        yield text[: match.start()] + rest


def word_forms(display: str) -> set[str]:
    """The plain words a display or headword stands for, one per alternative.

    Soft hyphens, colour and other markup, case, the homonym number, a
    trailing comma, affix marks and infix brackets are dropped; ``/``
    separates alternatives and ``(e)`` marks optional letters.
    """
    text = SUPERSCRIPT_PATTERN.sub("", display)
    text = LINK_TARGET_PATTERN.sub("", text)
    text = text.replace("\\-", "").replace("\\hyp{}", "-")
    text = text.replace("\\slash", "/").replace("~", " ")
    previous = None
    while text != previous:
        previous = text
        text = COMMAND_ARGUMENT_PATTERN.sub(r"\1", text)
    text = COMMAND_PATTERN.sub("", text)
    text = re.sub(r"[{}‹›]", "", text).casefold()

    forms: set[str] = set()
    for alternative in text.split("/"):
        for form in optional_letter_forms(alternative):
            form = " ".join(form.split()).strip(AFFIX_MARKS)
            if form:
                forms.add(form)
    return forms


def agrees(display: str, headword: str) -> bool:
    """Whether a reference display agrees with its target's headword.

    One alternative has to agree, or, in a phrase, one word has to equal it;
    a phrase headword has to stand in the phrase word for word.
    """
    displayed = word_forms(display)
    headwords = word_forms(headword)
    if displayed & headwords:
        return True
    for form in displayed:
        words = [word.strip(AFFIX_MARKS) for word in form.split()]
        for headword_form in headwords:
            wanted = [word.strip(AFFIX_MARKS) for word in headword_form.split()]
            if any(
                words[start : start + len(wanted)] == wanted
                for start in range(len(words))
            ):
                return True
    return False


def headword_displays(macros: Iterable[Macro]) -> dict[str, str]:
    """Each anchor's typeset word: headwords and the forms anchored in them."""
    return {
        macro.arguments[0].text.strip(): macro.arguments[1].text
        for macro in macros
        if macro.name in ("Headword", "HT")
    }


def check_option(macro: Macro) -> Iterator[tuple[Macro, str]]:
    allowed = OPTIONS[macro.name]
    if macro.option is not None and macro.option != allowed:
        yield macro, f"\\{macro.name} option {macro.option!r} must be [{allowed}]"


def check_agreement(
    macro: Macro, words: dict[str, str]
) -> Iterator[tuple[Macro, str]]:
    target = macro.arguments[0].text.strip()
    display = macro.arguments[1].text.strip()
    if not display or target not in words:
        return  # reported as an empty display or a missing target
    if agrees(display, words[target]):
        if macro.option == FORM:
            yield macro, (
                f"\\{macro.name} {target!r} display '{display}' agrees with "
                f"its headword; drop [{FORM}]"
            )
    elif macro.option != FORM:
        headword = " / ".join(sorted(word_forms(words[target])))
        yield macro, (
            f"\\{macro.name} {target!r} display '{display}' does not agree with "
            f"its headword {headword!r}; correct it or mark it [{FORM}]"
        )


def check_references(
    macros: Iterable[Macro], words: dict[str, str]
) -> Iterator[tuple[Macro, str]]:
    for macro in macros:
        if macro.name == "HL":
            if enclosing_headword(macro) is not None:
                yield macro, "\\HL in an entry must be \\Ref"
        elif macro.name == "Ref":
            target = macro.arguments[0].text.strip()
            display = macro.arguments[1].text
            yield from check_option(macro)
            if not display.strip():
                yield macro, f"\\Ref {target!r} has an empty display text"
            if "\\slash" in display:
                yield macro, f"\\Ref {target!r} must use / instead of \\slash"
            yield from check_agreement(macro, words)
        elif macro.name == "Derivative":
            yield from check_option(macro)
            yield from check_agreement(macro, words)


def check_derivatives(
    macros: list[Macro], headwords: dict[str, CollationKey]
) -> Iterator[tuple[Macro, str]]:
    children: dict[Macro, list[Macro]] = defaultdict(list)
    for macro in macros:
        if macro.parent is not None:
            children[macro.parent].append(macro)

    for macro in macros:
        if macro.name == "Derivatives":
            yield from check_derivatives_list(macro, children[macro])
            seen: set[str] = set()
            items = [item for item in children[macro] if item.name == "Derivative"]
            for item in items:
                yield from check_derivative_item(item, headwords, seen)
            yield from check_derivatives_order(macro, items, headwords)
        elif macro.name == "Derivative":
            if macro.parent is None or macro.parent.name != "Derivatives":
                yield macro, "\\Derivative must be inside \\Derivatives"
        elif macro.name == "textsc":
            if macro.arguments[0].text.startswith("Deriv"):
                yield macro, "derivative list must use \\Derivatives"


def brackets(source: str, start: int, end: int) -> Iterator[tuple[int, int]]:
    """Each balanced (...) between start and end that closes within its braces."""
    opening = source.find("(", start, end)
    while opening >= 0:
        braces = parentheses = 0
        cursor = opening
        while cursor < end:
            character = source[cursor]
            if character == "\\":
                cursor += 2
                continue
            if character == "{":
                braces += 1
            elif character == "}":
                braces -= 1
                if braces < 0:
                    break
            elif character == "(" and braces == 0:
                parentheses += 1
            elif character == ")" and braces == 0:
                parentheses -= 1
                if parentheses == 0:
                    yield opening, cursor + 1
                    break
            cursor += 1
        opening = source.find("(", opening + 1, end)


def holds_only_references(text: str) -> bool:
    """Whether a bracket's text is a hand-written ☞ or ⇔ list of references."""
    if not LIST_SYMBOL_PATTERN.search(text):
        return False
    rest = REFERENCE_PATTERN.sub("", text)
    rest = LIST_SYMBOL_PATTERN.sub("", rest)
    return not LIST_PUNCTUATION_PATTERN.sub("", rest)


def check_reference_list(
    macro: Macro, children: list[Macro]
) -> Iterator[tuple[Macro, str]]:
    yield from check_items_only(macro, children, "Ref")
    items = [child for child in children if child.name == "Ref"]
    entry = enclosing_headword(macro)
    own = entry.arguments[0].text.strip() if entry is not None else None
    seen: set[str] = set()
    for item in items:
        target = item.arguments[0].text.strip()
        if target == own:
            yield item, f"\\{macro.name} target {target!r} is its own entry"
        if target in seen:
            yield item, f"\\{macro.name} target {target!r} repeats within the list"
        seen.add(target)


def check_lists(macros: list[Macro]) -> Iterator[tuple[Macro | Location, str]]:
    children: dict[Macro, list[Macro]] = defaultdict(list)
    for macro in macros:
        if macro.parent is not None:
            children[macro.parent].append(macro)
    lists = {
        (macro.path, macro.start): macro for macro in macros if macro.name in LISTS
    }

    for macro in lists.values():
        yield from check_reference_list(macro, children[macro])
        if macro.name != "Opposite":
            continue
        # TeX joins lists across spaces and one line end, not a blank line.
        gap = LIST_GAP_PATTERN.match(macro.source, macro.end)
        after = lists.get((macro.path, gap.end()))
        if after is not None and after.name == "SeeAlso":
            yield after, "\\SeeAlso must come before \\Opposite in one bracket"

    for macro in macros:
        if macro.name != "Headword":
            continue
        body = macro.arguments[2]
        for start, end in brackets(macro.source, body.start, body.end):
            if holds_only_references(macro.source[start + 1 : end - 1]):
                line = macro.source.count("\n", 0, start) + 1
                yield Location(macro.path, line), (
                    "bracket of references must be written as \\SeeAlso or "
                    "\\Opposite, without a hand-written \\ding"
                )


def is_pointer(entry: Macro) -> bool:
    """Whether an entry only points to another: an empty body, or a body
    reaching : outside any braces or brackets before its word type or, in an
    entry without one, before its first \\emph."""
    body = entry.arguments[2].text
    if not body.strip():
        return True
    head_end = WORD_TYPE_PATTERN.search(body) or POINTER_END_PATTERN.search(body)
    depth = 0
    escaped = False
    for character in body[: head_end.start() if head_end else None]:
        if escaped:
            escaped = False
        elif character == "\\":
            escaped = True
        elif character in "{[(":
            depth += 1
        elif character in "}])":
            depth = max(depth - 1, 0)
        elif character == ":" and depth == 0:
            return True
    return False


def check_ipa(macro: Macro, ipa: str) -> Iterator[tuple[Macro, str]]:
    """IPA set by a macro, which adds the brackets itself."""
    ipa = ipa.strip()
    if not ipa:
        yield macro, f"\\{macro.name} has an empty pronunciation"
    elif "[" in ipa or "]" in ipa:
        yield macro, f"\\{macro.name} pronunciation must not hold brackets; the macro sets them"


def check_dialect(macro: Macro) -> Iterator[tuple[Macro, str]]:
    tag = macro.arguments[0].text.strip()
    if tag not in DIALECTS:
        yield macro, (
            f"\\{macro.name} tag {tag!r} must be one of {', '.join(DIALECTS)}"
        )


def check_heads(macros: list[Macro]) -> Iterator[tuple[Macro, str]]:
    """Pronunciations and dialect labels in the entry heads."""
    pronounced: dict[Macro, Macro] = {}
    typed: dict[Macro, Macro] = {}
    previous_end: dict[Path, int] = {}
    for macro in macros:
        if macro.name == "Grammar":
            entry = enclosing_headword(macro)
            if entry is not None:
                typed.setdefault(entry, macro)
        elif macro.name == "Pronunciation":
            yield from check_option(macro)
            yield from check_ipa(macro, macro.arguments[0].text)
            follows = previous_end.get(macro.path)
            adjacent = follows is not None and not macro.source[follows : macro.start].strip()
            if macro.option == COLLOQUIAL and not adjacent:
                yield macro, (
                    f"\\Pronunciation[{COLLOQUIAL}] must follow another \\Pronunciation"
                )
            previous_end[macro.path] = macro.end
            entry = enclosing_headword(macro)
            if entry is not None:
                pronounced.setdefault(entry, macro)
        elif macro.name == "DialectForm":
            yield from check_dialect(macro)
            if not macro.arguments[1].text.strip():
                yield macro, "\\DialectForm has an empty word"
            yield from check_ipa(macro, macro.arguments[2].text)
        elif macro.name == "Dialect":
            yield from check_dialect(macro)

    for macro in macros:
        if macro.name != "Headword" or is_pointer(macro):
            continue
        anchor = macro.arguments[0].text.strip()
        pronunciation = pronounced.get(macro)
        word_type = typed.get(macro)
        if pronunciation is None:
            yield macro, f"entry {anchor!r} has no \\Pronunciation"
        elif word_type is not None and word_type.start < pronunciation.start:
            yield word_type, (
                f"entry {anchor!r} has its \\Grammar before its first \\Pronunciation"
            )
        head_line = macro.arguments[2].text.strip().split("\n", 1)[0]
        if word_type is None and not LETTERED_LABEL_PATTERN.search(head_line):
            yield macro, f"entry {anchor!r} has no \\Grammar"


def check_label_list(macro: Macro, allowed: tuple[str, ...]) -> Iterator[tuple[Macro, str]]:
    """Comma-separated labels, each from its list, once, in the list's order."""
    labels = [label.strip() for label in macro.arguments[0].text.split(",")]
    seen: set[str] = set()
    previous = -1
    for label in labels:
        if label not in allowed:
            yield macro, (
                f"\\{macro.name} label {label!r} is not on its list: {', '.join(allowed)}"
            )
            continue
        if label in seen:
            yield macro, f"\\{macro.name} label {label!r} appears twice"
            continue
        seen.add(label)
        if allowed.index(label) < previous:
            yield macro, (
                f"\\{macro.name} label {label!r} is out of order; the order is "
                f"{', '.join(allowed)}"
            )
        previous = max(previous, allowed.index(label))


def check_infix_positions(macro: Macro, ipa: str | None) -> Iterator[tuple[Macro, str]]:
    positions = macro.arguments[0].text.strip()
    match = INFIX_POSITIONS_PATTERN.fullmatch(positions)
    if match is None:
        yield macro, (
            f"\\InfixPositions {positions!r} must be two syllable numbers from 1 "
            "separated by a comma, without spaces: 2,3"
        )
        return
    if ipa is None:
        return  # the entry is reported for its missing \Pronunciation
    wanted = 1 if match.group("first") == match.group("second") else 2
    dots = ipa.count(INFIX_DOT)
    if dots != wanted:
        yield macro, (
            f"\\InfixPositions {positions} needs {wanted} $\\cdot$ in the entry's "
            f"first \\Pronunciation, which has {dots}"
        )


def hand_written_label(macro: Macro) -> str | None:
    """A label written by hand right after a head macro or \\Grammar: an \\emph
    holding a listed label, or, after \\Grammar, a category's sign."""
    if macro.name == "Grammar":
        sign = HAND_WRITTEN_SIGN_PATTERN.match(macro.source, macro.end)
        if sign is not None:
            return sign.group("sign")
    match = HAND_WRITTEN_LABEL_PATTERN.match(macro.source, macro.end)
    if match is None:
        return None
    parsed = braced_argument(macro.source, match.end() - 1)
    if parsed is None:
        return None
    text = parsed[0].replace("~", " ")
    # After \Grammar the definition's prose may name a word type (a n. ending
    # in ...); only an \emph opening with a label is a hand-written label.
    find = LISTED_LABEL_PATTERN.match if macro.name == "Grammar" else LISTED_LABEL_PATTERN.search
    return text if find(text) else None


def check_labels(macros: list[Macro]) -> Iterator[tuple[Macro, str]]:
    """Word types, categories and infix positions in the entry heads."""
    grammar_ends = {
        (macro.path, macro.end) for macro in macros if macro.name == "Grammar"
    }
    first_ipa: dict[Macro, str] = {}
    for macro in macros:
        if macro.name == "Pronunciation":
            entry = enclosing_headword(macro)
            if entry is not None:
                first_ipa.setdefault(entry, macro.arguments[0].text)

    for macro in macros:
        if macro.name == "Grammar":
            yield from check_label_list(macro, GRAMMAR)
        elif macro.name == "Category":
            yield from check_label_list(macro, CATEGORIES)
            before = macro.source[: macro.start].rstrip()
            if (macro.path, len(before)) not in grammar_ends:
                yield macro, "\\Category must come directly after \\Grammar"
        elif macro.name == "InfixPositions":
            entry = enclosing_headword(macro)
            yield from check_infix_positions(
                macro, first_ipa.get(entry) if entry is not None else None
            )
        if macro.name in ("Pronunciation", "DialectForm", "Dialect", "Grammar"):
            text = hand_written_label(macro)
            if text is not None:
                place = "word type" if macro.name == "Grammar" else "pronunciation"
                yield macro, (
                    f"hand-written label {text!r} after the {place} must be "
                    "\\Grammar, \\Category or \\InfixPositions"
                )


def abbreviation_key(label: str) -> str:
    """The first column of a label's row in the Abbreviations chapter."""
    return ABBREVIATION_KEYS.get(label, f"\\emph{{{label}}}")


def abbreviation_rows(source: str) -> set[str]:
    return {
        match.group(1) for match in ABBREVIATION_ROW_PATTERN.finditer(source)
    }


def check_abbreviations(rows: set[str]) -> list[str]:
    """Every label on either list has a row in the Abbreviations chapter."""
    return [
        f"label {label!r} is missing from the Abbreviations chapter "
        f"(a row starting {abbreviation_key(label)})"
        for label in GRAMMAR + CATEGORIES
        if abbreviation_key(label) not in rows
    ]


def annotation_escape(value: str, *, property_value: bool = False) -> str:
    value = value.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    if property_value:
        value = value.replace(":", "%3A").replace(",", "%2C")
    return value


def report_error(reference: Reference | Macro | Location, message: str) -> None:
    relative_path = reference.path.as_posix()
    print(f"{relative_path}:{reference.line}: error: {message}")
    if os.environ.get("GITHUB_ACTIONS") == "true":
        file_property = annotation_escape(relative_path, property_value=True)
        annotation = annotation_escape(message)
        print(f"::error file={file_property},line={reference.line}::{annotation}")


def main() -> int:
    repository = Path(__file__).resolve().parents[1]
    source_files = sorted(repository.glob("*.tex"))
    found = [
        macro
        for path in source_files
        for macro in find_macros(path, repository)
    ]
    macros = [macro for macro in found if macro.complete]

    targets: dict[str, list[Reference]] = defaultdict(list)
    links: list[Reference] = []
    errors = 0

    for macro in found:
        if not macro.complete:
            report_error(macro, f"\\{macro.name} is missing an argument")
            errors += 1

    for reference in find_references(macros):
        if not reference.target:
            report_error(reference, f"\\{reference.command} has an empty target")
            errors += 1
        elif reference.defines:
            targets[reference.target].append(reference)
        else:
            links.append(reference)

    for target, definitions in sorted(targets.items()):
        if len(definitions) <= 1:
            continue
        locations = ", ".join(
            f"{definition.path.as_posix()}:{definition.line}"
            for definition in definitions
        )
        for definition in definitions:
            report_error(
                definition,
                f"duplicate \\HT target {target!r}; definitions: {locations}",
            )
            errors += 1

    for link in links:
        if link.target not in targets:
            report_error(
                link,
                f"\\{link.command} target {link.target!r} has no matching \\HT",
            )
            errors += 1

    for macro, message in check_derivatives(macros, headword_keys(macros)):
        report_error(macro, message)
        errors += 1

    for macro, message in check_references(macros, headword_displays(macros)):
        report_error(macro, message)
        errors += 1

    for location, message in check_lists(macros):
        report_error(location, message)
        errors += 1

    for macro, message in check_heads(macros):
        report_error(macro, message)
        errors += 1

    for macro, message in check_labels(macros):
        report_error(macro, message)
        errors += 1

    abbreviations = repository / ABBREVIATIONS_FILE
    table = strip_comments(abbreviations.read_text(encoding="utf-8"))
    # A missing row is reported at the start of the table it belongs in.
    table_line = table.count("\n", 0, max(table.find("\\begin{tabular}"), 0)) + 1
    for message in check_abbreviations(abbreviation_rows(table)):
        report_error(Location(abbreviations.relative_to(repository), table_line), message)
        errors += 1

    derivatives = sum(macro.name == "Derivative" for macro in macros)
    references = sum(macro.name == "Ref" for macro in macros)
    lists = sum(macro.name in LISTS for macro in macros)
    pronunciations = sum(macro.name == "Pronunciation" for macro in macros)
    word_types = sum(macro.name == "Grammar" for macro in macros)
    checked = (
        f"{len(targets)} targets, {len(links)} links, {references} references, "
        f"{lists} lists, {derivatives} derivatives, {pronunciations} "
        f"pronunciations and {word_types} word types"
    )
    if errors:
        print(f"Dictionary validation failed with {errors} error(s): {checked} checked.")
        return 1

    print(f"Dictionary validation passed: {checked} checked across {len(source_files)} files.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
