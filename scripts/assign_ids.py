#!/usr/bin/env python3
"""Give each headword, form, variant, sense, use, sub-use and example sentence
of the letters, and each row of the Abbreviations chapter, that has none an ID
(docs/stable-ids-and-audio.md): \\Sense<q7k2xm>{..}, \\Abbreviation<h3w9rt>{..}{..}, in
angle brackets straight after its macro's name and star. CI runs it after each
push to master; anyone may run it before a commit, and CI then finds nothing
to do.

- A new ID is 6 characters of 23456789abcdefghijkmnpqrstuvwxyz drawn at
  random, never one in use, in the previous revision or in retired-ids.txt.
- A sentence is its Na'vi words: a new copy of a sentence already in the
  dictionary gets that sentence's ID; all copies of a new one get one new ID.
- With --previous <rev>, the revision before the push:
  an ID on two items where <rev> had it on one stays on the one that matches
  <rev>'s (the one written as before; failing that, a headword's anchor, a
  form's anchor, a variant's spelling or a sense's, use's or sub-use's place,
  under the anchors of the headword and form it stands in, or a row's label); the other, a copy, gets a new one. The copies of a
  sentence share its ID; a copy whose words were changed is another
  sentence, and gets that one's ID or a new one.
  A row whose label or explanation was changed keeps its ID.
  An ID of <rev>'s that no letter or row has now is added to retired-ids.txt, one a
  line, but for the ID of an item that has one not well formed now; a line
  old -> new, for a merged word, is written by hand and kept.
- The files are written back as they were, line ends and all, but for the
  IDs put in; a second run changes nothing.

usage: assign_ids.py [--previous <rev>] [--check]
  --check   print what would change, change nothing; exit 1 if anything would
"""

from __future__ import annotations

import argparse
import re
import secrets
import subprocess
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from validate_dictionary import (
    ABBREVIATIONS_FILE,
    CHAPTER_PATTERN,
    FORM_MACRO,
    ID_ALPHABET,
    ID_ITEMS,
    ID_LENGTH,
    ID_PATTERN,
    PARTS,
    RETIRED_IDS,
    ROWS,
    SENTENCES,
    WELL_FORMED_ID,
    Macro,
    anchor_of,
    blank_ids,
    complete_rows,
    id_marks,
    read_retired,
    sentence_of,
    spelling,
    strip_comments,
    walk,
)

REPOSITORY = Path(__file__).resolve().parents[1]
# an ID as written before it was the macro's own argument, a macro before the
# item's, on its line or the line above: \Id{q7k2xm} \Sense{..}
SEPARATE_ID = re.compile(r"\\Id\{([^{}\n]*)\}\s*(\\(?:Headword|Form|Sense|(?:Variant|Example)\*?))(?![A-Za-z*])")
KINDS = {
    "Headword": "headword", FORM_MACRO: "form", "Variant": "variant", "Variant*": "variant",
    "Sense": "sense", "Use": "use", "SubUse": "sub-use", "Example": "example", "Example*": "example",
    "Abbreviation": "abbreviation", "Abbreviation*": "abbreviation",
}


def strip_ids(text: str) -> str:
    """The text without the IDs put in: as it was before assign_ids ran."""
    return ID_PATTERN.sub(lambda match: match["macro"], text)


def with_ids_joined(text: str) -> str:
    """The text of an older revision, its separate IDs as they are written
    now: \\Sense<q7k2xm>{..} for \\Id{q7k2xm} \\Sense{..}."""
    return SEPARATE_ID.sub(r"\2<\1>", text)


def new_id(taken: set[str]) -> str:
    """A random ID none of taken, then taken too."""
    while True:
        value = "".join(secrets.choice(ID_ALPHABET) for _ in range(ID_LENGTH))
        if value not in taken:
            taken.add(value)
            return value


@dataclass
class Item:
    """A headword, form, variant, sense or example of a letter, or a row of the
    Abbreviations chapter, its ID (None
    if it has none, or one not well formed) and where that ID is written."""

    macro: Macro
    value: str | None
    id_start: int | None  # where the ID's characters start, in the source without comments
    malformed: str | None = None  # an ID written but not well formed, left for a person

    @property
    def sentence(self) -> bool:
        return self.macro.name in SENTENCES


@dataclass
class Letter:
    """A letter, or the Abbreviations chapter, its items its rows."""

    name: str
    text: str  # as read, line ends kept
    source: str  # without comments
    items: list[Item]


def owner_of(macro: Macro) -> Macro | None:
    """The headword or form a variant, sense, use or sub-use stands in."""
    parent = macro.parent
    while parent is not None and parent.name not in ("Headword", FORM_MACRO):
        parent = parent.parent
    return parent


def owners(macro: Macro) -> tuple[str, ...]:
    """The anchors of the headword and form a part stands in, outermost
    first."""
    anchors: list[str] = []
    owner = owner_of(macro)
    while owner is not None:
        anchors.insert(0, anchor_of(owner))
        owner = owner_of(owner)
    return tuple(anchors)


def item_key(item: Item, letter_items: list[Item]) -> tuple[str, ...]:
    """What makes an item the same one in two revisions: a headword's or
    form's anchor; a variant's spelling, a sense's place among its owner's, a
    use's in its sense, a sub-use's in its use;
    each with the anchors of the headword and form it stands in; a
    sentence's Na'vi words; a row's label."""
    macro = item.macro
    if macro.name in ROWS:
        return ("Abbreviation", macro.arguments[0].text.strip())
    if item.sentence:
        return ("Example", sentence_of(macro))
    if macro.name in ("Headword", FORM_MACRO):
        return (macro.name, *owners(macro), anchor_of(macro))
    if macro.name in PARTS:
        places: list[str] = []
        part: Macro | None = macro
        while part is not None and part.name in PARTS:
            alike = [
                other.macro for other in letter_items
                if other.macro.name == part.name and other.macro.parent is part.parent
            ]
            places.insert(0, str(alike.index(part)))
            part = part.parent
        return (macro.name, *owners(macro), *places)
    return ("Variant", *owners(macro), spelling(macro.arguments[0].text))


def read_letter(name: str, text: str) -> Letter:
    source = strip_comments(text)
    path = Path(name)
    blanked = blank_ids(source)
    if name == ABBREVIATIONS_FILE:
        macros = complete_rows(blanked, path)
    else:
        macros = [macro for macro in walk(blanked, path, 0, len(blanked)) if macro.complete]
    marks, _ = id_marks(path, source, macros)
    named = {id(mark.item): mark for mark in marks}
    items = []
    for macro in macros:
        if macro.name not in ID_ITEMS:
            continue
        mark = named.get(id(macro))
        if mark is not None and WELL_FORMED_ID.fullmatch(mark.value):
            items.append(Item(macro, mark.value, mark.start))
        else:
            items.append(Item(macro, None, None, mark.value if mark is not None else None))
    return Letter(name, text, source, items)


def has_items(name: str, text: str) -> bool:
    """Whether a file is a letter or the Abbreviations chapter."""
    return name == ABBREVIATIONS_FILE or CHAPTER_PATTERN.search(text) is not None


def current_letters(repository: Path) -> list[Letter]:
    """The letters and the Abbreviations chapter."""
    letters = []
    for path in sorted(repository.glob("*.tex")):
        with open(path, encoding="utf-8", newline="") as file:
            text = file.read()
        if has_items(path.name, text):
            letters.append(read_letter(path.name, text))
    return letters


def git(repository: Path, *arguments: str) -> str:
    return subprocess.run(
        ["git", *arguments], cwd=repository, check=True, capture_output=True, encoding="utf-8"
    ).stdout


def previous_letters(repository: Path, revision: str) -> list[Letter]:
    """The letters and the Abbreviations chapter as they stood at revision."""
    names = [name for name in git(repository, "ls-tree", "--name-only", revision).splitlines() if name.endswith(".tex")]
    letters = []
    for name in sorted(names):
        text = with_ids_joined(git(repository, "show", f"{revision}:{name}"))
        if has_items(name, text):
            letters.append(read_letter(name, text))
    return letters


@dataclass
class Change:
    letter: Letter
    item: Item
    value: str
    copy: bool  # an ID replaced on a copy, not one put in


def line_starts(text: str) -> list[int]:
    starts = [0]
    starts.extend(index + 1 for index, character in enumerate(text) if character == "\n")
    return starts


def apply(letter: Letter, changes: list[Change]) -> str:
    """The letter's text with the changes made: an ID put in straight after
    its macro's name and star; a copy's ID written over. Comments end lines,
    so a place in the source without them is the same line and column in the
    text."""
    text_starts = line_starts(letter.text)
    source_starts = line_starts(letter.source)
    edits: list[tuple[int, int, str]] = []  # start, end, text
    for change in changes:
        macro = change.item.macro
        # where the ID goes: a copy's in the place of the one it has
        place = change.item.id_start if change.copy else macro.start + 1 + len(macro.name)
        line = letter.source.count("\n", 0, place)
        at = text_starts[line] + place - source_starts[line]
        if change.copy:
            edits.append((at, at + ID_LENGTH, change.value))
        else:
            edits.append((at, at, f"<{change.value}>"))
    text = letter.text
    for start, end, insert in sorted(edits, key=lambda edit: edit[0], reverse=True):
        text = text[:start] + insert + text[end:]
    return text


def holder_units(held: list[tuple[Letter, Item]]) -> list[list[tuple[Letter, Item]]]:
    """The things holding one ID: each headword, form, variant, sense,
    use, sub-use and row alone, the copies of a sentence together."""
    units: list[list[tuple[Letter, Item]]] = []
    sentences: dict[str, list[tuple[Letter, Item]]] = {}
    for letter, item in held:
        if item.sentence:
            text = sentence_of(item.macro)
            if text not in sentences:
                sentences[text] = []
                units.append(sentences[text])
            sentences[text].append((letter, item))
        else:
            units.append([(letter, item)])
    return units


def written(item: Item) -> str:
    """An item's source as written, IDs and spaces aside."""
    macro = item.macro
    return "".join(macro.source[macro.start:macro.end].split())


def matching_unit(
    units: list[list[tuple[Letter, Item]]], before: list[tuple[Letter, Item]]
) -> list[tuple[Letter, Item]] | None:
    """The one of units that is the thing before held the ID in the previous
    revision: the sentence of the same words; the one of the same kind
    written the same, as a copy edited is not; failing that, the headword or
    form of the same anchor, the variant of the same spelling, the sense, use
    or sub-use in the same place, under the same headword and form, the row of
    the same label. None if not one alone."""
    letter, item = before[0]
    if item.sentence:
        text = sentence_of(item.macro)
        found = [unit for unit in units if unit[0][1].sentence and sentence_of(unit[0][1].macro) == text]
        return found[0] if len(found) == 1 else None
    alone = [unit for unit in units if not unit[0][1].sentence]
    text = written(item)
    found = [unit for unit in alone if unit[0][1].macro.name == item.macro.name and written(unit[0][1]) == text]
    if len(found) != 1:
        key = item_key(item, letter.items)
        found = [unit for unit in alone if item_key(unit[0][1], unit[0][0].items) == key]
    return found[0] if len(found) == 1 else None


@dataclass
class Plan:
    changes: list[Change]
    retired: list[str]
    warnings: list[str]


def where(letter: Letter, item: Item) -> str:
    return f"{letter.name}:{item.macro.line}"


def plan(letters: list[Letter], retired_text: str | None, previous: list[Letter] | None) -> Plan:
    """What to change: IDs for the items without one, new IDs for copies,
    the IDs to retire."""
    warnings: list[str] = []
    changes: list[Change] = []
    retired_lines, _ = read_retired(retired_text)
    retired = {old for _, old, _ in retired_lines}
    taken = retired | {new for _, _, new in retired_lines if new}
    for letter in letters:
        taken.update(item.value for item in letter.items if item.value)
    previous_values: list[str] = []
    for letter in previous or []:
        previous_values.extend(item.value for item in letter.items if item.value)
    taken.update(previous_values)

    holders: defaultdict[str, list[tuple[Letter, Item]]] = defaultdict(list)
    for letter in letters:
        for item in letter.items:
            if item.value:
                holders[item.value].append((letter, item))

    # sentences, each with its copies
    sentences: defaultdict[str, list[tuple[Letter, Item]]] = defaultdict(list)
    for letter in letters:
        for item in letter.items:
            if item.sentence:
                sentences[sentence_of(item.macro)].append((letter, item))

    # copies: an ID on two things or more, one of them the one that had it in
    # the previous revision, the others given new IDs; the copies of a
    # sentence are one thing
    previous_holders: defaultdict[str, list[tuple[Letter, Item]]] = defaultdict(list)
    for letter in previous or []:
        for item in letter.items:
            if item.value:
                previous_holders[item.value].append((letter, item))
    for value, held in holders.items():
        units = holder_units(held)
        if len(units) < 2:
            continue
        listed = ", ".join(where(*holder) for holder in held)
        if previous is None:
            warnings.append(
                f"ID {value} stands on {len(held)} items ({listed}): run with --previous <rev> to give the copies new IDs"
            )
            continue
        before = holder_units(previous_holders.get(value, []))
        keeper = matching_unit(units, before[0]) if len(before) == 1 else None
        if keeper is None:
            warnings.append(
                f"ID {value} stands on {len(held)} items ({listed}), none of them alone the one that had it "
                "in the previous revision: left for a person to settle"
            )
            continue
        for unit in units:
            if unit is keeper:
                continue
            first = unit[0][1]
            replacement = None
            if first.sentence:
                others = {item.value for _, item in sentences[sentence_of(first.macro)] if item.value and item.value != value}
                replacement = others.pop() if len(others) == 1 else None
            replacement = replacement or new_id(taken)
            for letter, item in unit:
                changes.append(Change(letter, item, replacement, copy=True))
                item.value = replacement

    # sentences: the copies share one ID
    for sentence, copies in sentences.items():
        values = sorted({item.value for _, item in copies if item.value})
        missing = [(letter, item) for letter, item in copies if not item.value and item.malformed is None]
        if not missing:
            continue
        if len(values) > 1:
            warnings.append(
                f"the copies of the sentence {sentence!r} carry {len(values)} IDs ({', '.join(values)}): "
                "the copies without one are left for a person to settle"
            )
            continue
        value = values[0] if values else new_id(taken)
        changes.extend(Change(letter, item, value, copy=False) for letter, item in missing)

    # the rest, one new ID each
    for letter in letters:
        for item in letter.items:
            if item.malformed is not None:
                warnings.append(
                    f"{where(letter, item)}: \\{item.macro.name} has the ID {item.malformed!r}, not well formed: "
                    "left for a person to settle"
                )
            elif not item.value and not item.sentence:
                changes.append(Change(letter, item, new_id(taken), copy=False))

    # retired: an ID of the previous revision written nowhere now, but for
    # one whose item has an ID not well formed now, as mistyped
    now = {item.value for letter in letters for item in letter.items if item.value}
    mistyped = {item_key(item, letter.items) for letter in letters for item in letter.items if item.malformed is not None}
    to_retire = []
    for value in dict.fromkeys(previous_values):
        if value in now or value in retired:
            continue
        held = [item_key(item, letter.items) for letter, item in previous_holders.get(value, [])]
        if any(key in mistyped for key in held):
            warnings.append(f"ID {value} not retired: its item has an ID not well formed now")
            continue
        to_retire.append(value)
    return Plan(changes, to_retire, warnings)


def retired_with(retired_text: str | None, values: list[str]) -> str:
    """retired-ids.txt with values added at its end, one a line, its line
    ends kept."""
    text = retired_text or ""
    ending = "\r\n" if "\r\n" in text else "\n"
    if text and not text.endswith("\n"):
        text += ending
    return text + "".join(value + ending for value in values)


def main(arguments: list[str], repository: Path = REPOSITORY) -> int:
    parser = argparse.ArgumentParser(description="Give the letters' headwords, forms, variants, senses, uses, sub-uses and examples, and the Abbreviations chapter's rows, IDs.")
    parser.add_argument("--previous", metavar="REV", help="the revision before the push: copies and retired IDs")
    parser.add_argument("--check", action="store_true", help="print what would change, change nothing; exit 1 if anything would")
    options = parser.parse_args(arguments)
    letters = current_letters(repository)
    previous = None
    if options.previous is not None:
        try:
            previous = previous_letters(repository, options.previous)
        except subprocess.CalledProcessError as error:
            print(f"assign_ids.py: cannot read revision {options.previous!r}: {error.stderr.strip()}", file=sys.stderr)
            return 2
    retired_path = repository / RETIRED_IDS
    retired_text = None
    if retired_path.is_file():
        with open(retired_path, encoding="utf-8", newline="") as file:
            retired_text = file.read()
    result = plan(letters, retired_text, previous)
    for warning in result.warnings:
        print(f"warning: {warning}", file=sys.stderr)

    by_letter: defaultdict[str, list[Change]] = defaultdict(list)
    for change in result.changes:
        by_letter[change.letter.name].append(change)
    if options.check:
        for change in result.changes:
            what = "a new ID for a copy" if change.copy else "an ID"
            print(f"{where(change.letter, change.item)}: \\{change.item.macro.name} would get {what}")
        for value in result.retired:
            print(f"{RETIRED_IDS}: {value} would be retired")
    else:
        for letter in letters:
            if by_letter[letter.name]:
                with open(repository / letter.name, "w", encoding="utf-8", newline="") as file:
                    file.write(apply(letter, by_letter[letter.name]))
        if result.retired:
            with open(retired_path, "w", encoding="utf-8", newline="") as file:
                file.write(retired_with(retired_text, result.retired))
    counts: defaultdict[str, int] = defaultdict(int)
    for change in result.changes:
        counts["copies" if change.copy else KINDS[change.item.macro.name]] += 1
    told = ", ".join(f"{count} {kind}" for kind, count in counts.items()) or "none"
    verb = "would be given" if options.check else "given"
    print(f"IDs {verb}: {told}; {len(result.retired)} {'would be ' if options.check else ''}retired.")
    if options.check and (result.changes or result.retired):
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
