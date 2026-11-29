#!/usr/bin/env python3
"""Focused tests for Na'vi grapheme collation."""

from __future__ import annotations

import unittest

from navi_collation import collation_key, graphemes, headword_word, main_ipa


class CollationTests(unittest.TestCase):
    def test_diphthong_is_one_grapheme(self) -> None:
        self.assertEqual(graphemes("'awve", '"Paw.vE'), ("'", "aw", "v", "e"))

    def test_syllable_boundary_splits_apparent_diphthong(self) -> None:
        self.assertEqual(graphemes("txawew", '"t\'a.wEw'), ("tx", "a", "w", "ew"))

    def test_split_sequence_sorts_before_diphthong(self) -> None:
        self.assertLess(
            collation_key("txawew", '"t\'a.wEw'), collation_key("txaw", "t'aw")
        )

    def test_diphthongs_are_resolved_in_later_syllables(self) -> None:
        self.assertEqual(
            graphemes("tìtxanew", 'tI."t\'a.nEw'),
            ("t", "ì", "tx", "a", "n", "ew"),
        )
        self.assertLess(
            collation_key("tìtxanew", 'tI."t\'a.nEw'),
            collation_key("tìtxaw", 'tI."t\'aw'),
        )

    def test_consonant_multigraphs_are_indivisible(self) -> None:
        self.assertEqual(
            graphemes("ngaru txantsan ll rr"),
            (
                "ng", "a", "r", "u", " ", "tx", "a", "n", "ts", "a", "n",
                " ", "ll", " ", "rr",
            ),
        )

    def test_authoring_markers_do_not_affect_order(self) -> None:
        self.assertEqual(collation_key("-a+2"), collation_key("a"))
        self.assertEqual(collation_key("<a>"), collation_key("a"))

    def test_capitals_collate_as_small_letters(self) -> None:
        self.assertEqual(collation_key("Atan"), collation_key("atan"))


class HeadwordTests(unittest.TestCase):
    def test_the_word_is_the_spelling_of_the_display(self) -> None:
        self.assertEqual(headword_word(r"\B{säf\-pìl}"), "säfpìl")

    def test_capitals_are_kept(self) -> None:
        self.assertEqual(headword_word(r"\B{A\-o\-nung}"), "Aonung")

    def test_a_reference_in_the_display_counts_by_its_text(self) -> None:
        # tì- + ‹us› collates with its prefix tì-
        self.assertEqual(headword_word(r"\Ref{tì-}{\mbox{tì-}}"), "tì-")

    def test_affix_marks_are_kept(self) -> None:
        self.assertEqual(headword_word(r"\B{ay}\texttt{+}"), "ay+")
        self.assertEqual(headword_word(r"‹\B{eyk}›"), "<eyk>")
        self.assertEqual(collation_key(headword_word(r"‹\B{eyk}›")), collation_key("eyk"))

    def test_main_ipa_is_the_first_ipa_argument(self) -> None:
        self.assertEqual(
            main_ipa(r"""\I{"t'a.wEw} \emph{n.} or \I{t'aw}"""), "\"t'a.wEw"
        )
        self.assertEqual(main_ipa(r"\I*{ta} \I{tu}"), "ta")

    def test_main_ipa_is_the_first_pronunciation(self) -> None:
        self.assertEqual(
            main_ipa(r"\Pronunciation{t'a.wEw} \Pronunciation[coll.]{t'aw} \emph{n.}"),
            "t'a.wEw",
        )
        self.assertEqual(main_ipa(r"\B{x} \I{ta} \Pronunciation{tu}"), "ta")

    def test_body_without_ipa_has_none(self) -> None:
        self.assertIsNone(main_ipa(r"\emph{n.} cf. \Ipsum"))


if __name__ == "__main__":
    unittest.main()
