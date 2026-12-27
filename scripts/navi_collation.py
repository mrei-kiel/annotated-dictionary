"""Na'vi grapheme collation, shared by the dictionary checks.

The four vowel sequences aw, ay, ew and ey are single graphemes only when
they form a diphthong. The main IPA spelling of a headword tells a diphthong
(``aw``) from a syllable boundary (``a.w``).
"""

from __future__ import annotations

import re

from navi_ipa import expand


# The order of the chapter files. Diphthongs are separate graphemes;
# ejectives, ng and ts must likewise not be sorted letter by letter.
GRAPHEME_ORDER = (
    "'", "a", "aw", "ay", "ä", "e", "ew", "ey", "f", "h", "i", "ì",
    "k", "kx", "l", "ll", "m", "n", "ng", "o", "p", "px", "r", "rr", "s",
    "t", "tx", "ts", "u", "v", "w", "y", "z",
)
GRAPHEME_RANK = {grapheme: rank for rank, grapheme in enumerate(GRAPHEME_ORDER)}
MULTIGRAPHS = ("kx", "px", "tx", "ts", "ng", "ll", "rr")
DIPHTHONGS = ("aw", "ay", "ew", "ey")

CollationKey = tuple[tuple[int, int | str], ...]

# The IPA macro, \I or \I* (dictionary.sty), up to its braced argument: the
# one pattern every check that reads free-text IPA builds on.
IPA_MACRO = r"\\I(?![A-Za-z])\*?"


def braced_argument(source: str, position: int) -> tuple[str, int] | None:
    while position < len(source) and source[position].isspace():
        position += 1
    if position >= len(source) or source[position] != "{":
        return None

    start = position + 1
    depth = 1
    position += 1
    while position < len(source):
        character = source[position]
        preceding_backslashes = 0
        cursor = position - 1
        while cursor >= 0 and source[cursor] == "\\":
            preceding_backslashes += 1
            cursor -= 1
        if preceding_backslashes % 2 == 0:
            if character == "{":
                depth += 1
            elif character == "}":
                depth -= 1
                if depth == 0:
                    return source[start:position], position + 1
        position += 1
    return None


def latex_text(source: str) -> str:
    """Extract the plain text of a small display argument."""
    source = re.sub(r"\\I\s*\{.*", "", source, count=1, flags=re.DOTALL)
    source = re.sub(r"\\textsuperscript\s*\{.*", "", source, count=1, flags=re.DOTALL)
    # a reference shows its text, not its target
    source = re.sub(r"\\(?:HL\s*\{[^{}]*\}|N!(?:\[[^][{}]*\])?)", "", source)
    previous = None
    while source != previous:
        previous = source
        source = re.sub(r"\\(?:B|cp|mbox)\s*\{([^{}]*)\}", r"\1", source)
    source = source.replace(r"\-", "").replace(r"\hyp{}", "-")
    source = re.sub(r"\\[A-Za-z]+\*?(?:\[[^]]*\])?", "", source)
    return re.sub(r"[{}]", "", source).strip()


def headword_word(display: str) -> str:
    """The word a headword, form or redirect stands for: the spelling of its
    display, a reference in it read as its text, an infix's ‹› as <> (the
    marks as the anchor spells them: <eyk>)."""
    return latex_text(display).replace("‹", "<").replace("›", ">")


def main_ipa(body: str) -> str | None:
    """The first pronunciation of a headword body, or its first \\I, spelled
    out as the build sets it (navi_ipa.expand)."""
    match = re.search(
        r"(?:\\Pronunciation(?![A-Za-z])\s*(?:\[[^\]{}]*\])?|" + IPA_MACRO + r")\s*", body
    )
    if match is None:
        return None
    argument = braced_argument(body, match.end())
    return expand(argument[0]) if argument is not None else None


def normalized_ipa(source: str) -> str:
    source = re.sub(r"\\ae(?:\{\})?", "a", source.lower())
    source = source.replace(r"\textcorner", "")
    source = source.replace(r"\cdot", "")
    previous = None
    while source != previous:
        previous = source
        source = re.sub(r"\\[a-z]+\*?\s*\{([^{}]*)\}", r"\1", source)
    source = re.sub(r"\\[a-z]+", "", source)
    return re.sub(r"[^a-z.]", "", source)


def diphthong_flags(word: str, ipa: str | None) -> list[bool]:
    spellings = [match.group(0) for match in re.finditer("|".join(DIPHTHONGS), word)]
    if not spellings or ipa is None:
        return [True] * len(spellings)

    ipa_sequences = [
        (match.group(1) + {"w": "w", "j": "y"}[match.group(3)], not match.group(2))
        for match in re.finditer(r"([ae])(\.?)([wj])", normalized_ipa(ipa))
    ]
    if [sequence for sequence, _ in ipa_sequences] != spellings:
        # Missing or unusually typeset IPA must not make the order unstable:
        # treat the spelling as diphthongs.
        return [True] * len(spellings)
    return [is_diphthong for _, is_diphthong in ipa_sequences]


def graphemes(word: str, ipa: str | None = None) -> tuple[str, ...]:
    # Affix marks (-x, x-, x+, an infix's <x>), productive-form and homograph
    # marks are not part of the order.
    word = word.casefold()
    word = re.sub(r"[-+.<>\d]", "", word)
    flags = iter(diphthong_flags(word, ipa))
    result: list[str] = []
    index = 0
    while index < len(word):
        character = word[index]
        if character.isspace():
            result.append(" ")
            index += 1
            continue

        pair = word[index:index + 2]
        if pair in DIPHTHONGS and next(flags):
            result.append(pair)
            index += 2
            continue
        multigraph = next(
            (candidate for candidate in MULTIGRAPHS if word.startswith(candidate, index)),
            None,
        )
        if multigraph is not None:
            result.append(multigraph)
            index += len(multigraph)
            continue
        result.append(character)
        index += 1
    return tuple(result)


def collation_key(word: str, ipa: str | None = None) -> CollationKey:
    key: list[tuple[int, int | str]] = []
    for grapheme in graphemes(word, ipa):
        if grapheme == " ":
            key.append((0, 0))
        elif grapheme in GRAPHEME_RANK:
            key.append((1, GRAPHEME_RANK[grapheme]))
        else:
            # Uncommon punctuation stays deterministic and after the letters.
            key.append((2, grapheme))
    return tuple(key)
