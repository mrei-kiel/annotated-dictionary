"""The IPA the entries write, spelled out as dictionary.sty prints it.

The entries write a short IPA and the build sets what follows from it by rule
(dictionary.sty, "IPA by rule"): this module does the same for the validator,
whose checks all read the spelled-out IPA.

expand     ts, tS, rr, ll, ä, a closed Forest u, a p t k closing its syllable,
           Reef's unstressed ä and its glottal stop between identical vowels;
reef_ipa   a word's Reef IPA, from its Forest IPA and its Reef spelling;
needless_marks   the commands an IPA writes that the rules set anyway.

A command written out always stays as it is, for the few words a rule does not
hold for: -t [t\\textcorner], rä'ä [R\\ae."Pä].
"""

from __future__ import annotations

import re
from collections.abc import Iterator

TOKEN_PATTERN = re.compile(
    r"\\(?:[A-Za-z]+|[^A-Za-z])\{[^{}]+\}|\\[A-Za-z]+(?:\{\}|\s+)?|\\.|\{\}|.", re.DOTALL
)
# What a rule sets, as the entries would write it by hand.
FOREST_U, REEF_AE, AE, REEF_STOP, UNRELEASED = r"\uU", r"\aeE", r"\ae", r"\optP", r"\textcorner"
PAIRS = {"ts": r"\t{ts}", "tS": r"\t{tS}", "rr": r"\s{r}", "ll": r"\s{l}"}
SHORT = {
    FOREST_U: "u", REEF_AE: "ä", AE: "ä", REEF_STOP: "P", UNRELEASED: "",
    **{long: short for short, long in PAIRS.items()},
}
SYLLABICS = (r"\s{r}", r"\s{l}")
VOWELS = ("a", "E", "I", "i", "o", "u", "U", "ä", AE, REEF_AE, FOREST_U)
CONSONANTS = tuple("ptk'PfshvzmnNlRwjbdgS") + (r"\t{ts}", r"\t{tS}")
STOPS = ("p", "t", "k")
VOICED = {"p": "b", "t": "d", "k": "g"}
BOUNDARIES = (".", '"', "-", " ")
INFIX_DOT = "*"


def symbol(token: str) -> str:
    """A token without the {} or spaces that end its command's name."""
    if token.isspace():
        return " "
    return re.sub(r"(?:\{\}|\s+)$", "", token) if token.startswith("\\") else token


def tokens_of(ipa: str) -> list[str]:
    """The tokens of an IPA, a pair (ts, rr) as one."""
    found: list[str] = []
    for token in TOKEN_PATTERN.findall(ipa):
        if found and found[-1] + token in PAIRS:
            found[-1] = PAIRS[found[-1] + token]
        else:
            found.append(token)
    return found


def joined(tokens: list[str]) -> str:
    """The tokens as one IPA, a command a rule has set closed before a letter
    or a space."""
    written = []
    for token, after in zip(tokens, [*tokens[1:], ""]):
        if token in (FOREST_U, REEF_AE, REEF_STOP) and after[:1].isalpha():
            token += " "
        elif token in (FOREST_U, REEF_AE, AE, REEF_STOP, UNRELEASED) and (after[:1].isalpha() or after[:1].isspace()):
            token += "{}"
        written.append(token)
    return "".join(written)


def at(symbols: list[str], index: int) -> str:
    """The symbol at index, a boundary beyond either end."""
    return symbols[index] if 0 <= index < len(symbols) else " "


def after_infix(symbols: list[str], index: int) -> int:
    """index, or the one after an infix's place standing there."""
    return index + 1 if at(symbols, index) == INFIX_DOT else index


def words(symbols: list[str]) -> Iterator[tuple[int, int]]:
    """The start and end of each word, split at its spaces."""
    start = 0
    for index in range(len(symbols) + 1):
        if index == len(symbols) or symbols[index] == " ":
            yield start, index
            start = index + 1


def stops_between_vowels(symbols: list[str]) -> Iterator[tuple[int, bool]]:
    """Each glottal stop between two vowels of a word, starting a syllable or
    closing one, and whether the vowels are the same."""
    def same(vowel: str) -> str:
        return "ä" if vowel in (AE, REEF_AE) else vowel

    for index, sound in enumerate(symbols):
        if sound != "P":
            continue
        before, after = index - 1, index + 1
        while at(symbols, before) in ('"', ".", INFIX_DOT):
            before -= 1
        while at(symbols, after) in ('"', ".", INFIX_DOT):
            after += 1
        if at(symbols, before) in VOWELS and at(symbols, after) in VOWELS:
            yield index, same(at(symbols, before)) == same(at(symbols, after))


def expand(ipa: str, reef: bool = False) -> str:
    """An IPA as written, with what the build sets by rule written out."""
    tokens = tokens_of(ipa)
    symbols = [symbol(token) for token in tokens]
    if reef:
        for index, identical in list(stops_between_vowels(symbols)):
            if identical:
                tokens[index] = REEF_STOP
        for start, end in words(symbols):
            unstressed = '"' in symbols[start:end] and "." in symbols[start:end]
            syllable = start
            for index in range(start, end):
                if symbols[index] == ".":
                    syllable = index + 1
                elif symbols[index] == "ä" and unstressed:
                    if at(symbols, syllable) != '"':
                        tokens[index] = REEF_AE
    result: list[str] = []
    for index, token in enumerate(tokens):
        sound = symbols[index]
        if token == "ä":
            token = AE
        elif token == "u" and not reef and at(symbols, after_infix(symbols, index + 1)) in CONSONANTS:
            token = FOREST_U
        result.append(token)
        if sound in STOPS and at(symbols, index + 1) in BOUNDARIES:
            # after its vowel, a long one or a diphthong's glide between them
            before = at(symbols, index - 2 if at(symbols, index - 1) in (":", "w", "j") else index - 1)
            if before in VOWELS or before in SYLLABICS:
                result.append(UNRELEASED)
    return joined(result)


def reef_u(word: str) -> list[str]:
    """Each u of a Reef spelling as its IPA: ù is U."""
    letters = re.sub(r"\\[A-Za-z]+", "", word).lower()
    return ["U" if letter == "ù" else "u" for letter in letters if letter in "uù"]


def reef_ipa(forest: str, word: str) -> str | None:
    """A word's Reef IPA as the entries would write it, from its Forest IPA as
    written and its Reef spelling; None where the two differ in their u's.
    sj and tsj are S and tS, an ejective starting a syllable is voiced and so
    is one right before it, and a glottal stop between different vowels goes."""
    vowels = iter(reef_u(word))
    tokens = tokens_of(forest)
    symbols = [symbol(token) for token in tokens]
    for index, sound in enumerate(symbols):
        if sound in ("u", FOREST_U):
            replaced = next(vowels, None)
            if replaced is None:
                return None
            symbols[index] = tokens[index] = replaced
    if next(vowels, None) is not None:
        return None
    dropped = {index for index, identical in stops_between_vowels(symbols) if not identical}
    for index, sound in enumerate(symbols):
        following = at(symbols, index + 1)
        if following == "j" and sound in ("s", r"\t{ts}"):
            tokens[index] = "S" if sound == "s" else r"\t{tS}"
            dropped.add(index + 1)
        elif sound in STOPS and following == "'" and at(symbols, index - 1) in ('"', ".", " "):
            tokens[index] = VOICED[sound]
            dropped.add(index + 1)
    for index, sound in enumerate(symbols):
        if sound in STOPS and at(symbols, index + 1) == "'" and at(symbols, index + 2) == ".":
            after = index + 3
            while at(symbols, after) == '"':
                after += 1
            if after < len(tokens) and tokens[after] in VOICED.values():
                tokens[index] = VOICED[sound]
                dropped.add(index + 1)
    text = joined([token for index, token in enumerate(tokens) if index not in dropped])
    for long, short in SHORT.items():
        if long.endswith("}"):
            text = text.replace(long, short)
    return text


def same_ipa(first: str, second: str) -> bool:
    """Whether two IPAs print alike: their symbols, the {} between them aside."""
    def symbols(ipa: str) -> list[str]:
        return [symbol(token) for token in tokens_of(ipa.strip()) if token != "{}"]

    return symbols(first) == symbols(second)


def shortened(ipa: str, reef: bool = False) -> str:
    """An IPA without the commands the rules set anyway."""
    position = 0
    while position < len(ipa):
        match = TOKEN_PATTERN.match(ipa, position)
        assert match is not None
        short = SHORT.get(symbol(match[0]))
        if short is not None:
            # the spaces after a command are its own, a {} guards one
            shorter = ipa[:position] + short + ipa[match.end() :]
            if same_ipa(expand(shorter, reef), expand(ipa, reef)):
                ipa = shorter
                position += len(short)
                continue
        position = match.end()
    return ipa


def needless_marks(ipa: str, reef: bool = False) -> list[str]:
    """The commands an IPA writes that the rules set anyway."""
    kept = [symbol(token) for token in TOKEN_PATTERN.findall(shortened(ipa, reef))]
    needless = []
    for token in TOKEN_PATTERN.findall(ipa):
        if (mark := symbol(token)) in SHORT:
            if mark in kept:
                kept.remove(mark)
            elif mark not in needless:
                needless.append(mark)
    return needless
