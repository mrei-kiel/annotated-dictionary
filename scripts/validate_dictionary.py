#!/usr/bin/env python3
"""Validate the structure and internal links of the LaTeX dictionary sources."""

from __future__ import annotations

import itertools
import os
import re
import string
import sys
from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Iterator
from dataclasses import dataclass
from datetime import date, timedelta
from difflib import SequenceMatcher
from functools import cache
from itertools import chain
from pathlib import Path
from urllib.parse import urlsplit

from navi_collation import (
    IPA_MACRO,
    CollationKey,
    braced_argument,
    collation_key,
    headword_word,
    main_ipa,
)
from navi_hyphenation import hyphenate, syllables
from navi_ipa import SHORT, expand, needless_marks, reef_ipa, same_ipa
from navi_forms import LENITION, shows as navi_shows, tokens as navi_tokens, unquoted

ANCHOR = "anchor"  # defines a hyperlink target
TARGET = "target"  # links to a hyperlink target
TEXT = "text"  # typeset text, walked for nested macros
CODE = "code"  # a site or origin code
SOURCE = "source"  # defines a source key
KEY = "key"  # cites a source key
REASONS = "reasons"  # why an entry's source was chosen, a comma list (SOURCE_REASONS)
URL = "url"
DATE = "date"  # a source's date (date_interval)
# A comma list of anchors, each item an anchor or a \N! with a display:
# \Etymology{tìng, \N![tsenge]{tseng}}. walk gives each bare anchor a
# \N! of its own, so the checks read every item as a \N!.
ANCHORS = "anchors"

# Every macro the validator reads, with the role of each braced argument.
SIGNATURES = {
    "DefineSite": (CODE, TEXT, TEXT),
    "DefineOrigin": (CODE, TEXT, TEXT),
    "DefineSource": (SOURCE, CODE, URL, DATE),
    "Example": (TEXT, TEXT, KEY),
    "Example*": (TEXT, TEXT),
    # \Sources{\SourceFor{key}{reasons} ..}: a headword's or a form's sources,
    # last in its body, not printed; \Sources[scope]{..} after it, those of
    # one part of that body (SPELLED_SCOPES, DESCRIBED_SCOPES)
    "Sources": (TEXT,),
    "SourceFor": (KEY, REASONS),
    # \SourceUnknown[piece]{parts}, last in a \Sources: printed parts no page
    # gives (UNKNOWN_PARTS)
    "SourceUnknown": (REASONS,),
    "Literally": (TEXT,),
    "LINK": (URL, TEXT),
    "href": (URL, TEXT),
    "HL": (TARGET, TEXT),
    # the front matter's sections, and a link to one by its heading
    "FrontSection": (TEXT,),
    "SectionRef": (TEXT,),
    "N!": (TARGET, TEXT),
    "Headword": (ANCHOR, TEXT, TEXT),
    # \Variant[labels]{display}{body}: its redirect, see generated_redirects
    "Variant": (TEXT, TEXT),
    "Variant*": (TEXT, TEXT),
    # \Redirects[labels]{display} in a head: one more redirect to the entry
    "Redirects": (TEXT,),
    "Form": (ANCHOR, TEXT, ANCHORS, TEXT),
    "Derivatives": (TEXT,),
    # \Derivative[form]{anchor}[display]{gloss}: the display in brackets,
    # read as the second argument, empty where none is written
    "Derivative": (TARGET, TEXT, TEXT),
    "Etymology": (ANCHORS,),
    "Synonym": (ANCHORS,),
    "SeeAlso": (ANCHORS,),
    "Opposite": (ANCHORS,),
    "Pronunciation": (TEXT,),
    "Reef": (TEXT, TEXT),
    "Grammar": (TEXT,),
    "Category": (TEXT,),
    "InfixPositions": (TEXT,),
    "textsc": (TEXT,),
    "Sense": (TEXT,),
    "Use": (TEXT,),
    "SubUse": (TEXT,),
    # marks a macro sets, one shape each
    "InfixSlot": (TEXT,),
    "Control": (TEXT,),
    "Note": (TEXT,),
    "Scientific": (TEXT,),
    "Ordinal": (TEXT,),
    "Fraction": (TEXT, TEXT),
    "Numeral": (TEXT,),
    "Spoken": (TEXT, TEXT),
    "Spoken*": (TEXT, TEXT),
    "Phrase": (TEXT, TEXT),
    "Placeholder": (TEXT,),
}
# Macros whose last argument, a display, may be left out: \N!{anchor} prints
# its target's display, \N![anchor]{display} the display.
OPTIONAL_DISPLAY = ("N!",)
# The heads, whose display the macro sets in bold with its affix marks, and
# the macros whose display argument (by index) is set the same way.
DISPLAYS = {
    "Headword": 1, "Form": 1, "Variant": 0, "Variant*": 0, "Redirects": 0, "Reef": 0,
    "N!": 1, "Derivative": 1,
}
# Affix marks are typed as the anchor spells them (ay+, <eyk>, fì-); the
# build sets the typewriter + and the ‹›.
HAND_MARK_PATTERN = re.compile(r"\\texttt\s*\{\s*[+-]\s*\}|[‹›]")
# Heads whose anchor is derived from their display, the spelling (see
# derived_anchor), and written in brackets only where another head has taken
# it: \Headword[kelutral2]{kelutral}{..}. Either way it stands as the
# head's first argument.
DERIVED_ANCHOR = ("Headword", "Form")

# The relation lists, in the fixed order they share a bracket in. Each owner,
# a headword or one of its parts, has one bracket; \Etymology and \Synonym
# stand in it once, a repeated \SeeAlso or \Opposite adds a ;-group.
LISTS = ("Etymology", "Synonym", "SeeAlso", "Opposite")
SINGLE_LISTS = ("Etymology", "Synonym")
# Pairs of lists no target may share within one entry: a word is a synonym or
# an opposite, not both, and stands under See also only when no stronger list
# names it. A derived word may still be a synonym or an opposite.
KEPT_APART = (
    ("Synonym", "Opposite"),
    ("Etymology", "SeeAlso"),
    ("Derivatives", "SeeAlso"),
    ("Synonym", "SeeAlso"),
    ("Opposite", "SeeAlso"),
)
# Lists whose targets list the entry back, or an error is reported.
MIRRORED_LISTS = ("Synonym", "Opposite")
# Word types of an affix, which lists no Derivatives for words naming it.
AFFIX_TYPES = ("pref.", "suf.", "inf.", "circumfix")
# Headwords built into words like an affix, which list no Derivatives either:
# the auxiliary verb si of every n. si verb.
AFFIX_LIKE_ENTRIES = ("si",)
# Headwords built of one word and affixes that build forms elsewhere, which the
# owner has ruled headwords: their meaning not predictable, or the affix
# unproductive on that kind of word.
FORM_STAYS = frozenset({
    # -tsyìp words of unpredictable meaning
    "'oratsyìp", "sa'nutsyìp", "hawtsyìp", "hufwetsyìp", "ingyentsyìp", "mawuptsyìp",
    "nantangtsyìp", "palulukantsyìp", "parultsyìp", "puktsyìp", "pìwopxtsyìp", "ramtsyìp",
    "skxirtsyìp", "snatanhìtsyìp", "srungtsyìp", "säfleltsyìp", "säwäsultsyìp",
    "trrpxìvitsyìp", "tskxaytsyìp", "tsongtsyìp", "txeptsyìp", "tìsyortsyìp", "utraltsyìp",
    "vultsyìp", "yawntutsyìp",
    # agent nouns and a pronoun ruled to stay
    "mìnyu", "zeykoyu", "mohe",
    # fì- on a word other than a n.
    "fìtxan",
    # ke- on a word other than an adj.
    "ke'aw",
    # a participle with a meaning of its own, "a frozen form" (Frommer)
    "fpusìl",
})
# Each list's symbol, as its row in the Abbreviations chapter starts.
LIST_SYMBOLS = {
    "Etymology": "<",
    "Synonym": "=",
    "SeeAlso": r"\ding{43}",
    "Opposite": r"\ding{214}",
}

# Why a source stands in a \Sources block, one or more of these to a key, a
# comma list, never a colon and a part after one: a form's reasons stand in a
# block of the form's, a part's in a scoped block. Each names a part of the
# word the line's page gives: plain, the line adds to that part (the first
# plain line its first statement); X changed, it replaces or corrects an
# earlier statement of it; X confirmed, a text of Frommer's confirms part X,
# which until then rested only on pages not his own (the Guide, a game, the
# film, a members' page, a compound read as dividing) or on his own proposal
# now made official: it needs an earlier line of the block giving X, or an
# unchecked one, as X changed does; the plain confirmed, which said not
# which part, is gone. register: the label coll., formal, slang, derog.
# and the like; usage, how the word is used; explained, beyond its gloss.
# A line's reasons stand in this order: the plain parts, the changed ones,
# the confirmed ones (each in the table's order),
# copy (the page quotes or copies the wording of a lost page cited on an
# earlier line of the block, the evidence for what that line gives; never
# first, and alone it gives no part); unchecked (audio or video for the owner
# to check) stands alone. word type as X (WORD_TYPE_AS) is a plain word type
# whose page calls the word X, the entry printing another word type: X the
# page's own label (adv., pro., conv., imp., expression), on no list.
SOURCE_PARTS = (
    "spelling", "explained", "etymology", "meaning", "word type", "pronunciation",
    "stress", "colloquial pronunciation", "Reef", "variant", "form", "usage", "register",
)
CHANGED = " changed"
CONFIRMED = " confirmed"
# The reason that said Frommer confirmed the word, not which part of it.
PLAIN_CONFIRMED = CONFIRMED.strip()
COPY = "copy"
UNCHECKED = "unchecked"
SOURCE_REASONS = (
    SOURCE_PARTS
    + tuple(part + CHANGED for part in SOURCE_PARTS if part != "explained")
    + tuple(part + CONFIRMED for part in SOURCE_PARTS)
    + (COPY, UNCHECKED)
)
WORD_TYPE = "word type"
WORD_TYPE_AS = f"{WORD_TYPE} as"
# What \SourceUnknown may name: a part, or a label (coll.) no page gives.
UNKNOWN_PARTS = SOURCE_PARTS + ("label",)
# The parts plain on one line of a block at most: a later page giving them
# again repeats them or changes them.
PLAIN_ONCE = ("spelling", "stress", "pronunciation")

# The parts of an entry, and those taking a [label] of free text, which may
# hold braces and is walked like a text argument.
PARTS = ("Sense", "Use", "SubUse")
LABELLED = ("Use", "SubUse")
# Where each part may stand: directly in an entry's body or in another part.
# Every headword and form with a gloss, examples or uses has at least one
# \Sense; its uses stand in it.
PART_PARENTS = {
    "Sense": ("Headword", "Form"),
    "Use": ("Sense",),
    "SubUse": ("Use",),
}
# The cases in case order, each with its variant label (the subjective has
# none). Uses that set out a word's case forms are labelled with the case's
# name; a label written instead of one, in any capitalisation, is corrected.
CASES = (
    ("subjective", None),
    ("agentive", "agent."),
    ("genitive", "gen."),
    ("dative", "dat."),
    ("patientive", "pat."),
    ("topical", "top."),
)
CASE_LABELS = tuple(case for case, _ in CASES)
CASE_VARIANT_LABELS = tuple(label for _, label in CASES if label is not None)
CASE_LABEL_CORRECTIONS = {"topic": "topical"}
# A word formed predictably from the headword with productive affixes, of
# predictable meaning: \Form[anchor]{display}{affix references}{body}, in the
# entry's body after its uses and before its lists. Its body is a small head:
# a \Pronunciation and a \Grammar of its own.
FORM_MACRO = "Form"
# Macros that belong to the headword and never to one of its parts.
WHOLE_WORD = ("Derivatives", "Etymology")
# Macros of an entry's head, before its first \Sense: pronunciations, variants,
# Reef forms, declared redirects and labels.
HEAD_MACROS = (
    "Pronunciation", "Variant", "Variant*", "Reef", "Redirects",
    "Grammar", "Category", "InfixPositions", "InfixSlot",
)
# What follows an entry's senses: its forms, lists and derivatives.
ENTRY_TAIL = (FORM_MACRO,) + LISTS + ("Derivatives",)

FORM = "form"
COLLOQUIAL = "coll."
# A word of one piece, which the syllable notice reads.
ONE_PIECE_PATTERN = re.compile(r"[A-Za-zäìÄÌé']+")
# A pronunciation whose stress no source gives.
STRESS_UNKNOWN = "stress unknown"
# A word said in Reef, in free text: \Spoken[Reef]{..}{..}.
REEF_SPOKEN = "Reef"
# The macros whose last argument is IPA, read as written; a \Reef's follows by rule.
FREE_IPA_ARGUMENTS = ("Pronunciation", "Spoken", "Spoken*")
# Macros taking a [bracketed] option before their braced arguments, and the
# options each accepts.
OPTIONS = {
    "Derivatives": None,  # none: read so check_derivatives_order reports it
    "Derivative": FORM,
    "Pronunciation": (COLLOQUIAL, STRESS_UNKNOWN),
    "DefineSource": None,  # the origin code, checked by check_sources
    "Headword": None,  # a written anchor, checked by check_anchors
    "Form": None,  # a written anchor, checked by check_anchors
    "Reef": None,  # its IPA, where the rules do not give it, checked by check_reef_notation
    "Redirects": None,  # variant labels, checked by check_declared_redirects
    "Variant": None,
    "Variant*": None,
    "Spoken": (REEF_SPOKEN,),
    "Spoken*": (REEF_SPOKEN,),
    "Sources": None,  # its scope, checked by check_entry_sources
    "SourceUnknown": None,  # the piece of the part meant, free text
}
# Macros with a starred form of their own signature.
STARRED = ("Example", "Variant", "Spoken")
# A starred variant is a regular form: printed, without a redirect.
VARIANTS = ("Variant", "Variant*")

# Examples: renderings of the Na'vi are separated by |, not joined by hand.
HAND_JOINED_PATTERN = re.compile(r"\\emph\s*\{\s*or\s*\}|\\B(?![A-Za-z])")
SLASH_PATTERN = re.compile(r"\\slash(?![A-Za-z])")
# A literal translation written by hand: lit. or lit: not ending a Na'vi word,
# except "lit. and fig.".
HAND_LITERAL_PATTERN = re.compile(r"(?<![\w'\\-])lit[.:](?!\s*and fig\.)", re.IGNORECASE)
# Verse lines: {|} in an example's Na'vi, | in its translation, never /{}. A
# translation broken into lines needs a broken Na'vi; a verse saying rendered
# by its meaning (a proverb's) may run on, so the other way is not checked.
VERSE_BREAK = "{|}"
# No tie in an entry: between sentences, after an abbreviation or at a change
# of speaker a space, or the speaker's dash. \~ is the IPA's nasal mark.
TIE_PATTERN = re.compile(r"(?<!\\)~")
# A change of speaker in an example: after the end mark (and closing quotes)
# a spaced dash, -- ; a dash inside a sentence unspaced, --; never ---, and
# no speaker letters (A: .. -- B: ..).
SPEAKER_DASH_PATTERN = re.compile(r"(?<=[.?!…])(['’]*)([ \t]*)(-{2,3})([ \t]*)")
INNER_DASH_PATTERN = re.compile(
    r"(?<![.?!…\s-])(?<![.?!…]')(?<![.?!…]'')(?<![.?!…]’)(\s*)(-{2,3})(\s*)(?!-)"
)
SPEAKER_LETTER_PATTERN = re.compile(r"(?:^|-- )[A-Z]: ")
# An italic phrase ending in its sentence's period, \emph{...}: the period goes
# after the brace; an abbreviation's stays (\emph{.. of a n.}, s.t., e.g.).
EMPH_PERIOD_PATTERN = re.compile(r"\\emph\{(?P<body>(?:[^{}]|\{[^{}]*\})*?)\.\}")
LAST_WORD_PATTERN = re.compile(r"[^\s(/{}]+$")
TEXT_ABBREVIATIONS = frozenset({"s.t.", "s.o.", "e.g.", "i.e.", "etc.", "cf.", "lit.", "fig."})
# A use of sayings, whose translation may render the meaning, not the lines.
SAYING_PATTERN = re.compile(r"\b(?:idiom|proverb|expression|saying)\b")
# A use that holds one saying, by its label: an idiom, a proverb or what is
# said in conversation; what the pattern finds is the saying's kind.
ONE_SAYING_PATTERN = re.compile(r"\b(?:idiom|proverb)\b|\bconv\.")
# A \Note, its braces nesting twice.
NOTE_TEXT = r"\\Note\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\}"
# What may follow a reading that closes a translation: notes and an end
# mark (the build sets the reading before the notes).
NOTE_AND_MARK_PATTERN = re.compile(r"\s*(?:" + NOTE_TEXT + r"\s*)*[.!?]?\s*")
# A literal reading opening with a capital, I aside (a name is \N{..}).
LITERAL_CAPITAL_PATTERN = re.compile(r"[(\s]*(?!I\b)[A-Z]")
# A translation's closing note stands before its end mark: X \Note{..}.
NOTE_AFTER_MARK_PATTERN = re.compile(r"[.!?]\s*" + NOTE_TEXT + r"\.?$")
# Square brackets hold words supplied in a translation, not a note (a
# command or i.e. in them).
SQUARE_PATTERN = re.compile(r"\[[^\[\]]*\]")
NOTE_IN_SQUARE_PATTERN = re.compile(r"\\|\bi\.e\.|\be\.g\.")
# Quotes: ``, a closing '' (with a period after it, a slip), a lone `.
QUOTE_PATTERN = re.compile(r"``|''\.?|(?<![\\`])`")
# An ellipsis is one mark, …: never \ldots, \dots or spaced periods.
ELLIPSIS_PATTERN = re.compile(r"\\(?:ldots|dots)(?![A-Za-z])(?:\{\})?|\.(?: \.){2}")
# "topic" naming the case, which is called topical; the English word stays.
TOPIC_CASE_PATTERN = re.compile(
    r"\b(?:with|in|or) the topic\b|\btopic (?:case|subordinate)\b"
    r"|\(\s*(?:\\emph\s*\{\s*)?topic\s*\}?\s*\)",
    re.IGNORECASE,
)
# Macros whose text is a translation rather than the dictionary's own prose.
TRANSLATION_MACROS = ("Example", "Example*", "Literally")

# The word types \Grammar holds and the labels \Category holds, each list in
# the order its labels are written; the senses of an entry stand in the order
# of their word types too.
GRAMMAR = (
    "inter.", "num.", "ord. num.", "pn.",
    "n.", "countable n.", "uncountable n.", "rarely countable n.", "plural n.", "collective n.",
    "time n.",
    "adj.", "adv.", "v.", "vin.", "vtr.", "modal",
    "adp.", "adp.+", "conj.", "part.", "intj.", "conv.",
    "pref.", "suf.", "inf.", "circumfix", "root", "ph.", "idiom",
)


def sense_rank(word_type: str) -> int:
    """Where a sense of this word type stands among an entry's senses: in
    GRAMMAR's order, every kind of noun (countable n., collective n.) with n."""
    return GRAMMAR.index("n." if word_type.endswith(" n.") else word_type)


# The word types of a verb, which takes infixes.
VERB_TYPES = {"v.", "vtr.", "vin.", "modal"}
CATEGORIES = (
    "prod.", "unprod.", "dual", "trial", "pl.",
    "flora", "fauna", "funga", "astr.", "text.", "military",
    "name", "male name", "female name", "family name", "clan name", "language name", "loan",
    "coll.", "vulg.", "rude", "derog.", "slang", "hon.", "fig.", "proverbial", "nfp.", "ofp.", "rn",
)
# The number labels of a \Variant; only irregular number forms are given, so a
# \Variant* (a regular form) prints under none of them.
NUMBER_LABELS = ("dual", "trial", "pl.", "short pl.")
# The labels of a number's factor and rest forms (ki- and -hin of kinä): its
# variants spelled as affixes, redirected to it (where spelled like the
# affix's headword too; \Variant* where it is that headword's own word, me+).
AFFIX_VARIANT_LABELS = ("factor", "rest")
# The labels of an irregular verb form built with an infix of the second
# position (zenängke under zenke), beside perf and imperf for the first.
INFIX_FORM_LABELS = ("pej", "laud", "formal", "evid")
# The labels of a verb's variant that already holds an infix, so marks no
# infix place.
INFIXED_FORM_LABELS = {"perf", "imperf", *INFIX_FORM_LABELS}
# The labels of a \Variant and a \Redirects, in the order they are written,
# the cases in case order.
VARIANT_LABELS = (
    "coll.", "short", "abbr.", *NUMBER_LABELS,
    *(label for _, label in CASES if label is not None),
    "perf", "imperf", *INFIX_FORM_LABELS, *AFFIX_VARIANT_LABELS,
)
# The words of a \Use or \SubUse label that are no word type or category but
# have a row in the Abbreviations chapter: \Use[proverb], \Use[idiom, poetic].
USE_LABELS = ("proverb", "poetic")
# What a variant's body may hold besides spaces.
VARIANT_BODY = ("Pronunciation", "Reef")
# How a label prints where it is no italic word: the same markup typed by
# hand after a label is an error.
SIGN_MARKUP = {
    "flora": r"\ding{96}",
    "military": r"\ding{246}",
    "loan": r"\textsc{lw}",
    "rn": r"\textsc{rn}",
    "perf": r"\textsc{perf}",
    "imperf": r"\textsc{imperf}",
    "pej": r"\textsc{pej}",
    "laud": r"\textsc{laud}",
    "formal": r"\textsc{formal}",
    "evid": r"\textsc{evid}",
}
# The Abbreviations chapter: \Abbreviation{label}{..} a label of the lists,
# printed by the package as the entries print it; \Abbreviation*{text}{..} a
# row printed as written, one of a closed list: the relation lists' symbols
# and the marks the entries print by other macros, each needing its row (a
# form's sign, lenition's, the literal reading's), the affix marks, the
# control marks and abbreviations of the glosses (dem. until its notes are
# reworded).
ABBREVIATIONS_FILE = "05_abbr.tex"
ABBREVIATION_ROW_PATTERN = re.compile(r"\\Abbreviation(?P<written>\*?)\s*(?=\{)")
MARK_ROWS = (r"$\triangleright$", r"\texttt{+}", "lit.")
WRITTEN_ROWS = frozenset(
    (*LIST_SYMBOLS.values(), *MARK_ROWS, "-", r"‹\,›", r"\Control{+}", r"\Control{-}", "s.o.", "s.t.", r"\emph{dem.}")
)
LISTED_LABEL_PATTERN = re.compile(
    r"(?<![\w.])(?:"
    + "|".join(re.escape(label) for label in sorted(GRAMMAR + CATEGORIES, key=len, reverse=True))
    + r")(?=$|[\s,;])"
)
HAND_WRITTEN_LABEL_PATTERN = re.compile(r"[\s~]*\\emph\s*\{")
HAND_WRITTEN_SIGN_PATTERN = re.compile(
    r"[\s~,{]*(?P<sign>"
    + "|".join(re.escape(key) for key in SIGN_MARKUP.values())
    + ")"
)
# Infix positions: two syllable numbers, comma-separated so either may pass 9.
INFIX_POSITIONS_PATTERN = re.compile(r"(?P<first>[1-9]\d*),(?P<second>[1-9]\d*)")
# An infix's place in the IPA, set as a centred dot.
INFIX_DOT = "*"
# Forest IPA: a u in a closed syllable may be spoken u or U, written \uU. A
# control word swallows the spaces after it; a command and its argument (\t{ts},
# \~{o}) are one sound; $..$, {} and brackets set nothing.
FOREST_U = r"\uU"
# Reef IPA: an unstressed ä may be spoken ae or E, written \aeE.
REEF_AE = r"\aeE"
# Reef IPA: a glottal stop between two identical vowels may be left out,
# written \optP; one between two different vowels Reef always leaves out.
REEF_STOP = r"\optP"
# The one word whose unstressed ä stays \ae in Reef: rä'ä, don't.
REEF_PLAIN_AE = ("rä'ä",)
# Reef spelling: a raised dot parts n and g where they are two sounds, the g
# Reef's for kx (tìkan·gan); without it they are ng.
REEF_DOT = "·"
IPA_TOKEN_PATTERN = re.compile(
    r"(?P<alternation>(?:" + "|".join(re.escape(pair) for pair in (FOREST_U, REEF_AE, REEF_STOP))
    + r")(?![A-Za-z])\s*)"
    r"|(?P<command>\\(?:[A-Za-z]+\s*|[^A-Za-z])(?:\{[^{}]*\})?)"
    r"|(?P<silent>\$[^$]*\$|\{\}|[\[\]*+])"
    r"|(?P<boundary>[.\"\-\s])"
    r"|(?P<sound>.)",
    re.DOTALL,
)
# The sounds a pronunciation may hold: \Pronunciation is Forest, \Reef
# Reef. \- is left to the notices; U in a \Pronunciation to check_forest_u.
# tipa's : is the IPA length mark.
LENGTH = ":"
FOREST_SOUNDS = (
    "a", "E", "I", "i", "o", "u", FOREST_U, r"\ae",
    "p", "t", "k", "'", "P", "f", "s", "h", "v", "z", "m", "n", "N", "l", "R",
    "w", "j", r"\t{ts}", r"\s{r}", r"\s{l}", r"\textcorner", LENGTH,
)
REEF_SOUNDS = FOREST_SOUNDS + ("U", REEF_AE, REEF_STOP, "b", "d", "g", "S", r"\t{tS}")  # \uU: check_reef_forms
# A colloquial pronunciation may nasalise a vowel: vonvä' [v\~{o}."v\ae{}P].
COLLOQUIAL_SOUNDS = {r"\~{o}"}
UNUSUAL_MARKS = (r"\-",)
# + joins the parts of a circumfix: tI. + u.s
SILENT_MARKS = ("{}", INFIX_DOT, "+", "[", "]")
# The IPA symbols that copy out of the PDF as Unicode: dictionary.sty gives
# tipa's glyphs their Unicode and tags \t, \s and \~ (see \I there), each of
# those on the letters below only (\s{N} would copy as N̩); the sounds and
# marks above are among them. \I{..} by hand holds only these
# (check_hand_markup); a new one needs its Unicode in dictionary.sty first.
COPYABLE_IPA = (
    frozenset(REEF_SOUNDS) | COLLOQUIAL_SOUNDS | frozenset(UNUSUAL_MARKS) | frozenset(SILENT_MARKS)
    | frozenset(string.ascii_lowercase) | {"(", ")", "/"}
)
# Pronunciations whose infix dots stand where the word's own rule puts them,
# not before a nucleus: zenke takes its second infix after its first syllable
# (zenängke), as its entry says.
IRREGULAR_INFIXES = ('"z*EN*.kE',)
# The verbs a phrase is made a verb with, unstressed in it (IPA, marks dropped).
LIGHT_VERBS = ("si", "tIN", "slu")
# A ke that negates a si verb, before si, takes the stress from the word before
# it, which then has none of its own: pamrel ke si [pam.REl "kE si], kekem ke
# si (William Annis's notes of Dr. Frommer's workshop, 2010-10-09, "with a
# shift in accent to ke from pam<u>rel</u>"; naviteri.org, 2012-03-31, "the
# stress pattern with negative si-constructions is KE si"). Only that word.
NEGATING_KE = '"kE'
IPA_VOWELS = ("a", "E", "I", "i", "o", "u", "U", FOREST_U, r"\ae", REEF_AE, r"\s{r}", r"\s{l}")
# Pronunciations the owner has confirmed with \-.
MARKED_PRONUNCIATIONS: tuple[str, ...] = ()
# Words the owner has confirmed without a vowel.
VOWELLESS_WORDS = ("hRh",)
# tipa: " is the primary stress, "" the secondary. A word has one of each at
# most, save the words below, with two primary stresses.
PRIMARY_STRESS_PATTERN = re.compile(r'(?<!")"(?!")')
# A stress mark starts a syllable: at the word's start or after its dot (the
# secondary mark is two).
MISPLACED_STRESS_PATTERN = re.compile(r'(?<=[^."])"')
# A syllable dot followed by a space, which splits its word in print; a
# circumfix joins its parts with + (tI. + u.s).
DOT_SPACE_PATTERN = re.compile(r"\.\s(?!\s*\+)")
# Stops that are unreleased where they close a syllable. The build sets the
# \textcorner after a vowel or diphthong; after a consonant it is written.
UNRELEASED_STOPS = ("p", "t", "k")
TWO_STRESS_WORDS = (
    '"E.an."E.an',
    r'''"t'an.kEl."t\s{r}.t\s{r}''',
    r'''nI."t'an.kEl."t\s{r}.t\s{r}''',
    '''"p'oR.naP."loR''',
    '"boR.naP."loR',
)
# A control word that swallows the spaces after it, as in jak\textcorner si.
SWALLOWING_PATTERN = re.compile(r"\\[A-Za-z]+\s+")
# Spelling to IPA, each spelling with the sound sequences it may stand for.
SPELLING_SOUNDS: dict[str, tuple[tuple[str, ...], ...]] = {
    "ng": (("N",),), "tx": (("t", "'"),), "px": (("p", "'"),), "kx": (("k", "'"),),
    "ts": ((r"\t{ts}",),), "ll": ((r"\s{l}",),), "rr": ((r"\s{r}",),),
    "ì": (("I",),), "e": (("E",),), "é": (("E",),), "ä": ((r"\ae",),), "'": (("P",),),
    "r": (("R",),), "y": (("j",),), "u": (("u",), (FOREST_U,)),
    "oe": (("o", "E"), ("w", "E")),  # oe, oeng: [wE]
    " ": ((),),  # a space ends a word, and a long sound
    **{letter: ((letter,),) for letter in "aiopktfshvzmnlw"},
}
REEF_SPELLING_SOUNDS = {
    **SPELLING_SOUNDS,
    "ù": (("U",),), "ä": ((r"\ae",), (REEF_AE,)), "'": (("P",), (REEF_STOP,)),
    # Reef writes its own sounds: d g b, sh, ch; s and h may meet; where n and g do, a raised
    # dot between them (tìkan·gan), no sound itself, keeps them from ng
    REEF_DOT: ((),),
    "b": (("b",),), "d": (("d",),), "g": (("g",),),
    "sh": (("S",), ("s", "h")), "ch": ((r"\t{tS}",),),
}

OPTION_PATTERN = re.compile(r"\s*\[(?P<option>[^\]{}]*)\]")
MACRO_PATTERN = re.compile(r"\\(?:(?P<name>[A-Za-z]+)|.)", re.DOTALL)
# a derivative gloss ends in no period of its own; an abbreviation's is not one
FINAL_PERIOD_PATTERN = re.compile(r"(?<!s\.t)(?<!s\.o)(?<!etc)\.\}*$")

# Reference displays are compared with the target's headword without these.
SUPERSCRIPT_PATTERN = re.compile(r"\\textsuperscript\s*\{(?:[^{}]|\{[^{}]*\})*\}")
LINK_TARGET_PATTERN = re.compile(r"\\(?:HL\s*\{[^{}]*\}|N!(?:\[[^\]{}]*\])?)")
COMMAND_ARGUMENT_PATTERN = re.compile(r"\\[A-Za-z]+\*?\s*\{([^{}]*)\}")
COMMAND_PATTERN = re.compile(r"\\[A-Za-z]+\*?")
OPTIONAL_LETTERS_PATTERN = re.compile(r"\(([^()]*)\)")
AFFIX_MARKS = " ,+-"

# A bracket holding only these is a list and must be written as one.
REFERENCE_PATTERN = re.compile(
    r"\\N!(?:\[[^\]{}]*\])?\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\}"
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
    label: Argument | None = None
    # a + after a variant's star place, \Variant+: no longer written
    plus: bool = False
    # a \Reef's IPA by rule, as the entries would write it (navi_ipa.reef_ipa),
    # None where no rule gives it
    derived: str | None = None

    @property
    def complete(self) -> bool:
        wanted = len(SIGNATURES[self.name])
        if self.name in OPTIONAL_DISPLAY:
            return len(self.arguments) in (wanted - 1, wanted)
        return len(self.arguments) == wanted


@dataclass(frozen=True)
class Location:
    path: Path
    line: int


def strip_comments(source: str) -> str:
    """Remove unescaped LaTeX comments while preserving line numbers. A
    \\DefineSource reads its URL as it stands, % and all: on its line a
    comment starts after the last brace."""
    cleaned_lines: list[str] = []
    for line in source.splitlines(keepends=True):
        comment_at: int | None = None
        first = line.rfind("}") + 1 if line.lstrip().startswith("\\DefineSource") else 0
        for index, character in enumerate(line[first:], first):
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
    """Yield each macro in SIGNATURES, recursing into its text arguments. IPA
    is read spelled out, with all the build sets by rule (navi_ipa.expand); a
    \\Reef's, written [in brackets] or left to the rules, as its second argument."""
    position = start
    forest: str | None = None  # the first of the pronunciations just read
    forest_end = start
    while match := MACRO_PATTERN.search(source, position, end):
        position = match.end()
        name = match.group("name")
        if name in STARRED and source.startswith("*", position, end):
            name += "*"
            position += 1
        plus = name in VARIANTS and source.startswith("+", position, end)
        if plus:
            position += 1
        if name == "N" and source.startswith("!", position, end):
            name = "N!"  # a reference; \\N and \\N* are read by NAME_PATTERN
            position += 1
        roles = SIGNATURES.get(name)
        if roles is None:
            continue

        option = None
        label = None
        if name == "Reef":
            # its IPA, which may hold a {}
            parsed_ipa = bracketed_label(source, position, end)
            if parsed_ipa is not None:
                ipa_start, ipa_end, position = parsed_ipa
                option = source[ipa_start:ipa_end].strip()
        elif name in LABELLED:
            parsed_label = bracketed_label(source, position, end)
            if parsed_label is not None:
                label_start, label_end, position = parsed_label
                option = source[label_start:label_end].strip()
                label = Argument(TEXT, source[label_start:label_end], label_start, label_end)
        elif name in OPTIONS:
            bracket = OPTION_PATTERN.match(source, position, end)
            if bracket is not None:
                option = bracket.group("option").strip()
                position = bracket.end()

        arguments: list[Argument] = []
        if name == "N!":
            # \\N!{anchor}, or \\N![anchor]{display}
            bracket = OPTION_PATTERN.match(source, position, end)
            if bracket is not None:
                arguments.append(Argument(TARGET, bracket.group("option"), *bracket.span("option")))
                position = bracket.end()
            roles = roles[1:] if bracket is not None else roles[:1]
        elif name == "Reef":
            roles = roles[:1]  # its IPA is set below
        for index, role in enumerate(roles):
            if name in DERIVED_ANCHOR and role == ANCHOR:
                continue  # written in brackets or derived, below
            if name == "Derivative" and index == 1 and arguments:
                # [display], straight after the argument before
                parsed_bracket = bracketed_label(source, position, end, spaces=False)
                if parsed_bracket is not None:
                    text_start, text_end, position = parsed_bracket
                    text = source[text_start:text_end]
                    if text.startswith("{") and text.endswith("}"):
                        text_start, text_end, text = text_start + 1, text_end - 1, text[1:-1]
                    arguments.append(Argument(role, text, text_start, text_end))
                else:
                    arguments.append(Argument(role, "", position, position))
                continue
            if name == "Example" and role == KEY:
                # \Example{..}{..}[origin]{key}: the line's origin before its key
                bracket = OPTION_PATTERN.match(source, position, end)
                if bracket is not None:
                    option = bracket.group("option").strip()
                    position = bracket.end()
            parsed = braced_argument(source, position)
            if parsed is None:
                if name == "N!":
                    arguments.clear()  # an anchor without its display
                break
            text, position = parsed
            arguments.append(
                Argument(role, text, position - 1 - len(text), position - 1)
            )
        if name in DERIVED_ANCHOR and arguments:
            display = arguments[0]
            anchor = option if option is not None else derived_anchor(display.text)
            arguments.insert(0, Argument(ANCHOR, anchor, display.start, display.start))
        derived = None
        if name == "Pronunciation" and arguments:
            if forest is None or source[forest_end : match.start()].strip():
                forest = arguments[0].text
            forest_end = position
        elif name == "Reef" and arguments:
            if forest is not None and not source[forest_end : match.start()].strip():
                derived = reef_ipa(forest, arguments[0].text)
            if option is not None:
                arguments.append(Argument(TEXT, expand(option, reef=True), ipa_start, ipa_end))
            else:
                arguments.append(Argument(TEXT, expand(derived or "", reef=True), position, position))
        if name in FREE_IPA_ARGUMENTS and len(arguments) == len(roles):
            written = arguments[-1]
            said_in_reef = name.startswith("Spoken") and option == REEF_SPOKEN
            arguments[-1] = Argument(written.role, expand(written.text, said_in_reef), written.start, written.end)
        # \Example{..}{..}{key}[literal], \Example*{..}{..}[literal]: the
        # literal reading, walked as a \Literally of the example's
        literal = None
        if name in ("Example", "Example*") and len(arguments) == len(roles):
            parsed_literal = bracketed_label(source, position, end, spaces=False)
            if parsed_literal is not None:
                literal_start, literal_end, position = parsed_literal
                literal = Argument(TEXT, source[literal_start:literal_end], literal_start, literal_end)

        macro = Macro(
            name=name,
            arguments=tuple(arguments),
            source=source,
            start=match.start(),
            end=position,
            path=path,
            line=source.count("\n", 0, match.start()) + 1,
            parent=parent,
            container=container,
            option=option,
            label=label,
            plus=plus,
            derived=derived,
        )
        yield macro
        if label is not None:
            yield from walk(source, path, label.start, label.end, macro, label)
        for argument in macro.arguments:
            if argument.role == TEXT:
                yield from walk(
                    source, path, argument.start, argument.end, macro, argument
                )
            elif argument.role == ANCHORS:
                yield from anchor_items(macro, argument)
        if literal is not None:
            reading = Macro(
                name="Literally", arguments=(literal,), source=source,
                start=literal.start - 1, end=literal.end + 1, path=path,
                line=source.count("\n", 0, literal.start) + 1, parent=macro, container=literal,
            )
            yield reading
            yield from walk(source, path, literal.start, literal.end, reading, literal)


def list_items(text: str) -> list[tuple[int, int]]:
    """The items of a comma list, as spans of the text, spaces trimmed;
    commas inside braces or brackets do not split."""
    spans = []
    depth = 0
    start = 0
    position = 0
    while position <= len(text):
        character = text[position] if position < len(text) else ","
        if character == "\\":
            position += 2
            continue
        if character in "{[":
            depth += 1
        elif character in "}]":
            depth -= 1
        elif character == "," and depth == 0:
            item = text[start:position]
            stripped = item.strip()
            offset = start + len(item) - len(item.lstrip())
            spans.append((offset, offset + len(stripped)))
            start = position + 1
        position += 1
    return spans


def anchor_items(macro: Macro, argument: Argument) -> Iterator[Macro]:
    """Each item of a comma list of anchors as a \\N!: one written as \\N!
    as it is walked, a bare anchor as a \\N! of its own."""
    if not argument.text.strip():
        return  # reported as an empty list
    for item_start, item_end in list_items(argument.text):
        start, end = argument.start + item_start, argument.start + item_end
        if macro.source.startswith("\\", start):
            yield from walk(macro.source, macro.path, start, end, macro, argument)
            continue
        yield Macro(
            name="N!",
            arguments=(Argument(TARGET, macro.source[start:end], start, end),),
            source=macro.source, start=start, end=end, path=macro.path,
            line=macro.source.count("\n", 0, start) + 1, parent=macro, container=argument,
        )


def bracketed_label(
    source: str, position: int, end: int, spaces: bool = True
) -> tuple[int, int, int] | None:
    """A [label] at position, after spaces: its text's start and end and the
    position after the ]. Braces in the label may hold a ], and so may brackets
    of its own (\\N[makto]{..})."""
    while spaces and position < end and source[position].isspace():
        position += 1
    if position >= end or source[position] != "[":
        return None
    start = position + 1
    cursor = start
    depth = 0
    while cursor < end:
        character = source[cursor]
        if character == "\\":
            cursor += 2
            continue
        if character == "{":
            parsed = braced_argument(source, cursor)
            if parsed is None:
                return None
            cursor = parsed[1]
            continue
        if character == "[":
            depth += 1
        elif character == "]":
            if depth == 0:
                return start, cursor, cursor + 1
            depth -= 1
        cursor += 1
    return None


def find_macros(path: Path, repository: Path) -> list[Macro]:
    """The macros of a file, read without its comments and its IDs."""
    source = blank_ids(strip_comments(path.read_text(encoding="utf-8")))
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


def children_of(macros: Iterable[Macro]) -> defaultdict[Macro, list[Macro]]:
    """Each macro's children, the macros standing in its arguments, in order."""
    children: defaultdict[Macro, list[Macro]] = defaultdict(list)
    for macro in macros:
        if macro.parent is not None:
            children[macro.parent].append(macro)
    return children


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
    elif (rest := macro.source[macro.end : entry.arguments[2].end].strip()) and not re.match(r"\\Sources\s*[\[{]", rest):
        # only the entry's \Sources blocks follow, themselves checked to stand last
        yield macro, "\\Derivatives must be last in its entry but for its \\Sources"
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
    if argument.role == ANCHORS:
        remainder = remainder.replace(",", "")
        if argument.text.strip() and len(list_items(argument.text)) < len(items):
            yield macro, f"\\{macro.name} items are separated by commas"
    if remainder.strip():
        what = "anchors" if argument.role == ANCHORS else f"\\{item_name} items"
        yield macro, f"\\{macro.name} may hold only {what}"
    if not items:
        yield macro, f"\\{macro.name} is empty"


def check_derivative_item(
    macro: Macro, headwords: set[str], seen: set[str]
) -> Iterator[tuple[Macro, str]]:
    anchor = macro.arguments[0].text.strip()
    gloss = macro.arguments[2].text.strip()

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

    # \\ and \slash are errors anywhere in a letter's entries (CHAPTER_MARKUP)
    if FINAL_PERIOD_PATTERN.search(gloss):
        yield macro, f"\\Derivative {anchor!r} gloss must not end in a period"


def headword_keys(macros: Iterable[Macro]) -> dict[str, CollationKey]:
    """Each headword's anchor, and each form's, with the collation key of its
    word and IPA: a \\Derivative may name a form built with its entry's word
    (maitan, ma + 'itan, under 'itan)."""
    return {
        macro.arguments[0].text.strip(): collation_key(
            headword_word(display_of(macro)),
            main_ipa(macro.arguments[-1].text),
        )
        for macro in macros
        if macro.name in ("Headword", FORM_MACRO)
    }


def check_derivatives_order(
    macro: Macro, items: list[Macro], headwords: dict[str, CollationKey]
) -> Iterator[tuple[Macro, str]]:
    if macro.option is not None:
        yield macro, f"\\Derivatives [{macro.option}]: \\Derivatives takes no option; drop {macro.option!r}"

    anchors = [item.arguments[0].text.strip() for item in items]
    if not all(anchor in headwords for anchor in anchors):
        return  # check_derivative_item reports the missing headword
    for item, anchor, previous in zip(items[1:], anchors[1:], anchors):
        if headwords[anchor] >= headwords[previous]:
            continue
        yield item, f"\\Derivative {anchor!r} is out of order; it belongs before {previous!r}"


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

    Markup (stress colour, a stray \\- or \\hyp), case, a typed homograph
    number, a trailing comma, affix marks and infix brackets are dropped;
    ``/`` separates alternatives and ``(e)`` marks optional letters.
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
    text = re.sub(r"[{}‹›<>]", "", text).casefold()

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
        if macro.name in ("Headword", FORM_MACRO)
    }


def check_option(macro: Macro) -> Iterator[tuple[Macro, str]]:
    allowed = OPTIONS[macro.name]
    if isinstance(allowed, str):
        allowed = (allowed,)
    if macro.option is not None and macro.option not in allowed:
        choices = " or ".join(f"[{option}]" for option in allowed)
        yield macro, f"\\{macro.name} option {macro.option!r} must be {choices}"


def check_agreement(
    macro: Macro, words: dict[str, str]
) -> Iterator[tuple[Macro, str]]:
    target = macro.arguments[0].text.strip()
    display = macro.arguments[1].text.strip()
    if not display or target not in words:
        return  # reported as an empty display or a missing target
    written, spelled = spelling(display), spelling(words[target])
    # the target's head shows its variants; a phrase may name alternatives
    # (pxek kinamfa / pxunfa)
    first = spelling(display.split("/")[0]).casefold()
    if (macro.name == "Derivative" and re.search(r"[/(]", display)) or (
        "/" in display and first in word_forms(words[target])
    ):
        yield macro, (
            f"\\{macro.name} {target!r} display '{display}' lists its target's variants; "
            + ("leave it empty" if macro.name == "Derivative" else "drop it")
            + ": the target's head shows them"
        )
    # by spelling, as the build reads a display: other markup (stress colour,
    # \N) prints the same word
    if written == spelled and not in_head_display(macro):
        yield macro, (
            f"\\{macro.name} {target!r} display '{display}' is its target's; "
            + (f"write \\N!{{{target}}}" if macro.name == "N!" else "leave it empty")
        )
    if macro.name == "N!":
        return  # an anchor written says the display differs on purpose
    if written != spelled and written.casefold() == spelled.casefold():
        yield macro, (
            f"\\{macro.name} {target!r} display '{display}' differs from its target "
            f"{spelled!r} only in capitals; write them as the target does"
        )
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


def in_head_display(macro: Macro) -> bool:
    """Whether the macro stands in a headword's or form's display."""
    child, parent = macro, macro.parent
    while parent is not None:
        if parent.name in DERIVED_ANCHOR and child.container is parent.arguments[1]:
            return True
        child, parent = parent, parent.parent
    return False


def check_section_references(macros: list[Macro]) -> Iterator[tuple[Macro, str]]:
    """Every \\SectionRef names a front section by its heading as written."""
    headings = {macro.arguments[0].text for macro in macros if macro.name == "FrontSection"}
    for macro in macros:
        if macro.name == "SectionRef" and macro.arguments[0].text not in headings:
            yield macro, (
                f"\\SectionRef {macro.arguments[0].text!r} names no \\FrontSection heading"
            )


def check_references(
    macros: Iterable[Macro], words: dict[str, str]
) -> Iterator[tuple[Macro, str]]:
    for macro in macros:
        if macro.name == "HL":
            if enclosing_headword(macro) is not None:
                yield macro, "\\HL in an entry must be \\N!"
        elif macro.name == "N!":
            target = macro.arguments[0].text.strip()
            if len(macro.arguments) == 1:
                continue  # the build prints the target's display
            display = macro.arguments[1].text
            if not display.strip():
                yield macro, f"\\N!{target!r} has an empty display text"
            if "\\slash" in display:
                yield macro, f"\\N!{target!r} must use / instead of \\slash"
            yield from check_agreement(macro, words)
        elif macro.name == "Derivative":
            yield from check_option(macro)
            # an empty display prints the target's
            if not macro.arguments[1].text.strip() and macro.option == FORM:
                yield macro, (
                    f"\\Derivative[{FORM}] {macro.arguments[0].text.strip()!r} needs a "
                    "display: the form it names"
                )
            yield from check_agreement(macro, words)


def check_derivatives(
    macros: list[Macro], headwords: dict[str, CollationKey]
) -> Iterator[tuple[Macro, str]]:
    children = children_of(macros)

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
    yield from check_items_only(macro, children, "N!")
    items = [child for child in children if child.name == "N!"]
    entry = enclosing_headword(macro)
    own = entry.arguments[0].text.strip() if entry is not None else None
    seen: set[str] = set()
    for item in items:
        target = item.arguments[0].text.strip()
        if target == own:
            yield item, f"\\{macro.name} target {target!r} is its own entry"
        # a number names one twice as factor and rest (mrrvomrr < mrr, vol, mrr)
        if target in seen and not (
            macro.name == "Etymology" and entry is not None and is_number_entry(entry)
        ):
            yield item, f"\\{macro.name} target {target!r} repeats within the list"
        seen.add(target)


def check_lists(macros: list[Macro]) -> Iterator[tuple[Macro | Location, str]]:
    children = children_of(macros)
    lists = {
        (macro.path, macro.start): macro for macro in macros if macro.name in LISTS
    }

    # Brackets: runs of lists that TeX joins across spaces and one line end,
    # not a blank line.
    bracket_runs: list[list[Macro]] = []
    joined: set[Macro] = set()
    for macro in lists.values():
        yield from check_reference_list(macro, children[macro])
        if macro in joined:
            continue
        run = [macro]
        while True:
            gap = LIST_GAP_PATTERN.match(run[-1].source, run[-1].end)
            after = lists.get((macro.path, gap.end()))
            if after is None:
                break
            run.append(after)
            joined.add(after)
        bracket_runs.append(run)

    owners: dict[Macro, list[Macro]] = defaultdict(list)
    for run in bracket_runs:
        for before, after in zip(run, run[1:]):
            if LISTS.index(after.name) < LISTS.index(before.name):
                yield after, (
                    f"\\{after.name} must come before \\{before.name} in one bracket"
                )
        for name in SINGLE_LISTS:
            for repeated in [macro for macro in run if macro.name == name][1:]:
                yield repeated, f"\\{name} may stand only once in a bracket"
        owner = list_owner(run[0])
        if owner is not None:
            owners[owner].append(run[0])
    for owner, starts in owners.items():
        for start in starts[1:]:
            yield start, (
                f"\\{owner.name} has its lists in more than one bracket; "
                "an owner's lists share one bracket"
            )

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


def list_owner(macro: Macro) -> Macro | None:
    """The part, or else the form, or else the headword, a relation list
    belongs to."""
    return enclosing_part(macro) or enclosing_form(macro) or enclosing_headword(macro)


def entry_anchors(macros: Iterable[Macro]) -> dict[str, str]:
    """Each anchor in an entry, a headword's or a form's, with its headword's."""
    entries: dict[str, str] = {}
    for macro in macros:
        if macro.name == "Headword":
            entries[macro.arguments[0].text.strip()] = macro.arguments[0].text.strip()
        elif macro.name == FORM_MACRO:
            entry = enclosing_headword(macro)
            if entry is not None:
                entries[macro.arguments[0].text.strip()] = entry.arguments[0].text.strip()
    return entries


@dataclass(frozen=True)
class Relation:
    kind: str  # a relation list's name, or Derivatives
    entry: str  # the headword anchor of the entry listing the target
    target: str  # the headword anchor of the target's entry
    item: Macro


def relations(macros: list[Macro]) -> list[Relation]:
    """Every item of a relation list or \\Derivatives inside an entry, with its
    target read as the entry it stands in. A word (not an affix) named among a
    \\Form's affixes, as 'itan in maitan (ma + 'itan), is part of the entry's
    \\Etymology."""
    entries = entry_anchors(macros)
    affixes = affix_entries(macros)
    found: list[Relation] = []
    for macro in macros:
        in_form_affixes = False
        if macro.name == "Derivative":
            kind = "Derivatives"
        elif macro.name == "N!" and macro.parent is not None and macro.parent.name in LISTS:
            kind = macro.parent.name
        elif (
            macro.name == "N!"
            and macro.parent is not None
            and macro.parent.name == FORM_MACRO
            and macro.container is macro.parent.arguments[2]
            and macro.arguments[0].text.strip() not in affixes
        ):
            kind, in_form_affixes = "Etymology", True
        else:
            continue
        entry = enclosing_headword(macro)
        target = entries.get(macro.arguments[0].text.strip())
        if in_form_affixes and entry is not None and target == entry.arguments[0].text.strip():
            continue  # check_forms reports a form naming its own headword
        if entry is not None and target is not None:
            found.append(Relation(kind, entry.arguments[0].text.strip(), target, macro))
    return found


def unnumbered(anchor: str) -> str:
    """An anchor without the number a homograph's written one ends in
    (za-2, kelutral2): its spelling, affix marks and all."""
    return anchor.rstrip("0123456789")


def affix_entries(macros: Iterable[Macro]) -> set[str]:
    """Headword anchors of the affixes, entries with an affix among their word
    types whose headword carries an affix mark (-tsyìp, fì-, ay+, <eyk>), and
    of the entries built into words like an affix (si). A word with an affix
    type, spelled as a word (sì, conj. and suf.), is no affix. A \\Form's word
    type is its own, not its headword's."""
    affixes: set[str] = set(AFFIX_LIKE_ENTRIES)
    for macro in macros:
        if macro.name != "Grammar" or enclosing_form(macro) is not None:
            continue
        entry = enclosing_headword(macro)
        types = {label.strip() for label in macro.arguments[0].text.split(",")}
        if entry is None or not types & set(AFFIX_TYPES):
            continue
        anchor = entry.arguments[0].text.strip()
        if is_affix(anchor) or "<" in anchor:
            affixes.add(anchor)
    return affixes


def check_relations(macros: list[Macro]) -> Iterator[tuple[Macro, str]]:
    """Targets kept apart and mirrored across entries. An affix, or an entry
    built into words like one, needs no \\Derivatives for the words naming it
    in their \\Etymology: it would list every word built with it. Nor does a
    number for a number built on it (mevolaw < mune, vol, 'aw): a number
    lists no number under \\Derivatives, its factor and rest \\Use being
    the way in, but a power of eight lists the powers built on it (vol,
    zam: vozam). A headword ending in such an entry's word (an n. si verb)
    names it in its \\Etymology. An \\Opposite shares a word type with its
    entry."""
    found = relations(macros)
    affixes = affix_entries(macros)
    numbers = number_entries(macros)

    def between_numbers(relation: Relation) -> bool:
        """Two numbers, not both powers of eight."""
        named = {relation.entry, relation.target}
        return named <= numbers and not named <= POWERS_OF_EIGHT

    listed: dict[tuple[str, str], set[str]] = defaultdict(set)
    for relation in found:
        listed[relation.entry, relation.kind].add(relation.target)

    # a form is a word of its own here, not its headword
    forms = {macro.arguments[0].text.strip() for macro in macros if macro.name == FORM_MACRO}
    kinds: dict[tuple[str, str], set[str]] = defaultdict(set)
    for relation in found:
        anchor = relation.item.arguments[0].text.strip()
        form = enclosing_form(relation.item)
        owner = form.arguments[0].text.strip() if form is not None else relation.entry
        # a headword listing what stands in its own entry, or a form listing
        # itself; forms of one entry may list each other (check_reference_list
        # reports a list naming its own headword)
        if (
            relation.kind != "Derivatives"
            and relation.target == relation.entry
            and anchor != relation.entry
            and (form is None or anchor == owner)
        ):
            yield relation.item, (
                f"\\{relation.kind} target {anchor!r} stands inside its own entry {relation.entry!r}"
            )
        word = anchor if anchor in forms else relation.target
        seen = kinds[owner, word]
        for other in sorted(seen):
            if (other, relation.kind) in KEPT_APART or (relation.kind, other) in KEPT_APART:
                weaker = "SeeAlso" if "SeeAlso" in (other, relation.kind) else None
                yield relation.item, (
                    f"{word!r} stands in both \\{other} and \\{relation.kind} of "
                    f"{relation.entry!r}; "
                    + ("drop it from \\SeeAlso" if weaker else "a word is a synonym or an opposite, not both")
                )
        seen.add(relation.kind)

    for relation in found:
        entry, target = relation.entry, relation.target
        if relation.kind == "Derivatives":
            if between_numbers(relation):
                yield relation.item, (
                    f"\\Derivative {target!r}: a number lists no number under \\Derivatives"
                )
            elif entry not in listed[target, "Etymology"]:
                yield relation.item, (
                    f"\\Derivative {target!r} has no \\Etymology back to {entry!r}"
                )
        elif relation.kind == "Etymology":
            if (
                entry not in listed[target, "Derivatives"]
                and target not in affixes
                and not between_numbers(relation)
            ):
                yield relation.item, (
                    f"\\Etymology {target!r} does not list {entry!r} under \\Derivatives"
                )
        elif relation.kind in MIRRORED_LISTS:
            if entry not in listed[target, relation.kind]:
                yield relation.item, (
                    f"\\{relation.kind} {target!r} does not list {entry!r} under "
                    f"\\{relation.kind}"
                )

    # what an etymology may show for an entry: its headword or one of its forms
    form_spellings: dict[str, set[str]] = defaultdict(set)
    for macro in macros:
        entry = macro if macro.name == "Headword" else enclosing_headword(macro) if macro.name == FORM_MACRO else None
        if entry is not None:
            form_spellings[anchor_of(entry)] |= word_forms(macro.arguments[1].text)
    for relation in found:
        item = relation.item
        if relation.kind != "Etymology" or item.name != "N!" or len(item.arguments) < 2:
            continue
        shown = word_forms(item.arguments[1].text)
        if relation.target in affixes or shown & form_spellings[relation.target]:
            continue
        yield item, (
            f"\\Etymology item {anchor_of(item)!r} shows {spelling(item.arguments[1].text)!r}: "
            "name and show the headword, a display only for a form of it"
        )

    # the stem in the etymology, never only under See also (fìkintrr < fì-, kintrr)
    head_spellings = {
        anchor_of(macro): word_forms(macro.arguments[1].text) for macro in macros if macro.name == "Headword"
    }
    for relation in found:
        if relation.kind != "SeeAlso" or enclosing_form(relation.item) is not None:
            continue
        parts = listed[relation.entry, "Etymology"]
        if not parts or not parts <= affixes:
            continue
        own = head_spellings.get(relation.entry, set())
        if any(stem in word for stem in head_spellings.get(relation.target, set()) for word in own):
            yield relation.item, (
                f"\\SeeAlso {relation.target!r} is the word {relation.entry!r} is built on, "
                "beside an \\Etymology of affixes only: name it in the \\Etymology"
            )

    types = entry_word_types(macros)
    for relation in found:
        if relation.kind != "Opposite":
            continue
        entry_types, target_types = types.get(relation.entry, set()), types.get(relation.target, set())
        if entry_types and target_types and not entry_types & target_types:
            yield relation.item, (
                f"\\Opposite {relation.target!r} has no word type in common with "
                f"{relation.entry!r}; an opposite is a word of the same kind"
            )

    for macro in macros:
        if macro.name != "Headword":
            continue
        anchor = macro.arguments[0].text.strip()
        for word in AFFIX_LIKE_ENTRIES:
            parts = listed[anchor, "Etymology"]
            # a part that is itself such a verb holds the word (eltur tìtxen si < tìtxen si)
            if any(part.endswith(f" {word}") for part in parts):
                continue
            if anchor.endswith(f" {word}") and word not in parts:
                yield macro, f"{anchor!r} does not name {word!r} in its \\Etymology"


def entry_word_types(macros: list[Macro]) -> dict[str, set[str]]:
    """The word types each entry's \\Grammar labels give it anywhere (head,
    senses, forms), as kinds of word: a verb whether transitive or not, adp.+
    as adp., without ph. and idiom, which say how a word is built."""
    kinds: dict[str, set[str]] = defaultdict(set)
    for entry, found in entry_labels(macros, ("Grammar",)).items():
        for macro in found:
            for label in label_list(macro):
                if label in ("ph.", "idiom"):
                    continue
                if label in VERB_TYPES:
                    label = "v."
                elif label.endswith(" n."):  # countable n., plural n.: nouns
                    label = "n."
                kinds[anchor_of(entry)].add(label.rstrip("+"))
    return kinds


# Derivative glosses that cannot be a cut of their target's: kuma's opens
# with a usage note.
GLOSS_CUT_EXCEPTIONS = {"kuma"}
GLOSS_LABEL_PATTERN = re.compile(r"\s*\(\\(?:Grammar|Category)\{[^}]*\}\)")


def gloss_words(text: str) -> str:
    """A gloss as words, for comparing a derivative's with its target's: no
    literal reading or scientific name; references as their words,
    notes as brackets, other markup out, one case."""
    text = re.sub(r"\\(?:Literally|Scientific)\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\}", "", text)
    text = re.sub(r"\\Note\{((?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*)\}", r"(\1)", text)
    text = re.sub(r"\\N[*!]?(?:\[[^\]{}]*\])?(?=\{)", "", text)
    text = re.sub(r"\\(?:emph|textit|B|I)\{((?:[^{}]|\{[^{}]*\})*)\}", r"\1", text)
    text = text.replace("\\hyp{}", "-").replace("\\slash", "/").replace("\\-", "").replace("~", " ")
    text = re.sub(r"\\[A-Za-z]+\*?(\[[^\]]*\])?", "", text)
    text = re.sub(r"[{}`'\"]", "", text)
    return " ".join(text.split()).strip(" .").casefold()


def gloss_items(text: str) -> list[str]:
    """A gloss's items, split at the commas and semicolons outside brackets."""
    found, depth, current = [], 0, ""
    for char in gloss_words(text):
        depth += (char == "(") - (char == ")")
        if char in ",;" and depth == 0:
            found.append(current.strip())
            current = ""
        else:
            current += char
    found.append(current.strip())
    return [item for item in found if item]


def bracket_cuts(item: str) -> set[str]:
    """An item with each choice of its brackets dropped, the item itself too;
    a merged note (a; b) may also be cut to its leading parts, (a)."""
    # each choice per bracket: six brackets at most, more than any gloss has
    brackets = list(re.finditer(r"\([^()]*\)", item))[:6]
    choices = []
    for bracket in brackets:
        parts = bracket.group()[1:-1].split(";")
        choices.append([""] + ["(" + ";".join(parts[:count]).strip() + ")" for count in range(1, len(parts) + 1)])
    cuts = set()
    for picked in itertools.product(*choices):
        text, last = "", 0
        for bracket, choice in zip(brackets, picked):
            text += item[last : bracket.start()] + choice
            last = bracket.end()
        cuts.add(" ".join((text + item[last:]).split()))
    return cuts


def is_gloss_cut(gloss: list[str], target: list[str]) -> bool:
    """Every item of the gloss a target item, or one without some of its
    brackets, in the target's order."""
    position = 0
    for item in gloss:
        while position < len(target) and item not in bracket_cuts(target[position]):
            position += 1
        if position == len(target):
            return False
        position += 1
    return True


def part_glosses(owner: Macro, children: dict[Macro, list[Macro]]) -> list[list[str]]:
    """The gloss items of each sense, use and sub-use of a headword or form:
    its first sentence, before its examples and lists, without a leading
    label, note or usage instruction."""
    found = []
    stack = list(children[owner])
    while stack:
        part = stack.pop(0)
        if part.name not in PARTS:
            continue
        stack[:0] = children[part]
        body = part.arguments[-1]
        first = min(
            (
                child.start for child in children[part]
                if child.container is body and child.name in ("Example", "Example*", FORM_MACRO) + PARTS + LISTS
            ),
            default=body.end,
        )
        text = part.source[body.start:first]
        text = re.sub(r"^\s*(\\(?:Grammar|Category|Control)\{[^}]*\}\s*)+", "", text)
        text = re.sub(r"^\s*\\Note\{(?:[^{}]|\{[^{}]*\})*\}\s*", "", text)
        text = re.sub(r"^\s*\\emph\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\.\}\s*", "", text)
        text = re.sub(r"^\s*,?\s*\\emph\{(?:sentence|manner|tag question)\}\s*", "", text)
        text = re.split(r"(?<!s\.o)(?<!s\.t)(?<!e\.g)(?<!i\.e)\.\s+(?=\\|[A-Z(`])", text.strip())[0]
        if gloss_words(text):
            found.append(gloss_items(text))
    return found


NAME_GLOSS_PATTERN = re.compile(
    r"^\s*(?:\\Category\{[^}]*\}\s*)?\\N(?:\[[^\]{}]*\])?\{(?:[^{}]|\{[^{}]*\})*\}\s*\\Note\{((?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*)\}"
)


def name_notes(owner: Macro, children: dict[Macro, list[Macro]]) -> list[list[str]]:
    """The gloss items of each note that follows a name's gloss, the name:
    \\N{Vitrautral} \\Note{Tree of Souls}, which a derivative line may give."""
    found = []
    for part in children[owner]:
        if part.name != "Sense":
            continue
        labels = [child for child in children[owner] + children[part] if child.name == "Category"]
        if not any(set(label_list(label)) & NAME_CATEGORIES for label in labels):
            continue
        match = NAME_GLOSS_PATTERN.match(part.arguments[0].text)
        if match:
            found.append(gloss_items(match.group(1)))
    return found


def check_derivative_glosses(macros: list[Macro]) -> Iterator[tuple[Macro, str]]:
    """A derivative gloss is its target's gloss or a cut of it (whole items or
    brackets dropped, nothing added, reordered or reworded; a word type or
    category label may follow), and every parent glosses a target alike. An
    affix's derivatives keep their formula (perfective past infix)."""
    children = children_of(macros)
    owners = {anchor_of(m): m for m in macros if m.name in ("Headword", FORM_MACRO)}
    affixes = affix_entries(macros)
    by_target: dict[str, list[Macro]] = defaultdict(list)
    for macro in macros:
        if macro.name != "Derivative":
            continue
        target = macro.arguments[0].text.strip()
        owner = owners.get(target)
        if owner is None or target in affixes or target in GLOSS_CUT_EXCEPTIONS:
            continue
        by_target[target].append(macro)
        mine = gloss_items(GLOSS_LABEL_PATTERN.sub("", macro.arguments[2].text))
        glosses = part_glosses(owner, children) + name_notes(owner, children)
        if not any(is_gloss_cut(mine, items) for items in glosses + [sum(glosses, [])]):
            yield macro, (
                f"\\Derivative {target!r} gloss is not its target's gloss or a cut of it: "
                "copy the target's words, dropping whole items or brackets"
            )
    for target, lines in by_target.items():
        if len({gloss_words(line.arguments[2].text) for line in lines}) > 1:
            for line in lines:
                yield line, f"\\Derivative {target!r} is glossed otherwise elsewhere: one gloss under every parent"


def word_order_of_parts(head: str, parts: list[str]) -> list[str] | None:
    """The parts as they stand in the headword's letters, an infix right
    after the word it sits in; None where a part cannot be found (a
    contraction: pa'o in fa)."""
    def letters(text: str) -> str:
        return spelling(text).casefold().strip("-+<>‹› ")

    word = letters(head)
    infixes = [part for part in parts if part.startswith("<")]
    cut_at: dict[str, int] = {}
    for part in infixes:
        found = word.find(letters(part))
        if found < 0:
            return None
        cut_at[part] = found
        word = word[:found] + word[found + len(letters(part)):]
    keys: dict[str, float] = {}
    spans: list[tuple[int, int]] = []
    # the longer parts first, so a short one (ay+) is not found inside a longer (way)
    for part in sorted((p for p in parts if p not in infixes), key=lambda p: -len(letters(p))):
        found = word.find(letters(part))
        while found >= 0 and any(found < end and start < found + len(letters(part)) for start, end in spans):
            found = word.find(letters(part), found + 1)
        if not letters(part) or found < 0:
            return None
        spans.append((found, found + len(letters(part))))
        keys[part] = found + len(letters(part)) / 1000
    for part, at in cut_at.items():
        hosts = [key for key in keys.values() if int(key) <= at]
        keys[part] = (max(hosts) if hosts else 0) + 0.0005
    return sorted(parts, key=lambda part: keys[part])


def part_order_notices(macros: list[Macro]) -> Iterator[tuple[Macro, str, str]]:
    """An \\Etymology whose parts stand otherwise than in the word: word
    order, an affix after the word it sits on (txewluke < txew, luke; eykil
    < il, <eyk>). Parts a word holds contracted cannot be placed and pass."""
    for macro in macros:
        if macro.name != "Etymology" or macro.parent is None or macro.parent.name != "Headword":
            continue
        # the anchors of the comma list, a \N! item by its anchor
        listed = re.sub(r"\\N!\[([^\]]*)\]\{(?:[^{}]|\{[^{}]*\})*\}", r"\1", macro.arguments[0].text)
        listed = re.sub(r"\\N!\{([^{}]*)\}", r"\1", listed)
        parts = [item.strip() for item in listed.split(",") if item.strip()]
        if len(parts) < 2:
            continue
        wanted = word_order_of_parts(macro.parent.arguments[1].text, parts)
        if wanted is not None and wanted != parts:
            yield macro, "parts out of word order", (
                f"\\Etymology of {anchor_of(macro.parent)!r} names {', '.join(parts)}; in word order "
                f"{', '.join(wanted)}"
            )


def etymology_level_notices(macros: list[Macro]) -> Iterator[tuple[Macro, str, str]]:
    """An \\Etymology naming a part and that part's own part (koaktan < koaktu,
    koak, -an): it names its immediate parts only. A notice, as a few words
    hold a part twice (kekem ke si, Vospxìvol)."""
    parts: dict[str, list[Macro]] = defaultdict(list)
    for relation in relations(macros):
        if relation.kind == "Etymology" and enclosing_form(relation.item) is None:
            parts[relation.entry].append(relation.item)
    named = {entry: {item.arguments[0].text.strip() for item in items} for entry, items in parts.items()}
    for entry, items in parts.items():
        for item in items:
            part = item.arguments[0].text.strip()
            for inner in sorted(named.get(part, set()) & named[entry] - {part}):
                yield item, "parts named at two levels", (
                    f"\\Etymology of {entry!r} names {inner!r} beside {part!r}, which holds it: "
                    "name the immediate parts only"
                )


def relation_notices(macros: list[Macro]) -> Iterator[tuple[Macro, str]]:
    """A \\SeeAlso target whose entry lists the entry in none of its lists and
    names it in no reference of its text (an inline \\N! is the link back, and so
    is a factor or rest variant spelled as the target, which dictionary.sty
    links: me+ under mune). main reports each as an error: See also is mutual."""
    found = relations(macros)
    linked = {(relation.entry, relation.target) for relation in found}
    entries = entry_anchors(macros)
    for macro in macros:
        if macro.name == "N!" and (entry := enclosing_headword(macro)) is not None:
            target = entries.get(macro.arguments[0].text.strip())
            if target is not None:
                linked.add((anchor_of(entry), target))
        elif (
            macro.name in VARIANTS
            and (entry := enclosing_headword(macro)) is not None
            and enclosing_affix_variant(macro) is macro
        ):
            target = entries.get(derived_anchor(macro.arguments[0].text))
            if target is not None:
                linked.add((anchor_of(entry), target))
    for relation in found:
        if relation.kind != "SeeAlso":
            continue
        if (relation.target, relation.entry) not in linked:
            yield relation.item, (
                f"\\SeeAlso {relation.target!r} does not list {relation.entry!r}"
            )


def in_variant(macro: Macro) -> bool:
    parent = macro.parent
    while parent is not None:
        if parent.name in VARIANTS:
            return True
        parent = parent.parent
    return False


def enclosing_variant(macro: Macro) -> Macro | None:
    """The \\Variant or \\Variant* a macro stands in, if any."""
    parent = macro.parent
    while parent is not None:
        if parent.name in VARIANTS:
            return parent
        parent = parent.parent
    return None


def enclosing_use(macro: Macro) -> Macro | None:
    """The \\Use a macro stands in, directly or in one of its \\SubUse, if any."""
    parent = macro.parent
    while parent is not None:
        if parent.name == "Use":
            return parent
        parent = parent.parent
    return None


def enclosing_form(macro: Macro) -> Macro | None:
    """The \\Form a macro stands in, if any."""
    parent = macro.parent
    while parent is not None:
        if parent.name == FORM_MACRO:
            return parent
        parent = parent.parent
    return None


def in_derivative(macro: Macro) -> bool:
    """Whether a macro stands in a \\Derivative line (its target's type there,
    kiss (\\Grammar{n.}), says nothing of the entry listing it)."""
    parent = macro.parent
    while parent is not None:
        if parent.name == "Derivative":
            return True
        parent = parent.parent
    return False


def enclosing_part(macro: Macro) -> Macro | None:
    """The \\Sense, \\Use or \\SubUse a macro stands in, if any."""
    parent = macro.parent
    while parent is not None:
        if parent.name in PARTS:
            return parent
        parent = parent.parent
    return None


def in_label(macro: Macro) -> bool:
    """Whether a macro stands in the [label] of a part."""
    child, parent = macro, macro.parent
    while parent is not None:
        if parent.name in LABELLED and child.container is parent.label:
            return True
        child, parent = parent, parent.parent
    return False


def in_head(macro: Macro) -> bool:
    """Whether a macro stands in an entry's head: outside every part and form."""
    return (
        enclosing_headword(macro) is not None
        and enclosing_part(macro) is None
        and enclosing_form(macro) is None
    )


def sense_grammar(macro: Macro) -> bool:
    """A \\Grammar opening the body of a \\Sense, not in a use below it nor
    inside its gloss (evening; \\Grammar{adv.} in the evening)."""
    return (
        macro.parent is not None
        and macro.parent.name == "Sense"
        and not in_label(macro)
        and opens_container(macro)
    )


def in_gloss(macro: Macro) -> bool:
    """Whether a macro stands in a derivative's gloss or an example."""
    parent = macro.parent
    while parent is not None:
        if parent.name in ("Derivative", "Example", "Example*"):
            return True
        parent = parent.parent
    return False


# What may stand before a part's own labels: its head's word, pronunciation
# and variants (tsa'u's second sense: \B{tsa'u} \Variant{tsaw}{..} \Grammar{pn.}).
OPENING_LABEL_PATTERN = re.compile(
    r"\\(?:Grammar|Category|B|Pronunciation|Reef|Variant\*?)\s*(?:\[[^\]]*\])?"
    r"(?:\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\})+"
)


def opens_container(macro: Macro) -> bool:
    """Whether a label stands at the start of its argument, nothing but
    other labels before it: a part's word type or category, not a label
    inside a gloss or translation."""
    if macro.container is None:
        return False
    before = macro.source[macro.container.start : macro.start]
    return not OPENING_LABEL_PATTERN.sub("", before).strip()


# Names glossed with their English name, not the Na'vi one, by ruling; a loan
# (name, loan) is glossed so too.
ENGLISH_NAME_GLOSSES = frozenset({
    "Ayram Alusìng", "Ayvitrayä Ramunong", "Txärpawk", "Txintseng Sawtuteyä", "Uniltaron",
    "Uniltìrantokx", "Uniltìrantokxolo'",
})
# A clan's note: `a Forest Na'vi clan', `l'Ona, a Na'vi clan', `a Na'vi clan of ..'.
CLAN_NOTE_PATTERN = re.compile(
    r"\\Note\{(?:[^{}]*, )?a (?:(?:Forest|Reef) )?\\N\{Na'vi\} clan\b"
)


def opens_with_name(sense: Macro, anchor: str) -> bool:
    """Whether a sense's gloss, after its labels, is \\N{name}, the name its
    anchor spells, homograph number aside, in any capitalisation (seze's
    second sense, Seze)."""
    text = re.sub(r"^\s*(\\(?:Grammar|Category)\{[^}]*\}\s*)+", "", sense.arguments[0].text)
    match = re.match(r"\s*\\N(?:\[[^\]{}]*\])?\{((?:[^{}]|\{[^{}]*\})*)\}", text)
    name = re.sub(r"\d+$", "", anchor)
    return match is not None and spelling(match.group(1)).casefold() == name.casefold()


def gloss_text(scope: Macro, start: int, end: int) -> str:
    """The text of scope's body between start and end that would be a gloss,
    without its punctuation (the period of a head, n., is none)."""
    return scope.source[start:end].strip(" \t\n.,;:")


# Entries whose senses may stand without a gloss of their own: ftxey, whose
# conj. sense gives its two readings as equal ways in two unlabelled uses.
GLOSSLESS_SENSES = {"ftxey"}

# What a sense's gloss is not: its labels and notes.
NOT_GLOSS = ("Grammar", "Category", "Note", "Variant", "Variant*", "InfixPositions", "Control")


def sense_gloss(sense: Macro, children: list[Macro]) -> str:
    """The gloss a sense writes before its first use or example."""
    body = sense.arguments[0]
    top = [child for child in children if child.container is body]
    stops = [child.start for child in top if child.name in ("Use", "Example", "Example*")]
    end = min(stops, default=body.end)
    text = sense.source[body.start:end]
    for child in sorted(top, key=lambda child: child.start, reverse=True):
        if child.name in NOT_GLOSS and child.end <= end:
            text = text[: child.start - body.start] + text[child.end - body.start :]
    return text.strip(" \t\n.,;:()")


def check_parts(macros: list[Macro]) -> Iterator[tuple[Macro, str]]:
    """Senses, uses and sub-uses, and what a part may hold."""
    children = children_of(macros)

    for macro in macros:
        if macro.name in PARTS:
            parent = macro.parent.name if macro.parent is not None else None
            if parent not in PART_PARENTS[macro.name] or in_label(macro):
                yield macro, (
                    f"\\{macro.name} must stand in "
                    + " or ".join(f"\\{name}" for name in PART_PARENTS[macro.name])
                )
        elif macro.name in ("Pronunciation", "Reef"):
            part = enclosing_part(macro)
            if part is not None and not in_variant(macro):
                yield macro, (
                    f"\\{macro.name} in a \\{part.name}; a part takes no pronunciation "
                    "of its own"
                )
        elif macro.name in WHOLE_WORD:
            part = enclosing_part(macro) or enclosing_form(macro)
            if part is not None:
                yield macro, (
                    f"\\{macro.name} in a \\{part.name}; it belongs to the whole headword"
                )

    # a saying has a use of its own: one \Phrase at most in such a use
    phrases: dict[Macro, int] = {}
    for macro in macros:
        if macro.name == "Phrase":
            use = enclosing_use(macro)
            if use is not None and ONE_SAYING_PATTERN.search(use.option or ""):
                phrases[use] = phrases.get(use, 0) + 1
    for use, count in phrases.items():
        if count > 1:
            yield use, (
                f"{count} \\Phrase in one \\Use[{use.option}]: an idiom, proverb or conv. "
                "use holds one saying, so give each a \\Use of its own (a construction with many "
                "fillers takes a label of its own and a \\SubUse per phrase)"
            )

    for scope in macros:
        if scope.name not in ("Headword", FORM_MACRO) + PARTS:
            continue
        body = scope.arguments[-1]
        parts = [
            child for child in children[scope]
            if child.name in PARTS and child.container is body
        ]
        for name in PARTS:
            same = [part for part in parts if part.name == name]
            if len(same) != 1 or name == "Sense":
                continue
            if not same[0].option:
                yield same[0], (
                    f"lone \\{name} without a label: give it a label, add a second "
                    "one or drop the part"
                )
        yield from check_case_order(parts)

        if scope.name not in ("Headword", FORM_MACRO):
            continue
        senses = [part for part in parts if part.name == "Sense"]
        top = [child for child in children[scope] if child.container is body]
        for child in top:
            if child.name in ("Example", "Example*"):
                yield child, (
                    f"\\{child.name} outside every \\Sense; put it in the \\Sense it belongs to"
                )
        named = any(
            child.name == "Category" and set(label_list(child)) & NAME_CATEGORIES
            for child in top
        )
        if not senses:
            if named:
                anchor = anchor_of(scope)
                yield scope, (
                    f"name {anchor!r} has no \\Sense: give it its name as gloss, "
                    f"\\Sense{{\\N{{{anchor}}}.}}, a \\Note on what it names where a source says"
                )
                continue
            # without a gloss the head needs no sense
            head = [child for child in top if child.name in HEAD_MACROS]
            after = [child for child in top if child.name in ENTRY_TAIL]
            start = head[-1].end if head else body.start
            end = after[0].start if after else body.end
            if gloss_text(scope, start, end):
                yield scope, (
                    f"\\{scope.name} {anchor_of(scope)!r} has no \\Sense; write its gloss, "
                    "examples and uses in one"
                )
            continue
        # the gloss stands in a sense: no text between the head and the first
        # sense, nor between the senses and what follows them
        head = [child for child in top if child.start < senses[0].start and child.name in HEAD_MACROS]
        gaps = [(head[-1].end if head else body.start, senses[0].start)]
        for sense in senses:
            later = [child for child in top if child.start >= sense.end]
            gaps.append((sense.end, later[0].start if later else body.end))
        for child in top:
            if child.name in HEAD_MACROS and child.start > senses[0].start:
                yield child, f"\\{child.name} after the first \\Sense; it belongs in the head"
        if len(senses) == 1:
            for child in children[senses[0]]:
                if child.name in ("Category", "InfixPositions") and opens_container(child):
                    yield child, f"\\{child.name} in a lone \\Sense; it belongs in the head"
                elif child.name in LISTS:
                    yield child, f"\\{child.name} in a lone \\Sense; put it after the \\Sense"
        head_labels = {
            label for child in top if child.name == "Category" for label in label_list(child)
        }
        for sense in senses:
            sense_body = sense.arguments[0]
            own_name = any(
                child.name == "Category" and set(label_list(child)) & NAME_CATEGORIES
                for child in children[sense]
                if child.container is sense_body
            )
            if (
                (named or own_name)
                and "loan" not in head_labels
                and anchor_of(scope) not in ENGLISH_NAME_GLOSSES
                and sense_gloss(sense, children[sense])
                and not opens_with_name(sense, anchor_of(scope))
            ):
                yield sense, (
                    f"name {anchor_of(scope)!r}: its gloss is the name, \\N{{..}} after the "
                    "sense's labels, what it names a \\Note after it"
                )
            if "clan name" in head_labels and not CLAN_NOTE_PATTERN.search(sense_body.text):
                yield sense, (
                    f"clan {anchor_of(scope)!r}: its note calls it a Na'vi clan, "
                    "\\Note{X, a Forest (or Reef) \\N{Na'vi} clan ..}, Forest or Reef where a source says"
                )
            uses = [
                child for child in children[sense]
                if child.name == "Use" and child.container is sense_body
            ]
            unlabelled_first = bool(
                uses and not uses[0].option and not scope.source[sense_body.start:uses[0].start].strip()
            )
            if (
                not unlabelled_first
                and anchor_of(scope) not in GLOSSLESS_SENSES
                and not sense_gloss(sense, children[sense])
            ):
                yield sense, (
                    f"\\Sense of {anchor_of(scope)!r} has no gloss of its own: write it "
                    "before the first \\Use or example"
                )
            if unlabelled_first:
                yield uses[0], (
                    "gloss in an unlabelled first \\Use: write it in the \\Sense, "
                    "or label the use"
                )
        for start, end in gaps:
            if text := gloss_text(scope, start, end):
                yield scope, (
                    f"text outside every \\Sense in {anchor_of(scope)!r}: "
                    f"{text[:40]!r}; put the gloss in a \\Sense"
                )
        head_types = [
            child for child in children[scope]
            if child.name == "Grammar" and child.container is body
        ]
        types = {
            sense: [
                child for child in children[sense]
                if child.name == "Grammar" and sense_grammar(child)
            ]
            for sense in senses
        }
        if head_types:
            for sense in senses:
                if types[sense]:
                    yield types[sense][0], (
                        "\\Grammar both in the head and in a \\Sense; write it in one place"
                    )
            continue
        for sense in senses:
            if not types[sense]:
                yield sense, (
                    f"\\Sense has no \\Grammar and the head of {anchor_of(scope)!r} has none"
                )
        # senses in the order of their word types, each by its first
        last: str | None = None
        for sense in senses:
            first = label_list(types[sense][0])[0] if types[sense] else None
            if first not in GRAMMAR:
                continue
            if last is not None and sense_rank(first) < sense_rank(last):
                yield types[sense][0], (
                    f"\\Sense typed {first} after one typed {last} in {anchor_of(scope)!r}; "
                    f"senses stand in the order of their word types: {', '.join(GRAMMAR)}"
                )
            else:
                last = first
        written = [
            types[sense][0].arguments[0].text.strip() for sense in senses if types[sense]
        ]
        if len(written) == len(senses) and len(set(written)) == 1:
            which = "every \\Sense has" if len(senses) > 1 else "the lone \\Sense has"
            yield types[senses[0]][0], (
                f"{which} \\Grammar{{{written[0]}}}; it belongs in the head"
            )


# Unlabelled uses ruled to stand: equal ways of one sense (ftxey, wä) and the
# correlative comparisons of nän and 'ul, each use a \Phrase.
UNLABELLED_USES = {"ftxey", "wä", "nän", "'ul"}
# Entries whose variants may stand in a use that is no case use: sa (sivako),
# and the suffixes in their use as a suffix: tsenge (-tseng), 'opin (-pin),
# sähena (-sena), sämunge (-smung).
VARIANT_USES = {"sa", "tsenge", "'opin", "sähena", "sämunge"}
# Word types whose readings differ: never two of them in one \Grammar.
RULED_APART = (
    ({"v.", "vtr.", "vin."}, {"modal"}),
    ({"n.", "part."}, {"intj."}),
    ({"adv.", "adj."}, {"conj."}),
)
# Entries the owner has ruled one sense across word types ruled apart, each
# word type a use: ketsran (adj. with -a-, conj. introducing a clause, one
# meaning), srankehe (part., intj., one gloss in its source), natkenong (conj.,
# in some contexts also an adv., one gloss).
RULED_TOGETHER = {"ketsran", "srankehe", "natkenong"}
# A use label naming a word type: the word type takes a sense instead.
WORD_TYPE_LABEL_PATTERN = re.compile(r"(?:as )?(?:vtr|vin)\.|(?:in)?transitive use")


def is_affix(anchor: str) -> bool:
    """Whether an anchor carries an affix mark; one spelled like another
    affix carries it before its number (za-2)."""
    return anchor.startswith(("-", "<")) or unnumbered(anchor).endswith(("-", "+"))


def check_entry_structure(macros: list[Macro]) -> Iterator[tuple[Macro, str]]:
    """The shape of an entry: no empty or unlabelled use, no word type as a
    use label, word types whose readings differ in senses of their own, a
    variant in the head (or opening a sense, or in a case use), and a word
    before the affix spelled alike."""
    # idiom, ph. and conv. name a kind of use as well as a word type
    word_types = set(GRAMMAR) - {"idiom", "ph.", "conv."}
    for macro in macros:
        headword = enclosing_headword(macro)
        entry = anchor_of(headword) if headword is not None else None
        if macro.name == "Sense" and macro.arguments[0].text.lstrip().startswith(","):
            head = enclosing_form(macro) or headword
            if any(
                m.name == "Category" and m.parent is head and "clan name" in m.arguments[0].text
                for m in macros
            ):
                yield macro, (
                    "a clan name's gloss runs on after its label with a comma; give it a "
                    "\\Sense of its own, its name as gloss (\\N{..} \\Note{clan of ..}.)"
                )
        if macro.name in LABELLED:
            if not macro.arguments[-1].text.strip():
                yield macro, f"\\{macro.name} with an empty body; drop it or give it its text"
            if macro.name == "Use" and macro.option is None and entry not in UNLABELLED_USES:
                yield macro, "\\Use without a label; label it or write its text in the \\Sense"
            labels = [label.strip() for label in (macro.option or "").split(",")]
            if entry not in RULED_TOGETHER and any(
                label in word_types or WORD_TYPE_LABEL_PATTERN.fullmatch(label) for label in labels
            ):
                yield macro, (
                    f"\\{macro.name} label {macro.option!r} names a word type; give the word type a \\Sense"
                )
        elif macro.name == "Grammar" and not in_label(macro) and not in_gloss(macro):
            types = {label.strip() for label in macro.arguments[0].text.split(",")}
            for first, second in RULED_APART:
                if types & first and types & second and entry not in RULED_TOGETHER:
                    yield macro, (
                        f"\\Grammar{{{macro.arguments[0].text.strip()}}} holds two word types whose "
                        "readings differ; give each a \\Sense"
                    )
            if {"vtr.", "vin."} <= types:
                yield macro, (
                    f"\\Grammar{{{macro.arguments[0].text.strip()}}}: a transitive verb used without its object is vtr. "
                    "still, so write vtr. alone; where the two readings differ, give each a \\Sense"
                )
        elif macro.name in VARIANTS and not in_gloss(macro):
            part = enclosing_part(macro)
            if part is None or entry in VARIANT_USES:
                continue
            if part.name == "Sense" and macro.parent is part and opens_container(macro):
                continue
            if part.name in LABELLED and (part.option or "").strip().lower() in CASE_LABELS:
                continue
            yield macro, "\\Variant below the head; it belongs in the head of its headword or form"

    previous: Macro | None = None
    for macro in macros:
        if macro.name != "Headword":
            continue
        if (
            previous is not None
            and previous.path == macro.path
            and is_affix(anchor_of(previous))
            and not is_affix(anchor_of(macro))
            and spelling(display_of(previous)).strip("-+<>") == spelling(display_of(macro))
        ):
            yield previous, (
                f"affix {anchor_of(previous)!r} stands before the word {anchor_of(macro)!r} "
                "spelled alike; the word comes first"
            )
        previous = macro


def check_case_order(parts: list[Macro]) -> Iterator[tuple[Macro, str]]:
    """Sibling uses labelled with cases stand in case order, each case
    label spelled as the glossary names the case: lower case, topical not topic."""
    previous = -1
    for part in parts:
        if part.name not in LABELLED:
            continue
        written = (part.option or "").strip()
        label = written.lower()
        label = CASE_LABEL_CORRECTIONS.get(label, label)
        if label not in CASE_LABELS:
            continue
        if written != label:
            yield part, f"\\{part.name} label {written!r} must use {label!r} instead"
        if CASE_LABELS.index(label) < previous:
            yield part, (
                f"\\{part.name} label {label!r} is out of order; the case order is "
                f"{', '.join(CASE_LABELS)}"
            )
        previous = max(previous, CASE_LABELS.index(label))


def check_forms(macros: list[Macro]) -> Iterator[tuple[Macro, str]]:
    """Each \\Form: in an entry's body, after its uses and before its lists,
    in grapheme order; its affixes references to affix entries; its body
    a head with a \\Pronunciation and a \\Grammar of its own."""
    children = children_of(macros)
    affixes = affix_entries(macros)
    spelled_headwords: set[str] = set()
    headwords: set[str] = set()
    for macro in macros:
        if macro.name == "Headword":
            spelled_headwords |= word_forms(macro.arguments[1].text)
            headwords.add(macro.arguments[0].text.strip())

    for macro in macros:
        if macro.name != FORM_MACRO:
            continue
        anchor = macro.arguments[0].text.strip()
        if word_forms(macro.arguments[1].text) & spelled_headwords:
            yield macro, f"\\Form {anchor!r} is spelled like a headword; a word is a form or a headword"
        parent = macro.parent
        if parent is None or parent.name != "Headword" or macro.container is not parent.arguments[2]:
            yield macro, "\\Form must stand in an entry's body, outside its parts"
        affix_text, body = macro.arguments[2], macro.arguments[3]
        references = [
            child for child in children[macro]
            if child.container is affix_text and child.name == "N!"
        ]
        if (
            not references
            or remainder(macro, affix_text, children[macro], ("N!",)).replace(",", "").strip()
            or len(list_items(affix_text.text)) < len(references)
        ):
            yield macro, (
                f"\\Form {anchor!r} affixes may hold only anchors of affix entries or words, "
                "separated by commas"
            )
        own = parent.arguments[0].text.strip() if parent is not None else None
        for reference in references:
            target = reference.arguments[0].text.strip()
            if target == own:
                yield reference, f"\\Form {anchor!r} affix {target!r} is the form's own headword"
            elif target not in affixes and target not in headwords:
                yield reference, f"\\Form {anchor!r} affix {target!r} is not an affix entry or a headword"
        head = [child for child in children[macro] if child.container is body]
        pronunciation = next((child for child in head if child.name == "Pronunciation"), None)
        word_type = next((child for child in head if child.name == "Grammar"), None)
        if pronunciation is None:
            yield macro, f"form {anchor!r} has no \\Pronunciation"
        elif word_type is not None and word_type.start < pronunciation.start:
            yield word_type, f"form {anchor!r} has its \\Grammar before its first \\Pronunciation"
        senses = [child for child in head if child.name == "Sense"]
        if word_type is None and not senses:
            # with senses, check_parts asks for a \Grammar in each
            yield macro, f"form {anchor!r} has no \\Grammar"

    for entry in macros:
        if entry.name != "Headword":
            continue
        body = [child for child in children[entry] if child.container is entry.arguments[2]]
        listed = False  # a list stands before this point
        last_form: Macro | None = None
        reported: set[Macro] = set()
        previous: tuple[CollationKey, str] | None = None
        for child in body:
            if child.name in LISTS + WHOLE_WORD:
                listed = True
                continue
            # a part or an example after a form, or a form after a list
            misplaced = (
                child if child.name == FORM_MACRO and listed
                else last_form if child.name in PARTS + ("Example", "Example*") and not listed
                else None
            )
            if misplaced is not None and misplaced not in reported:
                reported.add(misplaced)
                yield misplaced, (
                    f"\\Form {misplaced.arguments[0].text.strip()!r} is out of order: an "
                    "entry's forms come after its uses and before its lists"
                )
            if child.name != FORM_MACRO:
                continue
            last_form = child
            anchor = child.arguments[0].text.strip()
            key = collation_key(
                headword_word(child.arguments[1].text),
                main_ipa(child.arguments[3].text),
            )
            if previous is not None and key < previous[0]:
                yield child, (
                    f"\\Form {anchor!r} is out of order; it belongs before {previous[1]!r}"
                )
            previous = (key, anchor)


HOMOGRAPH_NUMBER_PATTERN = re.compile(r"\\textsuperscript\s*\{\s*\\on\s*\{\d+\}\s*\}")
# Macros whose display the build gives a homograph number: the headwords, and
# the references, which print their target's. The redirects it generates it
# numbers too (check_homographs).
NUMBERED_DISPLAYS = ("Headword", "N!", "Derivative")


def affix_shape(name: str, display: str) -> tuple[bool, bool, bool]:
    """The affix marks a word is printed with, read from its name (see
    name_of): -x, x- or x+, ‹x›. A word and an affix of the same letters are
    told apart by them, not by a number; two affixes of the same letters and
    marks are homographs, the newer one's anchor ending in its number."""
    return (
        name.startswith("-"),
        unnumbered(name).endswith(("-", "+")),
        "<" in display or "‹" in display,
    )


def spelling(display: str) -> str:
    """A display as dictionary.sty's \\__dictionary_spelling:n reads it:
    commands (\\- among them) and braces dropped, runs of spaces as one. A
    typed superscript, reported on its own, is left out."""
    text = SUPERSCRIPT_PATTERN.sub("", display)
    text = re.sub(r"\\(?:[A-Za-z]+\s*|.)", "", text)
    text = re.sub(r"[{}]", "", text)
    return " ".join(text.split())


def homograph_key(display: str) -> str:
    """The text by which dictionary.sty groups homographs, as its
    \\__dictionary_homograph_key:n makes it: the spelling with its ASCII
    letters lowercased; affix marks and ‹› kept, so an affix and a word of the
    same letters stay apart."""
    return "".join(
        character.lower() if character.isascii() else character for character in spelling(display)
    )


def derived_anchor(display: str) -> str:
    """The anchor of a head, as dictionary.sty's \\__dictionary_anchor:nn derives it
    from the display: the spelling, letters and affix marks as written (ì, ä,
    capitals; -pe, pe+, <eyk>)."""
    return spelling(display).replace("‹", "<").replace("›", ">")


def display_of(macro: Macro) -> str:
    """The display of a head, after its anchor."""
    return macro.arguments[1].text


def name_of(macro: Macro) -> str:
    """How a head is named in a message: its anchor."""
    return anchor_of(macro)


def check_anchors(macros: list[Macro]) -> Iterator[tuple[Macro, str]]:
    """Every link target defined once, and every link naming one. A head's
    anchor is the spelling of its display; two heads spelled alike are told
    apart by the newer one's written anchor, \\Headword[kelutral2]{..}, which
    is written only where the derived one is taken: the build never renames
    an anchor, so a reference stays right when a homograph comes in. A head
    of two parts (tì- + <us>) may write its anchor, its spelling being no
    name. A redirect the build generates is no target: a link goes to what it
    names."""
    targets: dict[str, list[Macro]] = defaultdict(list)
    for macro in macros:
        if macro.name in DERIVED_ANCHOR:
            targets[anchor_of(macro)].append(macro)
    for anchor, definitions in targets.items():
        if len(definitions) < 2:
            continue
        places = ", ".join(f"{macro.path.as_posix()}:{macro.line}" for macro in definitions)
        for macro in definitions:
            advice = (
                "give the newer of them a written anchor, the spelling and a number: "
                f"\\{macro.name}[{derived_anchor(macro.arguments[1].text)}2]{{..}}"
                if macro.name in DERIVED_ANCHOR else "rename one"
            )
            yield macro, f"duplicate target {anchor!r}; definitions: {places}; {advice}"

    for macro in macros:
        if macro.name not in DERIVED_ANCHOR or macro.option is None:
            continue
        derived = derived_anchor(macro.arguments[1].text)
        if " + " in derived or (
            derived != macro.option
            and any(head.name in DERIVED_ANCHOR for head in targets.get(derived, ()))
        ):
            continue
        yield macro, (
            f"\\{macro.name} [{macro.option}]: its anchor is written only where the one "
            f"derived from its spelling, {derived!r}, is taken; drop [{macro.option}]"
        )

    redirects = {derived_anchor(redirect.display) for redirect in generated_redirects(macros)}
    for macro in macros:
        if macro.name not in ("N!", "Derivative", "HL"):
            continue
        target = anchor_of(macro)
        if not target:
            yield macro, f"\\{macro.name} has an empty target"
        elif target in targets:
            continue
        elif target in redirects:
            yield macro, (
                f"\\{macro.name} target {target!r} is a redirect, no link target; link to "
                "the word it names"
            )
        else:
            yield macro, f"\\{macro.name} target {target!r} has no headword or form of that anchor"


def check_homographs(macros: list[Macro]) -> Iterator[tuple[Macro, str]]:
    """Headwords and the redirects the build generates spelled alike are
    homographs; the build numbers them 1, 2, … in order, so no number is
    typed, in a head or in a reference. The build groups them by
    homograph_key, so words spelled alike have to read alike there too. A
    generated redirect is reported at the variant, form, headword or
    \\Redirects it is made of, named by its spelling."""
    for macro in macros:
        if macro.name in NUMBERED_DISPLAYS and len(macro.arguments) > 1:
            if HOMOGRAPH_NUMBER_PATTERN.search(display_of(macro)):
                yield macro, (
                    f"\\{macro.name} {name_of(macro)!r}: "
                    "homograph numbers are generated; drop the \\textsuperscript"
                )

    # (the macro reported at, display, name) of each headword and generated redirect
    words: list[tuple[Macro, str, str]] = [
        (macro, display_of(macro), name_of(macro)) for macro in macros if macro.name == "Headword"
    ] + [
        (redirect.made_of, redirect.display, derived_anchor(redirect.display))
        for redirect in generated_redirects(macros)
    ]
    groups: dict[tuple[str, tuple[bool, bool, bool]], list[int]] = defaultdict(list)
    keys: dict[str, list[int]] = defaultdict(list)
    for index, (_, display, name) in enumerate(words):
        for form in word_forms(display):
            groups[form, affix_shape(name, display)].append(index)
        keys[homograph_key(display)].append(index)

    homographs: set[int] = set()
    reported: set[tuple[int, int]] = set()  # words sharing several spellings
    for (form, _), group in groups.items():
        if len(group) < 2:
            continue
        homographs.update(group)
        first = group[0]
        for index in group[1:]:
            if (first, index) in reported:
                continue
            if homograph_key(words[index][1]) != homograph_key(words[first][1]):
                reported.add((first, index))
                yield words[index][0], (
                    f"{words[index][2]!r} is spelled like {words[first][2]!r} ({form!r}), but "
                    "the build numbers only displays that read alike; write the two alike"
                )
    for key, group in keys.items():
        if len(group) > 1 and not homographs.issuperset(group):
            yield words[group[1]][0], (
                f"{words[group[1]][2]!r} reads like {words[group[0]][2]!r} ({key!r}), and the "
                "build would number them, but they are not spelled alike"
            )


def check_displays(macros: list[Macro]) -> Iterator[tuple[Macro, str]]:
    """A head's display is set bold by its macro, and every display's affix
    marks are typed as the anchor spells them (ay+, <eyk>); two variants of
    one label are joined by the macro, not by a hand-typed "or"."""
    for macro in macros:
        index = DISPLAYS.get(macro.name)
        if index is None or index >= len(macro.arguments):
            continue
        display = macro.arguments[index].text
        if macro.name not in ("N!", "Derivative") and re.search(r"\\B(?![A-Za-z])", display):
            yield macro, f"\\{macro.name} display {display.strip()!r}: the macro sets it bold; drop the \\B"
        if HAND_MARK_PATTERN.search(display):
            yield macro, (
                f"\\{macro.name} display {display.strip()!r}: type an affix's marks as its "
                "anchor spells them (ay+, <eyk>, -pe); the build sets them"
            )
    variants = [macro for macro in macros if macro.name in VARIANTS]
    for before, after in zip(variants, variants[1:]):
        between = before.source[before.end : after.start] if before.source is after.source else ""
        if (
            before.parent is after.parent
            and re.fullmatch(r"\s*\\emph\s*\{\s*or\s*\}\s*", between)
            and variant_labels(before) == variant_labels(after)
        ):
            yield after, (
                f"\\{after.name} after one of the same labels: the macro prints \"or\"; "
                "drop the \\emph{or}"
            )


def check_ipa(macro: Macro, ipa: str) -> Iterator[tuple[Macro, str]]:
    """IPA set by a macro, which adds the brackets itself."""
    ipa = ipa.strip()
    if not ipa:
        yield macro, f"\\{macro.name} has an empty pronunciation"
    elif "[" in ipa or "]" in ipa:
        yield macro, f"\\{macro.name} pronunciation must not hold brackets; the macro sets them"


def notation_messages(command: str, ipa: str, reef: bool) -> Iterator[str]:
    """Each command of an IPA as written that the build sets by rule."""
    for mark in needless_marks(ipa, reef):
        short = f"write {SHORT[mark]}" if SHORT[mark] else "drop it"
        yield f"\\{command} {ipa.strip()!r} has {mark} written out: the build sets it here; {short}"


def check_notation(macro: Macro) -> Iterator[tuple[Macro, str]]:
    """An IPA is written short, what the build sets by rule left to it."""
    written = macro.arguments[-1]
    ipa = macro.source[written.start : written.end]
    reef = macro.name == "Reef" or macro.option == REEF_SPOKEN
    for message in notation_messages(macro.name, ipa, reef):
        yield macro, message


def check_reef_notation(macro: Macro) -> Iterator[tuple[Macro, str]]:
    """A \\Reef takes its IPA from the rules (navi_ipa.reef_ipa), or in
    brackets where they give none or another."""
    if macro.source.startswith("{", macro.end):
        yield macro, "\\Reef takes one argument, its word: the build derives its IPA; another stands before it, \\Reef[IPA]{word}"
    if macro.option is not None:
        yield from check_notation(macro)
        if macro.derived is not None and same_ipa(expand(macro.derived, reef=True), macro.arguments[1].text):
            yield macro, f"\\Reef[{macro.option}] is the IPA the build derives: drop it"
    elif macro.derived is None and macro.arguments[0].text.strip():
        yield macro, (
            f"\\Reef {spelling(macro.arguments[0].text)!r} has no IPA: no \\Pronunciation stands right before it, or "
            "one with other u's than its spelling's u and ù; write it, \\Reef[IPA]{word}"
        )


def ipa_syllables(ipa: str) -> Iterator[tuple[str, list[re.Match[str]]]]:
    """Each syllable of an IPA spelling, as its text and its sounding tokens."""
    tokens: list[re.Match[str]] = []
    for token in IPA_TOKEN_PATTERN.finditer(ipa + "."):
        if token.lastgroup == "boundary":
            if tokens:
                yield ipa[tokens[0].start() : tokens[-1].end()].strip(), tokens
            tokens = []
        elif token.lastgroup != "silent":
            tokens.append(token)


def check_forest_u(macro: Macro, ipa: str) -> Iterator[tuple[Macro, str]]:
    """A \\Pronunciation is Forest: no U of its own, and \\uU, which the build
    sets for a closed u, written out in no open syllable."""
    said = f"\\{macro.name} {ipa.strip()!r}"
    holds_u = False
    for syllable, tokens in ipa_syllables(ipa):
        holds_u = holds_u or "U" in [token[0] for token in tokens]
        if ipa_sound(tokens[-1]) == FOREST_U:
            yield macro, (
                f"{said} has {FOREST_U} in the open syllable {syllable!r}: write it u"
            )
    if holds_u:
        yield macro, (
            f"{said} holds U: Forest writes u, which the build sets as {FOREST_U} in a closed syllable, "
            "and Reef's U goes in its \\Reef form"
        )


# An ae that is not the pair \aeE.
PLAIN_AE_PATTERN = re.compile(r"\\ae(?![A-Za-z])")


def stress_syllables(ipa: str) -> Iterator[tuple[str, bool | None]]:
    """Each syllable of an IPA spelling as written, and whether it is
    stressed: True with a stress mark or as a word's one syllable, False
    beside a stressed one, None in a longer word without a mark."""
    for word in ipa_words(ipa):
        syllables = [part for part in re.split(r'\.|(?=")(?<!")', word) if part.strip()]
        for syllable in syllables:
            if '"' in syllable or len(syllables) == 1:
                yield syllable.strip(), True
            else:
                yield syllable.strip(), False if '"' in word else None


def check_reef_ae(macro: Macro, ipa: str) -> Iterator[tuple[Macro, str]]:
    """A Reef form's ä: unstressed, it may be spoken ae or E and is written
    \\aeE; stressed, or in a word of one syllable, it stays \\ae. A word of
    more syllables with no stress mark is left alone, and rä'ä may keep its
    unstressed \\ae (REEF_PLAIN_AE). The word is split at its dots and before
    its stress marks (the first of a secondary's two)."""
    said = f"\\{macro.name} {ipa.strip()!r}"
    plain = spelling(macro.arguments[0].text) in REEF_PLAIN_AE
    for syllable, stressed in stress_syllables(ipa):
        if stressed and REEF_AE in syllable:
            yield macro, (
                f"{said} has {REEF_AE} in the stressed syllable {syllable!r}: "
                "a stressed ä stays \\ae"
            )
        elif stressed is False and not plain and PLAIN_AE_PATTERN.search(syllable):
            yield macro, (
                f"{said} has \\ae in the unstressed syllable {syllable!r}: "
                "write it ä (Reef ae or E)"
            )


def ipa_sound(token: re.Match[str]) -> str:
    """A token as written, without spaces and a closing {}: \\ae{} is \\ae."""
    text = re.sub(r"\s+", "", token[0])
    if token.lastgroup == "command" and text.endswith("{}"):
        text = text[:-2]
    return text


def check_ipa_sounds(
    macro: Macro, ipa: str, dialect: str, sounds: tuple[str, ...]
) -> Iterator[tuple[Macro, str]]:
    """Each sound and silent mark outside the dialect's inventory, once."""
    allowed = set(sounds) | set(UNUSUAL_MARKS) | set(SILENT_MARKS)
    if macro.name == "Pronunciation":
        allowed.add("U")  # check_forest_u reports it
    if macro.name == "Pronunciation" and macro.option == COLLOQUIAL:
        allowed |= COLLOQUIAL_SOUNDS
    reported: set[str] = set()
    for token in IPA_TOKEN_PATTERN.finditer(ipa):
        sound = ipa_sound(token)
        if token.lastgroup == "boundary" or sound in allowed or sound in reported:
            continue
        reported.add(sound)
        yield macro, (
            f"\\{macro.name} {ipa.strip()!r} holds {sound!r}, not among the {dialect} "
            "sounds (see the IPA notes in dictionary.sty)"
        )


def check_swallowed_space(macro: Macro, ipa: str) -> Iterator[tuple[Macro, str]]:
    """A control word followed by spaces and more IPA: TeX drops the spaces,
    so jak\\textcorner si prints as one word. \\uU is a sound inside a
    syllable, and its space only ends the command's name."""
    tokens = list(IPA_TOKEN_PATTERN.finditer(ipa.rstrip()))
    for token in tokens[:-1]:
        if token.lastgroup == "command" and SWALLOWING_PATTERN.fullmatch(token[0]):
            command = token[0].strip()
            yield macro, (
                f"\\{macro.name} {ipa.strip()!r}: TeX drops the space after {command}; "
                f"write {command}{{}} before it"
            )


# {} after \ae where neither a letter nor a space follows, a control word
# otherwise, a control symbol, or {} after a plain letter or a stress mark.
LETTER_BRACES_PATTERN = re.compile(
    r"(?P<ae>\\ae)\{\}(?![A-Za-z ])|\\[A-Za-z]+|\\.|(?P<letter>[A-Za-z\"])\{\}"
)


def check_letter_braces(macro: Macro, ipa: str) -> Iterator[tuple[Macro, str]]:
    """{} where nothing would be swallowed: after a plain letter, a stress
    mark, or \\ae before a mark or the end."""
    for match in LETTER_BRACES_PATTERN.finditer(ipa):
        if match.group("letter") or match.group("ae"):
            letter = match["letter"]
            after = (
                match["ae"] if match["ae"]
                else "the stress mark" if letter == '"'
                else f"the letter {letter!r}"
            )
            yield macro, (
                f"\\{macro.name} {ipa.strip()!r}: {{}} after {after} guards nothing; drop it"
            )


def primary_stresses(word: str) -> int:
    return len(PRIMARY_STRESS_PATTERN.findall(word))


def most_primary_stresses(ipa: str) -> int:
    """The most primary stresses a word of the IPA has, at least one."""
    return max((primary_stresses(word) for word in ipa_words(ipa)), default=1) or 1


def check_stress_places(macro: Macro, ipa: str) -> Iterator[tuple[Macro, str]]:
    """A stress mark starts its syllable: at its word's start or after a dot."""
    for word in ipa_words(ipa):
        if MISPLACED_STRESS_PATTERN.search(word.replace("\\-", "")):
            yield macro, (
                f"\\{macro.name} {ipa.strip()!r}: a stress mark in {word!r} does not start a "
                "syllable; put the syllable dot before it"
            )


def before_negating_ke(words: list[str], index: int) -> bool:
    """Whether the word at index stands directly before a stressed ke that
    stands before si, which takes its stress (NEGATING_KE)."""
    return (
        index + 2 < len(words)
        and words[index + 1] == NEGATING_KE
        and re.sub(r'["*]|\{\}', "", words[index + 2]) == "si"
    )


def check_stresses(
    macro: Macro, ipa: str, needs_stress: bool, allowed: int = 1
) -> Iterator[tuple[Macro, str]]:
    """A stress on each word of two syllables or more where needs_stress, but
    in a fragment starting or ending in . or -, a pronunciation labelled
    stress unknown, which has none, or the word before a negating ke
    (NEGATING_KE); allowed primary stresses and one
    secondary per word at most, save the TWO_STRESS_WORDS."""
    unknown = macro.option == STRESS_UNKNOWN
    if unknown and '"' in ipa:
        yield macro, (
            f"\\{macro.name}[{STRESS_UNKNOWN}] {ipa.strip()!r} has a stress; "
            "drop the stress or the label"
        )
    yield from check_stress_places(macro, ipa)
    words = list(ipa_words(ipa))
    for index, word in enumerate(words):
        fragment = word.startswith((".", "-")) or word.endswith((".", "-"))
        if (
            '"' not in word
            and needs_stress
            and not (fragment or unknown or before_negating_ke(words, index))
            and len(list(ipa_syllables(word))) > 1
        ):
            yield macro, (
                f"\\{macro.name} {ipa.strip()!r}: the word {word!r} has no stress; "
                f"stress it or, if no source gives it, label it [{STRESS_UNKNOWN}]"
            )
        for count, most, kind in (
            (0 if word in TWO_STRESS_WORDS else primary_stresses(word), allowed, "stresses"),
            (word.count('""'), 1, "secondary stresses"),
        ):
            if count > most:
                yield macro, (
                    f"\\{macro.name} {ipa.strip()!r}: the word {word!r} has {count} {kind}; "
                    f"it may have {most} at most (see the IPA notes in dictionary.sty)"
                )


def check_dot_spaces(macro: Macro, ipa: str) -> Iterator[tuple[Macro, str]]:
    """A syllable dot followed by a space splits its word in print:
    a."k\\s{r}. maw prints [a."kr. maw]."""
    if DOT_SPACE_PATTERN.search(ipa.strip()):
        yield macro, (
            f"\\{macro.name} {ipa.strip()!r}: a space after a syllable dot splits the word; "
            "drop the space"
        )


def check_unreleased_stops(macro: Macro, ipa: str) -> Iterator[tuple[Macro, str]]:
    """A p, t or k that closes its syllable is unreleased, written with
    \\textcorner after it (03_ipa.tex)."""
    for syllable, tokens in ipa_syllables(ipa):
        if ipa_sound(tokens[-1]) in UNRELEASED_STOPS:
            yield macro, (
                f"\\{macro.name} {ipa.strip()!r}: {ipa_sound(tokens[-1])!r} closes the syllable "
                f"{syllable!r}; write \\textcorner after it"
            )


def check_monosyllables(macro: Macro, ipa: str) -> Iterator[tuple[Macro, str]]:
    """A word of one syllable has no stress mark: its stress is clear
    (03_ipa.tex). Held for now to a pronunciation of one whole word."""
    words = list(ipa_words(ipa))
    if len(words) != 1 or words[0].startswith((".", "-")) or words[0].endswith((".", "-")):
        return
    if primary_stresses(words[0]) and len(list(ipa_syllables(words[0]))) == 1:
        yield macro, (
            f"\\{macro.name} {ipa.strip()!r}: a word of one syllable has no stress mark; drop it"
        )


def check_light_verb_stress(macro: Macro, ipa: str) -> Iterator[tuple[Macro, str]]:
    """si, tìng and slu are unstressed in a phrase, and the word they make a
    verb with carries the stress, one syllable or more ("PEn si, tIN "ft'I):
    an si verb's first word, the other word of two."""
    words = list(ipa_words(ipa))
    light = [index for index, word in enumerate(words) if re.sub(r'["*]|\{\}', "", word) in LIGHT_VERBS]
    if len(words) < 2 or len(light) != 1:
        return
    word = words[light[0]]
    if '"' in word:
        yield macro, (
            f"\\{macro.name} {ipa.strip()!r}: {word.replace(chr(34), '')!r} is unstressed in "
            "its phrase; drop the stress"
        )
    if re.sub(r'["*]|\{\}', "", word) == "si":
        partner = 0
        if partner == light[0] - 2 and before_negating_ke(words, partner):
            return  # the negating ke carries the stress (NEGATING_KE)
    elif len(words) == 2:
        partner = 1 - light[0]
    else:
        return
    if not primary_stresses(words[partner]):
        yield macro, (
            f"\\{macro.name} {ipa.strip()!r}: {words[partner]!r} carries the phrase's "
            "stress, one syllable or more; stress it"
        )


def check_ipa_guards(
    macro: Macro,
    ipa: str,
    dialect: str,
    sounds: tuple[str, ...],
    needs_stress: bool,
    allowed_stresses: int = 1,
    affix: bool = False,
) -> Iterator[tuple[Macro, str]]:
    """The sounds, spaces and stresses of one IPA spelling; an affix's may
    end in a released stop (\\ae.p) and stress its one syllable."""
    yield from check_ipa_sounds(macro, ipa, dialect, sounds)
    yield from check_swallowed_space(macro, ipa)
    yield from check_letter_braces(macro, ipa)
    yield from check_dot_spaces(macro, ipa)
    yield from check_stresses(macro, ipa, needs_stress, allowed_stresses)
    if not affix:
        yield from check_unreleased_stops(macro, ipa)
        yield from check_monosyllables(macro, ipa)


def in_affix(macro: Macro, affixes: set[str]) -> bool:
    """Whether the macro belongs to an affix's entry, outside its forms, or to
    a number's factor or rest form (\\Variant[factor]{ki-})."""
    if enclosing_affix_variant(macro) is not None or enclosing_suffix_variant(macro) is not None:
        return True
    entry = enclosing_headword(macro)
    return entry is not None and enclosing_form(macro) is None and anchor_of(entry) in affixes


def enclosing_affix_variant(macro: Macro) -> Macro | None:
    """The factor or rest variant a macro is or stands in, if any."""
    parent: Macro | None = macro
    while parent is not None and parent.name not in VARIANTS:
        parent = parent.parent
    if parent is None or not set(variant_labels(parent).split(", ")) & set(AFFIX_VARIANT_LABELS):
        return None
    return parent


def enclosing_suffix_variant(macro: Macro) -> Macro | None:
    """The suffix a macro is or stands in, as a word's use as a suffix
    gives it (-tseng under tsenge): a variant spelled -x in a VARIANT_USES
    entry, its IPA an affix's."""
    parent: Macro | None = macro
    while parent is not None and parent.name not in VARIANTS:
        parent = parent.parent
    if parent is None or not parent.arguments or not parent.arguments[0].text.strip().startswith("-"):
        return None
    entry = enclosing_headword(parent)
    if entry is None or anchor_of(entry) not in VARIANT_USES:
        return None
    return parent


# The powers of eight with a word of their own: each lists those built on it
# (vol and zam vozam), as no other number lists a number.
POWERS_OF_EIGHT = frozenset({"vol", "zam", "vozam", "zazam"})


def number_entries(macros: Iterable[Macro]) -> set[str]:
    """The anchors of the headwords whose head is a number, num. first in
    their \\Grammar (mevolaw, num., adj.; not -pxì, a suffix)."""
    return {
        anchor_of(macro)
        for macro in macros
        if macro.name == "Headword" and macro.parent is None and is_number_entry(macro)
    }


HEAD_GRAMMAR_PATTERN = re.compile(r"\\Grammar\{([^{}]*)\}")


def is_number_entry(entry: Macro) -> bool:
    """Whether a headword's first \\Grammar labels it num. and no affix."""
    match = HEAD_GRAMMAR_PATTERN.search(entry.arguments[-1].text)
    if match is None:
        return False
    labels = [label.strip() for label in match[1].split(",")]
    return labels[0] == "num." and not set(labels) & set(AFFIX_TYPES)


def ipa_words(ipa: str) -> Iterator[str]:
    """The words of an IPA spelling, split where a space is set: a space
    swallowed by a command does not split. The last word ends the spelling,
    though a control word closing it (\\textcorner, \\ae) takes the spaces
    after it."""
    start = None
    for token in IPA_TOKEN_PATTERN.finditer(ipa):
        if token.lastgroup == "boundary" and token[0].isspace():
            if start is not None:
                yield ipa[start : token.start()]
            start = None
        elif start is None:
            start = token.start()
    if start is not None:
        yield ipa[start:].rstrip()


def is_vowel(sound: str) -> bool:
    """A vowel or syllabic consonant, also under an accent: \\~{o}."""
    accented = re.fullmatch(r"\\[^A-Za-z]\{(.+)\}", sound)
    return sound in IPA_VOWELS or (accented is not None and accented.group(1) in IPA_VOWELS)


def ipa_shape_notices(macro: Macro, ipa: str, affix: bool) -> Iterator[tuple[Macro, str, str]]:
    """Unusual marks and vowels of one IPA spelling. An affix may have a
    syllable without a vowel."""
    said = f"\\{macro.name} {ipa.strip()!r}"
    marks = sorted(
        {ipa_sound(token) for token in IPA_TOKEN_PATTERN.finditer(ipa)} & set(UNUSUAL_MARKS)
    )
    if marks and ipa.strip() not in MARKED_PRONUNCIATIONS:
        yield macro, "unusual mark", f"{said} holds {', '.join(marks)}"
    if affix or ipa.strip() in VOWELLESS_WORDS:
        return
    for syllable, tokens in ipa_syllables(ipa):
        sounds = [sound for token in tokens if (sound := ipa_sound(token)) != r"\-"]
        if sounds and not any(is_vowel(sound) for sound in sounds):
            yield macro, "no vowel", f"{said}: the syllable {syllable!r} has no vowel"


def spelled_sounds(ipa: str) -> list[str]:
    """The sounds of an IPA spelling, for comparing with the word's spelling."""
    return [
        sound
        for token in IPA_TOKEN_PATTERN.finditer(ipa)
        if token.lastgroup not in ("boundary", "silent")
        and (sound := ipa_sound(token)) not in (r"\textcorner", r"\-")
    ]


def spelling_matches(
    spelling: str, sounds: list[str], table: dict[str, tuple[tuple[str, ...], ...]]
) -> bool:
    """Whether the spelling, unit by unit, can stand for the sounds. A letter
    written two or more times may stand for one long sound: saa, [sa:]. ng is
    always one unit: where Reef's n and g meet, a raised dot parts them."""
    longest = max(len(unit) for unit in table)

    @cache
    def matches(letter: int, sound: int) -> bool:
        if letter == len(spelling):
            return sound == len(sounds)
        rest = spelling[letter:]
        run = len(rest) - len(rest.lstrip(rest[0]))
        if run > 1:
            for sequence in table.get(spelling[letter], ()):
                long = sequence + (LENGTH,)
                if tuple(sounds[sound : sound + len(long)]) == long and matches(
                    letter + run, sound + len(long)
                ):
                    return True
        for length in range(min(longest, len(rest)), 1 if rest.startswith("ng") else 0, -1):
            for sequence in table.get(rest[:length], ()):
                if tuple(sounds[sound : sound + len(sequence)]) == sequence and matches(
                    letter + length, sound + len(sequence)
                ):
                    return True
        return False

    return matches(0, 0)


def spelling_as_ipa(spelling: str, table: dict[str, tuple[tuple[str, ...], ...]]) -> list[str]:
    """The spelling as IPA, longest unit first, each unit's first reading."""
    longest = max(len(unit) for unit in table)
    sounds: list[str] = []
    letter = 0
    while letter < len(spelling):
        for length in range(longest, 0, -1):
            unit = spelling[letter : letter + length]
            if unit in table:
                sounds.extend(table[unit][0])
                letter += length
                break
        else:
            sounds.append(spelling[letter])
            letter += 1
    return sounds


def spelling_notice(display: str, ipa: str, reef: bool) -> str | None:
    """Where no spelling of a display can stand for its IPA, the first
    difference between the closest spelling, as IPA, and the IPA."""
    table = REEF_SPELLING_SOUNDS if reef else SPELLING_SOUNDS
    sounds = spelled_sounds(ipa)
    spellings = sorted(
        "".join(letter for letter in form.replace("’", "'") if letter.isalpha() or letter in f"' {REEF_DOT}")
        for form in word_forms(display)
    )
    if not spellings or any(spelling_matches(spelling, sounds, table) for spelling in spellings):
        return None

    def difference(spelling: str) -> tuple[float, str, list[str]]:
        spelled = spelling_as_ipa(spelling, table)
        return -SequenceMatcher(None, spelled, sounds).ratio(), spelling, spelled

    _, spelling, spelled = min(difference(spelling) for spelling in spellings)
    for tag, first, last, start, end in SequenceMatcher(None, spelled, sounds).get_opcodes():
        if tag != "equal":
            return (
                f"{spelling!r} spelled as IPA is {''.join(spelled)!r}, its IPA "
                f"{ipa.strip()!r}: {''.join(spelled[first:last])!r} against "
                f"{''.join(sounds[start:end])!r}"
            )
    return None


def as_spelled(sound: str) -> str:
    """An IPA sound as the syllable notice compares it: \\uU as u, the
    reading spelling_as_ipa gives the letter."""
    return "u" if sound == FOREST_U else sound


def ipa_syllable_sounds(ipa: str) -> list[list[str]]:
    """The sounds of each syllable of one IPA word, split at its dots and its
    stress marks (ni"{}\\ae); \\uU read as u, as spelling_as_ipa reads the
    letter."""
    found: list[list[str]] = [[]]
    for token in IPA_TOKEN_PATTERN.finditer(ipa.strip()):
        if token.lastgroup == "boundary":
            if token[0] in '."':
                found.append([])
        elif token.lastgroup != "silent" and (sound := ipa_sound(token)) != r"\textcorner":
            found[-1].append(as_spelled(sound))
    return [sounds for sounds in found if sounds]


def syllable_notice(display: str, ipa: str) -> str | None:
    """Where a word of one piece has its IPA's syllable dots elsewhere than
    the syllable rule of the build's hyphenation (navi_hyphenation) breaks its
    spelling: the word, the rule's syllables and the IPA. A spelling whose
    sounds differ from the IPA's is the spelling notice's."""
    word = spelling(display)
    if not ONE_PIECE_PATTERN.fullmatch(word) or "-" in ipa or len(list(ipa_words(ipa))) != 1:
        return None
    rule = syllables(word)
    wanted = [
        [as_spelled(sound) for sound in spelling_as_ipa(syllable, SPELLING_SOUNDS)]
        for syllable in rule
    ]
    have = ipa_syllable_sounds(ipa)
    if wanted == have or list(chain(*wanted)) != list(chain(*have)):
        return None
    return f"{word!r}: the syllable rule breaks it {'.'.join(rule)}, its IPA {ipa.strip()!r} elsewhere"


def unlabelled_pronunciations(macros: list[Macro]) -> dict[int, list[Macro]]:
    """Each head's \\Pronunciation lines without a label, by the head's id."""
    found: dict[int, list[Macro]] = {}
    for macro in macros:
        if macro.name == "Pronunciation" and macro.option is None and macro.parent is not None and macro.arguments:
            found.setdefault(id(macro.parent), []).append(macro)
    return found


def spelled_by_another(display: str, said: list[Macro], reef: bool) -> bool:
    """Whether a later \\Pronunciation without a label spells a display out,
    where the first, the usual one, does not: tìng nari, usually tìn nari. A
    Reef form is said as its head, so its spelling is held against the Reef
    reading of each."""
    for pronunciation in said[1:]:
        written = pronunciation.arguments[-1]
        ipa: str | None = pronunciation.source[written.start : written.end]
        if reef:
            ipa = reef_ipa(ipa, display)
        if ipa is not None and spelling_notice(display, expand(ipa, reef=reef), reef) is None:
            return True
    return False


def ipa_notices(macros: list[Macro]) -> Iterator[tuple[Macro, str, str]]:
    """Notices on the IPA, each with its kind: stress, unusual marks, vowels,
    a spelling its IPA does not spell out, and a headword's or form's syllable
    dots against the hyphenation's syllables. A headword, form or variant is
    compared with its first \\Pronunciation, a \\Reef form with its own IPA;
    a spelling that a later \\Pronunciation without a label spells out, the
    usual one standing first, is no notice."""
    affixes = affix_entries(macros)
    said_of = unlabelled_pronunciations(macros)
    for macro in macros:
        if macro.name in ("Pronunciation", "Reef"):
            yield from ipa_shape_notices(
                macro, macro.arguments[-1].text, in_affix(macro, affixes)
            )

        reef = False
        if macro.name in ("Headword", FORM_MACRO):
            display, ipa = macro.arguments[1].text, main_ipa(macro.arguments[-1].text)
        elif macro.name in VARIANTS:
            display, ipa = macro.arguments[0].text, main_ipa(macro.arguments[1].text)
        elif macro.name == "Reef":
            display, ipa = macro.arguments[0].text, macro.arguments[1].text
            reef = True
        else:
            continue
        if ipa is None or not ipa.strip():
            continue
        message = spelling_notice(display, ipa, reef)
        head = macro.parent if reef and macro.option is None else macro
        if message is not None and not (
            head is not None and spelled_by_another(display, said_of.get(id(head), []), reef)
        ):
            yield macro, "spelling", f"\\{macro.name} {message}"
        if macro.name in ("Headword", FORM_MACRO):
            message = syllable_notice(display, ipa)
            if message is not None:
                yield macro, "syllables", f"\\{macro.name} {message}"


def check_heads(macros: list[Macro]) -> Iterator[tuple[Macro, str]]:
    """Pronunciations and dialect labels in the entry heads, and the head's
    layout (check_head_layout)."""
    pronounced: dict[Macro, Macro] = {}
    typed: dict[Macro, Macro] = {}
    previous_end: dict[Path, int] = {}
    affixes = affix_entries(macros)
    main_forest_ipa: dict[Path, str] = {}  # the head's first \Pronunciation's
    for macro in macros:
        if macro.name == "Grammar":
            entry = enclosing_headword(macro)
            if entry is not None and (
                in_head(macro) or (sense_grammar(macro) and enclosing_form(macro) is None)
            ):
                typed.setdefault(entry, macro)
        elif macro.name == "Pronunciation":
            yield from check_option(macro)
            yield from check_notation(macro)
            yield from check_ipa(macro, macro.arguments[0].text)
            yield from check_forest_u(macro, macro.arguments[0].text)
            forest_ipa = macro.arguments[0].text
            affix = in_affix(macro, affixes)
            yield from check_ipa_guards(
                macro, forest_ipa, "Forest", FOREST_SOUNDS, not affix, affix=affix
            )
            if not affix and macro.option != STRESS_UNKNOWN:
                yield from check_light_verb_stress(macro, forest_ipa)
            if not affix and forest_ipa.strip().startswith(".") | forest_ipa.strip().endswith("."):
                yield macro, (
                    f"\\Pronunciation {forest_ipa.strip()!r} is a fragment: a pronunciation, "
                    "a colloquial one too, says the whole word"
                )
            follows = previous_end.get(macro.path)
            adjacent = follows is not None and not macro.source[follows : macro.start].strip()
            if not adjacent:  # the first of the pronunciations standing together
                main_forest_ipa[macro.path] = forest_ipa
            if macro.option == COLLOQUIAL and not adjacent:
                yield macro, (
                    f"\\Pronunciation[{COLLOQUIAL}] must follow another \\Pronunciation"
                )
            previous_end[macro.path] = macro.end
            entry = enclosing_headword(macro)
            if entry is not None and in_head(macro) and not in_variant(macro):
                pronounced.setdefault(entry, macro)
        elif macro.name == "Reef":
            if not macro.arguments[0].text.strip():
                yield macro, "\\Reef has an empty word"
            yield from check_reef_notation(macro)
            if macro.option is None and macro.derived is None:
                continue
            yield from check_ipa(macro, macro.arguments[1].text)
            # A Reef form needs a stress where the Forest pronunciation before
            # it has one, and may have as many as it has.
            forest_ipa = main_forest_ipa.get(macro.path, "")
            affix = in_affix(macro, affixes)
            yield from check_ipa_guards(
                macro, macro.arguments[1].text, "Reef", REEF_SOUNDS,
                '"' in forest_ipa and not affix,
                most_primary_stresses(forest_ipa),
                affix,
            )
            yield from check_reef_ae(macro, macro.arguments[1].text)
            if said_alike(macro.arguments[1].text, forest_ipa):
                yield macro, (
                    f"\\Reef {macro.arguments[1].text.strip()!r} is said as the Forest "
                    "pronunciation before it; a Reef form shows how Reef differs: drop it"
                )
            if forest_ipa.count(INFIX_DOT) != macro.arguments[1].text.count(INFIX_DOT):
                yield macro, (
                    f"\\Reef {macro.arguments[1].text.strip()!r}: the Forest pronunciation "
                    f"{forest_ipa.strip()!r} marks its infix places with {INFIX_DOT}; mark them "
                    "in the Reef form too"
                )

    yield from check_affix_dots(macros, affixes)

    for macro in macros:
        if macro.name != "Headword":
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
        if word_type is None:
            yield macro, f"entry {anchor!r} has no \\Grammar"
    yield from check_head_layout(macros)


# What a head macro glued to the one before it prints with no space: another
# head macro, italics, or a tie in its place. A \Sense glued to its head is
# left to the macro, which sets what stands there.
GLUED_HEAD_PATTERN = re.compile(
    r"~|\\(?:" + "|".join(re.escape(name) for name in HEAD_MACROS + ("emph",)) + r")(?![A-Za-z])"
)


def check_head_layout(macros: list[Macro]) -> Iterator[tuple[Macro, str]]:
    """A headword's or form's head macros stand a space apart, its Reef form
    and \\Redirects before its word type."""
    typed: set[int] = set()  # heads whose \Grammar has been passed, by id
    for macro in macros:
        if macro.name not in HEAD_MACROS or macro.parent is None:
            continue
        if macro.parent.name not in ("Headword", FORM_MACRO) or macro.container is not macro.parent.arguments[-1]:
            continue
        if GLUED_HEAD_PATTERN.match(macro.source, macro.end):
            yield macro, (
                f"\\{macro.name} glued to what follows it in the head: it prints with no "
                "space; set one space"
            )
        if macro.name == "Grammar":
            typed.add(id(macro.parent))
        elif macro.name == "Reef" and id(macro.parent) in typed:
            yield macro, "\\Reef after the head's \\Grammar: a Reef form follows the pronunciation"
        elif macro.name == "Redirects" and id(macro.parent) in typed:
            yield macro, (
                "\\Redirects after the head's \\Grammar: it follows the pronunciations and Reef forms"
            )


NAVI_VOWELS = "aäeiìouù"
# A glottal stop between two vowels: Reef leaves it out between two different
# ones (fra'u: frau) and may leave it out between two identical ones (rä'ä,
# said [R\aeE."\optP\ae]).
STOP_BETWEEN_VOWELS_PATTERN = re.compile(rf"(?<=[{NAVI_VOWELS}])'(?=[{NAVI_VOWELS}])", re.IGNORECASE)
# Reef forms spelled otherwise than their head, by the Reef spelling: pe+ before
# 'e keeps both vowels (peeginùm).
REEF_SPELLED_OTHERWISE = {"peeginùm": "pekxinum"}
# A word that does not keep the lax ù of the word in its \Etymology: Dr.
# Frommer's list of u and ù (naviteri.org, 2023-07-23, "The complete u/ù
# list for Reef Na'vi") has mùnge, kämùnge, zamùnge and sämùnge, but
# muwìntxu. Reef has ù in open syllables that end no word too (2023-01-13),
# so its open syllable does not explain it. This word alone.
LAX_U_LOST = {"muwìntxu": "munge"}
# The letters a Reef spelling may write for its head's: the voiced stops for
# the ejectives, sh and ch for sy and tsy. Whether a Reef form writes them is
# read from its IPA, which its spelling spells.
REEF_LETTERS = (("tsy", "ch"), ("sy", "sh"), ("tx", "d"), ("kx", "g"), ("px", "b"))
# The Forest clusters Reef says as one sound, in one syllable: sy [S], tsy [tS].
REEF_CLUSTERS = ((("s", "j"), "[S]"), ((r"\t{ts}", "j"), r"[\t{tS}]"))
# The ejectives Reef voices where they start a syllable, and where they close
# one before a voiced one (atxkxe [ad."gE]).
REEF_VOICED = {"p": "b", "t": "d", "k": "g"}


def reef_letters(word: str) -> str:
    """A spelling, Forest's or Reef's, in the letters Reef writes: every
    ejective as its voiced stop, sy and tsy as sh and ch, in lower case; ù
    stays (a Forest spelling has none)."""
    word = word.lower()
    for forest, reef in REEF_LETTERS:
        word = word.replace(forest, reef)
    return word


def stray_reef_dot(word: str) -> str | None:
    """Where a Reef spelling has a raised dot elsewhere than between n and g."""
    if REEF_DOT not in re.sub(f"(?<=n){REEF_DOT}(?=g)", "", word.lower()):
        return None
    return f"has a raised dot ({REEF_DOT}) elsewhere than between n and g: it parts the two where they are no ng"


def reef_stop_spelling(head: str, reef: str) -> str | None:
    """How a Reef spelling differs from its head's otherwise than Reef
    writes it, or None: the two alike in reef_letters but for ù against u,
    a glottal stop between two vowels, which Reef leaves out between
    different ones (ù and u are two) and keeps, as it may say it, between
    identical ones, and a raised dot, which parts n and g only."""
    head, reef = reef_letters(head), reef_letters(reef)
    if (message := stray_reef_dot(reef)) is not None:
        return message
    reef = reef.replace(REEF_DOT, "")

    def vowel(letter: str) -> bool:
        return len(letter) == 1 and letter in NAVI_VOWELS

    at = 0
    for letter in head:
        before = reef[at - 1] if at else ""
        found = reef[at] if at < len(reef) else ""
        if letter == "'" and found != "'":
            after = found
            if vowel(before) and before == after:
                return (
                    f"leaves out the glottal stop between identical vowels ({before}'{after}): "
                    "Reef may say it, spell it and write \\optP"
                )
            if not (vowel(before) and vowel(after)):
                return "leaves out a glottal stop not between two vowels"
            continue
        if letter == "'" and vowel(before) and vowel(after := reef[at + 1 : at + 2]) and after != before:
            return f"keeps the glottal stop between different vowels ({before}'{after}): Reef leaves it out"
        if found != letter and not (letter == "u" and found == "ù"):
            return "is not spelled as its head: a Reef form differs in ù, d g b, sh, ch and the glottal stop between different vowels only"
        at += 1
    if at != len(reef):
        return "is not spelled as its head: a Reef form differs in ù, d g b, sh, ch and the glottal stop between different vowels only"
    return None


def lax_rimes(reef_ipa: str) -> set[tuple[str, ...]]:
    """The rimes of a Reef IPA's syllables with the lax U, the U read as u."""
    rimes: set[tuple[str, ...]] = set()
    for word in ipa_words(reef_ipa):
        for sounds in ipa_syllable_sounds(word):
            if "U" in sounds:
                rimes.add(("u", *sounds[sounds.index("U") + 1 :]))
    return rimes


def keeps_rime(forest_ipa: str, rimes: set[tuple[str, ...]]) -> bool:
    """Whether a Forest IPA has a syllable ending as one of the rimes."""
    return any(
        "u" in sounds and tuple(sounds[sounds.index("u") :]) in rimes
        for word in ipa_words(forest_ipa)
        for sounds in ipa_syllable_sounds(word)
    )


def stop_neighbours(ipa: str, stop: str = "P") -> Iterator[tuple[str, str] | None]:
    """For each glottal stop of an IPA (the plain one, or the pair \\optP),
    the two vowels of a word it stands between, starting a syllable or
    closing one, \\aeE read as \\ae; None where it stands elsewhere. The
    pseudo-vowels rr and ll are no vowels here."""
    vowels = [sound for sound in IPA_VOWELS if not sound.startswith(r"\s")]
    for word in ipa_words(ipa):
        sounds = ["", *(sound for syllable in ipa_syllable_sounds(word) for sound in syllable), ""]
        for index, sound in enumerate(sounds):
            if sound == stop:
                before, after = (
                    r"\ae" if vowel == REEF_AE else vowel for vowel in (sounds[index - 1], sounds[index + 1])
                )
                yield (before, after) if before in vowels and after in vowels else None


def stops_between_vowels(ipa: str, stop: str = "P") -> Iterator[bool]:
    """For each glottal stop of an IPA, whether it stands between two vowels
    of a word (stop_neighbours)."""
    return (pair is not None for pair in stop_neighbours(ipa, stop))


def said_otherwise_in_reef(ipa: str) -> list[str]:
    """What of an IPA Reef says otherwise, each named by Reef's sound: sy and
    tsy in a syllable, an ejective starting a syllable, and one closing a
    syllable before a voiced stop (in a Reef IPA, where the next is voiced);
    Forest's closed u, tense or lax in Reef, its unstressed ä, and a glottal
    stop between vowels, which Reef leaves out between different ones and
    may leave out between identical ones."""
    found: list[str] = []
    if FOREST_U in ipa:
        found.append("[u] or [U]")
    if any(stops_between_vowels(ipa)):
        found.append(f"no glottal stop between different vowels, {REEF_STOP} between identical ones")
    if any(stressed is False and PLAIN_AE_PATTERN.search(syllable) for syllable, stressed in stress_syllables(ipa)):
        found.append(f"{REEF_AE} unstressed")
    for word in ipa_words(ipa):
        syllables = ipa_syllable_sounds(word)
        for index, sounds in enumerate(syllables):
            said = [
                reef
                for cluster, reef in REEF_CLUSTERS
                if any(tuple(sounds[i : i + 2]) == cluster for i in range(len(sounds) - 1))
            ]
            if len(sounds) > 1 and sounds[0] in REEF_VOICED and sounds[1] == "'":
                said.append(f"[{REEF_VOICED[sounds[0]]}]")
            following = syllables[index + 1] if index + 1 < len(syllables) else [""]
            if len(sounds) > 2 and sounds[-1] == "'" and sounds[-2] in REEF_VOICED and following[0] in REEF_VOICED.values():
                said.append(f"[{REEF_VOICED[sounds[-2]]}]")
            found.extend(reef for reef in said if reef not in found)
    return found


def check_reef_forms(macros: list[Macro]) -> Iterator[tuple[Macro, str]]:
    """Where a head needs a Reef form of its own, and how a Reef form is
    spelled. A head (headword, form, variant) needs one where Reef says it
    otherwise: with a glottal stop between vowels; with sy or tsy in a
    syllable, an ejective starting one or
    closing one before such a one, a closed u or an unstressed ä; as the form or variant of a head
    with a lax ù, as a phrase on a word with a Reef form, or as a headword
    whose \\Etymology names a word with a lax ù, where its own pronunciation
    keeps that syllable. Such a one's Reef form has the lax U too. A Reef
    form is spelled as Reef says it (or, its IPA derived, as a later
    \\Pronunciation without a label has its head), its head's
    letters but for ù, d g b, sh and ch, a raised dot between n and g where
    they are two sounds, and keeps no glottal stop between
    different vowels; one between identical vowels, which Reef may leave
    out, stays, \\optP in the IPA."""
    heads = [macro for macro in macros if macro.name in ("Headword", FORM_MACRO, *VARIANTS)]
    reef_of: dict[int, Macro] = {}
    said_of = unlabelled_pronunciations(macros)
    for macro in macros:
        if macro.name == "Reef" and macro.parent is not None:
            reef_of.setdefault(id(macro.parent), macro)
    by_anchor: dict[str, Macro] = {}
    by_spelling: dict[str, Macro] = {}
    for head in heads:
        if head.name not in VARIANTS:
            by_anchor.setdefault(anchor_of(head), head)
        display, _ = head_display_and_ipa(head)
        if id(head) in reef_of and " " not in spelling(display):
            by_spelling.setdefault(spelling(display), head)
    etymons: dict[int, list[Macro]] = defaultdict(list)
    for macro in macros:
        if (
            macro.name == "N!"
            and macro.parent is not None
            and macro.parent.name == "Etymology"
            and macro.parent.parent is not None
            and macro.parent.parent.name == "Headword"
            and anchor_of(macro) in by_anchor
        ):
            etymons[id(macro.parent.parent)].append(by_anchor[anchor_of(macro)])

    def rimes_of(head: Macro | None) -> set[tuple[str, ...]]:
        reef = reef_of.get(id(head)) if head is not None else None
        return lax_rimes(reef.arguments[1].text) if reef is not None else set()

    def lax_source(head: Macro, word: str, ipa: str) -> str | None:
        """What a head has its lax ù from, where its pronunciation keeps it:
        its head, a word of its phrase, or a word in its \\Etymology."""
        if head.name == FORM_MACRO:
            base = enclosing_headword(head)
        else:
            base = head.parent if head.name in VARIANTS else None
        if base is not None and keeps_rime(ipa, rimes_of(base)):
            return f"its head {spelling(head_display_and_ipa(base)[0])!r}"
        for part in word.split() if " " in word else ():
            if rimes_of(by_spelling.get(part)):
                return f"{part!r}, a word of the phrase"
        for etymon in etymons.get(id(head), []):
            if LAX_U_LOST.get(word) == anchor_of(etymon):
                continue
            if keeps_rime(ipa, rimes_of(etymon)):
                return f"{anchor_of(etymon)!r} in its \\Etymology"
        return None

    for head in heads:
        display, ipa = head_display_and_ipa(head)
        word = spelling(display)
        reef = reef_of.get(id(head))
        source = lax_source(head, word, ipa) if (ipa or "").strip() else None
        if reef is not None:
            reef_word = spelling(reef.arguments[0].text)
            reef_ipa = reef.arguments[1].text
            if (
                differs := reef_stop_spelling(word, REEF_SPELLED_OTHERWISE.get(reef_word, reef_word))
            ) is not None:
                yield reef, f"\\Reef {reef_word!r} of {word!r} {differs}"
            elif (message := spelling_notice(reef.arguments[0].text, reef_ipa, True)) is not None and not (
                reef.option is None and spelled_by_another(reef.arguments[0].text, said_of.get(id(head), []), True)
            ):
                yield reef, f"\\Reef {message}: a Reef form is spelled as Reef says it"
            for said in said_otherwise_in_reef(reef_ipa):
                if said.startswith(REEF_AE):
                    continue  # check_reef_ae reports it
                yield reef, (
                    f"\\Reef {reef_ipa.strip()!r} keeps a Forest sound: Reef says it {said}"
                )
            if not all(pair is not None and pair[0] == pair[1] for pair in stop_neighbours(reef_ipa, REEF_STOP)):
                yield reef, (
                    f"\\Reef {reef_ipa.strip()!r} has {REEF_STOP} elsewhere than between two identical "
                    "vowels: Reef may leave out a glottal stop only there, and always leaves out one "
                    "between different vowels (rr and ll are no vowels)"
                )
            if source is not None and not lax_rimes(reef_ipa):
                yield reef, (
                    f"\\Reef {reef_ipa.strip()!r} has no lax U: {word!r} keeps the lax ù of {source}"
                )
        elif source is not None:
            yield head, (
                f"\\{head.name} {word!r} keeps the lax ù of {source} and has no \\Reef: "
                "give its own"
            )
        elif STOP_BETWEEN_VOWELS_PATTERN.search(word):
            yield head, (
                f"\\{head.name} {word!r} has a glottal stop between vowels and no \\Reef: Reef "
                "leaves it out between different vowels and may between identical ones; give its "
                "Reef form"
            )
        elif (ipa or "").strip() and (said := said_otherwise_in_reef(ipa)):
            yield head, (
                f"\\{head.name} {word!r} has no \\Reef: Reef says it otherwise, with "
                f"{' and '.join(said)}; give its Reef form"
            )


def said_alike(first: str, second: str) -> bool:
    """Whether two IPA spellings write the same, but for spaces and {}."""
    def plain(ipa: str) -> str:
        return " ".join(ipa.replace("{}", "").split())

    return plain(first) == plain(second)


def head_display_and_ipa(macro: Macro) -> tuple[str, str | None] | None:
    """A head's display and its first pronunciation: a headword's, a form's,
    a variant's own (None for a variant said as its head), a Reef form's."""
    if macro.name in ("Headword", FORM_MACRO):
        return macro.arguments[1].text, main_ipa(macro.arguments[-1].text)
    if macro.name in VARIANTS:
        return macro.arguments[0].text, main_ipa(macro.arguments[1].text)
    if macro.name == "Reef":
        return macro.arguments[0].text, macro.arguments[1].text
    return None


def check_affix_dots(macros: list[Macro], affixes: set[str]) -> Iterator[tuple[Macro, str]]:
    """A prefix's IPA ends with the dot that joins it to the word, a suffix's
    that makes a syllable starts with one: fI.mE., .tu. A consonant suffix
    (-l) joins the syllable before it and has none. Read from the display of
    the headword or variant: a- is a prefix, its variant -a a suffix."""
    for macro in macros:
        if macro.name == "Headword":
            if anchor_of(macro) not in affixes:
                continue
        elif macro.name not in VARIANTS or not in_affix(macro, affixes):
            continue
        found = head_display_and_ipa(macro)
        if found is None or found[1] is None:
            continue
        shown, ipa = spelling(found[0]), found[1].strip()
        prefix = shown.endswith(("-", "+")) and not shown.startswith("-")
        suffix = shown.startswith("-") and not shown.endswith(("-", "+"))
        syllabic = any(
            is_vowel(ipa_sound(token))
            for token in IPA_TOKEN_PATTERN.finditer(ipa)
            if token.lastgroup not in ("boundary", "silent")
        )
        if prefix and syllabic and not ipa.endswith("."):
            yield macro, f"prefix {shown!r}: its IPA {ipa!r} must end with the dot that joins it to the word; add it"
        elif suffix and syllabic and not ipa.startswith("."):
            yield macro, f"suffix {shown!r}: its IPA {ipa!r} must start with the dot of the syllable it makes; add it"


# A display that stands for several spellings: alternatives, optional letters,
# infix brackets.
ALTERNATIVES_PATTERN = re.compile(r"[/()<>‹›]|\\slash(?![A-Za-z])")
# \cp{..} round a syllable, which may hold one level of braces.
COLOUR_PATTERN = re.compile(r"\\cp\s*\{((?:[^{}]|\{[^{}]*\})*)\}")


def display_words(display: str) -> list[list[tuple[str, bool]]] | None:
    """A display's words, each as its runs of letters and whether \\cp
    colours them; None for a display that stands for several spellings."""
    if ALTERNATIVES_PATTERN.search(display):
        return None
    text = spelling(COLOUR_PATTERN.sub("\x01\\1\x02", display))
    words = []
    for word in text.split():
        runs = [
            (letters, coloured == "\x01")
            for coloured, letters in re.findall("(\x01?)([^\x01\x02]*)\x02?", word)
            if letters
        ]
        words.append(runs)
    return words


def ipa_word_syllables(word: str) -> list[tuple[list[str], int]]:
    """Each syllable of one IPA word: its sounds as the spelling stands for
    them (no \\textcorner) and its stress, 1 primary, 2 secondary, 0 none."""
    found: list[tuple[list[str], int]] = []
    sounds: list[str] = []
    marks = stress = 0
    for token in IPA_TOKEN_PATTERN.finditer(word):
        if token.lastgroup == "boundary":
            if sounds:
                found.append((sounds, stress))
                sounds, marks = [], 0
            marks += token[0] == '"'
        elif token.lastgroup != "silent" and (sound := ipa_sound(token)) not in (r"\textcorner", r"\-"):
            if not sounds:
                stress, marks = min(marks, 2), 0
            sounds.append(sound)
    if sounds:
        found.append((sounds, stress))
    return found


def colour_message(display: str, ipa: str, reef: bool) -> str | None:
    """Where a display's colour (\\cp) is not the syllable its IPA stresses,
    word by word: a word of two syllables or more colours its primary
    stress, whole, as the IPA divides it, and nothing else; a display of one
    word of one syllable has no colour, a phrase's word of one syllable is
    coloured whole where its IPA stresses it ('en si)."""
    words = display_words(display)
    said = list(ipa_words(ipa))
    if words is None or len(words) != len(said):
        return None
    table = REEF_SPELLING_SOUNDS if reef else SPELLING_SOUNDS

    def letters(text: str) -> str:
        """The letters spelling_matches reads: the apostrophe and Reef's
        raised dot kept, marks dropped."""
        return "".join(
            letter for letter in text.casefold().replace("’", "'") if letter.isalpha() or letter in f"'{REEF_DOT}"
        )

    for runs, ipa_word in zip(words, said):
        parts = ipa_word_syllables(ipa_word)
        word = "".join(text for text, _ in runs)
        if len(parts) == 1:
            coloured_whole = runs == [(word, True)]
            if len(words) == 1 and any(colour for _, colour in runs):
                return f"{word!r} is a word of one syllable: its stress is clear; drop the \\cp"
            if len(words) > 1 and (parts[0][1] == 1) != coloured_whole:
                return (
                    f"{word!r}, a word of one syllable in a phrase, is coloured whole exactly "
                    f"where its IPA {ipa.strip()!r} stresses it"
                )
            continue
        if not spelling_matches(letters(word), list(chain(*(s for s, _ in parts))), table):
            continue
        stressed = [index for index, (_, stress) in enumerate(parts) if stress == 1]
        coloured = [index for index, (_, colour) in enumerate(runs) if colour]
        if len(stressed) > 1:
            continue  # a word of two primary stresses (TWO_STRESS_WORDS)
        if not stressed and not coloured:
            continue
        if not coloured:
            return f"{word!r} is stressed in its IPA {ipa.strip()!r} and not coloured: \\cp the stressed syllable"
        if not stressed:
            return f"{word!r} colours a syllable its IPA {ipa.strip()!r} does not stress"
        before = letters("".join(text for text, _ in runs[: coloured[0]]))
        inside = letters(runs[coloured[0]][0])
        sounds_before = list(chain(*(s for s, _ in parts[: stressed[0]])))
        if (
            len(coloured) > 1
            or REEF_DOT in inside  # between two syllables, in neither
            or not spelling_matches(before, sounds_before, table)
            or not spelling_matches(inside, parts[stressed[0]][0], table)
        ):
            return (
                f"{word!r} colours {', '.join(repr(runs[i][0]) for i in coloured)}; its IPA "
                f"{ipa.strip()!r} stresses the syllable {''.join(parts[stressed[0]][0])!r}: "
                "colour that syllable, whole"
            )
    return None


def check_stress_colour(macros: list[Macro]) -> Iterator[tuple[Macro, str]]:
    """The colour of a headword's, form's, variant's or Reef form's display
    against its own first pronunciation (colour_message). A variant said as
    its head is read against the head's, where it is spelled alike."""
    for macro in macros:
        found = head_display_and_ipa(macro)
        if found is None:
            continue
        display, ipa = found
        if macro.name in VARIANTS and not (ipa or "").strip():
            ipa = head_ipa_if_alike(macro, display)
        if ipa is None or not ipa.strip():
            continue
        message = colour_message(display, ipa, macro.name == "Reef")
        if message is not None:
            yield macro, f"\\{macro.name} {display.strip()!r}: {message}"


def head_ipa_if_alike(variant: Macro, display: str) -> str | None:
    """The first pronunciation of the headword or form a variant said as its
    head stands in, where the two are spelled alike (case aside)."""
    head = enclosing_form(variant) or enclosing_headword(variant)
    said = head_display_and_ipa(head) if head is not None else None
    if said is None or spelling(said[0]).casefold() != spelling(display).casefold():
        return None
    return said[1]


def check_label_list(
    macro: Macro, allowed: tuple[str, ...], text: str | None = None
) -> Iterator[tuple[Macro, str]]:
    """Comma-separated labels, each from its list, once, in the list's order."""
    if text is None:
        text = macro.arguments[0].text
    labels = [label.strip() for label in text.split(",")]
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


def check_infix_positions(
    macro: Macro, ipa: str | None, reef: str | None = None
) -> Iterator[tuple[Macro, str]]:
    """\\InfixPositions names two syllables, the syllables the * stand in in
    the entry's first \\Pronunciation and in its \\Reef (a verb of one word)."""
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
    wanted = sorted({int(match.group("first")), int(match.group("second"))})
    if wanted == infix_rule(ipa) and dotted_syllables(ipa) == wanted:
        yield macro, (
            f"\\InfixPositions {positions} names the last two syllables (or the one), which the "
            "rule gives a verb anyway: drop it"
        )
    for name, spelled in (("first \\Pronunciation", ipa), ("\\Reef", reef)):
        if spelled is None:
            continue
        # a verb of several words counts the positions in the word holding them
        dotted = [syllable for syllable, _ in infix_dots(infix_word(spelled))]
        if dotted != wanted:
            yield macro, (
                f"\\InfixPositions {positions} names the syllables {wanted}, the entry's "
                f"{name} {spelled.strip()!r} has its {INFIX_DOT} in {dotted}"
            )


def infix_word(ipa: str) -> str:
    """The word of an IPA spelling that holds its infix dots, its verb in a
    phrase ("PEn s*i), or the whole spelling."""
    holding = [word for word in ipa_words(ipa) if INFIX_DOT in word]
    return holding[0] if len(holding) == 1 else ipa


def dotted_syllables(ipa: str) -> list[int]:
    """The syllables of the infix word that hold a dot, counted in it."""
    return sorted({syllable for syllable, _ in infix_dots(infix_word(ipa))})


def infix_rule(ipa: str) -> list[int]:
    """Where a verb takes its infixes by the rule: its last two syllables, or
    its one (counted in the word that holds them)."""
    count = len(list(ipa_syllables(infix_word(ipa))))
    return [1] if count < 2 else [count - 1, count]


def infix_dots(ipa: str) -> list[tuple[int, bool]]:
    """Each infix dot of an IPA spelling: the number of the syllable it stands
    in (counted across the words) and whether it stands right before the
    syllable's nucleus, no vowel before it in the syllable."""
    dots: list[tuple[int, bool]] = []
    syllable = 1
    sounds: list[str] = []  # the sounds of the current syllable so far
    tokens = list(IPA_TOKEN_PATTERN.finditer(ipa.strip()))
    for index, token in enumerate(tokens):
        if token.lastgroup == "boundary":
            if sounds:
                syllable += 1
            sounds = []
        elif token[0] == INFIX_DOT:
            following = next(
                (ipa_sound(t) for t in tokens[index + 1 :] if t.lastgroup != "silent"), ""
            )
            dots.append((syllable, is_vowel(following) and not any(map(is_vowel, sounds))))
        elif token.lastgroup != "silent":
            sounds.append(ipa_sound(token))
    return dots


def check_infix_dots(macro: Macro, ipa: str) -> Iterator[tuple[Macro, str]]:
    """An infix dot stands right before the nucleus of its syllable; the IPA
    takes * for it, not $\\cdot$."""
    if "\\cdot" in ipa:
        yield macro, f"\\{macro.name} {ipa.strip()!r}: write an infix's place as {INFIX_DOT}"
    if ipa.strip() in IRREGULAR_INFIXES:
        return
    for syllable, before_nucleus in infix_dots(ipa):
        if not before_nucleus:
            yield macro, (
                f"\\{macro.name} {ipa.strip()!r}: the {INFIX_DOT} in syllable {syllable} must "
                "stand right before the syllable's nucleus"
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
    # each headword's and form's first pronunciation and Reef form in its
    # head, whether a word type is a verb's, and whether it has positions
    first_ipa: dict[Macro, str] = {}
    first_reef: dict[Macro, str] = {}
    verbs: set[Macro] = set()
    positioned: set[Macro] = set()
    # every Forest pronunciation of a headword's head, a variant's too, but
    # those of a form already holding an infix (perf, pej, ..)
    head_ipa: dict[Macro, list[Macro]] = {}
    for macro in macros:
        entry = enclosing_form(macro) or enclosing_headword(macro)
        if (
            macro.name == "Pronunciation"
            and enclosing_headword(macro) is not None
            and in_head(macro)
            and not (
                (variant := enclosing_variant(macro)) is not None
                and INFIXED_FORM_LABELS & set(variant_labels(variant).split(", "))
            )
        ):
            head_ipa.setdefault(enclosing_headword(macro), []).append(macro)
        if macro.name in ("Pronunciation", "Reef") and not in_variant(macro):
            heads = first_ipa if macro.name == "Pronunciation" else first_reef
            if enclosing_headword(macro) is not None and in_head(macro):
                heads.setdefault(enclosing_headword(macro), macro.arguments[-1].text)
            form = enclosing_form(macro)
            if form is not None and enclosing_part(macro) is None:
                heads.setdefault(form, macro.arguments[-1].text)
        elif macro.name == "Grammar" and entry is not None and not in_derivative(macro):
            if VERB_TYPES & {label.strip() for label in macro.arguments[0].text.split(",")}:
                verbs.add(entry)
        elif macro.name == "InfixPositions" and entry is not None:
            positioned.add(entry)
    affixes = affix_entries(macros)
    for entry in sorted(verbs, key=lambda m: (str(m.path), m.start)):
        ipa = first_ipa.get(entry)
        if ipa is None or anchor_of(entry) in affixes:
            continue
        dotted = dotted_syllables(ipa)
        if not dotted:
            yield entry, (
                f"verb {anchor_of(entry)!r}: its \\Pronunciation {ipa.strip()!r} marks no infix "
                f"place; mark them with {INFIX_DOT}"
            )
        elif entry not in positioned and ipa.strip() not in IRREGULAR_INFIXES:
            rule = infix_rule(ipa)
            if dotted != rule:
                yield entry, (
                    f"verb {anchor_of(entry)!r} with {INFIX_DOT} in its \\Pronunciation {ipa.strip()!r} "
                    f"takes its infixes in the syllables {dotted}, not the last two {rule}: name them "
                    "in \\InfixPositions"
                )
            reef = first_reef.get(entry)
            if reef is not None and dotted_syllables(reef) != dotted:
                yield entry, (
                    f"verb {anchor_of(entry)!r}: its \\Reef {reef.strip()!r} has its {INFIX_DOT} in "
                    f"{dotted_syllables(reef)}, its \\Pronunciation in {dotted}"
                )
        if dotted:
            for other in head_ipa.get(entry, []):
                spelled = other.arguments[-1].text
                if spelled.count(INFIX_DOT) != ipa.count(INFIX_DOT):
                    yield other, (
                        f"verb {anchor_of(entry)!r}: {spelled.strip()!r} marks "
                        f"{spelled.count(INFIX_DOT)} infix places, its first \\Pronunciation "
                        f"{ipa.strip()!r} {ipa.count(INFIX_DOT)}; every pronunciation of the word marks them"
                    )

    for macro in macros:
        if macro.name in ("Grammar", "Category") and macro.source.startswith(".", macro.end):
            yield macro, (
                f"\\{macro.name} followed by a period: a head no gloss follows closes "
                "itself; drop the period"
            )
        if macro.name in ("Pronunciation", "Reef"):
            yield from check_infix_dots(macro, macro.arguments[-1].text)
        if macro.name == "Grammar":
            yield from check_label_list(macro, GRAMMAR)
        elif macro.name == "Category":
            yield from check_label_list(macro, CATEGORIES)
            before = macro.source[: macro.start].rstrip()
            opens = macro.container is not None and not macro.source[
                macro.container.start : macro.start
            ].strip()
            opens_part = opens and (
                macro.parent.name == "Sense" or in_label(macro)
            )
            # in the head after the word type; in a part, a gloss, a
            # translation or a label anywhere
            in_text = enclosing_part(macro) is not None or in_gloss(macro)
            if (macro.path, len(before)) not in grammar_ends and not opens_part and not in_text:
                yield macro, "\\Category must come directly after \\Grammar"
        elif macro.name == "InfixPositions":
            entry = enclosing_form(macro) or enclosing_headword(macro)
            yield from check_infix_positions(
                macro,
                first_ipa.get(entry) if entry is not None else None,
                first_reef.get(entry) if entry is not None else None,
            )
        if macro.name in ("Pronunciation", "Reef", "Grammar"):
            text = hand_written_label(macro)
            if text is not None:
                place = "word type" if macro.name == "Grammar" else "pronunciation"
                yield macro, (
                    f"hand-written label {text!r} after the {place} must be "
                    "\\Grammar, \\Category or \\InfixPositions"
                )


# The one verb typed v.: the auxiliary, its forms too; every other verb says
# vtr. or vin.
PLAIN_VERB = "si"
# The Human figures and zero, numbers that are no adjective: num. alone. Every
# other cardinal is num., adj., a fraction num., n.
BARE_NUMBERS = ("'eyt", "nayn", "kew")
# The word types of an affix headword, which says whether it is productive.
AFFIX_WORD_TYPES = {"pref.", "suf.", "inf.", "circumfix"}
PRODUCTIVITY_LABELS = {"prod.", "unprod."}
# The categories under which a scientific name stands.
SPECIES_CATEGORIES = {"flora", "fauna", "funga"}
# The categories of a name, which is written with a capital.
NAME_CATEGORIES = {"name", "male name", "female name", "family name", "clan name"}
# A language's name has a capital too, but a gloss, not the name itself.
LANGUAGE_NAME = "language name"
# A category's row said in words, matched anywhere in a gloss, a note or a
# use label: beautiful \Note{inner beauty, only for people}; ohe, I (1st
# person singular; deferential or ceremonial).
CATEGORY_PHRASES = {
    "not for people": "nfp.",
    "only for people": "ofp.",
    "deferential": "hon.",
    "ceremonial form": "hon.",
    "in honorific language": "hon.",
}
# Words that say a category only as a note's whole item: \Note{astronomical},
# not \Use[of astronomical bodies rising], which says what the subject is;
# mil., an abbreviation no list holds.
CATEGORY_ITEMS = {"astronomical": "astr.", "mil.": "military"}


def label_list(macro: Macro) -> list[str]:
    """The comma list of labels a \\Grammar or \\Category holds."""
    return [item.strip() for item in macro.arguments[0].text.split(",") if item.strip()]


def check_label_families(macros: list[Macro]) -> Iterator[tuple[Macro, str]]:
    """Word types and categories that keep a family together: v. on si alone,
    num. alone on the Human figures alone, a scientific name under flora,
    fauna or funga; no label said in words, no name in lower case; no
    headword built as forms are, unless ruled a stay."""
    yield from labels_in_words(macros)
    yield from lower_case_names(macros)
    yield from unmarked_affixes(macros)
    yield from headwords_like_forms(macros)
    categories: defaultdict[Macro, set[str]] = defaultdict(set)
    for macro in macros:
        if macro.name == "Category" and macro.parent is not None:
            categories[macro.parent].update(label_list(macro))
    for macro in macros:
        if macro.name == "Grammar" and not in_gloss(macro):
            entry = enclosing_form(macro) or enclosing_headword(macro)
            if entry is None:
                continue
            types = label_list(macro)
            headword = enclosing_headword(macro)
            if "v." in types and (headword is None or anchor_of(headword) != PLAIN_VERB):
                yield macro, (
                    f"{anchor_of(entry)!r} typed v.: only the auxiliary {PLAIN_VERB} is; "
                    "write vtr. or vin."
                )
            if types == ["num."] and anchor_of(entry) not in BARE_NUMBERS:
                yield macro, (
                    f"{anchor_of(entry)!r} typed num. alone: a cardinal is num., adj., a fraction "
                    f"num., n.; num. alone only on {', '.join(BARE_NUMBERS)}"
                )
            if types == ["ord. num."]:
                yield macro, f"{anchor_of(entry)!r} typed ord. num. alone: an ordinal is ord. num., adj."
        elif macro.name == "Scientific" and not in_gloss(macro):
            labelled = False
            parent = macro.parent
            while parent is not None and not labelled:
                labels = set(categories[parent])
                if parent.name in LABELLED and parent.option:
                    labels.update(item.strip() for item in parent.option.split(","))
                labelled = bool(labels & SPECIES_CATEGORIES)
                parent = parent.parent
            if not labelled:
                entry = enclosing_form(macro) or enclosing_headword(macro)
                name = anchor_of(entry) if entry is not None else "?"
                yield macro, (
                    f"scientific name in {name!r} without flora, fauna or funga: give the "
                    "category to its entry, sense or use"
                )


def unmarked_affixes(macros: list[Macro]) -> Iterator[tuple[Macro, str]]:
    """An affix headword that says nowhere whether it is productive: prod. or
    unprod. in its head, a sense or a use label (nì-: one per use)."""
    affixes: dict[Macro, bool] = {}
    for macro in macros:
        headword = enclosing_headword(macro)
        if headword is None or enclosing_form(macro) is not None or in_gloss(macro):
            continue
        if macro.name == "Grammar" and AFFIX_WORD_TYPES & set(label_list(macro)):
            affixes.setdefault(headword, False)
        if macro.name == "Category":
            items = set(label_list(macro))
        elif macro.name in LABELLED and macro.option:
            items = {item.strip() for item in macro.option.split(",")}
        else:
            continue
        if items & PRODUCTIVITY_LABELS:
            affixes[headword] = True
    for headword, marked in affixes.items():
        if not marked:
            yield headword, (
                f"affix {anchor_of(headword)!r} carries neither prod. nor unprod.: give it one, "
                "in its head, or in each sense or use where it differs"
            )


def label_in_words(text: str, use_label: bool) -> tuple[str, str] | None:
    """The listed label a note or a use label says in words, with the macro
    that writes it (Grammar or Category), if any. A use label may hold
    categories plainly (\\Use[flora]); only their rows in words count there."""
    lowered = text.lower()
    for words, label in CATEGORY_PHRASES.items():
        if words in lowered:
            return "Category", label
    if use_label:
        return None
    for item in re.split(r"[,;]", text):
        item = item.strip()
        if item in CATEGORY_ITEMS:
            return "Category", CATEGORY_ITEMS[item]
        if item in CATEGORIES:
            return "Category", item
        if item in GRAMMAR:
            return "Grammar", item
    return None


def labels_in_words(macros: list[Macro]) -> Iterator[tuple[Macro, str]]:
    """A label said in words in a note, a use label, a derivative's gloss or
    a sense's (its phrases only: a gloss may well say the word slang)."""
    children = children_of(macros)
    for macro in macros:
        if macro.name == "Sense":
            text = sense_gloss(macro, children[macro])
            said, where = label_in_words(text, use_label=True), f"the gloss {text!r}"
        elif macro.name == "Note":
            said, text = label_in_words(macro.arguments[0].text, use_label=False), macro.arguments[0].text.strip()
            where = f"\\Note{{{text}}}"
        elif macro.name in LABELLED and macro.option:
            said, where = label_in_words(macro.option, use_label=True), f"\\{macro.name}[{macro.option}]"
        elif macro.name == "Derivative":
            # a derivative's gloss writes a label as its head does: sad (\Category{nfp.})
            said, where = label_in_words(macro.arguments[2].text, use_label=True), f"\\Derivative{{{anchor_of(macro)}}}"
        else:
            continue
        if said is not None:
            name, label = said
            yield macro, f"{where} says the label {label!r}: write \\{name}{{{label}}}"


def lower_case_names(macros: list[Macro]) -> Iterator[tuple[Macro, str]]:
    """A headword or form with a name category written in lower case, or with
    a language's, in its head or a sense (Na'vi, the people and the language);
    another name in a sense may be a common word's (seze, a flower)."""
    for macro in macros:
        head = macro.parent
        if (
            macro.name == "Category"
            and head is not None
            and head.name == "Sense"
            and LANGUAGE_NAME in label_list(macro)
        ):
            head = head.parent
        if (
            macro.name == "Category"
            and head is not None
            and head.name in DERIVED_ANCHOR
            and set(label_list(macro)) & (NAME_CATEGORIES | {LANGUAGE_NAME})
        ):
            letters = [char for char in spelling(display_of(head)) if char.isalpha()]
            if letters and letters[0].islower():
                yield macro, f"{anchor_of(head)!r} carries a name category but is written in lower case"


def affix_form_types(macros: list[Macro]) -> Iterator[tuple[Macro, str, str]]:
    """A form whose word type is not the one two thirds or more of its affix's
    forms have, three forms or more (fì- builds time words and pronouns
    alike: no family)."""
    by_affix: defaultdict[str, list[tuple[Macro, str]]] = defaultdict(list)
    typed: set[Macro] = set()
    for macro in macros:
        form = macro.parent
        if macro.name == "Grammar" and form is not None and form.name == FORM_MACRO and form not in typed:
            typed.add(form)
            by_affix[form.arguments[2].text.strip()].append((form, ", ".join(label_list(macro))))
    for affix, forms in by_affix.items():
        usual, count = Counter(types for _, types in forms).most_common(1)[0]
        if len(forms) < 3 or count * 3 < len(forms) * 2:
            continue
        for form, types in forms:
            if types != usual:
                yield form, "forms typed unlike their affix", (
                    f"form {anchor_of(form)!r} of {affix} typed {types}: {count} of its "
                    f"{len(forms)} forms are {usual}"
                )


def headwords_like_forms(macros: list[Macro]) -> Iterator[tuple[Macro, str]]:
    """A headword whose \\Etymology is one word and affixes that each build
    forms elsewhere and are productive on the whole (\\Category{prod.}, or an
    infix), not one the owner has ruled a headword (FORM_STAYS): an error, to
    be written a form of that word or recorded a stay."""
    children = children_of(macros)
    affixes = affix_entries(macros)
    # affixes labelled productive on the whole, in their head (an infix is)
    productive = {
        anchor_of(macro.parent) for macro in macros
        if macro.name == "Category" and macro.parent is not None
        and macro.parent.name == "Headword" and "prod." in label_list(macro)
    }
    building: set[str] = set()
    for macro in macros:
        if macro.name == FORM_MACRO:
            building |= {
                anchor_of(child) for child in children[macro]
                if child.name == "N!" and child.container is macro.arguments[2]
            }
    for macro in macros:
        if macro.name != "Etymology":
            continue
        entry = macro.parent
        if entry is None or entry.name != "Headword" or anchor_of(entry) in FORM_STAYS:
            continue
        parts = [anchor_of(child) for child in children[macro] if child.name == "N!"]
        words = [part for part in parts if part not in affixes]
        marks = [part for part in parts if part in affixes]
        if len(words) == 1 and marks and all(
            mark in building and (mark in productive or mark.startswith("<")) for mark in marks
        ):
            yield entry, (
                f"headword {anchor_of(entry)!r} is {words[0]!r} with {', '.join(marks)}, "
                f"which build forms: a form of {words[0]!r}, or a ruled stay in FORM_STAYS"
            )


def label_notices(macros: list[Macro]) -> Iterator[tuple[Macro, str, str]]:
    """The notices on labels: a form typed unlike its affix's family."""
    yield from affix_form_types(macros)


# One thing said one way across like entries (the wording rulings): spellings,
# abbreviations, use labels and the shape of a gloss, in English text only.
BRITISH_SPELLINGS = {
    "grey": "gray", "pretence": "pretense", "specialise": "specialize", "specialises": "specializes",
    "specialised": "specialized", "travelling": "traveling", "traveller": "traveler",
    "travellers": "travelers", "dialogues": "dialogs", "likeable": "likable", "axe": "ax",
    "specialising": "specializing",
}
# The losing spelling of a name, and the ruled one; Na'vi keeps its own (the
# clan is the Omatikaya in English too, never Omaticaya).
NAME_SPELLINGS = {
    "Sky People": "Skypeople", "skypeople": "Skypeople", "Sky Person": "Skyperson",
    "skyperson": "Skyperson", "Omaticaya": "\\N{Omatikaya}",
}
WORDING_WORD_PATTERN = re.compile(
    r"\b(" + "|".join(sorted(BRITISH_SPELLINGS | NAME_SPELLINGS, key=len, reverse=True)) + r")\b"
)
# A form ruled out wherever English text holds it, and what to write.
WORDING_PATTERNS = (
    (re.compile(r"pseudo(?:\\hyp\{\}|-)vowel"), "pseudovowel"),
    (re.compile(r"\bi\.e\.,"), "i.e. without a comma"),
    (re.compile(r"\be\.g\.[,:]"), "e.g. and a space"),
    (re.compile(r"\bpron\.s?"), "pn. (pn.s), the dictionary's abbreviation"),
    (re.compile(r"\\emph\{(?:on|to) (?:nouns|verbs|adjectives|adverbs|pronouns)\b"), "the word types abbreviated: on n.s, v.s, adj.s, pn.s"),
)
# A use label's losing form, and the family's ruled one.
LOSING_LABELS = {
    "idioms": "idiom", "idiomatic use": "idiom", "idiomatic uses": "idiom",
    "proverbial expression": "proverb", "conv. phrase": "conv.", "conversational expressions": "conv.",
    "expression": "conv.", "phrase": "conv.", "set phrase": "conv.", "idiom, conv.": "conv. idiom",
    "rhyming expression": "proverb",
    "metaphorically": "fig.", "metaphorical": "fig.", "of weather": "of the weather",
    "for astronomical bodies setting": "of astronomical bodies setting", "locally": "local",
    "locative": "local", "of time": "temporal", "physically": "physical",
    "of telling time": "to tell time", "colloquially": "coll.",
}
# An infix of tense, aspect or mood says `to form the ..'; `to indicate' is
# the attitude infixes' (‹äng›, ‹ei›, ‹uy›).
INDICATE_TENSE_PATTERN = re.compile(r"\\emph\{to indicate [^{}]*\b(?:past|future|subjunctive|aspect|participle)\b")
# A gloss's period before a note that ends its sense: the note goes before the period.
NOTE_AFTER_PERIOD_PATTERN = re.compile(
    r"(?<=[^\s.])(?<!s\.t)(?<!s\.o)(?<!etc)\.\s+\\Note\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\}\s*"
    r"(?=$|\\Example|\\Sources|\\Use|\\SubUse)"
)
NAVI_ARGUMENT_PATTERN = re.compile(r"(?:\\(?:B|N\*?)|" + IPA_MACRO + r")\s*\{[^{}]*\}")
# A number in English text is set in old-style figures, \on{24}: the digits
# outside the number macros and Na'vi; a number whole in one \on, a comma
# only from five digits.
NUMBER_MACRO_PATTERN = re.compile(
    r"\\(?:on|Numeral|Ordinal|B|N\*?|I|InfixSlot)\s*\{[^{}]*\}|\\(?:Fraction|Spoken\*?)\s*\{[^{}]*\}\s*\{[^{}]*\}"
)
DIGIT_PATTERN = re.compile(r"\d")
SPLIT_NUMBER_PATTERN = re.compile(r"\\on\{\d{1,3}\}[.,]\\on\{\d{3}\}|\\on\{\d+\.\d|\\on\{\d,\d{3}\}")
PLACEHOLDER_PATTERN = re.compile(r"\b(?:something|someone|somebody)\b")
# The tì- and sä- nouns' notes: abstract concept, particular instance.
UNRULED_ABSTRACT_NOTES = frozenset({
    "abstract", "abstract idea", "in general, abstract idea", "general sense", "in general",
    "specific instance", "concrete concept", "instance",
})


def english_texts(macros: list[Macro]) -> Iterator[tuple[Macro, str, bool]]:
    """Each English argument's own text (macros inside it blanked, Na'vi in
    \\B, \\N and \\I blanked), and whether it is a translation or a literal
    reading or stands in one (a note in a translation), which the
    placeholder notice leaves alone."""
    children = children_of(macros)
    for macro in macros:
        arguments = [macro.label] if macro.label is not None else []
        index = ENGLISH_ARGUMENTS.get(macro.name)
        if index is not None and index < len(macro.arguments):
            arguments.append(macro.arguments[index])
        translation, inside = False, macro
        while inside is not None and not translation:
            translation = inside.name in ("Example", "Example*", "Literally")
            inside = inside.parent
        for argument in arguments:
            yield macro, own_text(macro, argument, children[macro]), translation


def head_word_types(entry: Macro, children: dict[Macro, list[Macro]]) -> set[str]:
    """The word types a headword's or form's head gives."""
    return {
        label
        for child in children[entry]
        if child.name == "Grammar" and child.container is entry.arguments[-1]
        for label in label_list(child)
    }


def check_sayings(macros: list[Macro]) -> Iterator[tuple[Macro, str]]:
    """The copies of one saying, the \\Phrase or \\Example that opens a use
    labelled idiom, proverb or conv.: every copy that opens such a use
    is of the same kind, and none stands bare in a \\Sense (one inside
    another use, a case form's or a construction's, shows that use)."""
    children = children_of(macros)
    sayings: dict[str, tuple[Macro, tuple[str, ...]]] = {}
    for use in macros:
        if use.name != "Use":
            continue
        kinds = tuple(sorted(set(ONE_SAYING_PATTERN.findall(use.option or ""))))
        body = use.arguments[-1]
        opening = next(
            (child for child in children[use]
             if child.container is body and child.name in ("Example", "Example*", "Phrase")),
            None,
        )
        if not kinds or opening is None:
            continue
        text = opening.arguments[0].text.strip()
        first, ruled = sayings.setdefault(text, (use, kinds))
        if kinds != ruled:
            yield use, (
                f"{text!r} is {' '.join(kinds)} here and {' '.join(ruled)} at "
                f"{first.path.name}:{first.line}: the copies of a saying take one label"
            )
    for macro in macros:
        if macro.name in ("Example", "Example*") and macro.parent is not None and macro.parent.name == "Sense":
            text = macro.arguments[0].text.strip()
            if text in sayings:
                use = sayings[text][0]
                yield macro, (
                    f"{text!r} stands in \\Use[{use.option}] at {use.path.name}:{use.line}: "
                    "put this copy in a use of that label too, with the sentences that use it"
                )


def check_wording(macros: list[Macro]) -> Iterator[tuple[Macro, str]]:
    """The wording rulings: American spelling and the names' ruled spelling in
    English text; i.e., e.g. and the word types as ruled; one
    form per use label family; an infix's function in italics, `to form the'
    for a tense; a verb's gloss a bare infinitive; a note before the period."""
    for macro, text, _ in english_texts(macros):
        if DIGIT_PATTERN.search(NUMBER_MACRO_PATTERN.sub(" ", text)):
            yield macro, "a digit in English text outside \\on{..}: write \\on{24}"
        if SPLIT_NUMBER_PATTERN.search(text):
            yield macro, "a number split over two \\on or with a period: write \\on{1000}, \\on{18,000}"
        for pattern, ruled in WORDING_PATTERNS:
            for match in pattern.finditer(text):
                yield macro, f"{match.group()!r} in English text: write {ruled}"
        for match in WORDING_WORD_PATTERN.finditer(NAVI_ARGUMENT_PATTERN.sub(" ", text)):
            word = match.group()
            ruled = BRITISH_SPELLINGS.get(word) or NAME_SPELLINGS[word]
            yield macro, f"{word!r} in English text: write {ruled!r}"
    for macro in macros:
        if macro.name in LABELLED and macro.label is not None:
            label = macro.label.text.strip()
            ruled = LOSING_LABELS.get(label) or ("fig., " + label[len("metaphorically "):] if label.startswith("metaphorically ") else None)
            if ruled:
                yield macro, f"use label {label!r}: its family writes {ruled!r}"
    children = children_of(macros)
    kinds = entry_word_types(macros)
    owners = {anchor_of(m): m for m in macros if m.name in DERIVED_ANCHOR}
    for macro in macros:
        if macro.name == "Sense":
            entry = macro.parent
            while entry is not None and entry.name not in DERIVED_ANCHOR:
                entry = entry.parent
            if entry is None:
                continue
            own = own_text(macro, macro.arguments[0], children[macro]).strip()
            raw = macro.arguments[0].text
            # the sense's own gloss: up to its first example, use, phrase or list
            body = macro.arguments[0]
            gloss_end = min(
                (child.start for child in children[macro]
                 if child.container is body and child.name in ("Example", "Example*", "Phrase", FORM_MACRO) + PARTS + LISTS),
                default=body.end,
            )
            if NOTE_AFTER_PERIOD_PATTERN.search(macro.source[body.start:gloss_end].rstrip()):
                yield macro, "a note after the gloss's period: write it before the period, gloss \\Note{..}."
            if any(child.name == "InfixSlot" for child in children[entry]):
                if own.startswith("("):
                    yield macro, f"{anchor_of(entry)!r}: an infix's function in italics, \\emph{{to ..}}., not in brackets"
                if INDICATE_TENSE_PATTERN.search(raw):
                    yield macro, f"{anchor_of(entry)!r}: a tense, aspect or mood infix says \\emph{{to form the ..}}"
            types = {label for child in children[macro] if child.name == "Grammar" for label in label_list(child)}
            if not types:
                types = head_word_types(entry, children)
            if types & VERB_TYPES and own.startswith("to "):
                yield macro, f"{own.split('.')[0][:40]!r}: a verb's gloss is a bare infinitive"
        elif macro.name == "Derivative":
            target = macro.arguments[0].text.strip()
            gloss = macro.arguments[2].text.strip()
            if target in owners and "v." in kinds.get(target, set()) and gloss.startswith("to "):
                yield macro, f"{gloss[:40]!r}: a verb's gloss is a bare infinitive"


def wording_notices(macros: list[Macro]) -> Iterator[tuple[Macro, str, str]]:
    """A placeholder spelled out (s.o., s.t. where one is meant; the word may
    be the gloss itself); a tì- or sä- noun's note worded otherwise than
    abstract concept or particular instance."""
    for macro, text, translation in english_texts(macros):
        if translation:
            continue
        for match in PLACEHOLDER_PATTERN.finditer(text):
            yield macro, "placeholders", f"{match.group()!r}: write s.o. or s.t. where a placeholder is meant"
        if macro.name == "Note" and text.strip() in UNRULED_ABSTRACT_NOTES:
            yield macro, "abstract and instance notes", (
                f"\\Note{{{text.strip()}}}: a tì- noun's note is abstract concept, a sä- noun's particular instance"
            )


def variant_labels(macro: Macro) -> str:
    """A variant's or \\Redirects' labels, normalised for comparison."""
    return ", ".join(label.strip() for label in (macro.option or "").split(",") if label.strip())


def inherited_labels(macros: list[Macro]) -> dict[Macro, str]:
    """The labels an unlabelled variant prints under: those of the labelled
    variant it follows with nothing but other variants and spaces between,
    as dictionary.sty keeps it in that variant's bracket as "or". A coll.
    variant opens no bracket and passes on no label."""
    inherited: dict[Macro, str] = {}
    previous: Macro | None = None
    carried = ""
    for macro in macros:
        if macro.name not in VARIANTS:
            continue
        adjacent = (
            previous is not None
            and previous.source is macro.source
            and previous.parent is macro.parent
            and previous.container is macro.container
            and not macro.source[previous.end : macro.start].strip()
        )
        if not adjacent:
            carried = ""
        labels = variant_labels(macro)
        if labels in ("", "coll."):
            if carried and not labels:
                inherited[macro] = carried
        else:
            carried = labels
        previous = macro
    return inherited


def remainder(
    macro: Macro, argument: Argument, children: list[Macro], allowed: tuple[str, ...]
) -> str:
    """An argument's text without its direct children named in allowed."""
    text = ""
    cursor = argument.start
    for child in children:
        if child.container is argument and child.name in allowed:
            text += macro.source[cursor : child.start]
            cursor = child.end
    return text + macro.source[cursor : argument.end]


def anchor_of(macro: Macro) -> str:
    return macro.arguments[0].text.strip()


def check_variant_case_order(
    macros: list[Macro], inherited: dict[Macro, str]
) -> Iterator[tuple[Macro, str]]:
    """Sibling variants that differ only in their case name the cases in case
    order: short pl., agent. before short pl., gen."""
    reached: dict[tuple[Macro | None, Argument | None, str], int] = {}
    for macro in macros:
        if macro.name not in VARIANTS:
            continue
        labels = [label for label in inherited.get(macro, variant_labels(macro)).split(", ") if label]
        cases = [label for label in labels if label in CASE_VARIANT_LABELS]
        if len(cases) != 1:
            continue
        rest = ", ".join(label for label in labels if label not in CASE_VARIANT_LABELS)
        run = (macro.parent, macro.container, rest)
        index = CASE_VARIANT_LABELS.index(cases[0])
        if index < reached.get(run, -1):
            yield macro, (
                f"\\{macro.name} label {cases[0]!r} is out of order among the variants beside "
                f"it; the case order is {', '.join(CASE_VARIANT_LABELS)}"
            )
        reached[run] = max(reached.get(run, -1), index)


def check_variant_bodies(
    macros: list[Macro], children: dict[Macro, list[Macro]]
) -> Iterator[tuple[Macro, str]]:
    """A variant pronounced like its head's first pronunciation (a
    headword's in its head, a form's in its own) has an empty body."""
    head_ipa: dict[Macro, str] = {}
    for macro in macros:
        if macro.name == "Pronunciation" and not in_variant(macro) and enclosing_part(macro) is None:
            head = enclosing_form(macro) or enclosing_headword(macro)
            if head is not None:
                head_ipa.setdefault(head, macro.arguments[0].text.strip())
    for macro in macros:
        if macro.name not in VARIANTS:
            continue
        head = enclosing_form(macro) or enclosing_headword(macro)
        pronunciation = next(
            (
                child for child in children[macro]
                if child.name == "Pronunciation" and child.container is macro.arguments[1]
            ),
            None,
        )
        if head is None or pronunciation is None or pronunciation.option is not None:
            continue
        ipa = head_ipa.get(head)
        if pronunciation.arguments[0].text.strip() == ipa:
            yield macro, (
                f"\\{macro.name} {macro.arguments[0].text.strip()!r} is pronounced like its head "
                f"[{ipa}]: leave its body empty"
            )


NUMBER_PREFIXES = {"pl.": "ay", "dual": "me", "trial": "pxe"}


def regular_number_forms(
    macros: list[Macro],
    headwords: dict[str, Macro],
    forms: dict[str, Macro],
    inherited: dict[Macro, str],
) -> set[tuple[str, str]]:
    """The spellings a reader finds by taking the number prefix off, each with
    the anchor of the headword or form it belongs to: they have no redirect.

    A form built with ay+, me+ or pxe+ whose spelling is that prefix on its
    headword, lenited or not (aynga under nga, ayfo under po; not moe, where
    me+ and oe run together, nor a cardinal, num. and adj., built with the
    prefix as a factor: mevol is sixteen, no dual; mefan, the dual of a
    fraction, is one); a variant in such a form that is the prefix on
    the headword's own variant (ayngeyä beside ngeyä); a variant labelled pl.,
    dual or trial that is the prefix on its headword, its form or another of
    their variants (ayu under 'u), and one labelled short pl. that is such a
    word lenited (sal beside tsal). One spelled like another headword or form
    is left to the rules for those.
    """
    def labels_of(macro: Macro) -> list[str]:
        return inherited.get(macro, variant_labels(macro)).split(", ")

    def prefixed(prefix: str, bases: set[str]) -> set[str]:
        lenited = {short for short in map(short_plural, bases) if short is not None}
        return {prefix + base for base in (bases | lenited if prefix else lenited)}

    # headword or form -> its spellings and those of its variants, the number forms left out
    words: dict[Macro, set[str]] = defaultdict(set)
    spelled: dict[str, set[str]] = defaultdict(set)
    for anchor, macro in chain(headwords.items(), forms.items()):
        words[macro] |= word_forms(macro.arguments[1].text)
        for word in words[macro]:
            spelled[word].add(anchor)
    for macro in macros:
        owner = enclosing_form(macro) or enclosing_headword(macro) if macro.name in VARIANTS else None
        if owner is not None and not set(labels_of(macro)) & set(NUMBER_LABELS):
            words[owner] |= word_forms(macro.arguments[0].text)

    cardinals = {
        enclosing_form(macro) for macro in macros
        if macro.name == "Grammar" and {"num.", "adj."} <= set(label_list(macro))
    }
    found: set[tuple[str, str]] = set()
    number_forms: dict[Macro, str] = {}
    for anchor, form in forms.items():
        affix = form.arguments[2].text.strip()
        head = enclosing_headword(form)
        if head is None or form in cardinals:
            continue
        if not affix.endswith("+") or affix[:-1] not in NUMBER_PREFIXES.values():
            continue
        number_forms[form] = affix[:-1]
        regular = prefixed(affix[:-1], word_forms(head.arguments[1].text))
        found |= {(spelling, anchor) for spelling in word_forms(form.arguments[1].text) & regular}
    for macro in macros:
        owner = enclosing_form(macro) or enclosing_headword(macro) if macro.name in VARIANTS else None
        if owner is None:
            continue
        regular = set()
        head = enclosing_headword(macro)
        if owner in number_forms and head is not None:
            regular |= prefixed(number_forms[owner], words[head])
        for label in labels_of(macro):
            if label in NUMBER_LABELS:
                regular |= prefixed(NUMBER_PREFIXES.get(label, ""), words[owner])
        found |= {(spelling, anchor_of(owner)) for spelling in word_forms(macro.arguments[0].text) & regular}
    return {(spelling, anchor) for spelling, anchor in found if not spelled[spelling] - {anchor}}


# A case ending on a word that ends in a vowel, as it is spelled and said:
# one joining the last syllable, or a syllable of its own.
CASE_ENDINGS = {
    "agent.": (("l", "l"),),
    "gen.": (("yä", r".j\ae"), ("ä", r".\ae")),
    "dat.": (("r", "R"), ("ru", ".Ru")),
    "pat.": (("t", r"t\textcorner"), ("ti", ".ti")),
    "top.": (("ri", ".Ri"),),
}


def check_regular_case_variants(
    macros: list[Macro], inherited: dict[Macro, str],
) -> Iterator[tuple[Macro, str]]:
    """A case form spelled and said as its word with the ending is not given,
    starred or not: pol [pol] under po, oheru [ˈo.hɛ.ɾu] under ohe. One said
    otherwise stays (oel [wɛl] under oe [ˈo.ɛ]), and one spelled otherwise
    (peyä). Read only for a word ending in a vowel, where the ending leaves
    the syllables before it alone; -ä stands after o and u, -yä elsewhere."""
    for macro in macros:
        if macro.name not in VARIANTS:
            continue
        labels = inherited.get(macro, variant_labels(macro))
        owner = enclosing_form(macro) or enclosing_headword(macro)
        if labels not in CASE_ENDINGS or owner is None:
            continue
        ipa = main_ipa(owner.arguments[-1].text)
        said = main_ipa(macro.arguments[1].text)
        if not ipa or not said:
            continue
        ipa, said = ipa.strip(), said.strip()
        spelled = word_forms(macro.arguments[0].text)
        for base in word_forms(owner.arguments[1].text):
            if base[-1:] not in "aäeiìou":
                continue
            for ending, sound in CASE_ENDINGS[labels]:
                if ending in ("yä", "ä") and (ending == "ä") != (base[-1] in "ou"):
                    continue
                # a second syllable gives the word its stress mark
                stressed = ipa if '"' in ipa or not sound.startswith(".") else '"' + ipa
                if base + ending in spelled and said == stressed + sound:
                    yield macro, (
                        f"\\{macro.name} {base + ending!r} is spelled and said as expected of "
                        f"{base!r} with its ending: drop it, the case use holds the examples alone"
                    )


def check_variants(macros: list[Macro]) -> Iterator[tuple[Macro, str]]:
    """Variants in the entries and forms; the build makes their redirects
    (generated_redirects). A variant pronounced like its head's first
    pronunciation has an empty body; sibling variants name their cases in case
    order; a plural and its short plural are two variants, never (ay); a
    \\Variant* is no number form; no \\Variant+ is written (the build decides a
    variant's redirect: generated_redirects); two headwords do not give each
    other as a variant. The \\Redirects: check_declared_redirects."""
    children = children_of(macros)

    headwords = {
        macro.arguments[0].text.strip(): macro
        for macro in macros
        if macro.name == "Headword"
    }
    inherited = inherited_labels(macros)

    # two headwords each giving the other as a variant: one word, one headword
    variant_of: dict[str, set[str]] = defaultdict(set)
    for macro in macros:
        if macro.name in VARIANTS and macro.parent is not None and enclosing_form(macro) is None:
            entry = enclosing_headword(macro)
            if entry is not None:
                variant_of[anchor_of(entry)] |= word_forms(macro.arguments[0].text)
    spelling_of = {anchor: word_forms(macro.arguments[1].text) for anchor, macro in headwords.items()}
    spelled_by: dict[str, set[str]] = defaultdict(set)
    for anchor, spellings in spelling_of.items():
        for spelling in spellings:
            spelled_by[spelling].add(anchor)
    for anchor, macro in headwords.items():
        others = {other for spelling in variant_of[anchor] for other in spelled_by[spelling]}
        for other in sorted(others):
            if anchor < other and spelling_of[anchor] & variant_of[other]:
                yield macro, (
                    f"headwords {anchor!r} and {other!r} give each other as a variant: "
                    "one is the headword, the other only its variant"
                )

    yield from check_variant_case_order(macros, inherited)
    yield from check_regular_case_variants(macros, inherited)
    yield from check_variant_bodies(macros, children)
    for macro in macros:
        if macro.name not in VARIANTS:
            continue
        word = macro.arguments[0].text
        entry = enclosing_headword(macro)
        if entry is None:
            yield macro, "\\Variant must be inside an entry"
        if macro.option is not None:
            yield from check_label_list(macro, VARIANT_LABELS, macro.option)
        if not word.strip():
            yield macro, "\\Variant has an empty word"
        printed_labels = inherited.get(macro, variant_labels(macro)).split(", ")
        if word.strip().startswith("(ay)"):
            yield macro, (
                f"\\Variant {word.strip()!r} writes ay+ as optional: the plural and the "
                "short plural are two variants, [pl.] and [short pl.]"
            )
        if macro.name == "Variant*" and any(label in NUMBER_LABELS for label in printed_labels):
            yield macro, (
                f"\\Variant* {word.strip()!r} is a regular number form; only irregular "
                "number forms are given: drop it, or drop the * if it is irregular"
            )
        if remainder(macro, macro.arguments[1], children[macro], VARIANT_BODY).strip():
            yield macro, "\\Variant body may hold only \\Pronunciation and \\Reef"
        if macro.plus:
            yield macro, (
                f"\\{macro.name}+ {word.strip()!r}: drop the +; a variant spelled like another "
                "headword is redirected, write \\Variant* where it is that headword's own word"
            )
    yield from check_declared_redirects(macros)


def check_declared_redirects(macros: list[Macro]) -> Iterator[tuple[Macro, str]]:
    """A \\Redirects[labels]{display} in a head declares one more redirect to
    its headword or form, under labels a variant takes: one the build makes of
    nothing else. Not of the entry's own spelling, and not one it generates
    anyway: of a variant or form of the entry, or of the noun's short plural
    under the same labels."""
    generated = [redirect for redirect in generated_redirects(macros) if redirect.kind != DECLARED]
    for macro in macros:
        if macro.name != "Redirects":
            continue
        display = macro.arguments[0].text
        if macro.option is not None:
            yield from check_label_list(macro, VARIANT_LABELS, macro.option)
        head = enclosing_headword(macro)
        if head is None:
            yield macro, "\\Redirects must be inside an entry's head"
            continue
        spellings = word_forms(display)
        if not spellings:
            yield macro, "\\Redirects has an empty display"
            continue
        owner = enclosing_form(macro) or head
        if spellings & (word_forms(head.arguments[1].text) | word_forms(owner.arguments[1].text)):
            yield macro, (
                f"\\Redirects {display.strip()!r} spells its own headword: it would send the "
                "reader where they stand; drop it"
            )
            continue
        labels = variant_labels(macro)
        for redirect in generated:
            if redirect.head is not head or not word_forms(redirect.display) & spellings:
                continue
            if redirect.kind == SHORT_PLURAL and redirect.labels != labels:
                continue
            yield macro, (
                f"\\Redirects {display.strip()!r}: the build makes this redirect itself, of the "
                f"{redirect.kind} {redirect.display.strip()!r}; drop it"
            )
            break


COUNT_NOUN_TYPES = {"n.", "countable n.", "rarely countable n.", "time n."}


def short_plural(word: str) -> str | None:
    """The lenited word, the short plural of a count noun; None where nothing
    lenites. A ' stays before ll and rr, which are vowels."""
    if word.startswith(("'ll", "'rr")):
        return None
    for plain, lenited in LENITION:
        if word.startswith(plain):
            return lenited + word[len(plain):]
    return None


def entry_labels(macros: list[Macro], names: tuple[str, ...]) -> dict[Macro, list[Macro]]:
    """Each entry's label macros of the names given (\\Grammar, \\Category),
    in its head, senses and forms; not those inside a gloss or example
    (mawfwa, after (\\Grammar{conj.}), types maw no conjunction)."""
    labels: dict[Macro, list[Macro]] = defaultdict(list)
    for macro in macros:
        entry = enclosing_headword(macro)
        if macro.name in names and entry is not None and not in_gloss(macro):
            labels[entry].append(macro)
    return labels


# The kinds of redirect the build generates.
FORM_REDIRECT = "form"
VARIANT_REDIRECT = "variant"
SHORT_PLURAL = "short plural"
DECLARED = "declared redirect"


@dataclass(frozen=True, eq=False)
class GeneratedRedirect:
    """A redirect the build generates: its kind, the macro it is made of (the
    form, the variant, the noun's \\Headword for a short plural, the
    \\Redirects), its display and labels, the anchor of the headword or form
    it names, its headword, and whether it is dropped where it would stand
    right beside its headword."""
    kind: str
    made_of: Macro
    display: str
    labels: str
    target: str
    head: Macro
    beside: bool


def generated_redirects(macros: list[Macro]) -> list[GeneratedRedirect]:
    """The redirects the build generates and keeps, as dictionary.sty's
    \\DictionaryLetters makes them; a letter file holds none.

    One of each \\Form's display to the form, and of each \\Variant's to the
    headword or form it stands in, with the labels it prints (inherited
    labels too); none for a \\Variant*, a variant spelled like the headword or
    form it stands in, a form spelled like a headword, or a regular number
    form (regular_number_forms). A variant spelled like another headword is
    redirected all the same (fta under futa); one that is that headword's own
    word is a \\Variant* (me+ under mune). Then a count noun's (not a
    name's) short plural, its word lenited, where another headword, form or
    variant is spelled so and no redirect of it under short pl. is made yet,
    its display the spelling; then one of each \\Redirects. Of the forms' and
    variants' redirects, those that would stand right beside their headword
    are dropped (beside_their_headword)."""
    headwords = {anchor_of(macro): macro for macro in macros if macro.name == "Headword"}
    forms = {anchor_of(macro): macro for macro in macros if macro.name == FORM_MACRO}
    inherited = inherited_labels(macros)
    regular = regular_number_forms(macros, headwords, forms, inherited)
    spelled_headwords: set[str] = set()
    for macro in headwords.values():
        spelled_headwords |= word_forms(macro.arguments[1].text)
    # spelling -> the anchors of the headwords and forms spelled so, and of
    # the headwords and forms holding a variant spelled so
    spelled: dict[str, set[str]] = defaultdict(set)
    for anchor, macro in chain(headwords.items(), forms.items()):
        for word in word_forms(macro.arguments[1].text):
            spelled[word].add(anchor)
    variant_spelled: dict[str, set[str]] = defaultdict(set)

    redirects: list[GeneratedRedirect] = []
    for macro in macros:
        head = enclosing_headword(macro)
        if head is None:
            continue
        if macro.name == FORM_MACRO:
            target = anchor_of(macro)
            display = macro.arguments[1].text
            if any(
                word not in spelled_headwords and (word, target) not in regular
                for word in word_forms(display)
            ):
                redirects.append(GeneratedRedirect(FORM_REDIRECT, macro, display, "", target, head, True))
        elif macro.name in VARIANTS:
            owner = enclosing_form(macro) or head
            target = anchor_of(owner)
            display = macro.arguments[0].text
            words = word_forms(display)
            for word in words:
                variant_spelled[word].add(target)
            if macro.name != "Variant":
                continue
            labels = inherited.get(macro, variant_labels(macro))
            own = word_forms(owner.arguments[1].text)
            if any(word not in own and (word, target) not in regular for word in words):
                redirects.append(GeneratedRedirect(VARIANT_REDIRECT, macro, display, labels, target, head, True))

    made = {(word, redirect.target, redirect.labels) for redirect in redirects for word in word_forms(redirect.display)}
    found = entry_labels(macros, ("Grammar", "Category"))
    for anchor, macro in headwords.items():
        labels = {
            label for label_macro in found[macro] if enclosing_form(label_macro) is None
            for label in label_list(label_macro)
        }
        if not labels & COUNT_NOUN_TYPES or labels & NAME_CATEGORIES:
            continue
        for word in sorted(word_forms(macro.arguments[1].text)):
            short = short_plural(word) if " " not in word else None
            if short is None or not (spelled[short] | variant_spelled[short]) - {anchor}:
                continue
            if (short, anchor, "short pl.") in made:
                continue
            made.add((short, anchor, "short pl."))
            redirects.append(GeneratedRedirect(SHORT_PLURAL, macro, short, "short pl.", anchor, macro, False))

    for macro in macros:
        head = enclosing_headword(macro)
        if macro.name == "Redirects" and head is not None:
            owner = enclosing_form(macro) or head
            redirects.append(GeneratedRedirect(
                DECLARED, macro, macro.arguments[0].text, variant_labels(macro), anchor_of(owner), head, False,
            ))

    dropped = beside_their_headword(macros, redirects, spelled)
    return [redirect for redirect in redirects if redirect not in dropped]


def beside_their_headword(
    macros: list[Macro], redirects: list[GeneratedRedirect], spelled: dict[str, set[str]],
) -> set[GeneratedRedirect]:
    """The redirects the build drops for standing right beside their
    headword, where one would send the reader to the next line: of those
    dropped so (GeneratedRedirect.beside), each under its headword's first
    grapheme, spelled like no headword or form but the one it names, with
    nothing between it and its headword but redirects to the headword or its
    forms, or redirects dropped; round after round, until none is dropped.
    Headwords and redirects sort together across all files (entry_keys);
    spelled is each spelling's headword and form anchors."""
    keys = entry_keys(macros, redirects)
    order = sorted(keys, key=lambda entry: keys[entry][0])
    place = {entry: index for index, entry in enumerate(order)}
    dropped: set[GeneratedRedirect] = set()
    changed = True
    while changed:
        changed = False
        for redirect in redirects:
            if not redirect.beside or redirect in dropped or redirect.head not in keys:
                continue
            key, head_key = keys[redirect][0][0], keys[redirect.head][0][0]
            if not key or not head_key or key[0] != head_key[0]:
                continue
            if any(spelled[word] - {redirect.target} for word in word_forms(redirect.display)):
                continue
            low, high = sorted((place[redirect], place[redirect.head]))
            if all(
                isinstance(entry, GeneratedRedirect) and (entry in dropped or entry.head is redirect.head)
                for entry in order[low + 1 : high]
            ):
                dropped.add(redirect)
                changed = True
    return dropped


def spellings_with_ipa(macro: Macro, children: dict[Macro, list[Macro]]) -> Iterator[tuple[str, str | None]]:
    """The display of a headword or form and of each variant, dialect form and
    form inside it, in the order they are written, with its IPA."""
    if macro.name in ("Headword", FORM_MACRO):
        yield macro.arguments[1].text, main_ipa(macro.arguments[-1].text)
    elif macro.name in VARIANTS:
        yield macro.arguments[0].text, main_ipa(macro.arguments[1].text)
    elif macro.name == "Reef":
        yield macro.arguments[0].text, macro.arguments[1].text.strip() or None
    for child in children[macro]:
        yield from spellings_with_ipa(child, children)


# How the build orders headwords and redirects of one collation key: a word,
# a prefix, an infix, a suffix; lowercase before capitalised; an anchor
# without a number before a written one; a headword before a redirect; then
# as they are read.
SortKey = tuple[CollationKey, int, int, int, int, int]


def entry_keys(
    macros: list[Macro], redirects: list[GeneratedRedirect],
) -> dict[Macro | GeneratedRedirect, tuple[SortKey, str | None]]:
    """Each headword and generated redirect with the key the build sorts it
    by, and the IPA the key was taken from. A redirect has no IPA of its own:
    it takes that of the spelling it shares with the form or headword it
    names, or with a variant or dialect form in it, the form first; with
    none, its key is the spelling alone and its IPA None."""
    children = children_of(macros)
    anchored = {
        anchor_of(macro): macro for macro in macros if macro.name in ("Headword", FORM_MACRO)
    }

    def ties(display: str) -> tuple[int, int]:
        written = spelling(display)
        if "<" in written or "‹" in written:
            affix = 2
        elif written.startswith("-"):
            affix = 3
        elif written.endswith(("-", "+")):
            affix = 1
        else:
            affix = 0
        return affix, int(written != written.lower())

    keys: dict[Macro | GeneratedRedirect, tuple[SortKey, str | None]] = {}
    headwords = [macro for macro in macros if macro.name == "Headword" and macro.parent is None]
    for index, macro in enumerate(headwords):
        display = display_of(macro)
        ipa = main_ipa(macro.arguments[2].text)
        numbered = int(anchor_of(macro)[-1:].isdigit())
        keys[macro] = (collation_key(headword_word(display), ipa), *ties(display), numbered, 0, index), ipa
    for index, redirect in enumerate(redirects, len(headwords)):
        spelled = word_forms(redirect.display)
        target = anchored.get(redirect.target)
        ipa = next(
            (
                candidate_ipa
                for display, candidate_ipa in (spellings_with_ipa(target, children) if target else ())
                if candidate_ipa is not None and word_forms(display) & spelled
            ),
            None,
        )
        keys[redirect] = (
            (collation_key(headword_word(redirect.display), ipa), *ties(redirect.display), 0, 1, index), ipa
        )
    return keys


FORUM_HOST = "forum.learnnavi.org"
BLOG_HOST = "naviteri.org"
LAST_PAGED_COMMENT_YEAR = 2016  # the blog links comments on posts to this year on comment-page-1/
PORT_80_PATTERN = re.compile(r"://[^/]*:80(?=/|$)")
ARCHIVE_PATTERN = re.compile(r"https?://web\.archive\.org/web/[^/]+/(?P<page>.+)")


def page_host(url: str) -> str:
    """The host a URL's page is on, without www.: for a page archived on
    web.archive.org, the host it was archived from."""
    archived = ARCHIVE_PATTERN.match(url)
    if archived is not None:
        url = archived["page"] if "://" in archived["page"] else f"http://{archived['page']}"
    return re.sub(r"^www\.", "", urlsplit(url).hostname or "")


def live_host(url: str) -> str:
    """The host a URL itself names."""
    return urlsplit(url).hostname or ""


def on_host(host: str, domain: str) -> bool:
    """Whether a host is the domain or one of its subdomains."""
    return host == domain or host.endswith(f".{domain}")


@dataclass(frozen=True)
class CommentLink:
    """A link to a blog comment or forum message: its kind, the post's or
    topic's URL without its closing slash, the id, and how the link should
    have been written if it is not."""

    kind: str
    page: str
    id: str
    shape_error: str | None


def comment_link(url: str) -> CommentLink | None:
    """A forum message is linked as <topic>/msg56/#msg56; a blog comment as
    <post>/comment-page-1/#comment-7 on the posts to 2016, <post>/#comment-7
    on the later ones."""
    host = urlsplit(url).hostname
    if host == FORUM_HOST:
        match = re.fullmatch(r"(?P<page>.*?)/msg(?P<id>\d+)(?P<rest>.*)", url)
        if match is None:
            return None
        number = match["id"]
        error = None if match["rest"] == f"/#msg{number}" else (
            f"a forum message is linked as <topic>/msg{number}/#msg{number}"
        )
        return CommentLink("message", match["page"], number, error)
    if host == BLOG_HOST:
        match = re.fullmatch(r"(?P<page>.*?)/(?P<paged>comment-page-1/)?#comment-(?P<id>\d+)", url)
        if match is None:
            return None
        year = re.search(rf"{re.escape(BLOG_HOST)}/(\d{{4}})/", url)
        error = None
        if year and int(year[1]) <= LAST_PAGED_COMMENT_YEAR and not match["paged"]:
            error = (
                f"a comment on a post to {LAST_PAGED_COMMENT_YEAR} is linked on comment-page-1/, "
                "as the blog serves it"
            )
        return CommentLink("comment", match["page"], match["id"], error)
    return None


# A source's date: a day, a month or a year, c. (approximate) or by (no later
# than) before any.
DATE_PATTERN = re.compile(r"(?:(?P<mark>c\.|by) )?(?P<year>\d{4})(?:-(?P<month>\d{2})(?:-(?P<day>\d{2}))?)?")
DATE_FORMS = "YYYY-MM-DD, YYYY-MM or YYYY, c. or by and a space before any"


def month_start(year: int, month: int) -> date:
    """The first day of a month counted from a year's, past its end or
    before its start, kept within the calendar."""
    year, month = year + (month - 1) // 12, (month - 1) % 12 + 1
    return date(min(max(year, 1), 9999), month, 1)


def date_interval(text: str) -> tuple[date, date]:
    """The earliest and latest day a source's date stands for: a day itself,
    a month or a year whole; c. widens it by one step of its precision (a
    year, a month, a week either side), by runs from the beginning of time to
    its end. A ValueError for anything else or an impossible date."""
    match = DATE_PATTERN.fullmatch(text)
    if match is None:
        raise ValueError(f"not a date: write {DATE_FORMS}")
    year = int(match["year"])
    month = int(match["month"]) if match["month"] else None
    day = int(match["day"]) if match["day"] else None
    try:
        if day is not None:
            earliest = latest = date(year, month, day)
        elif month is not None:
            earliest = date(year, month, 1)
            latest = month_start(year, month + 1) - timedelta(days=1)
        else:
            earliest, latest = date(year, 1, 1), date(year, 12, 31)
    except ValueError:
        raise ValueError(f"no such date: write {DATE_FORMS}") from None
    if match["mark"] == "c.":
        if day is not None:
            week = timedelta(days=7)
            earliest = earliest - week if earliest > date.min + week else date.min
            latest = latest + week if latest < date.max - week else date.max
        elif month is not None:
            earliest = month_start(year, month - 1)
            latest = month_start(year, month + 2) - timedelta(days=1)
        else:
            earliest, latest = date(max(year - 1, 1), 1, 1), date(min(year + 1, 9999), 12, 31)
    elif match["mark"] == "by":
        earliest = date.min
    return earliest, latest


def check_url_shape(key: str, url: str) -> Iterator[str]:
    """A link as its site writes the rest of its links: a comment or message
    as comment_link reads it, a forum topic ending in /, ( ) ' escaped in a
    forum URL, no host naming port 80."""
    if PORT_80_PATTERN.search(url):
        yield f"source {key!r}: its URL names port :80; write the host without it"
    link = comment_link(url)
    parts = urlsplit(url)
    if parts.hostname == FORUM_HOST and re.search(r"[()']", url):
        yield f"source {key!r}: a forum URL writes ( ) ' as %28 %29 %27"
    if link is not None:
        if link.shape_error:
            yield f"source {key!r}: {link.shape_error}"
        return
    if parts.hostname == FORUM_HOST and parts.path.count("/") >= 2 and not parts.path.endswith("/"):
        yield f"source {key!r}: a forum topic's URL ends in /"


MAIL_SITE = "wiki"  # the site whose sections collect mails of several days


def mail_section(key: str, site: str, url: str, written: str) -> str | None:
    """The key of the wiki section a mail's source is part of: its own key
    without the mail's day, which is its date. None for any other source."""
    day = re.search(r"-(\d{4}-\d{2}-\d{2})$", key)
    if site != MAIL_SITE or "#" not in url or day is None or day[1] != written:
        return None
    return key[: day.start()]


GENERAL_SITE = "web"  # a page on a site without a code of its own


def closest_site(host: str, domains: dict[str, str]) -> str | None:
    """The site whose domain is the longest one the host is on."""
    matches = [code for code, domain in domains.items() if on_host(host, domain)]
    return max(matches, key=lambda code: len(domains[code]), default=None)


def check_site_host(key: str, site: str, url: str, links: dict[str, str]) -> Iterator[str]:
    """A source's URL on the host its site links or a subdomain of it, unless
    another site links that subdomain (ln takes all of learnnavi.org but the
    wiki). The general site takes any page but one on a host a site with a
    code of its own links. An archived page counts as on the host it was
    archived from, on any site; a site whose link is to an archive takes
    archived pages only."""
    if site == GENERAL_SITE:
        host = page_host(url)
        domains = {code: page_host(link) for code, link in links.items() if code != site}
        owner = closest_site(host, domains)
    elif site in links:
        host_of = page_host if ARCHIVE_PATTERN.match(url) else live_host
        host = host_of(url)
        domains = {code: host_of(link) for code, link in links.items()}
        domain = domains.pop(site)
        if not on_host(host, domain):
            yield f"source {key!r}: its URL is not on {domain}, where its site {site!r} links"
            return
        owner = closest_site(host, domains)
        if owner is not None and len(domains[owner]) <= len(domain):
            owner = None  # no site links a subdomain of its site's host
    else:
        return
    if owner is not None:
        yield f"source {key!r}: its URL is on {host}, where the site {owner!r} links; cite it under {owner!r}"


def navi_words(text: str) -> str:
    """A Na'vi field's words, to find one sentence cited in two places: its
    spelling lowercased, punctuation and brackets dropped."""
    return " ".join(re.sub(r"[^\w']+", " ", spelling(text).lower()).split())


def check_sources(macros: list[Macro]) -> Iterator[tuple[Macro, str]]:
    """Codes, the sources defined from them, and every citation of a source:
    a line's origin named at the citation, the same wherever it is quoted."""
    kinds: dict[str, str] = {}
    links: dict[str, str] = {}  # a site's code: the URL its link points to
    previous = ""
    for macro in macros:
        if macro.name in ("DefineSite", "DefineOrigin"):
            code = macro.arguments[0].text.strip()
            kind = "site" if macro.name == "DefineSite" else "origin"
            if code in kinds:
                yield macro, f"code {code!r} is defined twice"
            elif code < previous:
                yield macro, (
                    f"code {code!r} stands after {previous!r}: the codes stand in alphabetical "
                    "order, the order the Abbreviations chapter prints them in"
                )
            kinds.setdefault(code, kind)
            previous = max(previous, code)
            link = re.search(r"\\href\s*\{([^{}]*)\}", macro.arguments[2].text)
            if kind == "site" and link:
                links.setdefault(code, link[1])

    def check_code(macro: Macro, code: str, wanted: str) -> Iterator[tuple[Macro, str]]:
        kind = kinds.get(code)
        if kind is None:
            yield macro, f"\\{macro.name} has an unknown code {code!r}"
        elif kind != wanted:
            yield macro, f"\\{macro.name} has the {kind} {code!r} used as {'an' if wanted == 'origin' else 'a'} {wanted}"

    defined: dict[str, Macro] = {}
    urls: dict[str, str] = {}
    places: dict[tuple[str, str], str] = {}
    # the place of a wiki section: the section's key, its mails' keys leaving their day out
    sections: dict[tuple[str, str], str] = {}
    # a page's URL without its closing slash: the key of its source
    page_keys: dict[str, str] = {}
    definitions: list[tuple[Macro, str, str]] = []
    for macro in macros:
        if macro.name != "DefineSource":
            continue
        key = macro.arguments[0].text.strip()
        site = macro.arguments[1].text.strip()
        url = macro.arguments[2].text.strip()
        origin = (macro.option or "").strip()
        if key in defined:
            yield macro, f"source {key!r} is defined twice"
            continue
        defined[key] = macro
        urls[key] = url
        written = macro.arguments[3].text.strip()
        if not written:
            yield macro, f"source {key!r} has no date: write {DATE_FORMS}"
        else:
            try:
                date_interval(written)
            except ValueError as error:
                yield macro, f"source {key!r}: date {written!r} is {error}"
        if site and not key.startswith(f"{site}-"):
            yield macro, f"source {key!r} has the site {site!r}: its key starts with {site + '-'!r}"
        for message in check_url_shape(key, url):
            yield macro, message
        if url:
            for message in check_site_host(key, site, url, links):
                yield macro, message
            page_keys.setdefault(url.rstrip("/"), key)
        definitions.append((macro, key, url))
        escaped = re.search(r"\\[#%_&$~]", url)
        if escaped is not None:
            yield macro, (
                f"source {key!r}: its URL is read as it stands; write {escaped.group()[1]} "
                f"for {escaped.group()}"
            )
        if origin:
            yield from check_code(macro, origin, "origin")
        if site:
            yield from check_code(macro, site, "site")
        if url and origin:
            yield macro, (
                f"source {key!r} has a URL and the origin {origin!r}: a citation names the "
                f"origin of its line, \\Example{{..}}{{..}}[{origin}]{{{key}}}"
            )
        if site and not url:
            yield macro, f"source {key!r} has a site but no URL"
        elif url and not site:
            yield macro, f"source {key!r} has a URL but no site"
        elif not site and not origin:
            yield macro, f"source {key!r} has neither a site nor an origin"
        if not url and not origin:
            continue  # reported above as missing its URL or both codes
        place = (url, "" if url else origin)
        # the mails a wiki section collects share its URL, and its key but for their day
        section = mail_section(key, site, url, written) or key
        if place in places and (site != MAIL_SITE or section != sections[place]):
            yield macro, f"source {key!r} has the same URL as {places[place]!r}"
        places.setdefault(place, key)
        sections.setdefault(place, section)

    # a comment's or message's key is its post's or topic's with the id
    for macro, key, url in definitions:
        link = comment_link(url)
        if link is None or link.page not in page_keys:
            continue
        wanted = f"{page_keys[link.page]}-{link.id}"
        if key != wanted:
            yield macro, (
                f"source {key!r} links {link.kind} {link.id} of {page_keys[link.page]!r}: "
                f"its key is {wanted!r}"
            )

    cited: set[str] = set()
    sourced: dict[str, set[str]] = defaultdict(set)
    origins: dict[str, dict[str, list[Macro]]] = defaultdict(lambda: defaultdict(list))
    for macro in macros:
        if macro.name not in KEY_INDEX:
            continue
        key = macro.arguments[KEY_INDEX[macro.name]].text.strip()
        origin = (macro.option or "").strip()
        cited.add(key)
        if not key:
            yield macro, f"\\{macro.name} has an empty source key"
        elif key not in defined:
            yield macro, f"\\{macro.name} source {key!r} is not defined"
        elif origin and not urls[key]:
            yield macro, (
                f"\\{macro.name} names the origin {origin!r} of {key!r}, which gives its own"
            )
        if origin:
            yield from check_code(macro, origin, "origin")
        if macro.name == "Example":
            words = navi_words(macro.arguments[0].text)
            sourced[words].add(key)
            if key in defined and not urls[key]:
                origin = (defined[key].option or "").strip()
            origins[words][origin].append(macro)
    for key, macro in defined.items():
        if key not in cited:
            yield macro, f"source {key!r} is never cited"
    for macro in macros:
        keys = sourced.get(navi_words(macro.arguments[0].text)) if macro.name == "Example*" else None
        if keys:
            yield macro, (
                f"\\Example* {spelling(macro.arguments[0].text)!r} is cited elsewhere from "
                f"{', '.join(map(repr, sorted(keys)))}: it cites "
                f"{'that key' if len(keys) == 1 else 'one of them'}"
            )
    # a line keeps its origin wherever it is quoted
    for by_origin in origins.values():
        if len(by_origin) < 2:
            continue
        named = ", ".join(repr(origin) if origin else "none" for origin in sorted(by_origin))
        for origin, places_cited in sorted(by_origin.items()):
            for macro in places_cited:
                yield macro, (
                    f"\\Example {spelling(macro.arguments[0].text)!r} is cited with the origins "
                    f"{named}: a line has one origin wherever it is quoted"
                )
    yield from check_entry_sources(macros)


# The kinds of a scoped block, \Sources[kind: spelling]{..}, that name a part
# of their body by its spelling, each with the macros it matches against and
# how a message names them. A part matches where its first argument, markup
# removed, is the spelling; a pronunciation is a colloquial one's IPA so read.
SPELLED_SCOPES = {
    "variant": (VARIANTS, "\\Variant"),
    "Reef": (("Reef",), "\\Reef"),
    "phrase": (("Phrase",), "\\Phrase"),
    "pronunciation": (("Pronunciation",), "colloquial \\Pronunciation"),
}

# The reason naming the part a scoped block of each kind is about, and a
# form's plain block the form, never written in its block, plain or changed:
# the block already says the page gives that part (own_reason).
OWN_PART_REASONS = {"variant": "variant", "Reef": "Reef", "pronunciation": "colloquial pronunciation"}
FORM_REASON = "form"

# The kinds of a scoped block, \Sources[kind: text]{..}, whose text says what
# the source shows of the part it is about, for a person to map to the entry:
# only the kind is checked, and the text may hold commas. A subuse is a use.
DESCRIBED_SCOPES = ("sense", "use", "note")

# The argument of each citing macro that holds its key.
KEY_INDEX = {"Example": -1, "SourceFor": 0}


def source_owner(macro: Macro) -> Macro | None:
    """The headword or form in whose body a macro stands."""
    parent = macro.parent
    while parent is not None and parent.name not in ("Headword", FORM_MACRO):
        parent = parent.parent
    return parent


def block_scope(block: Macro) -> tuple[str, str] | None:
    """A \\Sources block's scope, its kind and the spelling it names, markup
    removed and spaces run together, or for a described kind its text, spaces
    run together; None for a body's plain block."""
    if block.option is None:
        return None
    kind, _, what = block.option.partition(":")
    kind = kind.strip()
    return kind, " ".join(what.split()) if kind in DESCRIBED_SCOPES else spelling(what)


def own_reason(block: Macro) -> str | None:
    """The reason naming the part a block is about, given by the block being
    there: a form's plain block's form, a scoped block's of OWN_PART_REASONS;
    None for the headword's plain block and the other scoped ones."""
    scope = block_scope(block)
    if scope is None:
        return FORM_REASON if block.parent is not None and block.parent.name == FORM_MACRO else None
    return OWN_PART_REASONS.get(scope[0])


def spelled_parts(macros: Iterable[Macro]) -> defaultdict[tuple[Macro, str, str], list[Macro]]:
    """The parts a spelled scope may name, by their owner, the headword or
    form in whose body they stand, their kind and their spelling."""
    parts: defaultdict[tuple[Macro, str, str], list[Macro]] = defaultdict(list)
    for macro in macros:
        owner = source_owner(macro)
        if owner is None or not macro.arguments:
            continue
        for kind, (part_macros, _) in SPELLED_SCOPES.items():
            if macro.name in part_macros and (kind != "pronunciation" or macro.option == COLLOQUIAL):
                parts[owner, kind, spelling(macro.arguments[0].text)].append(macro)
    return parts


def source_dates(macros: Iterable[Macro]) -> dict[str, tuple[str, tuple[date, date]]]:
    """Each source's date as written and the interval it stands for; a
    source without a date, or with one that is none, an error at its
    definition, is left out."""
    dates: dict[str, tuple[str, tuple[date, date]]] = {}
    for macro in macros:
        if macro.name != "DefineSource":
            continue
        written = macro.arguments[3].text.strip()
        try:
            dates.setdefault(macro.arguments[0].text.strip(), (written, date_interval(written)))
        except ValueError:
            pass  # reported by check_sources
    return dates


def check_entry_sources(macros: list[Macro]) -> Iterator[tuple[Macro, str]]:
    """\\Sources blocks: last in a headword's or a form's body, its plain
    block, about that body's own word, first and once, then its scoped blocks,
    each about one part of the body named by its kind and spelling
    (SPELLED_SCOPES), matching one part, in the order of their parts, or by
    its kind and what the source shows (DESCRIBED_SCOPES), anywhere among
    them, no scope twice. Each holds only \\SourceFor lines, checked by
    check_source_lines, and after them \\SourceUnknown ones, checked by
    check_unknown_lines; its \\SourceFor lines are its part's history
    (check_history). None is printed."""
    children = children_of(macros)
    parts = spelled_parts(macros)
    dates = source_dates(macros)
    types = printed_word_types(macros)
    blocks: defaultdict[Macro, list[Macro]] = defaultdict(list)
    for macro in macros:
        if macro.name in SOURCE_LINES and (macro.parent is None or macro.parent.name != "Sources"):
            yield macro, f"\\{macro.name} outside \\Sources: a body's sources stand together at its end"
        if macro.name != "Sources":
            continue
        owner = macro.parent
        if (
            owner is None
            or owner.name not in ("Headword", FORM_MACRO)
            or macro.container is not owner.arguments[-1]
        ):
            yield macro, "\\Sources stands in a headword's or a form's body, not in a part"
            continue
        blocks[owner].append(macro)
    for owner, owned in blocks.items():
        body = owner.arguments[-1]
        what = "entry" if owner.name == "Headword" else "form"
        scopes: set[tuple[str, str]] = set()
        last_part: Macro | None = None  # the part of the last spelled block
        for index, block in enumerate(owned):
            following = owned[index + 1].start if index + 1 < len(owned) else body.end
            if block.source[block.end:following].strip():
                yield block, f"\\Sources stands last in the {what}: nothing follows it but its other blocks"
            scope = block_scope(block)
            part = None
            if scope is None:
                if any(block_scope(earlier) is None for earlier in owned[:index]):
                    yield block, "a second \\Sources in the body without a scope: one block holds all its sources"
                elif index:
                    yield block, "\\Sources without a scope after a scoped one: the plain block stands first"
            else:
                about = f"{scope[0]}: {scope[1]}"
                part = yield from check_scope(block, owner, scope, parts, scopes)
                if part is not None:
                    if last_part is not None and part.start < last_part.start:
                        yield block, (
                            f"\\Sources[{about}] after the block of a later part: spelled scopes stand "
                            "in the order of their parts"
                        )
                    last_part = part
                scopes.add(scope)
            lines = yield from check_source_lines(block, children[block], own_reason(block))
            yield from check_unknown_lines(block, children[block], own_reason(block))
            yield from check_history(lines, dates, own_reason(block))
            own_types = types.get(part, set())  # a variant's, where it prints its own
            printed = own_types or types.get(owner) or types.get(enclosing_headword(owner), set())
            yield from check_page_labels(lines, printed, scope is None or bool(own_types))


def check_scope(
    block: Macro,
    owner: Macro,
    scope: tuple[str, str],
    parts: dict[tuple[Macro, str, str], list[Macro]],
    scopes: set[tuple[str, str]],
) -> Iterator[tuple[Macro, str]]:
    """A scoped block's kind is known, it names something, in no earlier
    block of its owner (scopes), and a spelled kind's spelling names one part
    of that kind in its owner's body; returns that part, or None, always for
    a described kind."""
    kind, word = scope
    if kind not in SPELLED_SCOPES and kind not in DESCRIBED_SCOPES:
        yield block, (
            f"\\Sources[{block.option}]: unknown kind {kind!r}; a scope is "
            f"{', '.join(SPELLED_SCOPES)}, a colon and the part's spelling, or "
            f"{', '.join(DESCRIBED_SCOPES)}, a colon and what the source shows"
        )
        return None
    if not word:
        what = "its spelling" if kind in SPELLED_SCOPES else "what the source shows"
        yield block, f"\\Sources[{block.option}] names no {kind}: write {what} after the colon"
        return None
    if scope in scopes:
        yield block, f"\\Sources[{kind}: {word}]: the same scope as an earlier block; one block to a scope"
        return None
    if kind in DESCRIBED_SCOPES:
        return None
    found = parts.get((owner, kind, word), [])
    label = SPELLED_SCOPES[kind][1]
    where = "entry's" if owner.name == "Headword" else "form's"
    if not found:
        yield block, (
            f"\\Sources[{kind}: {word}] matches no {label} of the {where} body"
            + (": a part in a form has its block in the form's" if owner.name == "Headword" else "")
        )
        return None
    if len(found) > 1:
        yield block, f"\\Sources[{kind}: {word}] matches {len(found)} {label} of the {where} body, not one"
        return None
    return found[0]


# Each reason's place in a line: the plain parts, the changed ones, the
# confirmed ones, copy, in SOURCE_REASONS' order; unchecked, standing alone,
# has none.
REASON_PLACES = {reason: place for place, reason in enumerate(SOURCE_REASONS) if reason != UNCHECKED}
# The lines a \Sources block holds.
SOURCE_LINES = ("SourceFor", "SourceUnknown")


def page_label(reason: str) -> str | None:
    """The word type a page gives by word type as X, its own label; empty
    where none is named, None for any other reason."""
    if reason != WORD_TYPE_AS and not reason.startswith(f"{WORD_TYPE_AS} "):
        return None
    return reason.removeprefix(WORD_TYPE_AS).strip()


def reason_known_as(reason: str) -> str:
    """A reason as the table of reasons knows it: word type as X is a plain
    word type."""
    return WORD_TYPE if page_label(reason) is not None else reason


def printed_word_types(macros: Iterable[Macro]) -> defaultdict[Macro, set[str]]:
    """The word types each headword, form and variant prints as its own: its
    head's and its senses', not one a gloss names."""
    types: defaultdict[Macro, set[str]] = defaultdict(set)
    for macro in macros:
        if macro.name != "Grammar" or in_gloss(macro):
            continue
        owner = enclosing_variant(macro) or source_owner(macro)
        if owner is not None and (macro.parent is owner or sense_grammar(macro)):
            types[owner].update(label_list(macro))
    return types


def check_page_labels(lines: list[Macro], printed: set[str], strict: bool) -> Iterator[tuple[Macro, str]]:
    """word type as X says that the entry prints another word type than the
    page's X: never, strict, any of those printed, at a plain block its
    body's at any sense, at a variant's the variant's own; else, at a scoped
    block not saying which sense it is about, never the only one printed."""
    for line in lines:
        for item in line.arguments[1].text.split(","):
            label = page_label(item.strip())
            if label and label in printed and (strict or len(printed) == 1):
                yield line, (
                    f"\\SourceFor{{{line.arguments[0].text.strip()}}}: {item.strip()!r}, and the entry prints "
                    f"{label} itself: the page gives a plain {WORD_TYPE!r}"
                )


def check_unknown_lines(
    block: Macro, inside_block: list[Macro], own: str | None
) -> Iterator[tuple[Macro, str]]:
    """A block's \\SourceUnknown lines, the printed parts no page gives: after
    every \\SourceFor, each naming parts (UNKNOWN_PARTS), not own, the part the
    block is about, each once for the same piece of it, the option. A part
    may have a source in the block as well, a page that gives it otherwise
    than printed."""
    named: set[tuple[str | None, str]] = set()
    last = max((line.start for line in inside_block if line.name == "SourceFor"), default=-1)
    for line in inside_block:
        if line.name != "SourceUnknown":
            continue
        said = unknown_line(line)
        if line.start < last:
            yield line, f"{said} stands last in its block, after its sources"
        if line.option == "":
            yield line, f"{said} names no piece of the part in its brackets: name it or drop them"
        text = line.arguments[0].text
        if not text.strip():
            yield line, f"{said} names no part: one or more of {', '.join(UNKNOWN_PARTS)}"
            continue
        items = [item.strip() for item in text.split(",")]
        if not all(items):
            yield line, f"{said}: an empty part; parts are a comma list"
        here: set[str] = set()
        for item in filter(None, items):
            if item in here:
                yield line, f"{said} names {item!r} twice"
            elif item not in UNKNOWN_PARTS:
                yield line, f"{said}: unknown part {item!r}; one of {', '.join(UNKNOWN_PARTS)}"
            elif item == own:
                yield line, f"{said}: {item!r} in the block of that part: the block already says which part it is about"
            elif (line.option, item) in named:
                yield line, f"{said}: {item!r} is named unknown already in the block"
            here.add(item)
        named.update((line.option, item) for item in here)


def unknown_line(line: Macro) -> str:
    """A \\SourceUnknown as written."""
    piece = f"[{line.option}]" if line.option is not None else ""
    return f"\\SourceUnknown{piece}{{{line.arguments[0].text.strip()}}}"


def check_source_lines(
    block: Macro, inside_block: list[Macro], own: str | None
) -> Iterator[tuple[Macro, str]]:
    """A block's \\SourceFor lines, returned: each key once, each reason
    known (word type as X with its label), none with a colon nor own, the
    reason naming the block's own part (own_reason), plain or changed, the
    reasons in the table's order (REASON_PLACES), unchecked alone on its
    line, copy never on the first line nor with unchecked; no line without
    reasons. Nothing but these lines and \\SourceUnknown ones in the block."""
    inside = block.arguments[0]
    lines = [c for c in inside_block if c.name == "SourceFor"]
    rest = block.source[inside.start:inside.end]
    for line in reversed([c for c in inside_block if c.name in SOURCE_LINES]):
        rest = rest[:line.start - inside.start] + rest[line.end - inside.start:]
    if rest.strip() or any(c.name not in SOURCE_LINES for c in inside_block):
        yield block, "\\Sources holds only \\SourceFor{key}{reasons} and \\SourceUnknown{parts} lines"
    if not inside_block:
        yield block, "an empty \\Sources: drop it or give it its sources"
    seen: set[str] = set()
    for line in lines:
        key = line.arguments[0].text.strip()
        if key in seen:
            yield line, f"\\SourceFor{{{key}}} twice in the block: one line, all its reasons"
        seen.add(key)
        text = line.arguments[1].text
        if not text.strip():
            yield line, (
                f"\\SourceFor{{{key}}}{{{text}}}: no reasons; a line names the parts its page gives "
                "first, and a page giving nothing new is dropped"
            )
            continue
        items = [item.strip() for item in text.split(",")]
        if not all(items):
            yield line, f"\\SourceFor{{{key}}}: an empty reason; reasons are a comma list"
        named: set[str] = set()
        for item in filter(None, items):
            if ":" in item:
                yield line, (
                    f"\\SourceFor{{{key}}}: {item!r} with a colon: a form's reasons stand in a "
                    "\\Sources last in the form's body, a part's in a scoped block "
                    "(\\Sources[variant: ..], [sense: ..])"
                )
            elif page_label(item) == "":
                yield line, (
                    f"\\SourceFor{{{key}}}: {item!r} names no word type: {WORD_TYPE_AS} adv., the page's own label"
                )
            elif (page_label(item) or "").endswith(CHANGED):
                yield line, (
                    f"\\SourceFor{{{key}}}: {item!r}: a later page that changes the word type "
                    f"gives '{WORD_TYPE}{CHANGED}', without its label"
                )
            elif (page_label(item) or "").endswith(CONFIRMED):
                yield line, (
                    f"\\SourceFor{{{key}}}: {item!r}: a later page that confirms the word type "
                    f"gives '{WORD_TYPE}{CONFIRMED}', without its label"
                )
            elif item == PLAIN_CONFIRMED:
                yield line, (
                    f"\\SourceFor{{{key}}}: the plain {PLAIN_CONFIRMED!r} is gone: name each part the "
                    f"page confirms, 'spelling{CONFIRMED}', 'meaning{CONFIRMED}', "
                    f"'{WORD_TYPE}{CONFIRMED}' and the like, or drop it where it confirms none"
                )
            elif reason_known_as(item) not in SOURCE_REASONS:
                yield line, f"\\SourceFor{{{key}}}: unknown reason {item!r}; one of {', '.join(SOURCE_REASONS)}"
            elif own is not None and item.removesuffix(CHANGED).removesuffix(CONFIRMED) == own:
                yield line, (
                    f"\\SourceFor{{{key}}}: {item!r} in the block of that part: the block already says "
                    "the page gives it; drop it"
                )
            if item in named:
                yield line, f"\\SourceFor{{{key}}} gives {item!r} twice"
            named.add(item)
        placed = [item for item in filter(None, items) if reason_known_as(item) in REASON_PLACES]
        ordered = sorted(placed, key=lambda item: REASON_PLACES[reason_known_as(item)])
        if placed != ordered:
            yield line, (
                f"\\SourceFor{{{key}}}: reasons in the table's order, the plain parts, the changed "
                f"ones, the confirmed ones, copy: {', '.join(ordered)}"
            )
        if UNCHECKED in named and COPY in named:
            yield line, (
                f"\\SourceFor{{{key}}}: 'copy' never stands with 'unchecked': the lost page's line "
                "gives what its text gave, and the copy shows its wording"
            )
        elif UNCHECKED in named and len(named) > 1:
            yield line, (
                f"\\SourceFor{{{key}}}: 'unchecked' stands alone on its line: what the source "
                "gives is for the owner to check"
            )
        if COPY in named and line is lines[0]:
            yield line, (
                f"\\SourceFor{{{key}}}: 'copy' with no line before it in the block: a copy shows "
                "the wording of a lost page cited on an earlier line of the same block"
            )
    return lines


def check_history(
    lines: list[Macro], dates: dict[str, tuple[str, tuple[date, date]]], own: str | None
) -> Iterator[tuple[Macro, str]]:
    """A converted block's lines as its part's history: spelling, stress and
    pronunciation plain on one line at most, X changed after a line giving
    plain X (or an unchecked one), X confirmed after a line giving X, plain
    or changed (or an unchecked one), so never on the block's first line,
    and the lines in date order: a line out of
    place only where its earliest day comes after the latest of a line below
    it, a line whose source's date is an error at its definition left out.
    The block's own part is
    check_source_lines' to report."""
    given: dict[str, Macro] = {}  # each part given plain, at its first line
    stated: set[str] = set()  # each part given plain or changed
    unchecked = False
    for line in lines:
        key = line.arguments[0].text.strip()
        items = [item.strip() for item in line.arguments[1].text.split(",")]
        for item in items:
            if item in PLAIN_ONCE and item in given:
                first = given[item].arguments[0].text.strip()
                yield line, (
                    f"\\SourceFor{{{key}}}: a second plain {item!r} in the block, after "
                    f"\\SourceFor{{{first}}}: the part is given once; a later source that "
                    f"replaces it says '{item}{CHANGED}', one that repeats it is dropped"
                )
            elif item.endswith(CHANGED) and item in SOURCE_REASONS and not unchecked and item != f"{own}{CHANGED}":
                part = item.removesuffix(CHANGED)
                if part not in given:
                    yield line, (
                        f"\\SourceFor{{{key}}}: {item!r} with no line before it giving {part!r}: a "
                        "change replaces an earlier statement of the part in the same block, "
                        "or follows an unchecked line"
                    )
            elif item.endswith(CONFIRMED) and item in SOURCE_REASONS and not unchecked and item != f"{own}{CONFIRMED}":
                part = item.removesuffix(CONFIRMED)
                if part not in stated:
                    yield line, (
                        f"\\SourceFor{{{key}}}: {item!r} with no line before it giving {part!r}: a "
                        "page confirms what an earlier line of the same block gave, or what an "
                        "unchecked line before it gave"
                        + (", never on a block's first line" if line is lines[0] else "")
                    )
        for item in map(reason_known_as, items):
            if item in SOURCE_PARTS:
                given.setdefault(item, line)
            stated.add(item.removesuffix(CHANGED))
        unchecked = unchecked or UNCHECKED in items
    dated = [(line, dates[key]) for line in lines if (key := line.arguments[0].text.strip()) in dates]
    for index, (line, (written, (earliest, _))) in enumerate(dated):
        later = next(
            ((other, other_written) for other, (other_written, (_, latest)) in dated[index + 1:] if earliest > latest),
            None,
        )
        if later is not None:
            other, other_written = later
            yield line, (
                f"\\SourceFor{{{line.arguments[0].text.strip()}}} ({written}) stands before "
                f"\\SourceFor{{{other.arguments[0].text.strip()}}} ({other_written}), an earlier "
                "source: a block's lines stand in date order"
            )


def variant_notices(macros: list[Macro]) -> Iterator[tuple[Macro, str, str]]:
    """Each \\Variant or \\Variant* whose headword's or form's body has no
    \\Sources[variant: ..] for it."""
    scoped = {
        (macro.parent, *scope)
        for macro in macros
        if macro.name == "Sources" and (scope := block_scope(macro)) is not None
    }
    for macro in macros:
        if macro.name not in VARIANTS or not macro.arguments:
            continue
        owner = source_owner(macro)
        word = spelling(macro.arguments[0].text)
        if owner is not None and (owner, "variant", word) not in scoped:
            yield macro, "variants without sources", (
                f"{anchor_of(owner)}'s variant {word!r} has no \\Sources[variant: {word}]"
            )


def block_place(line: Macro) -> str:
    """Where a line of a \\Sources block stands, for a notice: its headword or
    form, and the block's scope."""
    owner = source_owner(line)
    block = line.parent.option if line.parent is not None and line.parent.option else None
    return f"{anchor_of(owner) if owner is not None else '?'}" + (f" [{block}]" if block else "")


def unchecked_notices(macros: list[Macro]) -> Iterator[tuple[Macro, str, str]]:
    """Each unchecked line, the owner's worklist: audio or video whose
    content no one could read."""
    for macro in macros:
        if macro.name != "SourceFor":
            continue
        if UNCHECKED in (item.strip() for item in macro.arguments[1].text.split(",")):
            yield macro, "unchecked lines", (
                f"{block_place(macro)}: \\SourceFor{{{macro.arguments[0].text.strip()}}}{{unchecked}}: for the owner to check"
            )


def unknown_notices(macros: list[Macro]) -> Iterator[tuple[Macro, str, str]]:
    """Each \\SourceUnknown: printed parts no page gives."""
    for macro in macros:
        if macro.name == "SourceUnknown" and macro.arguments:
            yield macro, "parts of unknown source", (
                f"{block_place(macro)}: {unknown_line(macro)}: printed, and no page gives it"
            )


def source_notices(macros: list[Macro]) -> Iterator[tuple[Macro, str, str]]:
    """One Na'vi sentence cited from two keys: the reader is sent to two pages
    for one line. A variant without a block of its own, a worklist: it is not
    regular, so its sources say what they give of it. Each unchecked line,
    and each part of unknown source."""
    yield from variant_notices(macros)
    yield from unchecked_notices(macros)
    yield from unknown_notices(macros)
    keys: dict[str, dict[str, Macro]] = defaultdict(dict)
    for macro in macros:
        if macro.name == "Example":
            keys[navi_words(macro.arguments[0].text)].setdefault(macro.arguments[-1].text.strip(), macro)
    for by_key in keys.values():
        if len(by_key) > 1:
            first = min(by_key.values(), key=lambda m: (m.path.as_posix(), m.line))
            yield first, "sentences under two keys", (
                f"{spelling(first.arguments[0].text)!r} is cited from "
                f"{', '.join(map(repr, sorted(by_key)))}"
            )


def top_level(text: str) -> str:
    """The text without its braced groups: a / or \\slash inside braces is
    left alone by the macros."""
    out: list[str] = []
    depth = 0
    escaped = False
    for character in text:
        if escaped:
            escaped = False
        elif character == "\\":
            escaped = True
        elif character == "{":
            depth += 1
            continue
        elif character == "}":
            depth = max(depth - 1, 0)
            continue
        if depth == 0:
            out.append(character)
    return "".join(out)


def check_repeated_examples(macros: list[Macro]) -> Iterator[tuple[Macro, str]]:
    """One sentence (navi_words) once in an entry: in its head and senses, or in
    one of its forms; the forms of a headword each count apart, so a sentence
    holding two of them may stand under both."""
    seen: dict[tuple[int, str], Macro] = {}
    for macro in macros:
        if macro.name not in ("Example", "Example*"):
            continue
        scope = macro.parent
        while scope is not None and scope.name not in ("Headword", FORM_MACRO):
            scope = scope.parent
        if scope is None:
            continue
        first = seen.setdefault((id(scope), navi_words(macro.arguments[0].text)), macro)
        if first is not macro:
            yield macro, (
                f"\\{macro.name} {spelling(macro.arguments[0].text)!r} stands twice in one "
                f"{'form' if scope.name == FORM_MACRO else 'entry'} (line {first.line}): keep it where it illustrates"
            )


# A label or note that says an example leaves its word out on purpose.
OMISSION_PATTERN = re.compile(r"\bomit|left out|leave out|in its place", re.IGNORECASE)
NOTE_PATTERN = re.compile(r"\\Note\s*\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\}")
# A translation that is a meaning: \emph{..} whole, its notes and end mark aside.
MEANING_PATTERN = re.compile(r"\\emph\s*\{(?:[^{}]|\{[^{}]*\})*\}\s*[.!?]?")
# A quoted part this long is a cut sentence; shorter ones are phrases and idioms
# that a sentence may hold translated in its own way.
CUT_MIN_WORDS = 4


def is_meaning(translation: str) -> bool:
    """The translation gives a meaning (an idiom's, a proverb's), not the words."""
    return MEANING_PATTERN.fullmatch(NOTE_PATTERN.sub("", translation).strip()) is not None


def example_key(macro: Macro) -> str:
    """The key an \\Example cites; an \\Example* has none."""
    return " ".join(macro.arguments[-1].text.split()) if macro.name == "Example" else ""


def english_words(text: str) -> str:
    """A translation's words: markup, quotation marks, punctuation and case set aside."""
    plain = unquoted(spelling(text)).replace("’", "'")
    return " ".join(re.sub(r"[^\w']+", " ", plain.lower()).split())


def says_word_left_out(macro: Macro, before: int) -> bool:
    """The labels of the uses an example stands in, the text between it and
    the example before it in its argument (a \\Note there), or a \\Note in its
    own translation say its word is left out."""
    if any(OMISSION_PATTERN.search(note) for note in NOTE_PATTERN.findall(macro.arguments[1].text)):
        return True
    container = macro.container
    if container is not None and OMISSION_PATTERN.search(macro.source, max(container.start, before), macro.start):
        return True
    node = macro.parent
    while node is not None:
        if node.name in ("Use", "SubUse") and OMISSION_PATTERN.search(
            macro.source, node.start, node.arguments[-1].start
        ):
            return True
        node = node.parent
    return False


def label_forms(macro: Macro) -> list[str]:
    """The Na'vi a use's label names in bold, \\B{..} or \\N![..]{..}, for each use an example stands in."""
    forms = []
    node = macro.parent
    while node is not None:
        if node.name in ("Use", "SubUse"):
            label = macro.source[node.start : node.arguments[-1].start]
            forms += [
                spelling(bold)
                for bold in re.findall(r"\\(?:B\s*|N!\[[^\]{}]*\])\{((?:[^{}]|\{[^{}]*\})*)\}", label)
            ]
        node = node.parent
    return forms


def check_placement(macros: list[Macro]) -> Iterator[tuple[Macro, str]]:
    """Examples that hold no form of their entry's words (any spelling of its
    head, forms, variants and Reef forms, by navi_forms' lenient matcher),
    unless they say the word is left out."""
    spellings: dict[int, list[str]] = defaultdict(list)
    for macro in macros:
        if macro.name in ("Headword", FORM_MACRO):
            head = macro if macro.name == "Headword" else enclosing_headword(macro)
            if head is not None:
                spellings[id(head)].append(spelling(macro.arguments[1].text))
        elif macro.name in ("Variant", "Variant*", "Reef", "Redirects"):
            head = enclosing_headword(macro)
            if head is not None:
                spellings[id(head)].append(spelling(macro.arguments[0].text))
    previous_end: dict[int, int] = {}
    for macro in macros:
        # the text an example's note may stand in: back to the sibling before it, a note aside
        before = previous_end.get(id(macro.container), 0)
        if macro.name != "Note":
            previous_end[id(macro.container)] = macro.end
        if macro.name not in ("Example", "Example*"):
            continue
        head = enclosing_headword(macro)
        if head is None:
            continue
        words = navi_tokens(spelling(macro.arguments[0].text))
        if any(navi_shows(words, written) for written in [*spellings[id(head)], *label_forms(macro)]):
            continue
        if says_word_left_out(macro, before):
            continue
        yield macro, (
            f"\\{macro.name} {spelling(macro.arguments[0].text)!r} holds no form of "
            f"{spelling(head.arguments[1].text)!r}: move it to the entry or form it shows, "
            "or say in its use or in a note that the word is left out"
        )


def check_cuts(macros: list[Macro]) -> Iterator[tuple[Macro, str]]:
    """A sentence of CUT_MIN_WORDS words or more quoted on its own and inside a
    longer example of the same key, its own translation not among the longer
    one's words. A sentence another source gives is no cut, and a meaning set
    in \\emph (an idiom's, a proverb's) is no translation of the words."""
    examples = [macro for macro in macros if macro.name in ("Example", "Example*")]
    translations: dict[tuple[str, str], str] = {}
    for macro in examples:
        if is_meaning(macro.arguments[1].text):
            continue
        cited = (navi_words(macro.arguments[0].text), example_key(macro))
        translations.setdefault(cited, english_words(macro.arguments[1].text))
    for macro in examples:
        if is_meaning(macro.arguments[1].text):
            continue
        whole = navi_words(macro.arguments[0].text).split()
        english = f" {english_words(macro.arguments[1].text)} "
        for size in range(CUT_MIN_WORDS, len(whole)):
            for start in range(len(whole) - size + 1):
                part = " ".join(whole[start : start + size])
                cited = (part, example_key(macro))
                if cited in translations and f" {translations[cited]} " not in english:
                    yield macro, (
                        f"{part!r} is translated {translations[cited]!r} alone, otherwise inside "
                        f"\\{macro.name} {spelling(macro.arguments[0].text)!r}: a cut takes the words "
                        "its whole's translation gives it"
                    )


def check_example_copies(macros: list[Macro]) -> Iterator[tuple[Macro, str]]:
    """The copies of one sentence (equal navi_words), each \\Example citing it,
    carry one Na'vi text, one translation and one key: every copy that differs
    from the first is named. (An \\Example* beside a sourced copy, and a line's
    origin, are check_sources'.)"""
    first: dict[str, Macro] = {}
    for macro in macros:
        if macro.name != "Example":
            continue
        fields = example_fields(macro)
        model = first.setdefault(navi_words(macro.arguments[0].text), macro)
        if model is macro:
            continue
        differ = [name for name, a, b in zip(("Na'vi", "translation", "key"), example_fields(model), fields) if a != b]
        if differ:
            yield macro, (
                f"\\Example {spelling(macro.arguments[0].text)!r}: the copies of a sentence "
                f"differ in {' and '.join(differ)} from {model.path.name}:{model.line}; "
                "every copy carries the same text"
            )


def example_fields(macro: Macro) -> tuple[str, str, str]:
    """An \\Example's Na'vi, translation (with its literal reading) and key, as
    written, runs of spaces and line breaks as one space."""
    first, second, key = (" ".join(macro.arguments[i].text.split()) for i in (0, 1, -1))
    reading = macro.source[macro.arguments[-1].end + 1 : macro.end]
    return first, second + " ".join(reading.split()), key


@cache
def label_abbreviations() -> frozenset[str]:
    """The labels that are abbreviations, n., vin., coll."""
    return frozenset(label for label in (*GRAMMAR, *CATEGORIES, *VARIANT_LABELS) if label.endswith("."))


def ends_in_abbreviation(text: str) -> bool:
    """Whether text's last word is an abbreviation (a label's, n., vin.,
    or s.t., e.g., ..), whose period is its own."""
    word = LAST_WORD_PATTERN.search(text.rstrip())
    return word is not None and (word[0] in label_abbreviations() or word[0] in TEXT_ABBREVIATIONS)


def quote_errors(source: str, start: int, end: int) -> Iterator[tuple[int, str]]:
    """Double quotes, ``..'', a single pair only inside them; a period inside
    the closing quote, none after one ending in ! or ?."""
    depth = 0
    for match in QUOTE_PATTERN.finditer(source, start, end):
        mark = match[0]
        if mark == "``":
            depth += 1
        elif mark == "''":
            depth = max(depth - 1, 0)
        elif mark == "`" and depth == 0:
            yield match.start(), "a single quote, `..': write double quotes, ``..''"
        elif mark.endswith("."):
            yield match.start(), f"{mark!r}: the period goes inside the closing quote, .''; none after ! or ?"
            depth = max(depth - 1, 0)


def whole_quote(text: str) -> bool:
    """Whether a translation is one quoted span, a note or literal reading
    after it at most."""
    text = text.strip()
    if not text.startswith("``"):
        return False
    close = text.find("''")
    if close < 0 or "``" in text[2:close]:
        return False
    rest = text[close + 2 :].strip(" .")
    return not rest or rest.startswith(("\\Note", "("))


def first_letter(text: str) -> str:
    """The first letter of a text, its commands and braces and an \\N's anchor
    dropped."""
    plain = re.sub(r"\\[A-Za-z]+\*?|[{}]", "", NAMED_PATTERN.sub("", text))
    match = re.search(r"[^\W\d_]", plain)
    return match[0] if match else ""


def check_example_case(macro: Macro, navi: str, english: str) -> Iterator[tuple[Macro, str]]:
    """A clause with an end mark starts with a capital; the translation's
    first letter follows the Na'vi's, but for a meaning in \\emph, a number
    or I first."""
    navi_first = first_letter(navi)
    if navi.lstrip().startswith("…"):
        return  # a cut out of a sentence
    if navi_first.islower() and re.search(r"[.!]['’]*$", navi.strip()):
        yield macro, (
            f"\\{macro.name}: a clause ending in . or ! starts with a capital; a phrase has "
            "neither (sentence form or phrase form)"
        )
    text = english.strip()
    if text.startswith(("\\emph", "\\on", "\\Ordinal", "\\Numeral")) or re.match(r"[(`']*I\b", text):
        return
    english_first = first_letter(text)
    if navi_first and english_first and navi_first.isupper() != english_first.isupper():
        yield macro, (
            f"\\{macro.name}: the translation's first letter does not follow the Na'vi's case"
        )


def check_dashes(macro: Macro, *texts: str) -> Iterator[tuple[Macro, str]]:
    """An example's dashes: -- spaced at a change of speaker (after an end
    mark), unspaced inside a sentence; never ---; no speaker letters."""
    for text in texts:
        for match in SPEAKER_DASH_PATTERN.finditer(text):
            if match.group(2, 3, 4) != (" ", "--", " "):
                yield macro, (
                    f"\\{macro.name}: {match[0].strip()!r} at a change of speaker; write ' -- '"
                )
        for match in INNER_DASH_PATTERN.finditer(text):
            if match.group(1, 2, 3) != ("", "--", ""):
                yield macro, (
                    f"\\{macro.name}: {match[0]!r} inside a sentence; write -- unspaced"
                )
        if SPEAKER_LETTER_PATTERN.search(text):
            yield macro, f"\\{macro.name}: speaker letters (A: ..); the dash marks the change"


def check_examples(macros: list[Macro]) -> Iterator[tuple[Macro | Location, str]]:
    """Examples, \\LINK in entries, literal translations written by hand and
    "topic" naming the case in an entry's prose."""
    translations: dict[int, list[tuple[int, int]]] = {}
    for macro in macros:
        if macro.name in TRANSLATION_MACROS:
            translations.setdefault(id(macro.source), []).append((macro.start, macro.end))
    yield from check_repeated_examples(macros)
    yield from check_example_copies(macros)
    # the examples standing in each part's body, for the notes after them
    examples_in: dict[int, list[Macro]] = defaultdict(list)
    for macro in macros:
        if macro.name in ("Example", "Example*") and macro.container is not None:
            examples_in[id(macro.container)].append(macro)
    for macro in macros:
        if macro.name in ("Example", "Example*"):
            navi, english = macro.arguments[0].text, macro.arguments[1].text
            if not navi.strip():
                yield macro, f"\\{macro.name} has an empty Na'vi field"
            if not english.strip():
                yield macro, f"\\{macro.name} has an empty English field"
            if HAND_JOINED_PATTERN.search(navi):
                yield macro, (
                    f"\\{macro.name} renderings must be separated by | , not "
                    "joined by \\emph{or} or \\B"
                )
            if SLASH_PATTERN.search(top_level(navi)):
                yield macro, (
                    f"\\{macro.name} Na'vi must use | between renderings and / "
                    "within one instead of \\slash"
                )
            if SLASH_PATTERN.search(top_level(english)):
                yield macro, f"\\{macro.name} must use / instead of \\slash"
            yield from check_dashes(macro, navi, english)
            yield from check_example_case(macro, navi, english)
            if re.search(r"[.?!]/", top_level(navi)):
                yield macro, (
                    f"\\{macro.name}: a / between whole sentences of the Na'vi; write | between "
                    "renderings, / only between words of one"
                )
            if "\\emph{or}" in english:
                yield macro, (
                    f"\\{macro.name}: \\emph{{or}} between alternatives in a translation; write /"
                )
            if NOTE_AFTER_MARK_PATTERN.search(english.strip()):
                yield macro, (
                    f"\\{macro.name}: a note after the translation's end mark; the mark goes "
                    "after the note, X \\Note{..}."
                )
            if any(NOTE_IN_SQUARE_PATTERN.search(m[0]) for m in SQUARE_PATTERN.finditer(english)):
                yield macro, (
                    f"\\{macro.name}: a note in square brackets, which are for words supplied "
                    "in the translation; write \\Note{..}"
                )
            if whole_quote(english):
                yield macro, (
                    f"\\{macro.name}: quotes round the whole translation; drop them (a use "
                    "label marks a formula)"
                )
            if any("/{}" in text for text in (navi, english)):
                yield macro, f"\\{macro.name}: /{{}} between verse lines; write {{|}} in the Na'vi, | in the translation"
            if "|" in top_level(english) and VERSE_BREAK not in navi:
                yield macro, (
                    f"\\{macro.name}: | breaks the translation into lines and the Na'vi has no "
                    f"{VERSE_BREAK}; break both alike"
                )
            if VERSE_BREAK in navi and "|" not in top_level(english):
                reading = next(
                    (m for m in macros if m.name == "Literally" and m.parent is macro and m.container not in macro.arguments),
                    None,
                )
                part = macro.parent
                saying = part is not None and part.name in LABELLED and SAYING_PATTERN.search(part.option or "")
                if reading is not None and "|" not in reading.arguments[0].text:
                    yield macro, (
                        f"\\{macro.name}: {VERSE_BREAK} breaks the Na'vi into lines; break its "
                        "literal reading with | at the same places"
                    )
                elif reading is None and not saying:
                    yield macro, (
                        f"\\{macro.name}: {VERSE_BREAK} breaks the Na'vi into lines and the "
                        "translation has no |; break both alike"
                    )
        elif macro.name == "Literally":
            reading = macro.arguments[0].text.strip()
            if SLASH_PATTERN.search(top_level(reading)):
                yield macro, "\\Literally must use / instead of \\slash"
            parent = macro.parent
            if (
                parent is not None
                and parent.name in ("Example", "Example*")
                and macro.container is not None
                and macro.container in parent.arguments
                and NOTE_AND_MARK_PATTERN.fullmatch(macro.source[macro.end : macro.container.end])
            ):
                yield macro, (
                    "\\Literally closing an example's translation: write the reading as the "
                    "example's last argument, \\Example{..}{..}{key}[reading]"
                )
            if LITERAL_CAPITAL_PATTERN.match(reading):
                yield macro, f"literal reading {reading!r}: lower case, as a reading, not a sentence"
            if reading.startswith(("`", "'")) or reading.endswith("'"):
                yield macro, f"literal reading {reading!r}: no quotes round it"
            elif reading.endswith((".", "!", "?")) and not ends_in_abbreviation(reading):
                yield macro, f"literal reading {reading!r}: no end mark of its own; the translation's ends it"
        elif (
            macro.name == "Note"
            and macro.parent is not None
            and macro.parent.name in ("Sense", "Use", "SubUse")
            and macro.container is macro.parent.arguments[-1]
            and any(
                sibling.name in ("Example", "Example*") and sibling.start < macro.start
                for sibling in examples_in.get(id(macro.container), ())
            )
        ):
            yield macro, "\\Note after an example: a note stands before the examples, in the gloss"
        elif macro.name in ("LINK", "href") and enclosing_headword(macro) is not None:
            yield macro, f"\\{macro.name} in an entry: an entry cites a source by its key, in \\Example or \\Sources"
        elif macro.name == "Headword":
            body = macro.arguments[2]
            for match in ELLIPSIS_PATTERN.finditer(macro.source, body.start, body.end):
                line = macro.source.count("\n", 0, match.start()) + 1
                yield Location(macro.path, line), f"{match[0]!r}: write … for an ellipsis"
            for match in EMPH_PERIOD_PATTERN.finditer(macro.source, body.start, body.end):
                if not ends_in_abbreviation(match["body"] + "."):
                    line = macro.source.count("\n", 0, match.start()) + 1
                    yield Location(macro.path, line), (
                        "a period inside \\emph{..}'s brace: it goes after the brace, \\emph{..}."
                    )
            for position, message in quote_errors(macro.source, body.start, body.end):
                line = macro.source.count("\n", 0, position) + 1
                yield Location(macro.path, line), message
            for match in TIE_PATTERN.finditer(macro.source, body.start, body.end):
                line = macro.source.count("\n", 0, match.start()) + 1
                yield Location(macro.path, line), (
                    "a tie (~): write a space (after an abbreviation, between sentences), "
                    "or -- at a change of speaker"
                )
            for match in HAND_LITERAL_PATTERN.finditer(macro.source, body.start, body.end):
                line = macro.source.count("\n", 0, match.start()) + 1
                yield Location(macro.path, line), (
                    "literal translation written by hand must be \\Literally{..}"
                )
            for match in TOPIC_CASE_PATTERN.finditer(macro.source, body.start, body.end):
                spans = translations.get(id(macro.source), ())
                if any(start <= match.start() < end for start, end in spans):
                    continue
                line = macro.source.count("\n", 0, match.start()) + 1
                yield Location(macro.path, line), (
                    f"{match.group()!r} names the case, which is called topical"
                )


# Na'vi text, which the build hyphenates (navi_hyphenation.py): each macro's
# argument holding Na'vi, by its index in Macro.arguments, and \B{..} and
# \N{..} anywhere.
NAVI_ARGUMENTS = {
    "Example": 0,
    "Example*": 0,
    "N!": 1,
    "HL": 1,
    "Derivative": 1,
    "Variant": 0,
    "Variant*": 0,
    "Redirects": 0,
    "Headword": 1,
    FORM_MACRO: 1,
    "Reef": 0,
    "Spoken": 0,
    "Spoken*": 0,
    "Phrase": 0,
}
# \B, \N, and \N*: an italic Na'vi word in English text
NAVI_TEXT_PATTERN = re.compile(r"\\(?:B|N\*?(?:\[[^\]{}]*\])?)(?![A-Za-z])\s*(?=\{)")
# Hand markup Na'vi takes none of: the build breaks Na'vi between syllables
# only, and keeps an affix's hyphen (-ti, tì-) to its letters.
NAVI_HAND_MARKUP = (
    (re.compile(r"\\-"), "\\- in Na'vi: the build hyphenates Na'vi by its syllables; drop it"),
    (
        re.compile(r"\\mbox(?![A-Za-z])"),
        "\\mbox in Na'vi: the build breaks Na'vi only between syllables and keeps "
        "an affix's hyphen to its letters; drop it, keeping its text",
    ),
    (
        re.compile(r"\\hyp(?![A-Za-z])\s*(?:\{\})?"),
        "\\hyp{} in Na'vi: write -; the build hyphenates each piece",
    ),
)
# Hand markup a macro has replaced, anywhere in the book.
REPLACED_MARKUP = (
    (
        re.compile(r"\\Ref(?![A-Za-z])"),
        "\\Ref: write \\N!{anchor}, or \\N![anchor]{display}",
    ),
    (re.compile(r"\\em(?![A-Za-z])"), "\\em, {\\em ..}: write \\emph{..}"),
    (
        re.compile(r"\\hyp(?![A-Za-z])"),
        "\\hyp: write a plain - between the words; the build sets it as \\hyp",
    ),
    (
        re.compile(r"\\cb(?![A-Za-z])"),
        "\\cb: no source is printed in an entry but an example's code, which \\Example sets; "
        "a word's sources are the lines of its \\Sources",
    ),
    (
        re.compile(r"\\Source(?![A-Za-z])"),
        "\\Source in the text: no source is printed in an entry but an example's code; its key "
        "goes in the \\Sources block of the part its page gives, with its reasons",
    ),
    (
        re.compile(r"\\ding\s*\{43\}[\s~]*(?=\\N!|\\B(?![A-Za-z])|‹)"),
        "\\ding{43} before a reference: the pointing hand stands only in a \\SeeAlso list; "
        "write the reference plain",
    ),
    (
        re.compile(IPA_MACRO + r"\s*\{\s*\["),
        "\\I{[..]}: \\I sets the brackets itself; write \\I{..}, or \\I*{..} for IPA without them",
    ),
    (
        re.compile(r"\$\s*\\cdot\s*\$"),
        "$\\cdot$ by hand: an infix's centre dot is * in the IPA (\\I{\"t*a.R*on})",
    ),
)
# Markup that prints wrong wherever it stands, the chapters before the
# letters included, which no closed list of commands covers.
LAYOUT_MARKUP = (
    (
        re.compile(r"\\subitem(?![A-Za-z])"),
        "\\subitem, the index's command, sets no item: a nested itemize sets a sub-point",
    ),
    (
        re.compile(r"\\end\s*\{tabular\}\s*\\\\"),
        "\\\\ after \\end{tabular} ends the paragraph with an empty line: drop it, \\medskip for space",
    ),
    (re.compile(r"\\t\s*\{\s*\["), "a bracket inside \\t{..}: the tie is set over it; write [\\t{ts}..]"),
)
# A redirect written by hand in a letter file, which stops the build: it
# generates them (generated_redirects).
HAND_REDIRECT_PATTERN = re.compile(r"\\Redirect(?![A-Za-z])")
HAND_REDIRECT_MESSAGE = (
    "\\Redirect in a letter: redirects are generated from the variants and forms; "
    "declare one more with \\Redirects[labels]{..} in the head"
)
# A file read, or the document's end, in a comment: left from building a part
# of the book.
LEFTOVER_PATTERN = re.compile(r"\\(?:input|include)\s*\{|\\end\s*\{document\}")
# Outside the letters (the front matter, the main file), markup a macro sets.
FRONT_MATTER_MARKUP = (
    (
        re.compile(r"\\textsuperscript\s*\{\s*\\on(?![A-Za-z])"),
        "a homograph number by hand: numbers are generated; \\N!{..} prints its target's",
    ),
    (
        re.compile(r"\\textsc\s*\{\s*rn\b"),
        "a Reef mark by hand: write \\Reef{word}{IPA}, or Reef Na'vi in a sentence",
    ),
    (
        re.compile(r"\\include(?![A-Za-z])"),
        "\\include: read the file with \\input; a chapter starts its page itself (\\FrontChapter)",
    ),
)
# A Na'vi word shown broken by hyphens, \B{ter-kup}: an example of the
# hyphenation rule, unless a * marks it as a counter-example.
HYPHENATED_EXAMPLE_PATTERN = re.compile(r"(?<!\*)\\B\s*\{([^{}\\\s-][^{}\\\s]*-[^{}\\\s]*[^{}\\\s-])\}")


@cache
def bold_spans(source: str) -> tuple[tuple[int, int], ...]:
    """Where \\B and \\N hold Na'vi in the source."""
    spans = []
    for match in NAVI_TEXT_PATTERN.finditer(source):
        parsed = braced_argument(source, match.end())
        if parsed is not None:
            spans.append((match.end(), parsed[1]))
    return tuple(spans)


def navi_spans(source: str, macros: Iterable[Macro]) -> list[tuple[int, int]]:
    """Where Na'vi stands in the source: \\B, \\N and the Na'vi arguments."""
    spans = list(bold_spans(source))
    for macro in macros:
        index = NAVI_ARGUMENTS.get(macro.name)
        if index is not None and index < len(macro.arguments):
            argument = macro.arguments[index]
            spans.append((argument.start, argument.end))
    return spans


# A listed label set in \emph by hand ((\emph{name}) only in brackets: 'O,
# \emph{name}' stands for a name).
LISTED_LABEL_EMPH_PATTERN = re.compile(
    r"\\emph\s*\{\s*(?:"
    + "|".join(re.escape(label) for label in sorted(set(GRAMMAR + CATEGORIES) - {"name"}, key=len, reverse=True))
    + r")\s*\}|\(\s*\\emph\s*\{\s*name\s*\}\s*\)"
)
# Markup replaced inside a letter's Chapter environment, where / is active.
CHAPTER_MARKUP = (
    (re.compile(r"\\slash(?![A-Za-z])"), "\\slash in an entry: write /, which is set as \\slash"),
    (
        re.compile(r"\\FormMark(?![A-Za-z])"),
        "\\FormMark: the build generates a form's redirect, its headword added",
    ),
    (re.compile(r"\\DialectForm(?![A-Za-z])"), "\\DialectForm{rn}{word}{IPA}: write \\Reef{word}"),
    (
        re.compile(r"‹\s*\\N!|\\N!\{<[^{}]*>\}\s*›"),
        "‹› by hand round a reference: \\N!{<x>} prints the infix's brackets",
    ),
    # marks a macro sets, one shape each
    (re.compile(r"\\ding(?![A-Za-z])"), "\\ding in an entry: a sign is set by \\Category or a list"),
    (re.compile(r"\\\\(?![A-Za-z])"), "\\\\ in an entry: a part starts its own line"),
    (re.compile(r"\\textup(?![A-Za-z])"), "\\textup in an entry"),
    (
        re.compile(r"\\textsuperscript(?![A-Za-z])"),
        "\\textsuperscript in an entry: an ordinal is \\Ordinal{3}; homograph numbers are generated",
    ),
    (re.compile(r"\\frac(?![A-Za-z])"), "\\frac in an entry: write \\Fraction{1}{7}"),
    # quotes typed straight: ' (the glottal stop's letter in Na'vi too), `..', ``..''
    (re.compile(r"[‘’“”]"), "a curly quote in an entry: type the straight ' (`..' and ``..'' for quotes)"),
    # math, $..$, has no place in an entry; a dollar is \$
    (re.compile(r"(?<!\\)\$(?:[^$\\]|\\.)*\$"), "math in an entry: write the text (a dollar as \\$)"),
    (re.compile(r"\(decimal\)"), "a numeral's value by hand: write \\Numeral{56}"),
    (re.compile(r"\\emph\s*\{\s*control\s*\}"), "a control mark by hand: write \\Control{+} or \\Control{-}"),
    (re.compile(r"\bin (?:pre-)?‹(?:pre-)?\d›"), "an infix's slot by hand: write \\InfixSlot{1} after its \\Grammar"),
    (re.compile(r"\\Use\s*\[\s*\\Category"), "a use label takes its labels plain: \\Use[flora]"),
    (
        re.compile(r"\\Use\s*\[\s*\\Control"),
        "a control mark as a use label: a sense of its own, \\Control{+} before its gloss",
    ),
    (
        re.compile(r"(?<!\()\\emph\s*\{\s*(?:name|noun|verb)\s*\}"),
        "a placeholder by hand: write \\Placeholder{..}",
    ),
    (
        re.compile(r"\}\s*(?:\\emph\s*\{\s*or\s*\}|/)\s*\\Example(?![A-Za-z])"),
        "two examples joined by hand: two \\Example, or one with its renderings separated by |",
    ),
    (LISTED_LABEL_EMPH_PATTERN, "a listed label in \\emph: write \\Grammar{..} or \\Category{..}, in a gloss too"),
    (
        # the pointing hand stands only in a \SeeAlso list; a reference in a
        # sentence is plain: used with \N!{tsnì}, base: \N!{ki-}
        re.compile(r"\\See(?![A-Za-z])"),
        "\\See in an entry: the pointing hand stands only in a \\SeeAlso list; write the reference plain",
    ),
    (
        # \emph holding only Na'vi; a title of mixed words keeps its \emph
        re.compile(r"\\emph\s*\{\s*(?:\\N(?:\[[^\]{}]*\])?(?![A-Za-z])\s*\{(?:[^{}]|\{[^{}]*\})*\}\s*)+\}"),
        "an italic Na'vi word: write \\N*{..}, which sets the italics",
    ),
)
# The closed list of commands a letter's entries may hold: the package's
# macros, a few text commands, and the IPA's sounds inside IPA only. Commands
# with a message of their own (CHAPTER_MARKUP, REPLACED_MARKUP, \HL) are left
# to it.
OUTSIDE_ENTRIES = (
    "DefineSite", "DefineOrigin", "DefineSource", "LINK", "href", "HL",
    "FrontSection", "SectionRef",
)
ENTRY_COMMANDS = frozenset(
    {name.rstrip("*!") for name in SIGNATURES if name not in OUTSIDE_ENTRIES}
    | {"B", "N", "I", "cp", "on", "emph", "textsc", "$", "-"}
)
IPA_COMMANDS = frozenset({"textcorner", "t", "ae", "aeE", "optP", "s", "~", "uU"})
OWN_MESSAGE_COMMANDS = frozenset(
    {
        "em", "cb", "Source", "See", "ding", "slash", "FormMark", "Redirect", "DialectForm", "\\", "textup", "textsuperscript", "frac",
        "HL", "subitem", "hyp",
    }
)
# \I{..} and \I*{..}: IPA in free text.
IPA_PATTERN = re.compile(IPA_MACRO + r"\s*(?=\{)")
# \B{word} straight before \I{..}: a \Spoken written out by hand.
HAND_SPOKEN_PATTERN = re.compile(r"\\B\s*\{[^{}]*\}[\s~]*" + IPA_MACRO + r"\s*\{")


def free_ipa_errors(name: str, ipa: str) -> Iterator[str]:
    """An entry's \\I{..} checked as a \\Spoken's IPA is: its sounds, dots and
    stress places, and a stress on each word of two syllables or more, but in
    a fragment (\\I{"wE-})."""
    macro = Macro(name, (), ipa, 0, len(ipa), Path(), 0, None, None)
    for check in (
        lambda: check_ipa_sounds(macro, ipa, "Na'vi", REEF_SOUNDS),
        lambda: check_swallowed_space(macro, ipa),
        lambda: check_dot_spaces(macro, ipa),
        lambda: check_stresses(macro, ipa, needs_stress=True),
        lambda: check_monosyllables(macro, ipa),
    ):
        yield from (message for _, message in check())


# The macros holding IPA, with the index of their IPA argument.
IPA_ARGUMENTS ={"Pronunciation": 0, "Reef": 1, "Spoken": 1, "Spoken*": 1}


def ipa_spans(source: str, macros: Iterable[Macro]) -> list[tuple[int, int]]:
    """Where IPA stands: a pronunciation's, a Reef form's or a spoken word's
    IPA, and \\I{..}."""
    spans = []
    for macro in macros:
        index = IPA_ARGUMENTS.get(macro.name)
        if index is not None and index < len(macro.arguments):
            spans.append((macro.arguments[index].start, macro.arguments[index].end))
    for match in IPA_PATTERN.finditer(source):
        parsed = braced_argument(source, match.end())
        if parsed is not None:
            spans.append((match.end(), parsed[1]))
    return spans


def unlisted_commands(
    source: str, start: int, end: int, ipa: list[tuple[int, int]]
) -> Iterator[tuple[int, str]]:
    """Each command between start and end off the closed list, or an IPA
    sound outside IPA, with its message."""
    for match in MACRO_PATTERN.finditer(source, start, end):
        name = match.group("name") or match.group()[1:]
        if name in ENTRY_COMMANDS or name in OWN_MESSAGE_COMMANDS:
            continue
        if name in IPA_COMMANDS:
            if not any(a <= match.start() < b for a, b in ipa):
                yield match.start(), (
                    f"\\{name} outside IPA: an IPA sound stands in \\Pronunciation, \\Reef, \\Spoken or \\I"
                )
            continue
        yield match.start(), (
            f"\\{name} in an entry: not a command an entry may hold (the authoring reference lists them)"
        )


CONTROL_MARKS = ("+", "-")
INFIX_SLOT_PATTERN = re.compile(r"(?:pre-)?[1-9]")
# A usage note typed by hand, an \emph opening a bracket: \Note{..} sets it.
HAND_NOTE_PATTERN = re.compile(r"\(\s*(?=\\emph\s*\{)")


def in_navi(macro: Macro) -> bool:
    """Whether a macro stands in Na'vi: a Na'vi argument (a \\Phrase's phrase
    aside, which may hold a placeholder), \\B or \\N."""
    child, parent = macro, macro.parent
    while parent is not None:
        index = NAVI_ARGUMENTS.get(parent.name)
        if (
            parent.name != "Phrase"
            and index is not None
            and index < len(parent.arguments)
            and child.container is parent.arguments[index]
        ):
            return True
        child, parent = parent, parent.parent
    return any(start <= macro.start < end for start, end in bold_spans(macro.source))


# Na'vi in English text is written \N{..}: a headword's or form's spelling,
# and Na'vi, wherever an entry's English text names it. The English arguments,
# by index (a use's label is English too): a gloss, a note, a translation, a
# derivative's gloss, a literal reading, a phrase's gloss.
ENGLISH_ARGUMENTS = {
    "Sense": 0, "Use": 0, "SubUse": 0, "Note": 0, "Example": 1, "Example*": 1,
    "Derivative": 2, "Literally": 0, "Phrase": 1,
}
# Na'vi words English text names besides the headwords: the language, the people.
NAVI_WORDS = ("Na'vi",)
# English words spelled like a Na'vi headword, which English text holds bare.
ENGLISH_WORDS = frozenset({
    "a", "e", "few", "flew", "key", "law", "lie", "man", "new", "no", "paw", "pay", "raw",
    "run", "sang", "say", "set", "to", "um", "vin", "way", "win", "ya",
})
# A head's spelling the \N rule reads: words of letters, ' within them.
NAVI_WORD_SPELLING_PATTERN = re.compile(r"'?[^\W\d_][\w']*(?: '?[^\W\d_][\w']*)*")


def navi_spellings(macros: Iterable[Macro]) -> frozenset[str]:
    """The spellings of the headwords and forms (no affix), and Na'vi; the
    ENGLISH_WORDS left out."""
    words = set(NAVI_WORDS)
    for macro in macros:
        if macro.name in DERIVED_ANCHOR:
            word = spelling(macro.arguments[1].text)
            if NAVI_WORD_SPELLING_PATTERN.fullmatch(word) and word.lower() not in ENGLISH_WORDS:
                words.add(word)
    return frozenset(words)


# A word of the text: letters and the apostrophes within and after them, not
# a piece of a command's name or of a hyphenated word (del\-ta).
TEXT_WORD_PATTERN = re.compile(r"(?<![\w'\\-])'?[^\W\d_][\w']*")
NAVI_ENDING_PATTERN = re.compile(r"'[^\W\d_]+(?!\w)")


@cache
def navi_word_lookup(words: frozenset[str]) -> dict[str, tuple[str, ...]]:
    """The words lowercased, by their first word, the longest first."""
    lookup: dict[str, list[str]] = defaultdict(list)
    for word in words:
        lookup[word.split(" ")[0].lower()].append(word.lower())
    return {first: tuple(sorted(found, key=len, reverse=True)) for first, found in lookup.items()}


def navi_word_end(source: str, start: int, word: str, lookup: dict[str, tuple[str, ...]]) -> int | None:
    """Where one of the words starting at start ends, in any case, the text's
    word being word: a Na'vi ending it takes inside (Sorewn'ite), an English
    's outside (Rini's); None where none starts there. The first word is the
    text's word or a piece of it before an apostrophe, the longest first."""
    pieces = [word] + [word[:index] for index in range(len(word) - 1, 0, -1) if word[index] == "'"]
    for piece in pieces:
        for spelled in lookup.get(piece.lower(), ()):
            stop = start + len(spelled)
            if source[start:stop].lower() != spelled or (stop < len(source) and source[stop].isalnum()):
                continue
            ending = NAVI_ENDING_PATTERN.match(source, stop)
            if ending is not None and ending.group().lower() != "'s":
                return ending.end()
            return stop
    return None


def bare_navi_words(
    source: str, start: int, end: int, words: frozenset[str], skip: list[tuple[int, int]]
) -> Iterator[tuple[int, int]]:
    """Each of the words standing bare between start and end, in any case,
    outside the spans in skip: its start and end, a Na'vi ending inside
    (\\N{Sorewn'ite}), an English 's outside (\\N{Rini}'s). A word ending in '
    right before another ' is not read: the two close a quote (``excuse me'')."""
    lookup = navi_word_lookup(words)
    found_until = start  # the end of the last word found: Makto in Toruk Makto is read with it
    for match in TEXT_WORD_PATTERN.finditer(source, start, end):
        if match.start() < found_until or any(a <= match.start() < b for a, b in skip):
            continue
        stop = navi_word_end(source, match.start(), match.group(), lookup)
        if stop is None or (source[stop - 1] == "'" and source.startswith("'", stop)):
            continue
        found_until = stop
        yield match.start(), stop


EMPH_BEFORE_PATTERN = re.compile(r"\\emph\s*\{\s*$")


def bare_navi_places(macros: list[Macro]) -> Iterator[tuple[Macro, int, int, bool]]:
    """Each Na'vi word bare in an entry's English text (ENGLISH_ARGUMENTS and
    use labels), outside \\B, \\N, \\I and the macros the text holds, which
    are read for themselves: the macro, the word's start and end, and whether
    it is all an \\emph holds (an italic Na'vi word, \\N*)."""
    words = navi_spellings(macros)
    children = children_of(macros)
    marked: dict[str, list[tuple[int, int]]] = {}
    for macro in macros:
        arguments = [macro.label] if macro.label is not None else []
        index = ENGLISH_ARGUMENTS.get(macro.name)
        if index is not None and index < len(macro.arguments):
            arguments.append(macro.arguments[index])
        if not arguments:
            continue
        if macro.source not in marked:
            marked[macro.source] = (
                list(bold_spans(macro.source)) + ipa_spans(macro.source, ())
                + [match.span() for match in NAME_PATTERN.finditer(macro.source)]  # a \N's anchor
            )
        for argument in arguments:
            skip = marked[macro.source] + [
                (child.start, child.end) for child in children[macro] if child.container is argument
            ]
            for start, end in bare_navi_words(macro.source, argument.start, argument.end, words, skip):
                italic = (
                    EMPH_BEFORE_PATTERN.search(macro.source, max(0, start - 12), start) is not None
                    and re.match(r"\s*\}", macro.source[end:]) is not None
                )
                yield macro, start, end, italic


def check_names(macros: list[Macro]) -> Iterator[tuple[Macro, str]]:
    """A Na'vi word bare in an entry's English text: \\N sets it as Na'vi,
    hyphenated by the build's rule, not by English patterns; \\N* in italics."""
    for macro, start, end, italic in bare_navi_places(macros):
        word = macro.source[start:end]
        written = f"\\N*{{{word}}}" if italic else f"\\N{{{word}}}"
        yield macro, f"{word!r} bare in English text: Na'vi is written {written}"


# An \\N, \\N* or \\N! and its anchor, before its braces; and the first two alone,
# whose word links by its spelling.
NAMED_PATTERN = re.compile(r"\\N[*!]?(?:\[[^\]{}]*\])?(?=\{)")
NAME_PATTERN = re.compile(r"\\N\*?(?:\[(?P<anchor>[^\]{}]*)\])?(?=\{)")
VOWEL_PATTERN = re.compile(r"[aeiouäìùé]|(?<![aeiouäìùé])(?:ll|rr)", re.IGNORECASE)


def syllable_count(text: str) -> int:
    """How many syllables a word has: its vowels, and ll and rr after none; the
    oe of oel, oet and oer is one (wE)."""
    text = re.sub(r"\boe(?=[ltr]\b)", "o", text, flags=re.IGNORECASE)
    return len(VOWEL_PATTERN.findall(text))


def check_name_links(
    macros: list[Macro], sources: Iterable[tuple[Path, str]]
) -> Iterator[tuple[Location, str]]:
    """Every \\N links to its word's entry where it has one, and shows its
    stress: \\N{word} by itself where one head is spelled so; else
    \\N[anchor]{display}, the display's stress coloured where the target's is."""
    heads = headword_displays(macros)
    spelled: dict[str, set[str]] = defaultdict(set)
    for anchor, display in heads.items():
        spelled[spelling(display)].add(anchor)
    for redirect in generated_redirects(macros):
        spelled[spelling(redirect.display)].add(redirect.target)
    folded: dict[str, list[str]] = defaultdict(list)
    for anchor, display in heads.items():
        folded[spelling(display).casefold()].append(anchor)
    for path, source in sources:
        for match in NAME_PATTERN.finditer(source):
            parsed = braced_argument(source, match.end())
            if parsed is None:
                continue
            display, anchor = parsed[0], match.group("anchor")
            word = spelling(display)
            named = anchor if anchor is not None else word
            place = Location(path, source.count("\n", 0, match.start()) + 1)
            coloured = "\\cp" in display
            if anchor is None and named not in heads:
                found = folded.get(word.casefold())
                if found:
                    yield place, f"\\N{{{display}}}: spelled as {found[0]!r} but for capitals; write \\N[{found[0]}]{{..}}"
                elif word in spelled:
                    yield place, f"\\N{{{display}}}: a variant's spelling; write its headword's anchor, \\N[{min(spelled[word])}]{{{display}}}"
                continue
            if named not in heads:
                yield place, f"\\N[{anchor}]{{{display}}}: no headword or form has the anchor {anchor!r}"
                continue
            as_target = word == spelling(heads[named])
            if anchor is None and len(spelled[word]) > 1:
                yield place, f"\\N{{{display}}}: spelled like several heads; write the one meant, \\N[..]{{{display}}}"
            elif anchor == word and as_target and len(spelled[word]) == 1:
                yield place, f"\\N[{anchor}]{{{display}}}: the anchor is the word; drop it"
            if as_target and coloured:
                yield place, f"\\N{{{display}}}: the build colours a word spelled as its target; drop the \\cp"
            elif not as_target and not coloured and "\\cp" in heads[named] and syllable_count(word) > 1:
                yield place, f"\\N[{anchor}]{{{display}}}: colour the stressed syllable with \\cp"


def check_reference_stress(macros: Iterable[Macro]) -> Iterator[tuple[Macro, str]]:
    """A \\N!'s own display shows its stress where its target's does."""
    macros = list(macros)
    heads = headword_displays(macros)
    for macro in macros:
        if macro.name != "N!" or len(macro.arguments) < 2:
            continue
        target, display = macro.arguments[0].text.strip(), macro.arguments[1].text
        if (
            "\\cp" not in display and "\\cp" in heads.get(target, "")
            and spelling(display) != spelling(heads[target]) and any(
                syllable_count(word) > 1 for word in spelling(display).split()
            )
        ):
            yield macro, f"\\N![{target}]{{{display}}}: colour the stressed syllable with \\cp"


def unstressed_names(
    macros: list[Macro], sources: Iterable[tuple[Path, str]]
) -> Iterator[tuple[Location, str, str]]:
    """Each \\N of several syllables that neither links to an entry nor shows a stress."""
    heads = headword_displays(macros)
    for path, source in sources:
        for match in NAME_PATTERN.finditer(source):
            parsed = braced_argument(source, match.end())
            if parsed is None or match.group("anchor") is not None or "\\cp" in parsed[0]:
                continue
            word = spelling(parsed[0])
            if word not in heads and syllable_count(word) > 1:
                yield (
                    Location(path, source.count("\n", 0, match.start()) + 1),
                    "names without entry or stress",
                    f"\\N{{{parsed[0]}}} has no entry of its spelling and no \\cp",
                )


def bracket_text(source: str, start: int) -> str:
    """The bracket opening at start, up to its closing bracket."""
    depth = 0
    for index in range(start, len(source)):
        if source[index] == "(":
            depth += 1
        elif source[index] == ")":
            depth -= 1
            if depth == 0:
                return source[start : index + 1]
    return source[start:]


def hand_notes(source: str, macros: list[Macro], start: int, end: int) -> Iterator[int]:
    """Where a usage note is typed by hand between start and end: not in an
    example (an "or" in a translation is another matter), not round
    variants (tsa'u's short forms), not round a listed label alone, which
    has its own message."""
    examples = [
        (argument.start, argument.end)
        for macro in macros
        if macro.name in ("Example", "Example*")
        for argument in macro.arguments
    ]
    for match in HAND_NOTE_PATTERN.finditer(source, start, end):
        if any(a <= match.start() < b for a, b in examples):
            continue
        if re.search(r"\\Variant", bracket_text(source, match.start())):
            continue
        if LISTED_LABEL_EMPH_PATTERN.match(source, match.start()) or LISTED_LABEL_EMPH_PATTERN.match(
            source, match.end()
        ):
            continue
        yield match.start()


def check_spoken_spelling(macro: Macro) -> Iterator[tuple[Macro, str]]:
    """\\Spoken's IPA spells out its word, in Forest spelling, or in Reef's
    with [Reef]; \\Spoken*'s departs from it, else the star goes."""
    display, ipa = macro.arguments[0].text, macro.arguments[1].text
    if not ipa.strip():
        return
    difference = spelling_notice(display, ipa, macro.option == REEF_SPOKEN)
    if macro.name == "Spoken" and difference is not None:
        yield macro, (
            f"\\Spoken {difference}: where the IPA departs from the spelling, write "
            "\\Spoken*; where the word is said in Reef, \\Spoken[Reef]"
        )
    elif macro.name == "Spoken*" and difference is None:
        yield macro, (
            f"\\Spoken* {spelling(display)!r}: its IPA {ipa.strip()!r} spells out the word; "
            "drop the star"
        )


def check_spoken_dialect(macro: Macro, ipa: str) -> Iterator[tuple[Macro, str]]:
    """A \\Spoken word is Forest: its sounds Forest's, its closed u \\uU. With
    [Reef] it is a \\Reef form: Reef's sounds, u or U and no \\uU, a raised dot
    between n and g only."""
    if macro.option == REEF_SPOKEN:
        yield from check_ipa_sounds(macro, ipa, "Reef", REEF_SOUNDS)
        if FOREST_U in ipa:
            yield macro, (
                f"\\{macro.name}[{REEF_SPOKEN}] {ipa.strip()!r} holds {FOREST_U}: "
                "Reef says u or U"
            )
        word = spelling(macro.arguments[0].text)
        if (message := stray_reef_dot(word)) is not None:
            yield macro, f"\\{macro.name}[{REEF_SPOKEN}] {word!r} {message}"
    else:
        yield from check_ipa_sounds(macro, ipa, "Forest", FOREST_SOUNDS)


def check_marks(macros: list[Macro]) -> Iterator[tuple[Macro, str]]:
    """The arguments of the macros that set a mark, a placeholder in Na'vi,
    a use label's attention marks and a derivative gloss holding a
    reference."""
    for macro in macros:
        argument = macro.arguments[0].text.strip() if macro.arguments else ""
        if macro.name == "Control" and argument not in CONTROL_MARKS:
            yield macro, f"\\Control {argument!r} must be + or -"
        elif macro.name == "InfixSlot":
            if not INFIX_SLOT_PATTERN.fullmatch(argument):
                yield macro, f"\\InfixSlot {argument!r} must be a slot, 1 or pre-1"
            entry = enclosing_form(macro) or enclosing_headword(macro)
            types = [m for m in macros if m.name == "Grammar" and m.parent is entry]
            if not any("inf." in m.arguments[0].text for m in types):
                yield macro, "\\InfixSlot in an entry whose word type is not inf."
        elif macro.name in ("Ordinal", "Numeral") and not argument.isdigit():
            yield macro, f"\\{macro.name} {argument!r} must be a number"
        elif macro.name == "Fraction" and not all(a.text.strip().isdigit() for a in macro.arguments):
            yield macro, "\\Fraction takes two numbers"
        elif macro.name in ("Spoken", "Spoken*"):
            yield from check_option(macro)
            yield from check_notation(macro)
            yield from check_ipa(macro, macro.arguments[1].text)
            yield from check_spoken_dialect(macro, macro.arguments[1].text)
            yield from check_swallowed_space(macro, macro.arguments[1].text)
            yield from check_dot_spaces(macro, macro.arguments[1].text)
            yield from check_infix_dots(macro, macro.arguments[1].text)
            yield from check_stress_places(macro, macro.arguments[1].text)
            yield from check_spoken_spelling(macro)
        elif macro.name == "Placeholder" and in_navi(macro):
            yield macro, (
                f"\\Placeholder {argument!r} in Na'vi: it stands for a word in a \\Phrase "
                "or in English text"
            )
        elif macro.name in LABELLED and macro.option and "!" in macro.option.replace("\\N!", ""):
            yield macro, f"\\{macro.name} label {macro.option!r}: no ! in a label; say it in words"
        elif macro.name == "Derivative" and "\\N!" in macro.arguments[2].text:
            yield macro, (
                f"\\Derivative {anchor_of(macro)!r} gloss holds a reference: a gloss is the "
                "word's meaning; what its target needs stands in its entry"
            )


# Punctuation slips a rule sees in a letter's entries, IPA aside.
PUNCTUATION_SLIPS = (
    (re.compile(r"[?!]\."), "?. or !.: one end mark"),
    (re.compile(r"\b(?:i\.e|e\.g),"), "i.e, or e.g,: write i.e., or e.g.,"),
    (re.compile(r"\\(?:on|Numeral)\s*\{\s*\d+\.\d"), "a period between digits in a number: write \\on{1000}, \\on{10,000}"),
)
# A space before a mark; a spaced ellipsis, . . ., is the dots' own spacing,
# which the entries write either way and no rule settles yet.
SPACE_BEFORE_MARK_PATTERN = re.compile(r"(?<=\S)[ \t]+([.,;])")
MARK_AFTER_PATTERN = re.compile(r"[ \t]*[.,;:]")


def own_text(macro: Macro, argument: Argument, children: list[Macro]) -> str:
    """An argument's text with the macros walked inside it blanked (spaces of
    the same length), so its own brackets and quotes can be paired."""
    text = list(macro.source[argument.start : argument.end])
    for child in children:
        if child.container is argument:
            for index in range(child.start - argument.start, child.end - argument.start):
                text[index] = " "
    return "".join(text)


def unpaired(text: str) -> str | None:
    """What does not pair in an argument's own text: a round bracket, a ``
    without '' after it, a single ` without ' after it. Lenient on quotes:
    any later ' closes a `, as an apostrophe may, and a '' that no ``
    opens is not reported."""
    depth = 0
    for character in text:
        depth += {"(": 1, ")": -1}.get(character, 0)
        if depth < 0:
            return "a closing round bracket that no bracket opens"
    if depth:
        return "a round bracket that is never closed"
    for match in re.finditer(r"``|`", text):
        rest = text[match.end() :]
        if match.group() == "``":
            closing = rest.find("''")
            opening = rest.find("``")
            if closing < 0 or 0 <= opening < closing:
                return "`` that no '' closes"
        elif "'" not in rest:
            return "` that no ' closes"
    return None


def punctuation_errors(source: str, macros: list[Macro], start: int, end: int) -> Iterator[tuple[int, str]]:
    """Punctuation slips between start and end, a letter's entries: doubled
    end marks, i.e, and e.g,, a period in a number, a space before a mark, a
    mark after an example or a relation list, and brackets and quotes that do
    not pair within a gloss, note, translation, label or phrase's gloss."""
    ipa = ipa_spans(source, macros)

    def outside_ipa(position: int) -> bool:
        return not any(a <= position < b for a, b in ipa)

    for pattern, message in PUNCTUATION_SLIPS:
        for match in pattern.finditer(source, start, end):
            if outside_ipa(match.start()):
                yield match.start(), message
    for match in SPACE_BEFORE_MARK_PATTERN.finditer(source, start, end):
        mark = match.start(1)
        spaced_ellipsis = source[mark] == "." and (
            source.startswith(" .", mark + 1) or source[match.start() - 1] == "."
        )
        if outside_ipa(mark) and not spaced_ellipsis:
            yield match.start(), f"a space before {source[mark]!r}"
    inside = [macro for macro in macros if start <= macro.start < end]
    children = children_of(inside)
    for macro in inside:
        if macro.name in ("Example", "Example*") and source.startswith(".", macro.end):
            yield macro.end, f"a period after an example's last brace: it prints after the \\{macro.name}"
        elif macro.name in LISTS and MARK_AFTER_PATTERN.match(source, macro.end):
            yield macro.end, f"a mark after a relation list, \\{macro.name}{{..}}: the list stands alone"
        arguments = []
        index = ENGLISH_ARGUMENTS.get(macro.name)
        if index is not None and index < len(macro.arguments):
            arguments.append(macro.arguments[index])
        if macro.label is not None:
            arguments.append(macro.label)
        for argument in arguments:
            if (problem := unpaired(own_text(macro, argument, children[macro]))) is not None:
                yield argument.start, f"{problem} in a \\{macro.name}'s text"


# What a part's gloss or a translation ends with is read without these: labels,
# notes, literal readings and pronunciations.
UNREAD_AT_END = frozenset(
    {"Note", "Literally", "Grammar", "Category", "InfixSlot", "Control", "Pronunciation",
     "Reef", "Variant", "Variant*", "Redirects", "Spoken", "Spoken*", "InfixPositions", "Derivatives"} | set(LISTS)
)
# A text ends in one of these; an ellipsis, whose spacing and marks no rule
# settles yet, and a colon before the examples it introduces are let be.
# \ldots{ is \ldots{} once the closing brace is read past (CLOSING_MARKS).
END_MARKS = (".", "?", "!", ":", "…", "\\ldots", "\\ldots{")
CLOSING_MARKS = " \t\r\n'}"
# Words in bold or italics and macros read as a word, which a list of forms
# or labels alone is made of; it ends in a form or a macro.
FORMS_ONLY_PATTERN = re.compile(r"\\(?:B|emph|N\*?)\s*\{[^{}]*\}|\bX\b|[^A-Za-z]")
FORM_AT_END_PATTERN = re.compile(r"(?:\\(?:B|N\*?)\s*\{[^{}]*\}|\bX)[\s}]*$")
# A translation that is one quoted phrase, `five o'clock', named in a sentence
# that goes on: no end mark of its own.
QUOTED_PHRASE_PATTERN = re.compile(r"(``[^`]*''|`[^`]*')")
# An abbreviation's period ends no text inside a bracket: hiss (at s.o.).
ABBREVIATION_ENDS = ("s.o.", "s.t.")


def ends_with_mark(text: str, bracketed: bool = False) -> bool:
    """Whether text ends in an end mark, read past closing quotes and braces;
    a closing bracket's group ends in one, or the text before it does
    (gloss (note). and gloss. (note) alike)."""
    text = text.rstrip(CLOSING_MARKS)
    if text.endswith(END_MARKS) and not (bracketed and text.endswith(ABBREVIATION_ENDS)):
        return True
    if text and text[-1] in ")]":
        opening = "(" if text[-1] == ")" else "["
        depth = 0
        for index in range(len(text) - 1, -1, -1):
            depth += {text[-1]: 1, opening: -1}.get(text[index], 0)
            if depth == 0:
                return ends_with_mark(text[index + 1 : -1], bracketed=True) or ends_with_mark(text[:index])
    return False


def readable_end(macro: Macro, start: int, end: int, children: dict[Macro, list[Macro]]) -> str:
    """macro's text between start and end as its end is read: the macros in
    UNREAD_AT_END left out, a \\Phrase read as its gloss, any other macro as
    a word."""
    pieces = []
    position = start
    for child in sorted(children[macro], key=lambda child: child.start):
        if not start <= child.start < end or child.start < position:
            continue
        pieces.append(macro.source[position : child.start])
        if child.name == "Phrase":
            gloss = child.arguments[1]
            pieces.append(" X " + readable_end(child, gloss.start, gloss.end, children))
        elif child.name == "Grammar":
            # a word type ends in its period: as adj./adv. as n./pn.
            pieces.append(" X.")
        elif child.name not in UNREAD_AT_END:
            pieces.append(" X ")
        position = child.end
    pieces.append(macro.source[position:end])
    return "".join(pieces)


def is_name(macro: Macro, children: dict[Macro, list[Macro]]) -> bool:
    """Whether macro stands in a name's entry: a head with \\Category{.. name}."""
    entry = enclosing_form(macro) or enclosing_headword(macro)
    return entry is not None and any(
        child.name == "Category" and re.search(r"\bname\b", child.arguments[0].text)
        for child in children[entry]
    )


def check_final_marks(macros: list[Macro]) -> Iterator[tuple[Macro, str]]:
    """A gloss, a use's or sub-use's body before its first example or use, and
    a translation, that end without . ? or ! (closing brackets and quotes,
    notes and \\Literally read past); names and senses of labels alone aside."""
    children = children_of(macros)
    for macro in macros:
        if macro.name in PARTS:
            body = macro.arguments[0]
            stops = [
                child.start for child in children[macro]
                if child.container is body and child.name in ("Example", "Example*", "Use", "SubUse")
            ]
            text = readable_end(macro, body.start, min(stops, default=body.end), children)
            what = f"the {'gloss' if macro.name == 'Sense' else 'body'} of a \\{macro.name}"
        elif macro.name in ("Example", "Example*") and len(macro.arguments) > 1:
            translation = macro.arguments[1]
            text = readable_end(macro, translation.start, translation.end, children)
            what = "a translation"
            if QUOTED_PHRASE_PATTERN.fullmatch(text.strip()):
                continue
        else:
            continue
        forms_only = not FORMS_ONLY_PATTERN.sub("", text) and (
            not text.strip() or FORM_AT_END_PATTERN.search(text) is not None
        )
        if forms_only or ends_with_mark(text) or (macro.name in PARTS and is_name(macro, children)):
            continue
        yield macro, f"{what} ends without . ? or !: {text.strip()[-40:]!r}; end it with one"


CHAPTER_PATTERN = re.compile(r"\\begin\{Chapter\}(.*?)\\end\{Chapter\}", re.DOTALL)


BOLD_PATTERN = re.compile(r"\\B(?![A-Za-z])\s*(?=\{)")
# a gloss after a comma; a word ending in a colon is the next item's label
# (base: \B{'aw-}, rest: ..)
GLOSS_AFTER_PATTERN = re.compile(r",\s+(?![a-z]+:)[a-z(`]")


def bold_notices(
    path: Path, source: str, spellings: dict[str, str]
) -> Iterator[tuple[Location, str, str]]:
    """\\B in an entry's text, outside heads, examples and labels: a phrase
    with its gloss is a \\Phrase, a word spelled like a headword or form in
    another entry a \\N!. spellings maps a head's spelling to its anchor."""
    macros = list(walk(source, path, 0, len(source)))
    spans = []
    for macro in macros:
        if macro.name in ("Example", "Example*", "N!", "HL", "Phrase", "Spoken", "Spoken*", "Derivative"):
            spans.append((macro.start, macro.end))
        elif macro.name in DISPLAYS:
            argument = macro.arguments[DISPLAYS[macro.name]] if len(macro.arguments) > DISPLAYS[macro.name] else None
            if argument is not None:
                spans.append((argument.start, argument.end))
        if macro.label is not None:
            spans.append((macro.label.start, macro.label.end))
    heads = [macro for macro in macros if macro.name == "Headword"]
    for match in BOLD_PATTERN.finditer(source):
        if any(start <= match.start() < end for start, end in spans):
            continue
        parsed = braced_argument(source, match.end())
        if parsed is None:
            continue
        text, end = parsed
        line = Location(path, source.count("\n", 0, match.start()) + 1)
        entry = next((head for head in reversed(heads) if head.start < match.start()), None)
        anchor = spellings.get(spelling(text))
        if anchor is not None and (entry is None or anchor_of(entry) != anchor):
            yield line, "bold mention", f"\\B{{{text}}} is spelled like {anchor!r}: write \\N!{{{anchor}}}"
        elif GLOSS_AFTER_PATTERN.match(source, end):
            yield line, "bold phrase", f"\\B{{{text}}} with a gloss: write \\Phrase{{..}}{{..}}"


# \emph{word}: one word in italics, no command in it.
EMPH_WORD_PATTERN = re.compile(r"\\emph\s*\{\s*([^{}\s\\]+)\s*\}")


def entries_start(source: str, chapter: re.Match[str]) -> int:
    """Where a letter's entries start: after its bookmark and heading."""
    body = chapter.start(1)
    for _ in range(2):
        parsed = braced_argument(source, body) if source.startswith("{", body) else None
        body = parsed[1] if parsed is not None else body
    return body


def italic_notices(path: Path, source: str, heads: set[str]) -> Iterator[tuple[Location, str, str]]:
    """\\emph{word} in a letter's entries, the word an English one spelled
    like a headword or form (ENGLISH_WORDS): maybe the Na'vi word in italics,
    which \\N*{..} sets (the Na'vi words are errors, check_names). heads holds
    the heads' spellings."""
    for chapter in CHAPTER_PATTERN.finditer(source):
        for match in EMPH_WORD_PATTERN.finditer(source, entries_start(source, chapter), chapter.end(1)):
            word = match.group(1)
            if word in heads and word.lower() in ENGLISH_WORDS:
                yield (
                    Location(path, source.count("\n", 0, match.start()) + 1),
                    "italic Na'vi",
                    f"\\emph{{{word}}} is spelled like a headword or form: if it is the Na'vi "
                    f"word, write \\N*{{{word}}}",
                )


def uncopyable_ipa(ipa: str) -> Iterator[str]:
    """Each symbol of \\I{..} that would copy out of the PDF as tipa's ASCII,
    once."""
    reported: set[str] = set()
    for token in IPA_TOKEN_PATTERN.finditer(ipa):
        sound = ipa_sound(token)
        # a bracket inside \t{..} has its own message (FRONT_MATTER_MARKUP)
        bracketed_tie = sound.startswith(r"\t{") and "[" in sound
        if token.lastgroup == "boundary" or sound in COPYABLE_IPA or bracketed_tie or sound in reported:
            continue
        reported.add(sound)
        yield (
            f"\\I{{{ipa}}} holds {sound!r}, which does not copy out of the PDF as IPA: "
            "give it its Unicode in dictionary.sty and add it to COPYABLE_IPA"
        )


def check_hand_markup(path: Path, source: str) -> Iterator[tuple[Location, str]]:
    """No \\-, \\mbox or \\hyp in Na'vi: the build hyphenates it (IPA keeps
    its own check); no {\\em ..}, \\cb, \\Source, \\I{[..]}, $\\cdot$ or other markup a
    macro has replaced (REPLACED_MARKUP) or that prints wrong (LAYOUT_MARKUP)
    anywhere; outside the letters, no markup a macro sets
    (FRONT_MATTER_MARKUP) and no hyphenated example the build breaks
    otherwise; no \\I{..} holding a symbol that would not copy out of the PDF
    as IPA (COPYABLE_IPA) anywhere; no \\slash, \\FormMark, \\DialectForm,
    other markup a macro sets, or usage note by hand in a letter's entries,
    and no \\Redirect anywhere in a letter file: the build generates them."""
    macros = list(walk(source, path, 0, len(source)))
    found = []

    def within(spans: list[tuple[int, int]], match: re.Match[str]) -> bool:
        return any(start <= match.start() < end for start, end in spans)

    navi = navi_spans(source, macros)
    for pattern, message in NAVI_HAND_MARKUP:
        found.extend((match.start(), message) for match in pattern.finditer(source) if within(navi, match))
    for pattern, message in REPLACED_MARKUP + LAYOUT_MARKUP:
        for match in pattern.finditer(source):
            found.append((match.start(), message))
    chapters = list(CHAPTER_PATTERN.finditer(source))
    letters = [chapter.span() for chapter in chapters]
    if chapters:
        found.extend((match.start(), HAND_REDIRECT_MESSAGE) for match in HAND_REDIRECT_PATTERN.finditer(source))
    for pattern, message in FRONT_MATTER_MARKUP:
        found.extend((match.start(), message) for match in pattern.finditer(source) if not within(letters, match))
    for match in IPA_PATTERN.finditer(source):
        parsed = braced_argument(source, match.end())
        found.extend((match.start(), message) for message in uncopyable_ipa(expand(parsed[0]) if parsed is not None else ""))
        if parsed is not None:
            found.extend((match.start(), message) for message in notation_messages("I", parsed[0], False))
    for match in HYPHENATED_EXAMPLE_PATTERN.finditer(source):
        example = match.group(1)
        if not within(letters, match) and example != (broken := hyphenate(example.replace("-", ""))):
            found.append((match.start(), f"{example!r} is not broken as the build breaks it: {broken!r}"))
    for chapter in chapters:
        for pattern, message in CHAPTER_MARKUP:
            for match in pattern.finditer(source, chapter.start(1), chapter.end(1)):
                found.append((match.start(), message))
        body = entries_start(source, chapter)
        found.extend(unlisted_commands(source, body, chapter.end(1), ipa_spans(source, macros)))
        for match in IPA_PATTERN.finditer(source, body, chapter.end(1)):
            parsed = braced_argument(source, match.end())
            if parsed is not None:
                name = match.group().strip().lstrip("\\")
                found.extend((match.start(), message) for message in free_ipa_errors(name, expand(parsed[0])))
        for match in HAND_SPOKEN_PATTERN.finditer(source, body, chapter.end(1)):
            found.append((match.start(), (
                f"{match.group().strip()}..}}: a word with its IPA is \\Spoken{{word}}{{IPA}} "
                "(\\Spoken* where the IPA departs from the spelling)"
            )))
        for position in hand_notes(source, macros, body, chapter.end(1)):
            found.append((position, "a usage note by hand, (\\emph{..}): write \\Note{..}"))
        found.extend(punctuation_errors(source, macros, body, chapter.end(1)))
    for position, message in sorted(found):
        yield Location(path, source.count("\n", 0, position) + 1), message


def check_leftovers(path: Path, source: str) -> Iterator[tuple[Location, str]]:
    """A commented-out \\input, \\include or \\end{document}, left from
    building a part of the book. source is the file as written."""
    for number, (line, kept) in enumerate(zip(source.splitlines(), strip_comments(source).splitlines()), 1):
        if LEFTOVER_PATTERN.search(line, len(kept)):
            yield Location(path, number), (
                "a commented-out \\input, \\include or \\end{document}: a leftover; delete it"
            )


def head_comment(macro: Macro) -> str:
    """The comment line a head stands under: % and its spelling
    as displayed, ‹› round an infix (no homograph number, no variants)."""
    return "% " + spelling(display_of(macro)).replace("<", "‹").replace(">", "›")


def check_head_comments(path: Path, source: str) -> Iterator[tuple[Location, str]]:
    """In a letter, the line straight above each \\Headword is % and the
    head's spelling as displayed. source is the file as written."""
    if not CHAPTER_PATTERN.search(source):
        return
    lines = source.splitlines()
    clean = blank_ids(strip_comments(source))
    for macro in walk(clean, path, 0, len(clean)):
        if macro.name != "Headword" or not macro.complete:
            continue
        want = head_comment(macro)
        above = lines[macro.line - 2].strip() if macro.line > 1 else ""
        if above != want:
            said = f"{above!r} stands" if above.startswith("%") else "no comment line stands"
            yield Location(path, macro.line), (
                f"\\{macro.name} {name_of(macro)!r}: {said} above it; write {want!r}, "
                "the head's spelling as displayed"
            )


# The parts of an entry, each starting a line of its own; a form's \Sense may
# share its head's line.
BLOCK_MACRO_PATTERN = re.compile(
    r"\\(Headword|Sense|Use|SubUse|Example\*?|Form|Etymology|SeeAlso|Opposite|Synonym|"
    r"Derivatives|Derivative|Sources|SourceFor|SourceUnknown)(?![A-Za-z*])"
)


# A space just inside a brace, { x or x }: none prints; a control space, \ },
# does.
BRACE_SPACE_PATTERN = re.compile(r"(?<!\\)\{ +(?=\S)|(?<=[^\s\\]) +\}")
# The parts whose last argument is a body of further parts, closed by its
# brace alone where it spans lines; an argument of text may close anywhere.
BODY_PARTS = frozenset({"Headword", FORM_MACRO, "Sense", "Use", "SubUse", "Derivatives", "Sources"})


def body_closes(clean: str, path: Path) -> set[int]:
    """Where a part's body closes in clean, the source without comments."""
    return {
        macro.arguments[-1].end
        for macro in walk(blank_ids(clean), path, 0, len(clean))
        if macro.name in BODY_PARTS and macro.complete
    }


# The macros of a headword's or form's head, each on a line of its own: two
# changes to one entry then seldom meet on a line, where git cannot merge them.
HEAD_ITEMS = frozenset({
    "Pronunciation", "Reef", *VARIANTS, "Note", "Redirects", "Grammar", "Category", "InfixPositions", "InfixSlot",
})
MISPLACED_PART = "\\{} after other text on its line: a part starts a line of its own"


def misplaced_breaks(source: str, path: Path) -> Iterator[tuple[int, int, str, str]]:
    """The line breaks between macros that stand where another layout has
    none, or lack where it has one; a line's comment keeps its break. Each
    as the start and end of the space in source, what stands there instead,
    and the rule: each macro of a headword's or form's head (HEAD_ITEMS) starts
    a line of its own; a sense's, use's or sub-use's text goes on from its
    labels and variants; its body of one line closes on that line."""
    # a comment as characters that are neither space nor macro, places kept
    clean = "\n".join(
        code + "\0" * (len(line) - len(code))
        for line, code in zip(source.split("\n"), strip_comments(source).split("\n"))
    )
    blanked = blank_ids(clean)  # a macro with an ID starts after the spaces for it
    macros = list(walk(blanked, path, 0, len(blanked)))
    children = children_of(macros)

    def space(start: int, end: int) -> tuple[int, int]:
        """The space before end, not before start."""
        while end > start and blanked[end - 1].isspace():
            end -= 1
        start = end
        while end < len(clean) and clean[end].isspace():
            end += 1
        return start, end

    for macro in macros:
        if macro.name not in ("Headword", FORM_MACRO, *PARTS) or not macro.complete:
            continue
        body = macro.arguments[-1]
        inside = [child for child in children[macro] if child.container is body]
        if macro.name not in PARTS:
            for child in inside:
                start, end = space(body.start, child.start)
                if child.name in HEAD_ITEMS and "\n" not in clean[start:end]:
                    yield start, end, "\n", MISPLACED_PART.format(child.name)
        else:
            place = body.start
            for child in inside:
                if child.name not in ("Grammar", "Category", "Control", *VARIANTS) or blanked[place:child.start].strip():
                    break
                place = child.end
            start, end = space(place, place)
            if end < body.end and clean[end] != "\0" and "\n" in clean[start:end] and not BLOCK_MACRO_PATTERN.match(clean, end):
                yield start, end, " " if place > body.start else "", (
                    f"\\{macro.name}'s text goes on from its opening, on its line"
                )
            start, end = space(body.start, body.end)
            if "\n" in clean[start:end] and clean[start - 1] != "\0" and "\n" not in clean[body.start:start]:
                yield start, end, "", f"\\{macro.name}'s body of one line closes on that line"


def check_source_layout(path: Path, source: str) -> Iterator[tuple[Location, str]]:
    """A letter's source laid out one way, though none of it prints: no tab,
    no trailing space, no two spaces inside a line, no space just inside a
    brace (BRACE_SPACE_PATTERN); two spaces of indent per
    open brace, a line opening with } one level less; each part
    (BLOCK_MACRO_PATTERN, HEAD_ITEMS) starting its line, a brace that closes a part's body
    (BODY_PARTS) begun on an earlier line alone on its line, an argument of
    text closing where it ends; the breaks of misplaced_breaks; one blank line before each entry and
    before the chapter's end, none inside an entry, never two; one newline at
    the file's end. source is the file as written."""
    if not CHAPTER_PATTERN.search(source):
        return
    lines = source.split("\n")
    if source.endswith("\n"):
        lines.pop()
    else:
        yield Location(path, len(lines)), "no newline at the file's end"
    if lines and not lines[-1].strip():
        yield Location(path, len(lines)), "a blank line at the file's end: end it with one newline"
    opened: list[int] = []  # the line each open brace stands on
    previous = "code"  # the line before: blank, comment or code
    in_chapter = False
    clean = strip_comments("\n".join(lines))
    closes = body_closes(clean, path)
    written = "\n".join(lines)
    said: set[int] = set()  # the lines a misplaced part is reported on, the first of each
    for start, _, _, rule in misplaced_breaks(written, path):
        number = written.count("\n", 0, start) + 1
        if number not in said:
            said.add(number)
            yield Location(path, number), rule
    offset = 0  # where the line starts in clean
    for number, (line, code) in enumerate(zip(lines, clean.split("\n")), 1):
        line_start, offset = offset, offset + len(code) + 1
        location = Location(path, number)
        text = line.strip()
        if "\t" in line:
            yield location, "a tab: indent with spaces"
        if line != line.rstrip():
            yield location, "trailing space: delete it"
        if "  " in text:
            yield location, "two spaces inside a line: one space parts words and macros"
        kind = "blank" if not text else "comment" if not code.strip() else "code"
        if kind == "blank":
            if in_chapter and opened:
                yield location, "a blank line inside an entry: blank lines stand only between entries"
            elif previous == "blank":
                yield location, "two blank lines in a row: one blank line stands between entries"
            previous = kind
            continue
        if text.startswith("\\begin{Chapter}") or text.startswith("\\end{Chapter}"):
            in_chapter = text.startswith("\\begin")
            if line != text:
                yield location, "the chapter's \\begin and \\end stand at the line's start"
            if not in_chapter and previous != "blank":
                yield location, "no blank line before the chapter's end: one blank line ends its last entry"
            previous = "code"
            continue
        if not in_chapter:
            previous = kind
            continue
        start = len(opened)
        if start == 0 and previous == "code":
            yield location, "no blank line before this line: one blank line stands between entries"
        expected = 2 * (start + 1) - (2 if code.lstrip().startswith("}") else 0)
        indent = len(line) - len(line.lstrip(" "))
        if "\t" not in line and indent != expected:
            yield location, f"indented {indent} spaces, not {expected}: two spaces per open brace"
        if BRACE_SPACE_PATTERN.search(code):
            yield location, "a space just inside a brace, { x or x }: delete it"
        misplaced = None
        closes_earlier = False
        index = 0
        while index < len(code):
            character = code[index]
            if character == "\\":
                match = BLOCK_MACRO_PATTERN.match(code, index)
                if match and misplaced is None and code[:index].strip():
                    misplaced = match.group(1)
                index += 2
                continue
            if character == "{":
                opened.append(number)
            elif character == "}" and opened and opened.pop() < number and line_start + index in closes:
                closes_earlier = True
            index += 1
        if misplaced is not None and number not in said:
            yield location, MISPLACED_PART.format(misplaced)
        if closes_earlier and code.strip() != "}":
            yield location, (
                "the closing brace of a part's body begun on an earlier line stands alone on its line, "
                "one brace a line"
            )
        previous = kind


def row_macros(source: str, path: Path) -> list[Macro]:
    """The rows of the Abbreviations chapter as macros, \\Abbreviation or
    \\Abbreviation*, each with its label and its explanation, or with those
    of the two it has. source is as blank_ids leaves it. SIGNATURES has no
    row: the other checks read an explanation's macros as the chapter's own."""
    rows = []
    for match in ABBREVIATION_ROW_PATTERN.finditer(source):
        position = match.end()
        arguments: list[Argument] = []
        while len(arguments) < 2 and (parsed := braced_argument(source, position)) is not None:
            text, position = parsed
            arguments.append(Argument(TEXT, text, position - 1 - len(text), position - 1))
        rows.append(Macro(
            name="Abbreviation" + match["written"], arguments=tuple(arguments), source=source,
            start=match.start(), end=position, path=path,
            line=source.count("\n", 0, match.start()) + 1, parent=None, container=None,
        ))
    return rows


def complete_rows(source: str, path: Path) -> list[Macro]:
    """The rows with both their label and their explanation."""
    return [row for row in row_macros(source, path) if len(row.arguments) == 2]


def abbreviation_rows(source: str) -> tuple[dict[str, int], dict[str, int]]:
    """The Abbreviations chapter's rows, with an ID or without, each with its
    line: the labels (\\Abbreviation) and the rows printed as written
    (\\Abbreviation*)."""
    labels: dict[str, int] = {}
    written: dict[str, int] = {}
    for row in row_macros(blank_ids(source), Path(ABBREVIATIONS_FILE)):
        if row.arguments:
            rows = written if row.name.endswith("*") else labels
            rows[row.arguments[0].text.strip()] = row.line
    return labels, written


def check_rows(source: str) -> Iterator[tuple[Location, str]]:
    """Each row has its label and its explanation, nothing between them."""
    for row in row_macros(blank_ids(source), Path(ABBREVIATIONS_FILE)):
        if len(row.arguments) < 2:
            yield Location(row.path, row.line), f"\\{row.name} is missing an argument"


def check_abbreviations(labels: Collection[str], written: Collection[str]) -> list[str]:
    """Every label on the lists has a row of its own, and only they; the rows
    printed as written are those of WRITTEN_ROWS, among them every relation
    list's symbol, a form's sign, lenition's and lit."""
    listed = dict.fromkeys(GRAMMAR + CATEGORIES + VARIANT_LABELS + USE_LABELS)
    errors = [
        f"label {label!r} is missing from the Abbreviations chapter (a row \\Abbreviation{{{label}}}{{..}})"
        for label in listed
        if label not in labels
    ]
    errors += [
        f"\\Abbreviation{{{label}}}: {label!r} is no label of the entries; a row for another "
        "abbreviation is printed as written, \\Abbreviation*{..}{..}"
        for label in labels
        if label not in listed
    ]
    errors += [
        f"\\{name} symbol is missing from the Abbreviations chapter (a row \\Abbreviation*{{{symbol}}}{{..}})"
        for name, symbol in LIST_SYMBOLS.items()
        if symbol not in written
    ]
    errors += [
        f"{mark!r} is missing from the Abbreviations chapter (a row \\Abbreviation*{{{mark}}}{{..}})"
        for mark in MARK_ROWS
        if mark not in written
    ]
    errors += [
        f"\\Abbreviation*{{{row}}}: not a row printed as written (WRITTEN_ROWS in "
        "scripts/validate_dictionary.py); a label of the entries is \\Abbreviation{label}{..}"
        for row in written
        if row not in WRITTEN_ROWS
    ]
    return errors


def label_items(macro: Macro) -> list[str]:
    """The labels a macro gives: a word type's or category's, a variant's,
    \\Redirects' or use's."""
    if macro.name in ("Grammar", "Category"):
        text = macro.arguments[0].text
    elif macro.name in VARIANTS + ("Redirects",) + LABELLED:
        text = macro.option or ""
    else:
        return []
    return [item.strip() for item in text.split(",") if item.strip()]


def abbreviation_notices(
    labels: dict[str, int], path: Path, macros: Iterable[Macro]
) -> Iterator[tuple[Location, str, str]]:
    """A row of the Abbreviations chapter whose label one entry uses, or none:
    the label may be the slip."""
    uses = Counter(item for macro in macros for item in label_items(macro))
    for label, line in labels.items():
        if uses[label] < 2:
            how = "once" if uses[label] else "by no entry"
            yield Location(path, line), "rarely used abbreviations", f"the label {label!r} is used {how}"


# Stable IDs: \Headword<q7k2xm>{..}, in angle
# brackets straight after the name, and the star, of the macro of each
# headword, form, variant, sense, use, sub-use and example sentence of a letter, before its
# [..] and {..}, and of each row of the Abbreviations chapter
# (\Abbreviation*<h3w9rt>{s.o.}{..}). Written by scripts/assign_ids.py, never by
# hand. Every other check reads the sources as without them (blank_ids).
ID_ALPHABET = "23456789abcdefghijkmnpqrstuvwxyz"
ID_LENGTH = 6
# a macro that has an ID with its ID as written, well formed or not
ID_PATTERN = re.compile(r"(?P<macro>\\(?:Headword|Form|Sense|Use|SubUse|(?:Variant|Example|Abbreviation)\*?))<(?P<id>[^<>{}\n]*)>")
WELL_FORMED_ID = re.compile(rf"[{ID_ALPHABET}]{{{ID_LENGTH}}}")
LETTER_ITEMS = ("Headword", FORM_MACRO, "Variant", "Variant*", *PARTS, "Example", "Example*")
ROWS = ("Abbreviation", "Abbreviation*")
ID_ITEMS = (*LETTER_ITEMS, *ROWS)
SENTENCES = ("Example", "Example*")
# IDs no longer used, one a line: the ID of a thing deleted, or old -> new for
# a word merged into another, the pointer written by hand
RETIRED_IDS = "retired-ids.txt"
RETIRED_PATTERN = re.compile(rf"(?P<old>[{ID_ALPHABET}]{{{ID_LENGTH}}})(?: -> (?P<new>[{ID_ALPHABET}]{{{ID_LENGTH}}}))?")


# <..> after a macro, and what may stand wrongly between: to find an ID in the
# wrong place
ID_PLACE_PATTERN = re.compile(
    r"\\(?P<name>[A-Za-z]+)(?P<between>\*?\s*(?:\[[^\]{}\n]*\]\s*)?)<(?P<id>[^<>{}\n]*)>(?P<star>\*?)"
)
# <..> after an argument: in the Abbreviations chapter an ID in the wrong place
ID_AFTER_ARGUMENT = re.compile(r"\}\s*<(?P<id>[^<>{}\n]*)>")


def blank_ids(source: str) -> str:
    """The source without its IDs, as many spaces before each one's macro as
    its <..> took: line numbers and all other places kept, and nothing between
    the macro's name and its arguments, for the other checks."""
    return ID_PATTERN.sub(lambda match: " " * (len(match["id"]) + 2) + match["macro"], source)


@dataclass(frozen=True)
class IdMark:
    """An ID in a letter or the Abbreviations chapter: its line, where its characters start in the source
    without comments, the ID as written, and the item whose macro has it."""

    path: Path
    line: int
    start: int
    value: str
    item: Macro


def id_marks(path: Path, source: str, macros: Iterable[Macro]) -> tuple[list[IdMark], list[tuple[Location, str]]]:
    """The IDs of a letter's source without comments, or the Abbreviations
    chapter's, each with the item whose macro has it, and the errors of their
    places: after a macro that has none, after a space, a [..] or before the
    star, and in the chapter after a row's argument. macros are those of
    the source as blank_ids leaves it."""
    chapter = path.name == ABBREVIATIONS_FILE
    items = ROWS if chapter else LETTER_ITEMS
    starts = {macro.start: macro for macro in macros if macro.name in items}
    names = {name.rstrip("*") for name in items}
    having = (
        "a row, \\Abbreviation, has an ID in this chapter" if chapter
        else "a headword, form, variant, sense, use, sub-use or example has an ID"
    )
    marks: list[IdMark] = []
    errors: list[tuple[Location, str]] = []
    for match in ID_PLACE_PATTERN.finditer(source):
        line = source.count("\n", 0, match.start()) + 1
        written = ID_PATTERN.match(source, match.start())
        if match["name"] not in names:
            errors.append((Location(path, line), (
                f"<{match['id']}> after \\{match['name']}: only {having}"
            )))
        elif written is None or match["star"]:
            star = "*" if match["star"] or match["between"].startswith("*") else ""
            errors.append((Location(path, line), (
                f"<{match['id']}> out of place: an ID stands straight after the macro's name, "
                f"\\{match['name']}{star}<{match['id']}>, before its [..] and {{..}}"
            )))
        elif (item := starts.get(match.start() + len(written["id"]) + 2)) is not None:
            marks.append(IdMark(path, line, written.start("id"), written["id"], item))
    for match in ID_AFTER_ARGUMENT.finditer(source) if chapter else ():
        errors.append((Location(path, source.count("\n", 0, match.start("id")) + 1), (
            f"<{match['id']}> out of place: an ID stands straight after the macro's name, "
            f"\\Abbreviation<{match['id']}>, before its {{..}}"
        )))
    return marks, errors


def read_retired(text: str | None) -> tuple[list[tuple[int, str, str | None]], list[tuple[int, str]]]:
    """The lines of retired-ids.txt, each (line, old, new or None), and the
    lines not written as an ID or old -> new."""
    retired: list[tuple[int, str, str | None]] = []
    malformed: list[tuple[int, str]] = []
    for number, line in enumerate((text or "").splitlines(), 1):
        match = RETIRED_PATTERN.fullmatch(line)
        if match is None:
            malformed.append((number, line))
        else:
            retired.append((number, match.group("old"), match.group("new")))
    return retired, malformed


def sentence_of(macro: Macro) -> str:
    """The sentence an example quotes, as check_example_copies finds its
    copies: its Na'vi words."""
    return navi_words(macro.arguments[0].text)


@dataclass
class IdReport:
    errors: list[tuple[Macro | Location, str]]
    items: int  # headwords, forms, variants, senses, uses, sub-uses and examples of the letters, rows of the chapter
    missing: int  # those without an ID
    shared: int  # those with the ID of another, or of a copy of theirs another


def check_ids(
    letters: Iterable[tuple[Path, str, list[Macro]]], retired_text: str | None, require: bool
) -> IdReport:
    """The IDs of the letters and the Abbreviations chapter, each (path,
    source without comments, its macros; the chapter's its rows): each well formed, standing where it belongs and naming one
    item; no two items with one ID but the copies of a sentence, which share
    one, two sentences never; none retired; retired-ids.txt's lines an ID or
    old -> new, new an ID in use. One shared where it should not be is an
    error on every branch: a copy drops its IDs. A missing ID is
    counted, an error only if required: CI gives it after the push to
    master, and only there, so that no two branches assign IDs."""
    errors: list[tuple[Macro | Location, str]] = []
    shared: list[tuple[Macro | Location, str]] = []
    holders: defaultdict[str, list[Macro]] = defaultdict(list)
    items: list[Macro] = []
    named: set[int] = set()
    for path, source, macros in letters:
        marks, placement = id_marks(path, source, macros)
        errors.extend(placement)
        items.extend(macro for macro in macros if macro.name in ID_ITEMS)
        for mark in marks:
            if not WELL_FORMED_ID.fullmatch(mark.value):
                errors.append((Location(mark.path, mark.line), (
                    f"\\{mark.item.name}<{mark.value}>: an ID is {ID_LENGTH} characters of {ID_ALPHABET}"
                )))
            else:
                holders[mark.value].append(mark.item)
            named.add(id(mark.item))
    for value, macros in holders.items():
        first = macros[0]
        for macro in macros[1:]:
            if macro.name in SENTENCES and first.name in SENTENCES:
                if sentence_of(macro) != sentence_of(first):
                    shared.append((macro, (
                        f"\\{macro.name} {spelling(macro.arguments[0].text)!r} has the ID {value} of another sentence, "
                        f"{spelling(first.arguments[0].text)!r} ({first.path.name}:{first.line}): "
                        f"two sentences never share one; delete the copied <{value}>, CI gives the sentence its own"
                    )))
            else:
                shared.append((macro, (
                    f"\\{macro.name} has the ID {value} of the \\{first.name} at {first.path.name}:{first.line}: "
                    "an ID names one headword, form, variant, sense, use, sub-use, sentence or abbreviation; "
                    "a copied entry or row drops its IDs in < >, CI gives it new ones"
                )))
    copies: dict[str, dict[str, Macro]] = defaultdict(dict)
    for value, macros in holders.items():
        for macro in macros:
            if macro.name in SENTENCES:
                copies[sentence_of(macro)].setdefault(value, macro)
    for sentence, carried in copies.items():
        if len(carried) > 1:
            (value, first), *others = carried.items()
            for other_value, macro in others:
                shared.append((macro, (
                    f"\\{macro.name} {spelling(macro.arguments[0].text)!r} has the ID {other_value}, "
                    f"its copy at {first.path.name}:{first.line} {value}: the copies of a sentence share one; "
                    "delete this one, CI gives the copy the sentence's"
                )))
    retired, malformed = read_retired(retired_text)
    retired_path = Path(RETIRED_IDS)
    for number, line in malformed:
        errors.append((Location(retired_path, number), (
            f"{line!r}: a line of {RETIRED_IDS} is an ID, or old -> new for a merged word"
        )))
    listed: dict[str, int] = {}
    for number, old, new in retired:
        if old in listed:
            errors.append((Location(retired_path, number), f"{old} is retired twice (line {listed[old]})"))
        listed.setdefault(old, number)
        if new is not None and new not in holders:
            errors.append((Location(retired_path, number), f"{old} -> {new}: {new} is no ID in use"))
    for value, macros in holders.items():
        if value in listed:
            for macro in macros:
                errors.append((macro, (
                    f"\\{macro.name} has the ID {value}, retired ({RETIRED_IDS}:{listed[value]}): "
                    "an ID is never used again"
                )))
    errors.extend(shared)
    missing = [macro for macro in items if id(macro) not in named]
    if require:
        for macro in missing:
            errors.append((macro, (
                f"\\{macro.name} without an ID: CI gives it one after the push to master (scripts/assign_ids.py)"
            )))
    return IdReport(errors, len(items), len(missing), len(shared))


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


def main(arguments: list[str], repository: Path | None = None) -> int:
    """Errors fail the run; notices never do: a normal run prints their count,
    --notices prints each. A part of a letter or a row of the Abbreviations
    chapter without an ID is counted, and
    an error under --require-ids (CI on master, after assigning them); an
    ID shared where it should not be is an error everywhere. The
    repository is this script's, unless given."""
    unknown = [argument for argument in arguments if argument not in ("--notices", "--require-ids")]
    if unknown:
        print(f"usage: validate_dictionary.py [--notices] [--require-ids]; unknown {' '.join(unknown)}")
        return 2
    show_notices = "--notices" in arguments
    require_ids = "--require-ids" in arguments
    if repository is None:
        repository = Path(__file__).resolve().parents[1]
    source_files = sorted(repository.glob("*.tex"))
    found = [
        macro
        for path in source_files
        for macro in find_macros(path, repository)
    ]
    macros = [macro for macro in found if macro.complete]

    references = list(find_references(macros))
    targets = {reference.target for reference in references if reference.defines}
    links = [reference for reference in references if not reference.defines]
    errors = 0

    for macro in found:
        if not macro.complete:
            report_error(macro, f"\\{macro.name} is missing an argument")
            errors += 1

    for reference in references:
        if reference.defines and not reference.target:
            report_error(reference, f"\\{reference.command} has an empty anchor")
            errors += 1

    for macro, message in check_anchors(macros):
        report_error(macro, message)
        errors += 1

    for macro, message in check_derivatives(macros, headword_keys(macros)):
        report_error(macro, message)
        errors += 1

    for macro, message in check_references(macros, headword_displays(macros)):
        report_error(macro, message)
        errors += 1

    for macro, message in check_section_references(macros):
        report_error(macro, message)
        errors += 1

    for location, message in check_lists(macros):
        report_error(location, message)
        errors += 1

    for macro, message in check_relations(macros):
        report_error(macro, message)
        errors += 1

    for macro, message in check_derivative_glosses(macros):
        report_error(macro, message)
        errors += 1

    # See also is mutual, as Synonym and Opposite are
    for macro, message in relation_notices(macros):
        report_error(macro, message)
        errors += 1

    notices: Counter[str] = Counter()
    # a head's spelling, for a bold word that names it; homographs name none
    head_spellings: dict[str, list[str]] = defaultdict(list)
    for macro in macros:
        if macro.name in DERIVED_ANCHOR:
            head_spellings[spelling(macro.arguments[1].text)].append(anchor_of(macro))
    spellings = {text: anchors[0] for text, anchors in head_spellings.items() if len(anchors) == 1}
    letters = [path for path in source_files if CHAPTER_PATTERN.search(path.read_text(encoding="utf-8"))]
    letter_paths = {path.relative_to(repository) for path in letters}
    abbreviations = Path(ABBREVIATIONS_FILE)
    table = strip_comments((repository / abbreviations).read_text(encoding="utf-8"))
    abbreviation_labels, abbreviation_written = abbreviation_rows(table)
    texts = [
        (path.relative_to(repository), blank_ids(strip_comments(path.read_text(encoding="utf-8"))))
        for path in source_files
    ]
    found_notices = chain(
        unstressed_names(macros, texts),
        abbreviation_notices(
            abbreviation_labels, abbreviations, (macro for macro in macros if macro.path in letter_paths)
        ),
        etymology_level_notices(macros),
        part_order_notices(macros),
        source_notices(macros),
        label_notices(macros),
        wording_notices(macros),
        ((macro, f"IPA {kind}", message) for macro, kind, message in ipa_notices(macros)),
        (
            (location, kind, message)
            for path in letters
            for location, kind, message in bold_notices(
                path.relative_to(repository), blank_ids(strip_comments(path.read_text(encoding="utf-8"))), spellings
            )
        ),
        (
            (location, kind, message)
            for path in letters
            for location, kind, message in italic_notices(
                path.relative_to(repository),
                blank_ids(strip_comments(path.read_text(encoding="utf-8"))),
                set(head_spellings),
            )
        ),
    )
    for macro, kind, message in found_notices:
        if show_notices:
            print(f"{macro.path.as_posix()}:{macro.line}: notice: {message}")
        notices[kind] += 1

    for macro, message in check_heads(macros):
        report_error(macro, message)
        errors += 1

    for macro, message in check_stress_colour(macros):
        report_error(macro, message)
        errors += 1

    for macro, message in check_reef_forms(macros):
        report_error(macro, message)
        errors += 1

    for macro, message in check_parts(macros):
        report_error(macro, message)
        errors += 1

    for macro, message in check_entry_structure(macros):
        report_error(macro, message)
        errors += 1

    for macro, message in check_forms(macros):
        report_error(macro, message)
        errors += 1

    for macro, message in check_homographs(macros):
        report_error(macro, message)
        errors += 1

    for macro, message in check_displays(macros):
        report_error(macro, message)
        errors += 1

    for macro, message in check_marks(macros):
        report_error(macro, message)
        errors += 1

    for macro, message in check_names(macros):
        report_error(macro, message)
        errors += 1

    for macro, message in check_reference_stress(macros):
        report_error(macro, message)
        errors += 1

    for location, message in check_name_links(macros, texts):
        report_error(location, message)
        errors += 1

    for macro, message in check_wording(macros):
        report_error(macro, message)
        errors += 1

    for macro, message in check_sayings([macro for macro in macros if macro.path in letter_paths]):
        report_error(macro, message)
        errors += 1

    for macro, message in check_final_marks([macro for macro in macros if macro.path in letter_paths]):
        report_error(macro, message)
        errors += 1

    for macro, message in check_labels(macros):
        report_error(macro, message)
        errors += 1

    for macro, message in check_label_families(macros):
        report_error(macro, message)
        errors += 1

    for macro, message in check_variants(macros):
        report_error(macro, message)
        errors += 1

    for macro, message in check_sources(macros):
        report_error(macro, message)
        errors += 1

    for location, message in chain(check_examples(macros), check_placement(macros), check_cuts(macros)):
        report_error(location, message)
        errors += 1

    for path in source_files:
        text = path.read_text(encoding="utf-8")
        source = strip_comments(text)
        relative = path.relative_to(repository)
        for location, message in chain(
            check_hand_markup(relative, blank_ids(source)),
            check_leftovers(relative, text),
            check_head_comments(relative, text),
            check_source_layout(relative, text),
        ):
            report_error(location, message)
            errors += 1

    by_path: defaultdict[Path, list[Macro]] = defaultdict(list)
    for macro in macros:
        by_path[macro.path].append(macro)
    retired_file = repository / RETIRED_IDS
    id_report = check_ids(
        (
            (abbreviations, table, complete_rows(blank_ids(table), abbreviations))
            if path.relative_to(repository) == abbreviations
            else (path.relative_to(repository), strip_comments(path.read_text(encoding="utf-8")), by_path[path.relative_to(repository)])
            for path in source_files
            if path in letters or path.relative_to(repository) == abbreviations
        ),
        retired_file.read_text(encoding="utf-8") if retired_file.is_file() else None,
        require_ids,
    )
    for location, message in id_report.errors:
        report_error(location, message)
        errors += 1

    # A missing row is reported at the start of the table it belongs in.
    table_line = table.count("\n", 0, max(table.find("\\begin{AbbreviationTable}"), 0)) + 1
    for message in check_abbreviations(abbreviation_labels, abbreviation_written):
        report_error(Location(abbreviations, table_line), message)
        errors += 1

    for location, message in check_rows(table):
        report_error(location, message)
        errors += 1

    derivatives = sum(macro.name == "Derivative" for macro in macros)
    references = sum(macro.name == "N!" for macro in macros)
    lists = sum(macro.name in LISTS for macro in macros)
    pronunciations = sum(macro.name == "Pronunciation" for macro in macros)
    word_types = sum(macro.name == "Grammar" for macro in macros)
    examples = sum(macro.name in ("Example", "Example*") for macro in macros)
    sources = sum(macro.name == "DefineSource" for macro in macros)
    checked = (
        f"{len(targets)} targets, {len(links)} links, {references} references, "
        f"{lists} lists, {derivatives} derivatives, {pronunciations} "
        f"pronunciations, {word_types} word types, {examples} examples, "
        f"{sources} sources and {id_report.items - id_report.missing} IDs"
    )
    if id_report.missing and not require_ids:
        checked += f" ({id_report.missing} without an ID)"
    if notices:
        hint = "" if show_notices else "; run with --notices to list them"
        kinds = ", ".join(f"{count} {kind}" for kind, count in notices.items())
        print(f"{notices.total()} notice(s): {kinds}{hint}.")
    if errors:
        print(f"Dictionary validation failed with {errors} error(s): {checked} checked.")
        return 1

    print(f"Dictionary validation passed: {checked} checked across {len(source_files)} files.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
