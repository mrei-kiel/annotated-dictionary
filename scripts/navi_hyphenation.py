"""Na'vi hyphenation as the build sets it (dictionary.sty, \\__dictionary_navi:n).

A word breaks only where a syllable starts. Nuclei are the vowels
a ä e i ì o u ù é, the diphthongs aw ay ew ey (not before a vowel, ll or
rr), and ll or rr after a consonant or at the start; kx px tx ts ng, and
Reef's sh and ch, are one consonant. Between two nuclei the break goes before the longest onset Na'vi
allows, a syllable taking its onset before the one before takes a coda: one
consonant, or f, s or ts before k kx l m n ng p px t tx r w y. Two vowels
meeting break between them. A break leaves at least 2 letters on each side
of it, within the word or the piece between hyphens. There are no
exceptions.
"""

from __future__ import annotations

VOWELS = frozenset("aäeiìouùé")
DIPHTHONGS = ("aw", "ay", "ew", "ey")
PSEUDO_VOWELS = ("ll", "rr")
DIGRAPHS = ("kx", "px", "tx", "ts", "ng", "sh", "ch")  # sh, ch: Reef spellings
ONSET_FIRST = ("f", "s", "ts")
ONSET_SECOND = ("k", "kx", "l", "m", "n", "ng", "p", "px", "t", "tx", "r", "w", "y")
SHORTEST_SIDE = 2  # letters before and after a break, at least


def parts(word: str) -> list[tuple[str, int, str]]:
    """The word as nuclei (V) and consonants (C): kind, position, letters."""
    result: list[tuple[str, int, str]] = []
    index = 0
    after_vowel = False
    while index < len(word):
        pair = word[index:index + 2]
        if not after_vowel and pair in PSEUDO_VOWELS:
            kind, length = "V", 2
        elif word[index] in VOWELS:
            # a diphthong's w or y goes to a following nucleus as its onset
            following = word[index + 2:index + 4]
            split = following[:1] in VOWELS or following in PSEUDO_VOWELS
            kind = "V"
            length = 2 if pair in DIPHTHONGS and not split else 1
        else:
            kind, length = "C", 2 if pair in DIGRAPHS else 1
        result.append((kind, index, word[index:index + length]))
        after_vowel = kind == "V"
        index += length
    return result


def syllable_starts(word: str) -> tuple[int, ...]:
    """Where each syllable after the first starts in one word (no hyphens),
    by the rule, before the shortest side is applied."""
    word = word.lower()
    breaks: list[int] = []
    cluster: list[tuple[int, str]] = []
    seen_nucleus = False
    for kind, position, letters in parts(word):
        if kind == "C":
            cluster.append((position, letters))
            continue
        if seen_nucleus:
            if not cluster:
                breaks.append(position)
            elif len(cluster) == 1:
                breaks.append(cluster[0][0])
            elif cluster[-2][1] in ONSET_FIRST and cluster[-1][1] in ONSET_SECOND:
                breaks.append(cluster[-2][0])
            else:
                breaks.append(cluster[-1][0])
        seen_nucleus = True
        cluster = []
    return tuple(breaks)


def syllables(word: str) -> list[str]:
    """The syllables of one word (no hyphens), lower case: syllables("ula")
    -> ["u", "la"], though no break is set there."""
    word = word.lower()
    starts = syllable_starts(word)
    return [word[a:b] for a, b in zip((0, *starts), (*starts, len(word)))]


def rule_breaks(word: str) -> tuple[int, ...]:
    """Break positions in one word (no hyphens): the syllable starts that
    leave at least SHORTEST_SIDE letters on each side."""
    word = word.lower()
    return tuple(b for b in syllable_starts(word) if SHORTEST_SIDE <= b <= len(word) - SHORTEST_SIDE)


def hyphenate(word: str) -> str:
    """The word with a - at each break the build sets, pieces between
    hyphens hyphenated apart: hyphenate("txana") -> "txa-na"."""
    pieces = []
    for piece in word.split("-"):
        breaks = rule_breaks(piece)
        pieces.append("-".join(piece[a:b] for a, b in zip((0, *breaks), (*breaks, len(piece)))))
    return "-".join(pieces)
