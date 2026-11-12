#!/usr/bin/env python3
"""Tests for the derivative list order rule."""

from __future__ import annotations

import unittest
from pathlib import Path

from validate_dictionary import (
    agrees,
    check_derivatives,
    check_heads,
    check_lists,
    check_references,
    headword_displays,
    headword_keys,
    walk,
)


HEADWORDS = r"""
\Headword{txaw}{\B{txaw}}{\I{[t'aw]} \emph{adj.} raw.}
\Headword{txawew}{\B{txa\-wew}}{\I{["t'a.wEw]} \emph{n.} hunt.}
\Headword{tsun}{\B{tsun}}{\I{[tsun]} \emph{vin.} can.}
\Headword{kxu}{\B{kxu}}{\I{[k'u]} \emph{n.} harm.}
"""


def errors(derivatives: str) -> list[str]:
    source = HEADWORDS + r"\Headword{ta}{\B{ta}}{\I{[ta]} from." + derivatives + "}\n"
    macros = [
        macro
        for macro in walk(source, Path("t.tex"), 0, len(source))
        if macro.complete
    ]
    return [message for _, message in check_derivatives(macros, headword_keys(macros))]


def items(*anchors: str) -> str:
    return "".join(rf"\Derivative{{{anchor}}}{{{anchor}}}{{gloss}}" for anchor in anchors)


class DerivativeOrderTests(unittest.TestCase):
    def test_list_in_grapheme_order_passes(self) -> None:
        self.assertEqual(errors(r"\Derivatives{" + items("kxu", "tsun") + "}"), [])

    def test_list_out_of_order_is_an_error(self) -> None:
        messages = errors(r"\Derivatives{" + items("tsun", "kxu") + "}")
        self.assertEqual(len(messages), 1)
        self.assertIn("'kxu'", messages[0])
        self.assertIn("'tsun'", messages[0])

    def test_ipa_settles_diphthongs(self) -> None:
        self.assertEqual(errors(r"\Derivatives{" + items("txawew", "txaw") + "}"), [])
        self.assertEqual(
            len(errors(r"\Derivatives{" + items("txaw", "txawew") + "}")), 1
        )

    def test_unsorted_list_keeps_its_order(self) -> None:
        self.assertEqual(
            errors(r"\Derivatives[unsorted]{" + items("tsun", "kxu") + "}"), []
        )

    def test_unsorted_mark_on_a_sorted_list_passes(self) -> None:
        self.assertEqual(
            errors(r"\Derivatives[unsorted]{" + items("kxu", "tsun") + "}"), []
        )

    def test_unknown_option_is_an_error(self) -> None:
        messages = errors(r"\Derivatives[sorted]{" + items("kxu", "tsun") + "}")
        self.assertEqual(len(messages), 1)
        self.assertIn("'sorted'", messages[0])


REFERENCE_HEADWORDS = r"""
\Headword{tute1}{\B{\cp{tu}te}\textsuperscript{\on{1}}}{\I{["tu.tE]} \emph{n.} person.}
\Headword{tseng}{\B{tseng}}{\I{[tsEN]} \emph{n.} place.}
\Headword{pe+}{\B{pe}\texttt{+}}{\I{[pE]} \emph{inter.} what.}
\Headword{nI-}{\B{\mbox{nì-}}}{\I{[nI]} \emph{pref.} adverbial.}
\Headword{us}{‹\B{us}›}{\I{[us]} \emph{inf.} participle.}
\Headword{aystampe}{\B{(ay)stam\cp{pe}}}{\I{[aj."stam.pE]} \emph{inter.} who?}
\Headword{win}{\B{win}}{\I{[win]} \emph{adj.} fast.}
\Headword{za'u}{\B{za'u}}{\I{["za.?u]} \emph{vin.} come; \emph{or} \HT{zau}{\B{zau}} \I{[za.u]}.}
"""


def reference_errors(body: str) -> list[str]:
    source = REFERENCE_HEADWORDS + r"\Headword{ta}{\B{ta}}{\I{[ta]} " + body + "}\n"
    macros = [
        macro
        for macro in walk(source, Path("t.tex"), 0, len(source))
        if macro.complete
    ]
    return [message for _, message in check_references(macros, headword_displays(macros))]


class AgreementTests(unittest.TestCase):
    def assertAgree(self, display: str, headword: str) -> None:
        self.assertTrue(agrees(display, headword), f"{display!r} vs {headword!r}")

    def assertDisagree(self, display: str, headword: str) -> None:
        self.assertFalse(agrees(display, headword), f"{display!r} vs {headword!r}")

    def test_soft_hyphens_colour_and_case_are_ignored(self) -> None:
        self.assertAgree(r"Tu\-te", r"\B{\cp{tu}te}")

    def test_homonym_number_is_ignored(self) -> None:
        self.assertAgree(
            r"tu\-te\textsuperscript{\on{1}}",
            r"\B{\cp{tu}te}\textsuperscript{\on{1}}",
        )

    def test_trailing_comma_is_ignored(self) -> None:
        self.assertAgree("tseng,", r"\B{tseng}")

    def test_affix_marks_are_ignored(self) -> None:
        self.assertAgree("pe", r"\B{pe}\texttt{+}")
        self.assertAgree(r"pe\texttt{+}", r"\B{pe}\texttt{+}")
        self.assertAgree(r"\mbox{nì-}", r"\B{\mbox{nì-}}")
        self.assertAgree("nì", r"\B{\mbox{nì-}}")

    def test_infix_brackets_are_ignored(self) -> None:
        self.assertAgree("us", r"‹\B{us}›")
        self.assertAgree("‹us›", r"‹\B{us}›")

    def test_one_alternative_has_to_agree(self) -> None:
        self.assertAgree("win / tseng", r"\B{tseng}")
        self.assertAgree(r"win\slash tseng", r"\B{tseng}")
        self.assertDisagree("win / kxu", r"\B{tseng}")

    def test_optional_letters_agree_with_or_without(self) -> None:
        self.assertAgree("stampe", r"\B{(ay)stam\cp{pe}}")
        self.assertAgree("aystampe", r"\B{(ay)stam\cp{pe}}")
        self.assertAgree("(ay)stampe", r"\B{stampe}")
        self.assertAgree("(ay)stampe", r"\B{(ay)stampe}")

    def test_one_word_of_a_phrase_equals_the_headword(self) -> None:
        self.assertAgree("win si", r"\B{win}")
        self.assertDisagree("wi si", r"\B{win}")

    def test_a_phrase_headword_agrees_with_a_longer_phrase(self) -> None:
        self.assertAgree(r"pam\-tseo si fa", r"\B{pam\cp{tseo} si}")
        self.assertAgree("ioi s(äp)i fa", r"\B{ioi si}")
        self.assertDisagree("ioi fa si", r"\B{ioi si}")

    def test_a_link_in_the_headword_counts_by_its_display(self) -> None:
        self.assertAgree(r"tì\texttt{-} + ‹us›", r"\Ref{tI-}{\mbox{tì-}}")
        self.assertAgree(r"tì\texttt{-} + ‹us›", r"\HL{tI-}{\B{\mbox{tì-}}}")

    def test_a_different_form_disagrees(self) -> None:
        self.assertDisagree(r"tse\-nge", r"\B{tseng}")


class ReferenceTests(unittest.TestCase):
    def test_agreeing_reference_passes(self) -> None:
        self.assertEqual(reference_errors(r"\Ref{tute1}{tu\-te\textsuperscript{\on{1}}}"), [])

    def test_reference_to_an_alternative_form_passes(self) -> None:
        self.assertEqual(reference_errors(r"\Ref{zau}{zau}"), [])

    def test_disagreement_without_form_is_an_error(self) -> None:
        messages = reference_errors(r"\Ref{tseng}{tse\-nge}")
        self.assertEqual(len(messages), 1)
        self.assertIn("'tseng'", messages[0])
        self.assertIn("[form]", messages[0])

    def test_disagreement_with_form_passes(self) -> None:
        self.assertEqual(reference_errors(r"\Ref[form]{tseng}{tse\-nge}"), [])

    def test_form_on_an_agreeing_pair_is_an_error(self) -> None:
        self.assertEqual(len(reference_errors(r"\Ref[form]{tseng}{tseng}")), 1)

    def test_unknown_option_is_an_error(self) -> None:
        messages = reference_errors(r"\Ref[sic]{tseng}{tseng}")
        self.assertEqual(len(messages), 1)
        self.assertIn("'sic'", messages[0])

    def test_empty_display_is_an_error(self) -> None:
        self.assertEqual(len(reference_errors(r"\Ref{tseng}{ }")), 1)

    def test_slash_command_in_the_display_is_an_error(self) -> None:
        messages = reference_errors(r"\Ref{tseng}{win\slash tseng}")
        self.assertEqual(len(messages), 1)
        self.assertIn("\\slash", messages[0])

    def test_unknown_target_is_left_to_the_link_check(self) -> None:
        self.assertEqual(reference_errors(r"\Ref{kxu}{kxu}"), [])

    def test_hyperlink_in_an_entry_is_an_error(self) -> None:
        messages = reference_errors(r"\HL{tseng}{\B{tseng}}")
        self.assertEqual(len(messages), 1)
        self.assertIn("\\Ref", messages[0])

    def test_hyperlink_outside_an_entry_passes(self) -> None:
        source = r"\item \HL{tseng}{\B{tseng}}"
        macros = list(walk(source, Path("c.tex"), 0, len(source)))
        self.assertEqual(list(check_references(macros, {})), [])

    def test_derivative_agrees_like_a_reference(self) -> None:
        self.assertEqual(
            reference_errors(r"\Derivatives{\Derivative{tseng}{tse\-nge}{place}}"),
            ["\\Derivative 'tseng' display 'tse\\-nge' does not agree with "
             "its headword 'tseng'; correct it or mark it [form]"],
        )
        self.assertEqual(
            reference_errors(r"\Derivatives{\Derivative[form]{tseng}{tse\-nge}{place}}"),
            [],
        )


def list_errors(body: str) -> list[str]:
    source = REFERENCE_HEADWORDS + r"\Headword{ta}{\B{ta}}{\I{[ta]} from." + body + "}\n"
    macros = [
        macro
        for macro in walk(source, Path("t.tex"), 0, len(source))
        if macro.complete
    ]
    return [message for _, message in check_lists(macros)]


class ListTests(unittest.TestCase):
    def test_lists_of_references_pass(self) -> None:
        self.assertEqual(
            list_errors(
                r"""
                \SeeAlso{
                  \Ref{win}{win}
                  \Ref[form]{tseng}{tse\-nge}
                }
                \SeeAlso{\Ref{win}{win}}
                \Opposite{\Ref{tseng}{tseng}}
                """
            ),
            [],
        )

    def test_empty_list_is_an_error(self) -> None:
        messages = list_errors(r"\SeeAlso{ }")
        self.assertEqual(len(messages), 1)
        self.assertIn("empty", messages[0])

    def test_anything_but_references_is_an_error(self) -> None:
        self.assertEqual(len(list_errors(r"\SeeAlso{\Ref{win}{win}, with}")), 1)
        self.assertIn("\\Opposite may hold only \\Ref items", list_errors(r"\Opposite{\B{win}}"))

    def test_see_also_after_opposite_is_an_error(self) -> None:
        messages = list_errors(
            r"\Opposite{\Ref{win}{win}}" "\n" r"\SeeAlso{\Ref{tseng}{tseng}}"
        )
        self.assertEqual(len(messages), 1)
        self.assertIn("\\SeeAlso", messages[0])
        self.assertIn("\\Opposite", messages[0])

    def test_see_also_after_opposite_in_another_bracket_passes(self) -> None:
        self.assertEqual(
            list_errors(r"\Opposite{\Ref{win}{win}} then \SeeAlso{\Ref{tseng}{tseng}}"),
            [],
        )

    def test_see_also_after_opposite_past_a_blank_line_passes(self) -> None:
        self.assertEqual(
            list_errors(
                r"\Opposite{\Ref{win}{win}}" "\n  \n" r"\SeeAlso{\Ref{tseng}{tseng}}"
            ),
            [],
        )

    def test_own_headword_is_an_error(self) -> None:
        messages = list_errors(r"\SeeAlso{\Ref{ta}{ta}}")
        self.assertEqual(len(messages), 1)
        self.assertIn("'ta'", messages[0])

    def test_same_target_twice_in_one_list_is_an_error(self) -> None:
        messages = list_errors(r"\SeeAlso{\Ref{win}{win} \Ref{win}{win}}")
        self.assertEqual(len(messages), 1)
        self.assertIn("'win'", messages[0])

    def test_same_target_under_see_also_and_opposite_passes(self) -> None:
        self.assertEqual(
            list_errors(r"\SeeAlso{\Ref{win}{win}} \Opposite{\Ref{win}{win}}"), []
        )

    def test_self_link_in_free_text_passes(self) -> None:
        self.assertEqual(list_errors(r"(\emph{with} \Ref{ta}{ta})"), [])

    def test_hand_written_reference_bracket_is_an_error(self) -> None:
        for bracket in (
            r"(\ding{43}~\Ref{win}{win}, \Ref{tseng}{tseng})",
            r"(\ding{214}~\Ref{win}{win})",
            r"(\ding{43}~\Ref{win}{win}; \ding{214}~‹\Ref{us}{us}›)",
        ):
            with self.subTest(bracket=bracket):
                messages = list_errors(" " + bracket)
                self.assertEqual(len(messages), 1)
                self.assertIn("\\SeeAlso", messages[0])

    def test_free_text_bracket_with_a_symbol_passes(self) -> None:
        self.assertEqual(
            list_errors(r"(\emph{used with} \ding{43}~\Ref{win}{win})"), []
        )
        self.assertEqual(
            list_errors(r"(\ding{43}~\Ref{win}{win}, with; \Ref{tseng}{tseng}, in)"),
            [],
        )


def head_errors(*entries: str) -> list[str]:
    source = "\n".join(entries)
    macros = [
        macro
        for macro in walk(source, Path("t.tex"), 0, len(source))
        if macro.complete
    ]
    return [message for _, message in check_heads(macros)]


class HeadTests(unittest.TestCase):
    def test_entry_with_pronunciations_and_dialect_forms_passes(self) -> None:
        self.assertEqual(
            head_errors(
                r"\Headword{'avum}{\B{'avum}}{\Pronunciation{Pa.vun} "
                r"\Pronunciation[coll.]{.vUn} \DialectForm{rn}{\cp{'a}vùn}{Pa.vUn} "
                r"\emph{vtr.} save.}",
                r"\Headword{val}{\B{val}}{\Pronunciation{val} \emph{adv.}\Dialect{rn} hard.}",
                r"\Headword{fn}{\B{fn}}{\Pronunciation{fn} \DialectForm{fn}{fn}{fn} \emph{n.} x.}",
            ),
            [],
        )

    def test_entry_without_pronunciation_is_an_error(self) -> None:
        messages = head_errors(r"\Headword{kxu}{\B{kxu}}{\I{[k'u]} \emph{n.} harm.}")
        self.assertEqual(len(messages), 1)
        self.assertIn("\\Pronunciation", messages[0])

    def test_numbered_sense_supplies_the_pronunciation(self) -> None:
        self.assertEqual(
            head_errors(
                r"\Headword{kxu}{\B{kxu}}{\textsc{i}. \Pronunciation{k'u} \emph{n.} harm."
                r" \textsc{ii}. \Pronunciation{k'u} \emph{vtr.} harm.}"
            ),
            [],
        )

    def test_pointers_are_skipped(self) -> None:
        self.assertEqual(
            head_errors(
                r"\Headword{eng}{\B{eng}}{}",
                r"\Headword{fo}{\B{fo}}{: \Ref{ayfo}{ayfo}}",
                r"\Headword{sar2}{\B{sar}}{: \B{'u} (\emph{short form})}",
                r"\Headword{sal}{\B{sal}}{\Pronunciation{sal}~:~\B{'u}}",
            ),
            [],
        )

    def test_colon_after_the_label_is_not_a_pointer(self) -> None:
        messages = head_errors(r"\Headword{kxu}{\B{kxu}}{\emph{n.} harm: much.}")
        self.assertEqual(len(messages), 1)

    def test_colon_in_the_ipa_does_not_make_a_pointer(self) -> None:
        self.assertEqual(
            head_errors(r"\Headword{sa}{\B{sa}}{\Pronunciation{sa:} \emph{intj.} cry.}"),
            [],
        )

    def test_empty_pronunciation_is_an_error(self) -> None:
        messages = head_errors(r"\Headword{kxu}{\B{kxu}}{\Pronunciation{ } \emph{n.} harm.}")
        self.assertEqual(len(messages), 1)
        self.assertIn("empty", messages[0])

    def test_brackets_in_a_pronunciation_are_an_error(self) -> None:
        for ipa in ("[k'u]", "k'u]", "[k'u"):
            with self.subTest(ipa=ipa):
                messages = head_errors(
                    r"\Headword{kxu}{\B{kxu}}{\Pronunciation{" + ipa + r"} \emph{n.} harm.}"
                )
                self.assertEqual(len(messages), 1)
                self.assertIn("bracket", messages[0])

    def test_unknown_pronunciation_option_is_an_error(self) -> None:
        messages = head_errors(
            r"\Headword{kxu}{\B{kxu}}{\Pronunciation{k'u} \Pronunciation[fast]{ku} \emph{n.} harm.}"
        )
        self.assertEqual(len(messages), 1)
        self.assertIn("'fast'", messages[0])

    def test_colloquial_pronunciation_not_after_another_is_an_error(self) -> None:
        for body in (
            r"\Pronunciation[coll.]{k'u} \emph{n.} harm.",
            r"\Pronunciation{k'u} \emph{or} \B{kxù} \Pronunciation[coll.]{ku} \emph{n.} harm.",
        ):
            with self.subTest(body=body):
                messages = head_errors(r"\Headword{kxu}{\B{kxu}}{" + body + "}")
                self.assertEqual(len(messages), 1)
                self.assertIn("must follow", messages[0])

    def test_brackets_in_a_dialect_pronunciation_are_an_error(self) -> None:
        messages = head_errors(
            r"\Headword{kxu}{\B{kxu}}{\Pronunciation{k'u} \DialectForm{rn}{kxù}{k'U]} \emph{n.} harm.}"
        )
        self.assertEqual(len(messages), 1)
        self.assertIn("bracket", messages[0])

    def test_dialect_tag_off_the_list_is_an_error(self) -> None:
        for macro in (r"\DialectForm{lw}{kxu}{k'u}", r"\Dialect{RN}"):
            with self.subTest(macro=macro):
                messages = head_errors(
                    r"\Headword{kxu}{\B{kxu}}{\Pronunciation{k'u} " + macro + r" \emph{n.} harm.}"
                )
                self.assertEqual(len(messages), 1)
                self.assertIn("rn, fn", messages[0])

    def test_dialect_form_without_word_or_pronunciation_is_an_error(self) -> None:
        for macro in (r"\DialectForm{rn}{ }{k'u}", r"\DialectForm{rn}{kxù}{}"):
            with self.subTest(macro=macro):
                messages = head_errors(
                    r"\Headword{kxu}{\B{kxu}}{\Pronunciation{k'u} " + macro + r" \emph{n.} harm.}"
                )
                self.assertEqual(len(messages), 1)
                self.assertIn("empty", messages[0])


class PronunciationOrderTests(unittest.TestCase):
    def test_pronunciation_settles_diphthongs(self) -> None:
        source = (
            r"\Headword{txaw}{\B{txaw}}{\Pronunciation{t'aw} \emph{adj.} raw.}"
            r"\Headword{txawew}{\B{txa\-wew}}{\Pronunciation{t'a.wEw} \emph{n.} hunt.}"
        )
        keys = headword_keys(list(walk(source, Path("t.tex"), 0, len(source))))
        self.assertLess(keys["txawew"], keys["txaw"])


if __name__ == "__main__":
    unittest.main()
