"""Tests for the IPA the build sets by rule."""

import re
import unittest
from pathlib import Path

from navi_ipa import expand, needless_marks, reef_ipa, same_ipa, shortened


class ExpandTests(unittest.TestCase):
    def test_forest(self) -> None:
        for written, said in (
            ("pum", r"p\uU m"), ("lu", "lu"), ("s*un", r"s*\uU n"), ("u/U", "u/U"), ('"tu.t*uts', r'"tu.t*\uU\t{ts}'),
            ("tok", r"tok\textcorner"), ("Pawk", r"Pawk\textcorner"), ("a.ma:k", r"a.ma:k\textcorner"),
            ('fpom."tok.NaP', r'fpom."tok\textcorner.NaP'), ('"jak si', r'"jak\textcorner{} si'), ("lik'", "lik'"),
            ("ä.p", r"\ae.p"), ("ä.pEj.k", r"\ae.pEj.k"), ("Ejk", r"Ejk\textcorner"), ("t", "t"),
            ("fäN", r"f\ae{}N"), ("k\\s{r}", r"k\s{r}"), ("trr a", r"t\s{r} a"), ("tsll", r"\t{ts}\s{l}"),
            ('at."sa', r'at\textcorner."sa'), ("al.la", "al.la"), ("mE.\"PEm", "mE.\"PEm"),
        ):
            with self.subTest(written):
                self.assertEqual(expand(written), said)

    def test_reef(self) -> None:
        for written, said in (
            ("pum", "pum"), ("tSUn", r"\t{tS}Un"),
            ('sä."mU.NE', r's\aeE."mU.NE'), ("kä", r"k\ae"), ("sä.nu", r"s\ae.nu"), ('"kä.nä', r'"k\ae.n\aeE'),
            ('""kä.ma."nä', r'""k\ae.ma."n\ae'), ('"wa.jä a', r'"wa.j\aeE{} a'), ('Räp."tUm', r'R\aeE p\textcorner."tUm'),
            ('mE."PEm', r'mE."\optP Em'), ('mE."P*Em', r'mE."\optP*Em'), ('a."Pa.Pa', r'a."\optP a.\optP a'),
            ("fRa.Pu", "fRa.Pu"), ('trr."Prr', r't\s{r}."P\s{r}'), (r'R\ae."Pä', r'R\ae."\optP\ae'), ("a Pa", "a Pa"),
        ):
            with self.subTest(written):
                self.assertEqual(expand(written, reef=True), said)

    def test_what_is_written_out_stays(self) -> None:
        for ipa in (r"p\uU m", r"t\textcorner", r'"jak\textcorner{} si', r"\t{ts}\ae{}N", r"at'{}.", r"v\~{o}"):
            with self.subTest(ipa):
                self.assertEqual(expand(ipa), ipa)


class ReefTests(unittest.TestCase):
    def test_from_forest(self) -> None:
        for forest, word, reef in (
            ("pum", "pùm", "pUm"), ("tsun", "tsun", "tsun"), ('"tu.tun', r"\cp{tu}tùn", '"tu.tUn'),
            ("sjaw", "shaw", "Saw"), ('"tsjEj.tsjIp', "cheychìp", '"tSEj.tSIp'), ("s.ja", "sya", "s.ja"),
            ("t'on", "don", "don"), ("k'it'", "gitx", "git'"), ("tsk'E", "tskxe", "tsk'E"), ('at\'."k\'E', "adge", 'ad."gE'),
            ('hol."p\'aj', "holbay", 'hol."baj'), ("fRa.Pu", "frau", "fRa.u"), ('"PiP.a', "'ia", '"Pi.a'),
            ('mE."PEm', "me'em", 'mE."PEm'), ('"ku.Pup', "kuùp", '"ku.Up'), ('"P*a.v*un', "'avùn", '"P*a.v*Un'),
            ('""k\'a. "p\'Ej', "ga bey", '""ga. "bEj'), ('kaw."Pit', "kaw'it", 'kaw."Pit'),
        ):
            with self.subTest(word):
                self.assertEqual(reef_ipa(forest, word), reef)

    def test_other_us_than_the_spelling_give_none(self) -> None:
        self.assertIsNone(reef_ipa("pum", "pam"))
        self.assertIsNone(reef_ipa("pam", "pùm"))


class NotationTests(unittest.TestCase):
    def test_only_marks_the_rules_set_are_needless(self) -> None:
        self.assertEqual(needless_marks(r"\t{ts}\uU n"), [r"\t{ts}", r"\uU"])
        self.assertEqual(needless_marks(r'R\ae."P\ae', reef=True), [r"\ae"])
        self.assertEqual(shortened(r'R\ae."\optP\ae', reef=True), r'R\ae."Pä')
        for ipa in (r"t\textcorner", r"\uU", r"\optP", "tsun"):
            with self.subTest(ipa):
                self.assertEqual(needless_marks(ipa), [])

    def test_spaces_between_words_are_kept(self) -> None:
        self.assertEqual(shortened(r't\s{r} a'), "trr a")
        self.assertFalse(same_ipa("trr a", "trra"))


if __name__ == "__main__":
    unittest.main()
