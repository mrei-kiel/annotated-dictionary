"""Does a Na'vi sentence show a dictionary word in some inflected form?

A lenient matcher, built to under-report: number and demonstrative prefixes,
lenition, infixes before any vowel or pseudo-vowel, case endings and enclitic
adpositions are all allowed freely, and an adposition is shown by any word
that ends in it; a word inside a compound (olo' in lì'fyaolo'mì) or with an
affix outside these lists is missed. validate_dictionary.py uses it for the
check on examples that hold no word of their entry.
"""

from __future__ import annotations

import functools
import re
import unicodedata

VOWELS = "aäeiìou"  # ù is read as u (normal)
PREFIXES = [
    "ay", "me", "pxe", "fì", "tsa", "fra", "fne", "pe", "pay", "fay", "tsay", "fray",
    "munsna", "a", "nì", "ke", "le", "sna", "tsuk", "ketsuk", "fìme", "tsame", "fìpxe", "tsapxe",
    "sa", "say",  # tsa- lenited after an adposition: mì sasna'o
]
INFIXES = [
    "äpeyk", "äp", "eyk", "us", "awn", "am", "ìm", "ìy", "ay", "er", "ol", "arm", "alm",
    "ìrm", "ìlm", "ìry", "ìly", "ary", "aly", "asy", "ìsy", "iv", "imv", "ìyev", "iyev",
    "ilv", "irv", "eiy", "ei", "äng", "eng", "uy", "ats",
]
ADPOSITIONS = [
    "mì", "ne", "hu", "ta", "ftu", "fa", "ro", "to", "teri", "vay", "wä", "ìlä", "kip", "ka",
    "pxel", "na", "fpi", "kam", "kay", "krrka", "kxamlä", "lok", "luke", "maw", "mìkam",
    "mungwrr", "nemfa", "pximaw", "pxisre", "raw", "rofa", "sìn", "sko", "sre", "talun",
    "takip", "tafkip", "uo", "io", "äo", "eo", "few", "ftumfa", "lisre", "nuä", "pxaw", "yoa",
    "fkip", "ftuopa", "ken", "sru",
]
SUFFIXES = [
    "l", "ìl", "t", "it", "ti", "r", "ur", "ru", "ä", "yä", "eyä", "ri", "ìri", "y",
    *ADPOSITIONS, "sì", "pe", "tsyìp", "fkeyk", "yu", "o", "a", "ya",
    "tswo", "e", "lo", "ve", "vi",
]
# The infixes that hold two: t‹arm›ok shows ‹am› and ‹er›.
FUSED_INFIXES = {
    "am": ("arm", "alm"), "ìm": ("ìrm", "ìlm"), "ay": ("ary", "aly", "asy"), "ìy": ("ìry", "ìly", "ìsy"),
    "er": ("arm", "ìrm", "ary", "ìry", "irv"), "ol": ("alm", "ìlm", "aly", "ìly", "ilv"),
    "iv": ("imv", "ilv", "irv", "ìyev", "iyev"),
}
_QUOTES = re.compile(r"``|''(?!')")
LENITION = [("kx", "k"), ("px", "p"), ("tx", "t"), ("ts", "s"), ("k", "h"), ("p", "f"), ("t", "s"), ("'", "")]
APOSTROPHES = "’‘`´"


def _alternatives(items: list[str]) -> str:
    return "(?:" + "|".join(sorted(map(re.escape, set(items)), key=len, reverse=True)) + ")"


_PREFIX = _alternatives(PREFIXES) + "*"
_INFIX = _alternatives(INFIXES) + "*"
_SUFFIX = _alternatives(SUFFIXES) + "*"


def unquoted(text: str) -> str:
    """The text without its quotation marks, `` and ''; a glottal stop before a closing mark stays."""
    return _QUOTES.sub(" ", text)


def normal(text: str) -> str:
    """Plain text (markup already dropped) lowercased, apostrophes plain, ù as u."""
    for mark in APOSTROPHES:
        text = text.replace(mark, "'")
    return unicodedata.normalize("NFC", text).lower().replace("ù", "u")


def tokens(text: str) -> set[str]:
    """The words of a plain Na'vi text; a bracketed part inside a word gives both readings."""
    text = normal(unquoted(text)).replace("‹", "").replace("›", "")
    versions = (re.sub(r"[()\[\]]", "", text), re.sub(r"\([^()]*\)", "", text), re.sub(r"[()\[\]]", " ", text))
    out: set[str] = set()
    for version in versions:
        for token in re.sub(r"[^a-zäìéèíáóú'\- ]+", " ", version).split():
            token = token.strip("-")
            if token:
                out.add(token)
                if "-" in token:
                    out.update(part for part in token.split("-") if part)
                    out.add(token.replace("-", ""))
    return out


def _lenitions(stem: str) -> list[str]:
    for plain, lenited in LENITION:
        if stem.startswith(plain):
            return [stem, lenited + stem[len(plain):]]
    return [stem]


def _infixed(stem: str) -> str:
    out = []
    i = 0
    while i < len(stem):
        if stem[i : i + 2] in ("ll", "rr"):  # p<ol>lltxe > poltxe: the pseudo-vowel may drop
            out.append(_INFIX + "(?:" + stem[i : i + 2] + ")?")
            i += 2
            continue
        out.append((_INFIX if stem[i] in VOWELS else "") + re.escape(stem[i]))
        i += 1
    return "".join(out)


@functools.lru_cache(maxsize=None)
def _word_pattern(stem: str) -> re.Pattern[str]:
    bodies = []
    for form in _lenitions(stem):
        bodies.append(_PREFIX + _infixed(form))
        bodies.append(_PREFIX + "tì(?=.*us)" + _infixed(form))  # the gerund: tìkusar
        if len(form) > 1 and form[0] in VOWELS:  # me + eltu > meltu
            enders = [p for p in PREFIXES if p.endswith(form[0])]
            if enders:
                bodies.append(_PREFIX + _alternatives(enders) + _infixed(form[1:]))
    patterns = ["(?:" + "|".join(bodies) + ")" + _SUFFIX]
    short = stem[:-1]
    shorts = "(?:" + "|".join(_PREFIX + _infixed(s) for s in _lenitions(short)) + ")" if short else ""
    if stem[-1:] in "ao" and short:  # po > peyä
        patterns.append(shorts + "ey(?:ä)?" + _SUFFIX)
    if stem.endswith("ia"):  # soaia > soaiä
        patterns.append(shorts + "ä" + _SUFFIX)
    if stem.endswith("e") and len(stem) > 3:  # tsenge > tseng
        patterns.append(shorts + _SUFFIX)
    return re.compile("^(?:" + "|".join(patterns) + ")$")


def _shows_affix(words: set[str], spelling: str) -> bool:
    parts = re.findall(r"[‹<]([^›>]*)[›>]|([a-zäì']+)[-+]|-([a-zäì']+)", spelling)
    for infix, prefix, suffix in parts:
        if infix:
            inside = r"(?<=.)" + _alternatives([infix, *FUSED_INFIXES.get(infix, ())]) + r"(?=.)"
            if not any(re.search(inside, w) for w in words):
                return False
        if prefix and not any(re.match(_PREFIX + re.escape(prefix), w) and len(w) > len(prefix) for w in words):
            return False
        if suffix and not any(re.search(re.escape(suffix) + _SUFFIX + "$", w) and len(w) > len(suffix) for w in words):
            return False
    return True


def _ends_in_adposition(word: str, part: str) -> bool:
    """An adposition at the end of the word it leans on: ayutraläo shows äo."""
    return part in ADPOSITIONS and word.endswith(part) and len(word) > len(part) + 1


def shows(words: set[str], spelling: str) -> bool:
    """Do the tokens show the plain spelling (a word, a phrase, an affix)?"""
    spelling = re.sub(r"\d+$", "", normal(spelling))
    if spelling.startswith(("‹", "<", "-")) or spelling.endswith(("-", "+")) or "‹" in spelling or "<" in spelling:
        return _shows_affix(words, spelling)
    parts = [
        part.strip(".,;")
        for part in re.sub(r"\([^()]*\)", " ", spelling).replace("-", " ").replace("/", " ").split()
        if re.search(r"[a-zäì]", part)
    ]
    return all(any(_word_pattern(part).match(w) or _ends_in_adposition(w, part) for w in words) for part in parts)
