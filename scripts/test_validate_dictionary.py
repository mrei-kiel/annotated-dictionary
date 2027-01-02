#!/usr/bin/env python3
"""Tests for the derivative list order rule."""

from __future__ import annotations

import contextlib
import io
import re
import tempfile
import unittest
from collections import Counter
from collections.abc import Callable
from datetime import date
from pathlib import Path
from unittest import mock

from validate_dictionary import (
    CATEGORIES,
    GRAMMAR,
    ID_ALPHABET,
    LIST_SYMBOLS,
    MARK_ROWS,
    SOURCE_PARTS,
    SOURCE_REASONS,
    USE_LABELS,
    VARIANT_LABELS,
    abbreviation_notices,
    abbreviation_rows,
    affix_entries,
    agrees,
    anchor_of,
    entry_keys,
    generated_redirects,
    check_abbreviations,
    check_derivatives,
    check_head_layout,
    check_reef_forms,
    check_heads,
    bold_notices,
    check_displays,
    check_hand_markup,
    check_head_comments,
    check_ids,
    blank_ids,
    IdReport,
    check_leftovers,
    check_source_layout,
    check_marks,
    bracketed_label,
    check_name_links,
    check_names,
    check_anchors,
    check_homographs,
    derived_anchor,
    check_final_marks,
    homograph_key,
    main,
    check_label_families,
    check_wording,
    check_sayings,
    wording_notices,
    check_labels,
    label_notices,
    Macro,
    check_entry_structure,
    check_parts,
    check_lists,
    REPLACED_MARKUP,
    check_reference_stress,
    check_references,
    check_relations,
    check_derivative_glosses,
    check_cuts,
    check_examples,
    check_forms,
    check_placement,
    check_sources,
    check_stress_colour,
    check_variants,
    date_interval,
    headword_displays,
    headword_keys,
    colour_message,
    ipa_notices,
    syllable_notice,
    ipa_words,
    italic_notices,
    relation_notices,
    etymology_level_notices,
    part_order_notices,
    source_notices,
    strip_comments,
    unstressed_names,
    walk,
    first_letter,
    gloss_words,
    spelling_notice,
)
from navi_hyphenation import hyphenate as hyphenated, rule_breaks, syllables

# Every label of the lists and every sign the Abbreviations chapter explains.
ALL_LABELS = tuple(dict.fromkeys(GRAMMAR + CATEGORIES + VARIANT_LABELS + USE_LABELS))
ALL_SIGNS = tuple(LIST_SYMBOLS.values()) + MARK_ROWS


HEADWORDS = r"""
\Headword{\B{txaw}}{\I{t'aw} \emph{adj.} raw.}
\Headword{\B{txa\-wew}}{\I{"t'a.wEw} \emph{n.} hunt.}
\Headword{\B{tsun}}{\I{tsun} \emph{vin.} can.}
\Headword{\B{kxu}}{\I{k'u} \emph{n.} harm.}
"""


def errors(derivatives: str) -> list[str]:
    source = HEADWORDS + r"\Headword{\B{ta}}{\I{ta} from." + derivatives + "}\n"
    macros = [
        macro
        for macro in walk(source, Path("t.tex"), 0, len(source))
        if macro.complete
    ]
    return [message for _, message in check_derivatives(macros, headword_keys(macros))]


def items(*anchors: str) -> str:
    return "".join(rf"\Derivative{{{anchor}}}[{{anchor}}]{{gloss}}" for anchor in anchors)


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

    def test_out_of_order_message_offers_no_option(self) -> None:
        messages = errors(r"\Derivatives{" + items("tsun", "kxu") + "}")
        self.assertEqual(len(messages), 1, messages)
        self.assertNotIn("unsorted", messages[0])

    def test_an_option_is_an_error(self) -> None:
        for option in ("unsorted", "sorted"):
            with self.subTest(option=option):
                messages = errors(rf"\Derivatives[{option}]{{" + items("kxu", "tsun") + "}")
                self.assertEqual(len(messages), 1, messages)
                self.assertIn(f"'{option}'", messages[0])
                self.assertIn("no option", messages[0])


class DerivativeItemTests(unittest.TestCase):
    """Where a derivative list stands, and what each item holds."""

    def test_each_defect_is_reported(self) -> None:
        for derivatives, expected in (
            (r"\Sense{x. \Derivatives{\Derivative{kxu}{harm}}}", "inside a \\Headword body"),
            (r"\Derivatives{\Derivative{kxu}{harm}} \SeeAlso{kxu}", "last in its entry"),
            (r"\Derivatives{\Derivative{kxu}{ }}", "empty gloss"),
            (r"\Derivatives{\Derivative{kxa}{harm}}", "has no \\Headword"),
            (r"\Derivatives{\Derivative{ta}{from}}", "its own entry"),
            (r"\Derivatives{\Derivative{kxu}{harm} \Derivative{kxu}{hurt}}", "repeats within the list"),
            (r"\Derivatives{\Derivative{kxu}{harm.}}", "period"),
            (r"\Sense{x. \Derivative{kxu}{harm}}", "inside \\Derivatives"),
            (r"\textsc{Deriv.} \N!{kxu}", "must use \\Derivatives"),
        ):
            with self.subTest(derivatives=derivatives):
                messages = errors(derivatives)
                self.assertEqual(len(messages), 1, messages)
                self.assertIn(expected, messages[0])


REFERENCE_HEADWORDS = r"""
\Headword{\B{\cp{tu}te}}{\I{"tu.tE} \emph{n.} person.}
\Headword{\B{tseng}}{\I{tsEN} \emph{n.} place.}
\Headword{\B{pe}\texttt{+}}{\I{pE} \emph{inter.} what.}
\Headword{\B{\mbox{nì-}}}{\I{nI} \emph{pref.} adverbial.}
\Headword{‹\B{us}›}{\I{us} \emph{inf.} participle.}
\Headword[aystampe]{\B{(ay)stam\cp{pe}}}{\I{aj."stam.pE} \emph{inter.} who?}
\Headword{\B{win}}{\I{win} \emph{adj.} fast.}
\Headword{\B{za'u}}{\I{"za.?u} \emph{vin.} come; \Form{\B{zau}}{}{\I{za.u}}}
"""


def reference_errors(body: str) -> list[str]:
    source = REFERENCE_HEADWORDS + r"\Headword{\B{ta}}{\I{ta} " + body + "}\n"
    macros = [
        macro
        for macro in walk(source, Path("t.tex"), 0, len(source))
        if macro.complete
    ]
    return [message for _, message in check_references(macros, headword_displays(macros))]


def gloss_errors(*entries: str) -> list[str]:
    source = "\n".join(entries)
    macros = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.complete]
    return [message for _, message in check_derivative_glosses(macros)]


GLOSS_TARGET = (
    r"\Headword{\B{tìng nari}}{\I{tIN na.ri} \Grammar{vin.}"
    r" \Sense{look, look out (for s.t.), look at \Literally{give eye} \Note{literally}. \Example{X}{Y}{z}}}"
)


class DerivativeGlossTests(unittest.TestCase):
    """A derivative gloss is its target's gloss or a cut of it, the same under every parent."""

    def test_the_target_gloss_or_a_cut_passes(self) -> None:
        for gloss in ("look, look out (for s.t.), look at", "look, look at", "look out", "look (\\Category{ofp.})"):
            with self.subTest(gloss=gloss):
                parent = rf"\Headword{{\B{{nari}}}}{{\I{{na.ri}} \Grammar{{n.}} \Sense{{eye.}} \Derivatives{{\Derivative{{tìng nari}}{{{gloss}}}}}}}"
                self.assertEqual(gloss_errors(GLOSS_TARGET, parent), [])

    def test_a_cut_of_a_gloss_whose_note_nests_braces_passes(self) -> None:
        # glove. \Note{.. \Spoken{mehawn\cp{tsyokx}}{..}}: the note before the period, a cut drops it
        target = (
            r"\Headword{\B{hawntsyokx}}{\I{hawn} \Grammar{n.}"
            r" \Sense{glove \Note{plurals usually pronounced \Spoken{mehawn\cp{tsyokx}}{mawn.tsjok}}.}}"
        )
        parent = r"\Headword{\B{tsyokx}}{\I{tsjok} \Grammar{n.} \Sense{hand.} \Derivatives{\Derivative{hawntsyokx}{glove}}}"
        self.assertEqual(gloss_errors(target, parent), [])

    def test_a_cut_may_drop_one_note_of_two(self) -> None:
        target = (
            r"\Headword{\B{fula}}{\I{fu.la} \Grammar{conj.}"
            r" \Sense{that \Note{to introduce a clause} \Note{\N!{tsala} exists but is rarely in use}.}}"
        )
        for gloss, errors in (("that \\Note{to introduce a clause}", 0), ("that", 0), ("that \\Note{to form}", 1)):
            with self.subTest(gloss=gloss):
                parent = rf"\Headword{{\B{{fu}}}}{{\I{{fu}} \Grammar{{conj.}} \Sense{{or.}} \Derivatives{{\Derivative{{fula}}{{{gloss}}}}}}}"
                self.assertEqual(len(gloss_errors(target, parent)), errors)

    def test_a_names_derivative_may_gloss_it_with_its_note(self) -> None:
        # Vitrautral (Tree of Souls) under vitra: the name, its note, or a cut of either
        target = (
            r"\Headword{\B{Vitrautral}}{\I{vit} \Grammar{n.} \Category{name}"
            r" \Sense{\N{Vitrautral} \Note{Tree of Souls, a sacred tree}.}}"
        )
        for gloss, errors in (("Tree of Souls", 0), ("Tree of Souls, a sacred tree", 0), ("Vitrautral", 0), ("Soul Tree", 1)):
            with self.subTest(gloss=gloss):
                parent = rf"\Headword{{\B{{vitra}}}}{{\I{{vit}} \Grammar{{n.}} \Sense{{soul.}} \Derivatives{{\Derivative{{Vitrautral}}{{{gloss}}}}}}}"
                self.assertEqual(len(gloss_errors(target, parent)), errors)
        # a word not a name keeps its note a bracket only
        target = r"\Headword{\B{utral}}{\I{ut} \Grammar{n.} \Sense{tree \Note{a tall plant}.}}"
        parent = r"\Headword{\B{ut}}{\I{ut} \Grammar{n.} \Sense{x.} \Derivatives{\Derivative{utral}{a tall plant}}}"
        self.assertEqual(len(gloss_errors(target, parent)), 1)

    def test_a_gloss_ending_in_an_abbreviation_is_no_final_period(self) -> None:
        def period_errors(gloss: str) -> list[str]:
            source = (
                r"\Headword{\B{'awlie}}{\Pronunciation{x} \Grammar{adv.} \Sense{x.}}"
                "\n" + rf"\Headword{{\B{{'aw}}}}{{\Pronunciation{{x}} \Grammar{{num.}} \Sense{{one.}}"
                rf" \Derivatives{{\Derivative{{'awlie}}{{{gloss}}}}}}}"
            )
            macros = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.complete]
            return [m for _, m in check_derivatives(macros, headword_keys(macros)) if "period" in m]

        for gloss in (r"once \Note{marks an experience of s.t.}", "expect s.o.", "and so on, etc."):
            with self.subTest(gloss=gloss):
                self.assertEqual(period_errors(gloss), [])
        self.assertEqual(len(period_errors("once.")), 1)

    def test_a_reworded_gloss_is_an_error(self) -> None:
        parent = r"\Headword{\B{nari}}{\I{na.ri} \Grammar{n.} \Sense{eye.} \Derivatives{\Derivative{tìng nari}{watch}}}"
        messages = gloss_errors(GLOSS_TARGET, parent)
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("cut", messages[0])

    def test_two_parents_glossing_one_target_differently_is_an_error(self) -> None:
        first = r"\Headword{\B{nari}}{\I{na.ri} \Grammar{n.} \Sense{eye.} \Derivatives{\Derivative{tìng nari}{look}}}"
        second = r"\Headword{\B{tìng}}{\I{tIN} \Grammar{vtr.} \Sense{give.} \Derivatives{\Derivative{tìng nari}{look at}}}"
        messages = gloss_errors(GLOSS_TARGET, first, second)
        self.assertEqual(len(messages), 2, messages)
        self.assertTrue(all("every parent" in message for message in messages), messages)


class VariantDisplayTests(unittest.TestCase):
    """A display listing its target's variants (takrra/akrrta): the target's
    head shows them, so the display is left empty."""

    def test_derivative_display_listing_variants_is_an_error(self) -> None:
        for display in ("tute/tutan", "tute(n)"):
            with self.subTest(display=display):
                messages = reference_errors(rf"\Derivatives{{\Derivative{{tute}}[{display}]{{person}}}}")
                self.assertTrue(any("variants" in message for message in messages), messages)

    def test_reference_display_listing_variants_is_an_error(self) -> None:
        messages = reference_errors(r"\N![tute]{tute / pesu}")
        self.assertTrue(any("variants" in message for message in messages), messages)

    def test_phrase_mention_with_alternatives_passes(self) -> None:
        # fa's use: \N![pxek]{pxek kinamfa / pxunfa}, a phrase, not the target's variants
        messages = reference_errors(r"\N![tute]{tute fa / tsengfa}")
        self.assertFalse(any("variants" in message for message in messages), messages)


class AgreementTests(unittest.TestCase):
    def assertAgree(self, display: str, headword: str) -> None:
        self.assertTrue(agrees(display, headword), f"{display!r} vs {headword!r}")

    def assertDisagree(self, display: str, headword: str) -> None:
        self.assertFalse(agrees(display, headword), f"{display!r} vs {headword!r}")

    def test_soft_hyphens_colour_and_case_are_ignored(self) -> None:
        self.assertAgree(r"Tu\-te", r"\B{\cp{tu}te}")

    def test_homograph_number_is_ignored(self) -> None:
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
        self.assertAgree(r"tì\texttt{-} + ‹us›", r"\N![tì-]{\mbox{tì-}}")
        self.assertAgree(r"tì\texttt{-} + ‹us›", r"\HL{tì-}{\B{\mbox{tì-}}}")

    def test_a_different_form_disagrees(self) -> None:
        self.assertDisagree(r"tse\-nge", r"\B{tseng}")


class ReferenceTests(unittest.TestCase):
    def test_agreeing_reference_passes(self) -> None:
        self.assertEqual(reference_errors(r"\N![tute]{tute,}"), [])

    def test_reference_without_a_display_passes(self) -> None:
        self.assertEqual(reference_errors(r"\N!{tute}"), [])
        self.assertEqual(reference_errors(r"\SeeAlso{\N!{tute}, \N!{tseng}}"), [])

    def test_display_is_taken_only_straight_after_the_target(self) -> None:
        source = r"\N!{tute} {x}"
        refs = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.name == "N!"]
        self.assertEqual(len(refs), 1)
        self.assertTrue(refs[0].complete)
        self.assertEqual(len(refs[0].arguments), 1)

    def test_derivative_with_an_empty_display_prints_the_targets(self) -> None:
        self.assertEqual(reference_errors(r"\Derivatives{\Derivative{tute}{person}}"), [])
        messages = reference_errors(r"\Derivatives{\Derivative[form]{tute}{person}}")
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("display", messages[0])

    def test_display_differing_from_its_target_only_in_capitals_is_an_error(self) -> None:
        messages = reference_errors(r"\Derivatives{\Derivative{tute}[TUTE]{person}}")
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("capitals", messages[0])
        # a reference writes its anchor, so its display differs on purpose
        self.assertEqual(reference_errors(r"\N![tute]{Tu\-te}"), [])
        self.assertEqual(reference_errors(r"\N![tute]{tute,}"), [])

    def test_a_reference_shows_a_form_by_its_anchor_alone(self) -> None:
        self.assertEqual(reference_errors(r"\N![tseng]{tse\-nge}"), [])

    def test_an_anchor_without_a_display_is_incomplete(self) -> None:
        source = r"\N![tute] x"
        refs = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.name == "N!"]
        self.assertFalse(refs[0].complete)

    def test_a_forms_reference_shows_its_stress(self) -> None:
        head = r"\Headword{\cp{tu}te}{} "
        for body, count in ((r"\N![tute]{tuteru}", 1), (r"\N![tute]{\cp{tu}teru}", 0), (r"\N![tute]{ftu sat}", 0), (r"\N!{tute}", 0)):
            with self.subTest(body=body):
                source = head + body
                macros = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.complete]
                self.assertEqual(len(list(check_reference_stress(macros))), count)

    def test_ref_is_replaced_markup(self) -> None:
        self.assertTrue(any(pattern.search(r"\Ref{tute}") for pattern, _ in REPLACED_MARKUP))

    def test_form_derivative_without_a_display_is_an_error(self) -> None:
        messages = reference_errors(r"\Derivatives{\Derivative[form]{tseng}{place}}")
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("display", messages[0])

    def test_reference_to_an_alternative_form_passes(self) -> None:
        self.assertEqual(reference_errors(r"\N![zau]{zau,}"), [])

    def test_disagreement_without_form_is_an_error(self) -> None:
        messages = reference_errors(r"\Derivatives{\Derivative{tseng}[tse\-nge]{place}}")
        self.assertEqual(len(messages), 1)
        self.assertIn("'tseng'", messages[0])
        self.assertIn("[form]", messages[0])

    def test_disagreement_with_form_passes(self) -> None:
        self.assertEqual(reference_errors(r"\N![tseng]{tse\-nge}"), [])

    def test_form_on_an_agreeing_pair_is_an_error(self) -> None:
        self.assertEqual(len(reference_errors(r"\Derivatives{\Derivative[form]{tseng}[tseng,]{place}}")), 1)

    def test_unknown_option_is_an_error(self) -> None:
        messages = reference_errors(r"\Derivatives{\Derivative[sic]{tseng}[tseng,]{place}}")
        self.assertEqual(len(messages), 1)
        self.assertIn("'sic'", messages[0])

    def test_empty_display_is_an_error(self) -> None:
        self.assertEqual(len(reference_errors(r"\N![tseng]{ }")), 1)

    def test_slash_command_in_the_display_is_an_error(self) -> None:
        messages = reference_errors(r"\N![tseng]{win\slash tseng}")
        self.assertEqual(len(messages), 1)
        self.assertIn("\\slash", messages[0])

    def test_unknown_target_is_left_to_the_link_check(self) -> None:
        self.assertEqual(reference_errors(r"\N![kxu]{kxu}"), [])

    def test_hyperlink_in_an_entry_is_an_error(self) -> None:
        messages = reference_errors(r"\HL{tseng}{\B{tseng}}")
        self.assertEqual(len(messages), 1)
        self.assertIn("\\N!", messages[0])

    def test_hyperlink_outside_an_entry_passes(self) -> None:
        source = r"\item \HL{tseng}{\B{tseng}}"
        macros = list(walk(source, Path("c.tex"), 0, len(source)))
        self.assertEqual(list(check_references(macros, {})), [])

    def test_derivative_agrees_like_a_reference(self) -> None:
        self.assertEqual(
            reference_errors(r"\Derivatives{\Derivative{tseng}[tse\-nge]{place}}"),
            ["\\Derivative 'tseng' display 'tse\\-nge' does not agree with "
             "its headword 'tseng'; correct it or mark it [form]"],
        )
        self.assertEqual(
            reference_errors(r"\Derivatives{\Derivative[form]{tseng}[tse\-nge]{place}}"),
            [],
        )


def list_errors(body: str) -> list[str]:
    source = REFERENCE_HEADWORDS + r"\Headword{\B{ta}}{\I{ta} from." + body + "}\n"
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
                  win,
                  \N![tseng]{tsenge}
                }
                \SeeAlso{win}
                \Opposite{tseng}
                """
            ),
            [],
        )

    def test_list_items_are_references(self) -> None:
        source = r"\Etymology{win, \N![tseng]{tsenge}, toruk makto}"
        refs = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.name == "N!"]
        self.assertEqual([anchor_of(ref) for ref in refs], ["win", "tseng", "toruk makto"])
        self.assertEqual(refs[1].arguments[1].text, "tsenge")

    def test_empty_list_is_an_error(self) -> None:
        messages = list_errors(r"\SeeAlso{ }")
        self.assertEqual(len(messages), 1)
        self.assertIn("empty", messages[0])

    def test_anything_but_references_is_an_error(self) -> None:
        self.assertEqual(len(list_errors(r"\SeeAlso{\N![win]{win} with}")), 1)
        self.assertIn("\\Opposite may hold only anchors", list_errors(r"\Opposite{\B{win}}"))

    def test_items_without_commas_are_an_error(self) -> None:
        self.assertIn(
            "\\SeeAlso items are separated by commas",
            list_errors(r"\SeeAlso{\N![win]{x} \N![tseng]{y}}"),
        )

    def test_see_also_after_opposite_is_an_error(self) -> None:
        messages = list_errors(
            r"\Opposite{\N![win]{win}}" "\n" r"\SeeAlso{\N![tseng]{tseng}}"
        )
        self.assertEqual(len(messages), 1)
        self.assertIn("\\SeeAlso", messages[0])
        self.assertIn("\\Opposite", messages[0])

    def test_lists_past_a_blank_line_are_two_brackets(self) -> None:
        messages = list_errors(
            r"\SeeAlso{\N![win]{win}}" "\n  \n" r"\Opposite{\N![tseng]{tseng}}"
        )
        self.assertEqual(len(messages), 1)
        self.assertIn("one bracket", messages[0])

    def test_relation_lists_in_fixed_order_pass(self) -> None:
        self.assertEqual(
            list_errors(
                r"""
                \Etymology{\N![win]{win}}
                \Synonym{\N![tseng]{tseng}}
                \SeeAlso{\N![<us>]{us}}
                \SeeAlso{\N![nì-]{nì-}}
                \Opposite{\N![tute]{tu\-te}}
                """
            ),
            [],
        )

    def test_relation_lists_out_of_order_are_an_error(self) -> None:
        for body in (
            r"\SeeAlso{\N![<us>]{us}}" "\n" r"\Etymology{\N![win]{win}}",
            r"\Synonym{\N![<us>]{us}}" "\n" r"\Etymology{\N![win]{win}}",
            r"\Opposite{\N![<us>]{us}}" "\n" r"\Synonym{\N![win]{win}}",
        ):
            with self.subTest(body=body):
                messages = list_errors(body)
                self.assertEqual(len(messages), 1)
                self.assertIn("must come before", messages[0])

    def test_empty_or_unreferenced_etymology_or_synonym_is_an_error(self) -> None:
        self.assertIn("\\Etymology is empty", list_errors(r"\Etymology{ }"))
        self.assertIn(
            "\\Synonym may hold only anchors", list_errors(r"\Synonym{\B{win}}")
        )

    def test_repeated_etymology_or_synonym_in_one_bracket_is_an_error(self) -> None:
        for name in ("Etymology", "Synonym"):
            with self.subTest(name=name):
                messages = list_errors(
                    rf"\{name}{{\N![win]{{win}}}} \{name}{{\N![us]{{us}}}}"
                )
                self.assertEqual(len(messages), 1)
                self.assertIn("once", messages[0])

    def test_two_brackets_of_one_owner_are_an_error(self) -> None:
        messages = list_errors(
            r"\SeeAlso{\N![win]{win}} then \Opposite{\N![tseng]{tseng}}"
        )
        self.assertEqual(len(messages), 1)
        self.assertIn("one bracket", messages[0])

    def test_brackets_of_different_parts_pass(self) -> None:
        self.assertEqual(
            list_errors(
                r"\Sense{\Use[a]{x. \SeeAlso{\N![win]{win}}} \Use[b]{y. \SeeAlso{\N![win]{win}}}}"
                r" \SeeAlso{\N![<us>]{us}}"
            ),
            [],
        )

    def test_own_headword_is_an_error(self) -> None:
        messages = list_errors(r"\SeeAlso{\N![ta]{ta}}")
        self.assertEqual(len(messages), 1)
        self.assertIn("'ta'", messages[0])

    def test_same_target_twice_in_one_list_is_an_error(self) -> None:
        messages = list_errors(r"\SeeAlso{win, \N![win]{win}}")
        self.assertEqual(len(messages), 1)
        self.assertIn("'win'", messages[0])

    def test_same_target_under_see_also_and_opposite_passes(self) -> None:
        self.assertEqual(
            list_errors(r"\SeeAlso{\N![win]{win}} \Opposite{\N![win]{win}}"), []
        )

    def test_self_link_in_free_text_passes(self) -> None:
        self.assertEqual(list_errors(r"(\emph{with} \N![ta]{ta})"), [])

    def test_hand_written_reference_bracket_is_an_error(self) -> None:
        for bracket in (
            r"(\ding{43}~\N![win]{win}, \N![tseng]{tseng})",
            r"(\ding{214}~\N![win]{win})",
            r"(\ding{43}~\N![win]{win}; \ding{214}~‹\N![<us>]{us}›)",
        ):
            with self.subTest(bracket=bracket):
                messages = list_errors(" " + bracket)
                self.assertEqual(len(messages), 1)
                self.assertIn("\\SeeAlso", messages[0])

    def test_free_text_bracket_of_references_passes(self) -> None:
        self.assertEqual(list_errors(r"(\emph{used with} \N![win]{win})"), [])
        self.assertEqual(list_errors(r"(\N![win]{win}, with; \N![tseng]{tseng}, in)"), [])


RELATED = {
    "kxu": r"\I{k'u} \emph{n.} harm.",
    "win": r"\I{win} \emph{adj.} fast.",
    "tseng": r"\I{tsEN} \emph{n.} place. \Form{\B{tsenge}}{}{}",
    "us": r"\I{us} \emph{inf.} participle.",
}


def relation_findings(**bodies: str) -> tuple[list[str], list[str]]:
    """Errors and notices of entries kxu, win, tseng and us, each with its
    default body plus the extra one given."""
    source = "".join(
        rf"\Headword{{\B{{{anchor}}}}}{{{body} {bodies.get(anchor, '')}}}" "\n"
        for anchor, body in RELATED.items()
    )
    macros = [
        macro
        for macro in walk(source, Path("t.tex"), 0, len(source))
        if macro.complete
    ]
    errors = [message for _, message in check_relations(macros)]
    notices = [message for _, message in relation_notices(macros)]
    return errors, notices


def ref(anchor: str) -> str:
    return rf"\N![{anchor}]{{{anchor}}}"


def derivative(anchor: str) -> str:
    return rf"\Derivatives{{\Derivative{{{anchor}}}[{{anchor}}]{{gloss}}}}"


class RelationTests(unittest.TestCase):
    def test_mirrored_relations_pass(self) -> None:
        self.assertEqual(
            relation_findings(
                kxu=rf"\Etymology{{{ref('win')}}} \Synonym{{{ref('tseng')}}}"
                rf" \SeeAlso{{{ref('us')}}}",
                win=derivative("kxu"),
                tseng=rf"\Sense{{\Use[a]{{x. \Synonym{{{ref('kxu')}}}}} \Use[b]{{y.}}}}",
                us=rf"\SeeAlso{{{ref('kxu')}}}",
            ),
            ([], []),
        )

    def test_see_also_beside_a_stronger_list_is_an_error(self) -> None:
        for bodies in (
            {
                "kxu": rf"\Etymology{{{ref('win')}}} \SeeAlso{{{ref('win')}}}",
                "win": derivative("kxu"),
            },
            {
                "win": rf"\SeeAlso{{{ref('kxu')}}} {derivative('kxu')}",
                "kxu": rf"\Etymology{{{ref('win')}}}",
            },
            {
                "kxu": rf"\Sense{{\Use[a]{{x. \SeeAlso{{{ref('us')}}}}}"
                r" \Use[b]{y.}}" rf" \Synonym{{{ref('us')}}}",
                "us": rf"\Synonym{{{ref('kxu')}}}",
            },
            {
                "kxu": rf"\SeeAlso{{{ref('win')}}} \Opposite{{{ref('win')}}}",
                "win": rf"\Opposite{{{ref('kxu')}}}",
            },
        ):
            with self.subTest(bodies=bodies):
                errors, _ = relation_findings(**bodies)
                self.assertEqual(len(errors), 1, errors)
                self.assertIn("\\SeeAlso", errors[0])

    def test_synonym_and_opposite_of_one_word_is_an_error(self) -> None:
        errors, _ = relation_findings(
            kxu=rf"\Synonym{{{ref('win')}}} \Opposite{{{ref('win')}}}",
            win=rf"\Synonym{{{ref('kxu')}}} \Opposite{{{ref('kxu')}}}",
        )
        self.assertEqual(len(errors), 2, errors)
        self.assertTrue(all("\\Synonym" in e and "\\Opposite" in e for e in errors), errors)

    def test_derived_word_may_be_a_synonym_or_an_opposite(self) -> None:
        for relation in ("Synonym", "Opposite"):
            with self.subTest(relation=relation):
                errors, _ = relation_findings(
                    kxu=rf"\Etymology{{{ref('win')}}} \{relation}{{{ref('win')}}}",
                    win=rf"\{relation}{{{ref('kxu')}}} {derivative('kxu')}",
                )
                self.assertEqual(errors, [])

    def test_lists_of_a_form_are_kept_apart_from_its_headword_lists(self) -> None:
        errors, _ = relation_findings(
            kxu=(
                r"\Form{kxutsyìp}{\N![-tsyìp]{\mbox{-tsyìp}}}{\I{k'u} \Grammar{n.} x."
                rf" \Opposite{{{ref('us')}}}}} \SeeAlso{{{ref('us')}}}"
            ),
            us=rf"\Opposite{{{ref('kxutsyìp')}}}",
        )
        self.assertEqual(errors, [])

    def test_forms_of_one_entry_may_list_each_other(self) -> None:
        errors, _ = relation_findings(kxu=(
            r"\Form{kxuam}{\N![-tsyìp]{\mbox{-tsyìp}}}{\I{k'u} \Grammar{n.} x."
            rf" \Opposite{{{ref('kxuay')}}}}}"
            r" \Form{kxuay}{\N![-tsyìp]{\mbox{-tsyìp}}}{\I{k'u} \Grammar{n.} y."
            rf" \Opposite{{{ref('kxuam')}}}}}"
        ))
        self.assertEqual(errors, [])

    def test_form_listing_its_headword_is_an_error(self) -> None:
        body = r"""\Pronunciation{"pam.tsjIp} \Grammar{n.} \Sense{small.} \SeeAlso{\N![pam]{pam}}"""
        messages = form_errors(pam(form(body=body)))
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("own entry", messages[0])

    def test_list_item_pointing_inside_its_own_entry_is_an_error(self) -> None:
        # (a list naming its own headword is check_reference_list's error)
        errors, _ = relation_findings(kxu=(
            r"\Form{kxutsyìp}{\N![-tsyìp]{\mbox{-tsyìp}}}{\I{k'u} \Grammar{n.} x.}"
            rf" \SeeAlso{{{ref('kxutsyìp')}}}"
        ))
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("own entry", errors[0])

    def test_derivative_without_etymology_is_an_error(self) -> None:
        errors, _ = relation_findings(win=derivative("kxu"))
        self.assertEqual(len(errors), 1)
        self.assertIn("'kxu'", errors[0])
        self.assertIn("\\Etymology", errors[0])

    def test_etymology_without_derivative_is_an_error(self) -> None:
        errors, _ = relation_findings(kxu=rf"\Etymology{{{ref('win')}}}")
        self.assertEqual(len(errors), 1)
        self.assertIn("'win'", errors[0])
        self.assertIn("\\Derivatives", errors[0])

    def test_etymology_to_an_affix_needs_no_derivative(self) -> None:
        source = (
            r"\Headword{\B{tì-}}{\I{tI} \Grammar{pref.} nominalizer.}" "\n"
            r"\Headword{\B{-tu}}{\I{tu} \Grammar{n., suf.} person.}" "\n"
            r"\Headword{\B{kxu}}{\I{k'u} \Grammar{n.} harm."
            r" \Etymology{\N![tì-]{tì-} \N![-tu]{-tu}}}" "\n"
        )
        macros = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.complete]
        self.assertEqual([message for _, message in check_relations(macros)], [])

    def test_etymology_to_an_affix_spelled_like_another_needs_no_derivative(self) -> None:
        source = (
            r"\Headword{\B{za-}}{\I{za} \Grammar{pref.} toward.}" "\n"
            r"\Headword[za-2]{\B{za-}}{\I{za} \Grammar{num., pref.} 64.}" "\n"
            r"\Headword{\B{kxu}}{\I{k'u} \Grammar{n.} harm. \Etymology{za-2}}" "\n"
        )
        macros = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.complete]
        self.assertEqual(affix_entries(macros), {"si", "za-", "za-2"})
        self.assertEqual([message for _, message in check_relations(macros)], [])

    def test_word_with_an_affix_type_but_no_affix_mark_lists_its_derivatives(self) -> None:
        # sì, conj. and suf., is spelled as a word: what is built with it is
        # listed under it
        head = r"\Headword{\B{sì}}{\I{sI} \Grammar{conj., suf.} and.BODY}" "\n"
        word = r"\Headword{\B{saylahe}}{\I{saj.\"la.hE} \Grammar{adv.} etc. \Etymology{sì}}" "\n"
        for body, wanted in (("", 1), (r" \Derivatives{\Derivative{saylahe}{et cetera}}", 0)):
            with self.subTest(body=body):
                source = head.replace("BODY", body) + word
                macros = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.complete]
                errors = [message for _, message in check_relations(macros)]
                self.assertEqual(len(errors), wanted, errors)
        self.assertNotIn("sì", affix_entries(walk(head.replace("BODY", ""), Path("t.tex"), 0, 60)))

    def test_etymology_to_si_needs_no_derivative(self) -> None:
        source = (
            r"\Headword{\B{si}}{\I{si} \Grammar{v.} auxiliary.}" "\n"
            r"\Headword{\B{win si}}{\I{win si} \Grammar{vin.} hurry."
            r" \Etymology{\N![si]{si}}}" "\n"
        )
        macros = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.complete]
        self.assertEqual([message for _, message in check_relations(macros)], [])

    def test_si_verb_built_on_an_si_verb_needs_no_si_of_its_own(self) -> None:
        # eltur tìtxen si < eltu, tìtxen si, -r: si stands in tìtxen si
        source = (
            r"\Headword{\B{si}}{\I{si} \Grammar{v.} auxiliary.}" "\n"
            r"\Headword{\B{win}}{\I{win} \Grammar{adj.} fast.}" "\n"
            r"\Headword{\B{win si}}{\I{win si} \Grammar{vin.} hurry. \Etymology{win, si}"
            r" \Derivatives{\Derivative{kxu win si}{x}}}" "\n"
            r"\Headword{\B{kxu}}{\I{k'u} \Grammar{n.} harm. \Derivatives{\Derivative{kxu win si}{x}}}" "\n"
            r"\Headword{\B{kxu win si}}{\I{k'u win si} \Grammar{vin.} x. \Etymology{kxu, win si}}" "\n"
        )
        macros = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.complete]
        errors = [message for _, message in check_relations(macros)]
        self.assertFalse(any("does not name 'si'" in error for error in errors), errors)

    def test_si_verb_without_si_in_etymology_is_an_error(self) -> None:
        source = (
            r"\Headword{\B{si}}{\I{si} \Grammar{v.} auxiliary.}" "\n"
            r"\Headword{\B{win}}{\I{win} \Grammar{adj.} fast.}" "\n"
            r"\Headword{\B{win si}}{\I{win si} \Grammar{vin.} hurry.}" "\n"
        )
        macros = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.complete]
        errors = [message for _, message in check_relations(macros)]
        self.assertEqual(len(errors), 1)
        self.assertIn("'win si'", errors[0])
        self.assertIn("'si'", errors[0])

    def test_one_way_synonym_or_opposite_is_an_error(self) -> None:
        for name in ("Synonym", "Opposite"):
            with self.subTest(name=name):
                errors, _ = relation_findings(kxu=rf"\{name}{{{ref('win')}}}")
                self.assertEqual(len(errors), 1)
                self.assertIn(f"\\{name}", errors[0])

    def test_a_form_anchor_stands_for_its_entry(self) -> None:
        errors, _ = relation_findings(
            kxu=r"\Opposite{\N![tsenge]{tse\-nge}}",
            tseng=rf"\Opposite{{{ref('kxu')}}}",
        )
        self.assertEqual(errors, [])

    def test_opposite_without_a_word_type_in_common_is_an_error(self) -> None:
        errors, _ = relation_findings(
            kxu=rf"\Grammar{{n.}} \Opposite{{{ref('win')}}}",
            win=rf"\Grammar{{adj.}} \Opposite{{{ref('kxu')}}}",
        )
        self.assertEqual(len(errors), 2, errors)
        self.assertTrue(all("no word type in common" in error for error in errors), errors)

    def test_opposite_sharing_a_word_type_passes(self) -> None:
        for kxu, win in (
            ("n., adj.", "adj."),
            ("vtr.", "vin."),  # one verb transitive, the other not
            ("adp.", "adp.+"),
            ("n.", "countable n."),
        ):
            with self.subTest(kxu=kxu, win=win):
                errors, _ = relation_findings(
                    kxu=rf"\Grammar{{{kxu}}} \Opposite{{{ref('win')}}}",
                    win=rf"\Sense{{\Grammar{{{win}}} x.}} \Sense{{\Grammar{{n.}} y.}} \Opposite{{{ref('kxu')}}}",
                )
                self.assertEqual(errors, [])

    def test_etymology_showing_other_than_the_headword_is_an_error(self) -> None:
        # kawtseng < tsenge: the headword, never its short variant
        errors, _ = relation_findings(kxu=r"\Etymology{\N![win]{wi}}", win=derivative("kxu"))
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("shows 'wi'", errors[0])

    def test_etymology_showing_a_form_or_an_affix_shape_passes(self) -> None:
        for kxu, other in (
            (r"\Etymology{\N![tsenge]{tse\-nge}}", "tseng"),  # a \Form of tseng
            (r"\Etymology{\N![us]{-us}}", "us"),  # an affix in its other shape
        ):
            with self.subTest(kxu=kxu):
                extra = r"\Grammar{inf.} " if other == "us" else derivative("kxu")
                errors, _ = relation_findings(kxu=kxu, **{other: extra})
                self.assertEqual([error for error in errors if "shows" in error], [])

    def test_word_type_inside_a_gloss_gives_the_entry_no_type(self) -> None:
        # mawfwa, after (\Grammar{conj.}), under maw: maw is no conjunction
        errors, _ = relation_findings(
            kxu=rf"\Grammar{{n.}} \Opposite{{{ref('win')}}}",
            win=(
                rf"\Grammar{{adj.}} \Opposite{{{ref('kxu')}}}"
                r" \Derivatives{\Derivative{tseng}{place (\Grammar{n.})}}"
            ),
        )
        self.assertEqual(len(errors), 2 + 1, errors)  # the two opposites and tseng's missing etymology
        self.assertEqual(sum("no word type in common" in error for error in errors), 2, errors)

    def test_opposite_of_an_untyped_entry_passes(self) -> None:
        errors, _ = relation_findings(
            kxu=rf"\Grammar{{n.}} \Opposite{{{ref('win')}}}",
            win=rf"\Opposite{{{ref('kxu')}}}",
        )
        self.assertEqual(errors, [])

    def test_stem_under_see_also_beside_an_affix_only_etymology_is_an_error(self) -> None:
        # fìkintrr < fì-, kintrr; not fì- with kintrr under See also
        source = (
            r"\Headword{\B{fì-}}{\I{fI} \Grammar{pref.} this.}" "\n"
            r"\Headword{\B{kintrr}}{\I{kin.tr} \Grammar{n.} week. \SeeAlso{fìkintrr}}" "\n"
            r"\Headword{\B{fìkintrr}}{\I{fI.kin.tr} \Grammar{n.} this week. \Etymology{fì-} \SeeAlso{kintrr}}" "\n"
        )
        macros = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.complete]
        errors = [message for _, message in check_relations(macros)]
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("'kintrr'", errors[0])

    def test_parts_out_of_word_order_are_a_notice(self) -> None:
        # txewluke < txew, luke; eykil < il, <eyk> (an infix after the word it sits in)
        source = (
            r"\Headword{\B{txew\cp{lu}ke}}{\I{t'Ew.lu.kE} \Grammar{adj.} x. \Etymology{luke, txew}}" "\n"
            r"\Headword{\B{eykil}}{\I{Ej.kil} \Grammar{vtr.} y. \Etymology{il, <eyk>}}" "\n"
        )
        macros = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.complete]
        notices = [message for _, _, message in part_order_notices(macros)]
        self.assertEqual(len(notices), 1, notices)
        self.assertIn("txew, luke", notices[0])

    def test_part_beside_its_own_part_is_a_notice(self) -> None:
        # koaktan < koaktu, -an; not koaktu, koak, -an
        source = (
            r"\Headword{\B{koak}}{\I{ko.ak} \Grammar{n.} x. \Derivatives{\Derivative{koaktu}{y}\Derivative{koaktan}{z}}}" "\n"
            r"\Headword{\B{koaktu}}{\I{ko.ak.tu} \Grammar{n.} y. \Etymology{koak} \Derivatives{\Derivative{koaktan}{z}}}" "\n"
            r"\Headword{\B{koaktan}}{\I{ko.ak.tan} \Grammar{n.} z. \Etymology{koaktu, koak}}" "\n"
        )
        macros = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.complete]
        notices = [message for _, _, message in etymology_level_notices(macros)]
        self.assertEqual(len(notices), 1, notices)
        self.assertIn("'koak'", notices[0])
        self.assertIn("'koaktu'", notices[0])

    def test_see_also_answered_by_a_reference_in_the_target_passes(self) -> None:
        errors, notices = relation_findings(
            kxu=rf"\SeeAlso{{{ref('win')}}}",
            win=r"\Sense{fast, unlike \N!{kxu}.}",
        )
        self.assertEqual(notices, [])

    def test_one_way_see_also_is_found(self) -> None:
        # main reports it as an error: See also is mutual
        errors, notices = relation_findings(kxu=rf"\SeeAlso{{{ref('win')}}}")
        self.assertEqual(errors, [])
        self.assertEqual(len(notices), 1)
        self.assertIn("'win'", notices[0])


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
                r"""\Headword{\B{'avum}}{\Pronunciation{"Pa.vun} """
                r"""\Pronunciation[coll.]{vun} \Reef{\cp{'a}vùn} """
                r"\Grammar{vtr.} save.}",
                r"\Headword{\B{val}}{\Pronunciation{val} \Grammar{adv.} \Category{rn} hard.}",
            ),
            [],
        )

    def test_entry_without_pronunciation_is_an_error(self) -> None:
        messages = head_errors(r"\Headword{\B{kxu}}{\I{k'u} \Grammar{n.} harm.}")
        self.assertEqual(len(messages), 1)
        self.assertIn("\\Pronunciation", messages[0])

    def test_senses_supply_the_word_type(self) -> None:
        self.assertEqual(
            head_errors(
                r"\Headword{\B{kxu}}{\Pronunciation{k'u} \Sense{\Grammar{n.} harm.}"
                r" \Sense{\Grammar{vtr.} harm.}}"
            ),
            [],
        )

    def test_word_type_in_a_use_label_does_not_supply_the_word_type(self) -> None:
        messages = head_errors(
            r"\Headword{\B{kxu}}{\Pronunciation{k'u} \Sense{\Use[\Grammar{n.}]{harm.}"
            r" \Use[\Grammar{vtr.}]{harm.}}}"
        )
        self.assertEqual(len(messages), 1)
        self.assertIn("\\Grammar", messages[0])

    def test_entry_that_only_points_is_an_error(self) -> None:
        messages = head_errors(
            r"\Headword{\B{eng}}{}",
            r"\Headword{\B{fo}}{: \N![ayfo]{ayfo}}",
        )
        self.assertEqual(len(messages), 4)
        self.assertEqual(sum("\\Pronunciation" in message for message in messages), 2)

    def test_variant_pronunciation_is_not_the_entrys(self) -> None:
        messages = head_errors(
            r"\Headword{\B{kxu}}{\Variant{kxù}{\Pronunciation{k'u}} \Grammar{n.} harm.}"
        )
        self.assertEqual(len(messages), 1)
        self.assertIn("\\Pronunciation", messages[0])

    def test_empty_pronunciation_is_an_error(self) -> None:
        messages = head_errors(r"\Headword{\B{kxu}}{\Pronunciation{ } \Grammar{n.} harm.}")
        self.assertEqual(len(messages), 1)
        self.assertIn("empty", messages[0])

    def test_brackets_in_a_pronunciation_are_an_error(self) -> None:
        for ipa in ("[k'u]", "k'u]", "[k'u"):
            with self.subTest(ipa=ipa):
                messages = head_errors(
                    r"\Headword{\B{kxu}}{\Pronunciation{" + ipa + r"} \Grammar{n.} harm.}"
                )
                self.assertEqual(len(messages), 1)
                self.assertIn("bracket", messages[0])

    def test_unknown_pronunciation_option_is_an_error(self) -> None:
        messages = head_errors(
            r"\Headword{\B{kxu}}{\Pronunciation{k'u} \Pronunciation[fast]{ku} \Grammar{n.} harm.}"
        )
        self.assertEqual(len(messages), 1)
        self.assertIn("'fast'", messages[0])

    def test_colloquial_pronunciation_not_after_another_is_an_error(self) -> None:
        for body in (
            r"\Pronunciation[coll.]{k'u} \Grammar{n.} harm.",
            r"\Pronunciation{k'u} \emph{or} \B{kxù} \Pronunciation[coll.]{ku} \Grammar{n.} harm.",
        ):
            with self.subTest(body=body):
                messages = head_errors(r"\Headword{\B{kxu}}{" + body + "}")
                self.assertEqual(len(messages), 1)
                self.assertIn("must follow", messages[0])

    def test_dialect_form_macro_is_an_error(self) -> None:
        source = (
            r"\begin{Chapter}{K}{K}\Headword{kxu}{\Pronunciation{k'u} "
            r"\DialectForm{rn}{kxu}{k'u} \Grammar{n.} harm.}\end{Chapter}"
        )
        messages = [message for _, message in check_hand_markup(Path("t.tex"), source)]
        self.assertEqual(len(messages), 1, messages)
        self.assertIn(r"\Reef{word}", messages[0])

    def test_ipa_by_hand_holds_only_symbols_that_copy_as_unicode(self) -> None:
        # the front matter's tables, outside the letters, too
        copyable = r"""\I{u/U} \I{tsun} \I{k\textcorner} \I*{ll} \I{ä\aeE} \I{v\~{o}} \I{"t*a}"""
        self.assertEqual([message for _, message in check_hand_markup(Path("t.tex"), copyable)], [])
        for source in (r"\I{@.A.@}", r"\I*{@.A.@}"):
            with self.subTest(source=source):
                messages = [message for _, message in check_hand_markup(Path("t.tex"), source)]
                self.assertEqual(len(messages), 2, messages)
                self.assertIn("holds '@', which does not copy out of the PDF as IPA", messages[0])
                self.assertIn("holds 'A'", messages[1])
        # a tagged mark on a letter it would copy wrong: N̩, Ẽ, P͡s
        for ipa in (r"\s{N}", r"\~{E}", r"\t{Ps}", r"\t{tsj}"):
            with self.subTest(ipa=ipa):
                messages = [m for _, m in check_hand_markup(Path("t.tex"), r"\I{" + ipa + "}")]
                self.assertEqual(len(messages), 1, messages)

    def test_ipa_brackets_and_centre_dot_by_hand_are_an_error(self) -> None:
        for source in (r"\I{[sI]}", r"\I*{[sI]}", r"\I{ [sI]}"):
            with self.subTest(source=source):
                messages = [m for _, m in check_hand_markup(Path("t.tex"), source)]
                self.assertEqual(len(messages), 1, messages)
                self.assertIn("\\I sets the brackets itself", messages[0])
        messages = [m for _, m in check_hand_markup(Path("t.tex"), r"""\I{"t$\cdot$a.R$\cdot$on}""")]
        self.assertEqual(len([m for m in messages if "is * in the IPA" in m]), 2, messages)
        self.assertEqual([m for _, m in check_hand_markup(Path("t.tex"), r"""\I{"t*a.R*on} \I*{(u/U)}""")], [])

    def test_dialect_form_without_word_or_pronunciation_is_an_error(self) -> None:
        for macro in (r"\Reef{ }", r"\Reef[]{kxù}"):
            with self.subTest(macro=macro):
                messages = head_errors(
                    r"\Headword{\B{kxu}}{\Pronunciation{k'u} " + macro + r" \Grammar{n.} harm.}"
                )
                self.assertEqual(len(messages), 1)
                self.assertIn("empty", messages[0])

    def test_entry_without_word_type_is_an_error(self) -> None:
        messages = head_errors(r"\Headword{\B{kxu}}{\Pronunciation{k'u} harm.}")
        self.assertEqual(len(messages), 1)
        self.assertIn("\\Grammar", messages[0])

    def test_word_type_before_the_pronunciation_is_an_error(self) -> None:
        messages = head_errors(
            r"\Headword{\B{kxu}}{\Grammar{n.} \Pronunciation{k'u} harm.}"
        )
        self.assertEqual(len(messages), 1)
        self.assertIn("before", messages[0])

    def test_forest_closed_u_passes(self) -> None:
        self.assertEqual(
            head_errors(
                r"""\Headword{\B{srungsiyu}}{\Pronunciation{"sRuN.si.ju} """
                r"""\Reef{srùngsiyu} \Grammar{n.} helper.}""",
                r"""\Headword{\B{'opinsrung}}{\Pronunciation{"Po.pin.s*uN} """
                r"""\Pronunciation[coll.]{"pin.vul} \Grammar{n.} x.}""",
                r"""\Headword{\B{tute}}{\Pronunciation{"tu.tE} \Grammar{n.} person.}""",
                r"""\Headword{\B{kxu}}{\Pronunciation{k'u} \Grammar{n.} harm.}""",
            ),
            [],
        )

    def test_what_the_build_sets_by_rule_written_out_is_an_error(self) -> None:
        for ipa, mark in (
            (r"h\uU m", r"\uU"),
            (r"tok\textcorner", r"\textcorner"),
            (r'"\t{ts}a.wa', r"\t{ts}"),
            (r't\s{r}', r"\s{r}"),
            (r'"p\ae.wa', r"\ae"),
        ):
            with self.subTest(ipa=ipa):
                messages = head_errors(r"\Headword{\B{x}}{\Pronunciation{" + ipa + r"} \Grammar{n.} x.}")
                self.assertEqual(len(messages), 1, messages)
                self.assertIn(f"has {mark} written out", messages[0])

    def test_reef_ipa_written_out_as_the_build_derives_it_is_an_error(self) -> None:
        messages = head_errors(r"\Headword{x}{\Pronunciation{k'um} \Reef[gUm]{gùm} \Grammar{n.} x.}")
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("the build derives", messages[0])

    def test_reef_form_without_an_ipa_to_derive_is_an_error(self) -> None:
        for head in (r"\Pronunciation{k'a} \Reef{gùm}", r"\Pronunciation{k'um} \Grammar{n.} \Reef{gùm}"):
            with self.subTest(head):
                messages = head_errors(r"\Headword{x}{" + head + r" \Grammar{n.} x.}")
                self.assertTrue(any("has no IPA" in message for message in messages), messages)

    def test_reef_form_with_its_ipa_as_a_second_argument_is_an_error(self) -> None:
        messages = head_errors(r"\Headword{x}{\Pronunciation{k'um} \Reef{gùm}{gUm} \Grammar{n.} x.}")
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("takes one argument", messages[0])
    def test_alternation_in_an_open_syllable_is_an_error(self) -> None:
        messages = head_errors(
            r"""\Headword{\B{tute}}{\Pronunciation{"t\uU.tE} \Grammar{n.} person.}"""
        )
        self.assertEqual(len(messages), 1)
        self.assertIn("open syllable", messages[0])

    def test_accent_on_an_open_u_is_one_sound(self) -> None:
        messages = head_errors(r"""\Headword{\B{x}}{\Pronunciation{"t\~{u}.tE} \Grammar{n.} x.}""")
        self.assertFalse([message for message in messages if "\\uU" in message], messages)

    def test_U_in_a_pronunciation_is_an_error(self) -> None:
        for body in (
            r"\Pronunciation{sRuN} \Pronunciation{sRUN}",
            r"""\Pronunciation{"Pa.vun} \Pronunciation[coll.]{"Pa.vUn}""",
        ):
            with self.subTest(body=body):
                messages = head_errors(r"\Headword{\B{x}}{" + body + r" \Grammar{n.} x.}")
                self.assertEqual(len(messages), 1)
                self.assertIn("U", messages[0])
                self.assertIn("\\Reef", messages[0])

    def test_hand_written_letters_do_not_supply_the_word_type(self) -> None:
        messages = head_errors(
            r"\Headword{\B{kan}}{\Pronunciation{kan} (\emph{a. vtr.}) aim."
            r" (\emph{b. vin.}) aim.}"
        )
        self.assertEqual(len(messages), 1)
        self.assertIn("\\Grammar", messages[0])


def ipa_entry(ipa: str, display: str = "x", body: str = "", grammar: str = "n.") -> str:
    return (
        rf"\Headword{{\B{{{display}}}}}{{\Pronunciation{{{ipa}}} {body}"
        rf"\Grammar{{{grammar}}} x.}}"
    )


def ipa_errors(*entries: str) -> list[str]:
    """Head errors other than check_forest_u's."""
    forest_u = ("closed syllable", "open syllable", "Reef's U")
    return [message for message in head_errors(*entries) if not any(part in message for part in forest_u)]


def ipa_findings(*entries: str) -> list[tuple[str, str]]:
    source = "\n".join(entries)
    macros = [macro for macro in walk(source, Path("t.tex"), 0, len(source)) if macro.complete]
    return [(kind, message) for _, kind, message in ipa_notices(macros)]


def ipa_kinds(*entries: str) -> list[str]:
    return [kind for kind, _ in ipa_findings(*entries)]


def shape_kinds(*entries: str) -> list[str]:
    """IPA notices other than the spelling's."""
    return [kind for kind in ipa_kinds(*entries) if kind != "spelling"]


class IpaInventoryTests(unittest.TestCase):
    def test_forest_sounds_and_marks_pass(self) -> None:
        for ipa in (
            r'"Pa.vun',
            r"t'aw",
            r'"pä.kä.tsE',
            r'"trr.tll.Na',
            r'"Pa.sap si',
            r'"zo.hi.j*af-fE',
            r'"E.wan',
        ):
            with self.subTest(ipa=ipa):
                self.assertEqual(ipa_errors(ipa_entry(ipa)), [])

    def test_ejective_before_a_consonant_is_no_error(self) -> None:
        for ipa in ("\"tap'.ma", "\"tat'.na", "tok'.\"NaP", "\"tap'.na", "\"tat'.ma", "\"Ek'.t'u", "\"na.k'a"):
            with self.subTest(ipa=ipa):
                self.assertEqual(ipa_errors(ipa_entry(ipa)), [])

    def test_ejective_before_its_nasal_is_written_as_spelled(self) -> None:
        for word, ipa in (("tokxnga", "tok'.Na"), ("tapxma", "tap'.ma"), ("tatxna", "tat'.na")):
            with self.subTest(word):
                self.assertIsNone(spelling_notice(word, ipa, False))
                self.assertIsNotNone(spelling_notice(word, ipa.replace("'", r"\textcorner"), False))
        self.assertIsNone(spelling_notice("toknga", r"tok\textcorner.Na", False))
        self.assertIsNotNone(spelling_notice("toknga", "tok'.Na", False))

    def test_colour_and_syllables_of_an_ejective_before_its_nasal(self) -> None:
        ipa = "fpom.\"tok'.NaP"
        self.assertIsNone(colour_message(r"fpom\cp{tokx}nga'", ipa, False))
        self.assertIsNotNone(colour_message(r"fpom\cp{tok}xnga'", ipa, False))
        self.assertIsNone(syllable_notice("fpomtokxnga'", ipa))
        self.assertIsNotNone(syllable_notice("fpomtokxnga'", "fpo.\"mtok'.NaP"))

    def test_sound_outside_the_forest_inventory_is_an_error(self) -> None:
        for ipa, sound in (
            ('"la.Pang', "'g'"),
            ("sngop", "'g'"),
            ('"{s}wa.Ran', "'{'"),
            ('"ba.sa', "'b'"),
            ('"tSa', r"'\\t{tS}'"),
            (r'"v\~{o}.va', r"'\\~{o}'"),
            ("$x$ka", "'$x$'"),
        ):
            with self.subTest(ipa=ipa):
                messages = ipa_errors(ipa_entry(ipa))
                self.assertTrue(messages, ipa)
                self.assertIn(sound, messages[0])
                self.assertIn("Forest", messages[0])

    def test_colloquial_pronunciation_may_nasalise_a_vowel(self) -> None:
        entry = ipa_entry(r'von."väP', body=r'\Pronunciation[coll.]{v\~{o}."väP} ')
        self.assertEqual(ipa_errors(entry), [])

    def test_reef_dialect_form_may_hold_reef_sounds(self) -> None:
        body = r'\Reef["gUm.ba.dE.Sa.tSa]{kxùm} '
        self.assertEqual(ipa_errors(ipa_entry(r"k'um", body=body)), [])

    def test_sound_outside_the_reef_inventory_is_an_error(self) -> None:
        body = r"\Reef[gUx]{kxùm} "
        messages = ipa_errors(ipa_entry(r"k'um", body=body))
        self.assertEqual(len(messages), 1)
        self.assertIn("'x'", messages[0])
        self.assertIn("Reef", messages[0])

    def test_U_in_a_pronunciation_is_reported_once(self) -> None:
        self.assertEqual(len(head_errors(ipa_entry("sRUN"))), 1)

    def test_length_and_soft_hyphen_are_not_errors(self) -> None:
        for ipa in ("sa:", r"""pIm.\-"t'an"""):
            with self.subTest(ipa=ipa):
                self.assertEqual(ipa_errors(ipa_entry(ipa)), [])

    def test_reef_form_takes_reef_sounds(self) -> None:
        self.assertEqual(ipa_errors(ipa_entry("ka", body=r"\Reef[ga]{ga} ")), [])
        messages = ipa_errors(ipa_entry("ka", body=r"\Reef[kx]{ka} "))
        self.assertEqual(len(messages), 1)
        self.assertIn("Reef", messages[0])


class IpaStressTests(unittest.TestCase):
    def test_one_stress_and_one_secondary_pass(self) -> None:
        for ipa in ('"ka.ma', '""ka.ma."ka', '""ka.ma', '"ka.ma "ka.ma'):
            with self.subTest(ipa=ipa):
                self.assertEqual(ipa_errors(ipa_entry(ipa)), [])

    def test_two_stresses_in_a_word_are_an_error(self) -> None:
        for ipa, count in (('"ka."ma', "2 stresses"), ('""ka.""ma."ka', "2 secondary stresses")):
            with self.subTest(ipa=ipa):
                messages = ipa_errors(ipa_entry(ipa))
                self.assertEqual(len(messages), 1, messages)
                self.assertIn(count, messages[0])

    def test_no_entry_is_exempt(self) -> None:
        for display in ("eanean", "txankeltrrtrr"):
            with self.subTest(display=display):
                entry = ipa_entry('"ka."ma', display=display)
                self.assertEqual(len(ipa_errors(entry)), 1)

    def test_words_with_two_stresses(self) -> None:
        for ipa in (
            '"E.an."E.an',
            r'''"t'an.kEl."trr.trr''',
            r'''nI."t'an.kEl."trr.trr''',
        ):
            with self.subTest(ipa=ipa):
                self.assertEqual(ipa_errors(ipa_entry(ipa)), [])

    def test_a_stress_mark_starts_a_syllable(self) -> None:
        # at the word's start or after a syllable dot; the secondary mark is two
        for ipa in ('pE.E"ki.num', 'ni"ä', 'jom.i"o.aN'):
            with self.subTest(ipa=ipa):
                messages = ipa_errors(ipa_entry(ipa))
                self.assertEqual(len(messages), 1, messages)
                self.assertIn("syllable dot", messages[0])
        for ipa in ('pE.E."ki.num', '""ka.ma."ka', '"ka.ma "ka.ma'):
            with self.subTest(ipa=ipa):
                self.assertEqual(ipa_errors(ipa_entry(ipa)), [])

    def test_colloquial_pronunciation_nasalises_only_o(self) -> None:
        entry = ipa_entry('"ka.ma', body=r'\Pronunciation[coll.]{"k\~{a}.ma} ')
        self.assertEqual(len(ipa_errors(entry)), 1)

    def test_last_word_ending_in_a_control_word_is_checked(self) -> None:
        # the command swallows the space ipa_words split on
        for ipa in ("aR.vok", '"swo.tu waj.ä'):
            with self.subTest(ipa=ipa):
                messages = ipa_errors(ipa_entry(ipa))
                self.assertEqual(len(messages), 1, messages)
                self.assertIn("no stress", messages[0])
        self.assertEqual(list(ipa_words(r'"swo.tu "waj.\ae')), ['"swo.tu', r'"waj.\ae'])


class IpaSpaceTests(unittest.TestCase):
    def test_space_swallowed_by_a_command_is_an_error(self) -> None:
        for ipa in (r"jak\textcorner si", r'"El.t\uU t\textcorner hEj."ka.haw', r'"v\ae P'):
            with self.subTest(ipa=ipa):
                messages = [m for m in ipa_errors(ipa_entry(ipa)) if "drops the space" in m]
                self.assertEqual(len(messages), 1, messages)
                self.assertIn("", messages[0])

    def test_space_kept_or_meant_passes(self) -> None:
        for ipa in (
            '"jak si',
            '"sRuN.si',
            "sNop",
        ):
            with self.subTest(ipa=ipa):
                self.assertEqual(ipa_errors(ipa_entry(ipa)), [])

    def test_braces_after_a_plain_letter_are_an_error(self) -> None:
        for ipa, errors in (
            (r'"jom.jo{} lE."RIk\textcorner', 1),
            (r'"Ul.da{} si', 1),
            (r'"jak\textcorner{} si', 0),
        ):
            with self.subTest(ipa=ipa):
                messages = [m for m in ipa_errors(ipa_entry(ipa)) if "" in m and "letter" in m]
                self.assertEqual(len(messages), errors, messages)

    def test_braces_after_a_stress_mark_or_a_final_ae_are_an_error(self) -> None:
        for ipa, errors in (
            (r'"{}Ej.tu', 1),
            (r'som."{}wEw', 1),
            (r'"w\ae{}', 1),
            (r'\ae{}."t\ae.lE', 1),
            (r'"Ej.tu', 0),
            (r'"w\ae', 0),
            (r'"\ae{}N', 0),  # before a letter: \ae would swallow it
            (r'"t\ae{} si', 0),  # before a space: likewise
        ):
            with self.subTest(ipa=ipa):
                messages = [m for m in ipa_errors(ipa_entry(ipa)) if "guards nothing" in m]
                self.assertEqual(len(messages), errors, messages)

    def test_space_in_a_dialect_form_is_checked(self) -> None:
        body = r"\Reef[jak\textcorner si]{x} "
        self.assertEqual(len(ipa_errors(ipa_entry("ja", body=body))), 1)

    def test_space_after_a_syllable_dot_is_an_error(self) -> None:
        # printed as two words: [a."kr. maw]
        for entry in (ipa_entry(r'a."krr. maw'), ipa_entry('"ka', body=r'\Reef["ka. ma]{x} ')):
            with self.subTest(entry=entry):
                messages = [m for m in ipa_errors(entry) if "after a syllable dot" in m]
                self.assertEqual(len(messages), 1, messages)
        self.assertEqual(ipa_errors(ipa_entry(r'a."krr.maw')), [])


class IpaUnreleasedStopTests(unittest.TestCase):
    def test_stop_closing_a_syllable_after_a_consonant_is_an_error(self) -> None:
        messages = [m for m in ipa_errors(ipa_entry("fast")) if "\\textcorner" in m]
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("'t'", messages[0])
    def test_reef_form_is_checked_too(self) -> None:
        messages = [m for m in ipa_errors(ipa_entry('"tsam.kuk', body=r'\Reef["tsam.kUst]{x} ')) if "\\textcorner" in m]
        self.assertEqual(len(messages), 1, messages)
    def test_released_and_ejective_stops_pass(self) -> None:
        for ipa in (
            '"tsa.hIk',
            r"t'at'",
            '"Pa.sap si',
            r'"ka.pa',
            "tok",
        ):
            with self.subTest(ipa=ipa):
                self.assertEqual(ipa_errors(ipa_entry(ipa)), [])

    def test_affix_fragment_is_exempt(self) -> None:
        entry = ipa_entry(r"ä.p", display="<äp>", grammar="inf.")
        self.assertEqual(ipa_errors(entry), [])


class IpaMonosyllableTests(unittest.TestCase):
    def test_stress_on_a_word_of_one_syllable_is_an_error(self) -> None:
        for entry in (
            ipa_entry(r"""\t{ts}aR""", body=r'\Variant{tsar}{\Pronunciation{"tsaR}} '),
            ipa_entry(""""t'at'"""),
        ):
            with self.subTest(entry=entry):
                messages = [m for m in ipa_errors(entry) if "one syllable" in m]
                self.assertEqual(len(messages), 1, messages)

    def test_affix_of_one_syllable_may_carry_its_stress(self) -> None:
        self.assertEqual(ipa_errors(ipa_entry('."am', display="-am", grammar="suf.")), [])


class AffixDotTests(unittest.TestCase):
    def test_prefix_ends_and_syllabic_suffix_starts_with_a_dot(self) -> None:
        for ipa, display, grammar in (
            ("fI.mE", "fìme+", "pref."),
            ("fnE", "fne-", "pref."),
            ("tu", "-tu", "suf."),
        ):
            with self.subTest(display=display):
                messages = [m for m in ipa_errors(ipa_entry(ipa, display=display, grammar=grammar)) if "dot" in m]
                self.assertEqual(len(messages), 1, messages)

    def test_affix_with_its_dot_passes(self) -> None:
        for ipa, display, grammar in (
            ("fI.mE.", "fìme+", "pref."),
            (".tu", "-tu", "suf."),
            ('."am', "-am", "suf."),
            ("l", "-l", "suf."),  # a consonant suffix makes no syllable
        ):
            with self.subTest(display=display):
                self.assertEqual(ipa_errors(ipa_entry(ipa, display=display, grammar=grammar)), [])

    def test_variant_takes_its_own_shape(self) -> None:
        # a- is a prefix, its variant -a a suffix
        good = ipa_entry("a.", display="a-", grammar="pref., suf.", body=r"\Variant{-a}{\Pronunciation{.a}} ")
        self.assertEqual(ipa_errors(good), [])
        bad = ipa_entry("a.", display="a-", grammar="pref., suf.", body=r"\Variant{-a}{\Pronunciation{a.}} ")
        self.assertEqual(len([m for m in ipa_errors(bad) if "dot" in m]), 1)


class WholeWordTests(unittest.TestCase):
    def test_pronunciation_of_a_word_is_whole(self) -> None:
        # a colloquial reduction says the whole word: vo.spI."Paw, not .spI.
        for body in (r"\Pronunciation[coll.]{.spI.} ", r'\Pronunciation{"wEjk.} '):
            with self.subTest(body=body):
                messages = [m for m in ipa_errors(ipa_entry('"ka.ma', body=body)) if "whole" in m]
                self.assertEqual(len(messages), 1, messages)
        entry = ipa_entry('"ka.ma', body=r'\Pronunciation[coll.]{"kma} ')
        self.assertEqual([m for m in ipa_errors(entry) if "whole" in m], [])

    def test_affix_may_start_or_end_with_a_dot(self) -> None:
        self.assertEqual(ipa_errors(ipa_entry(".tu", display="-tu", grammar="suf.")), [])

    def test_affix_spelled_like_another_may_end_with_a_dot(self) -> None:
        first = ipa_entry("za.", display="za-", grammar="pref.")
        second = first.replace(r"\Headword{", r"\Headword[za-2]{")
        self.assertEqual(ipa_errors(first, second), [])


class SiVerbStressTests(unittest.TestCase):
    def test_first_word_of_an_si_verb_is_stressed_and_si_not(self) -> None:
        for ipa in ("fta si", '"fta "si', '"u.nil "si'):
            with self.subTest(ipa=ipa):
                messages = [m for m in ipa_errors(ipa_entry(ipa, grammar="vin.")) if "stress" in m]
                self.assertEqual(len(messages), 1, messages)
        for ipa in ('"fta si', '"u.nil si', r'pi."ak si'):
            with self.subTest(ipa=ipa):
                self.assertEqual(ipa_errors(ipa_entry(ipa, grammar="vin.")), [])

    def test_tìng_and_slu_are_unstressed_their_word_stressed(self) -> None:
        for ipa, errors in (
            ("tIN ft'I", 1),
            (""""tIN "ft'I""", 1),
            ("""tIN "ft'I""", 0),
            ('tIN "na.Ri', 0),
            ("slu lEjR", 1),
            ('slu "lEjR', 0),
            (r'"\t{ts}awl slu', 0),
            ("zup nE", 0),  # no light verb: left as it is
        ):
            with self.subTest(ipa=ipa):
                messages = [m for m in ipa_errors(ipa_entry(ipa, grammar="vin.")) if "stress" in m]
                self.assertEqual(len(messages), errors, messages)


class NegatingKeStressTests(unittest.TestCase):
    def test_word_before_a_negating_ke_may_have_no_stress(self) -> None:
        for ipa in ('kE.kEm "kE s*i', 'pam.REl "kE si'):
            with self.subTest(ipa=ipa):
                self.assertEqual(ipa_errors(ipa_entry(ipa, grammar="vin.")), [])

    def test_only_the_word_before_a_stressed_ke_before_si(self) -> None:
        for ipa in (
            "kE.kEm kE s*i",  # ke unstressed
            'kE.kEm "kE',  # no si after ke
            'kE.kEm "kE "ka.ma',  # no si after ke
            'ka.ma kE.kEm "kE s*i',  # not the word directly before ke
        ):
            with self.subTest(ipa=ipa):
                messages = [m for m in ipa_errors(ipa_entry(ipa, grammar="vin.")) if "stress" in m]
                self.assertTrue(messages, ipa)


class ReefInfixTests(unittest.TestCase):
    def test_reef_form_of_a_marked_verb_repeats_its_marks(self) -> None:
        bad = ipa_entry(r'k\ae."m*u.N*E', grammar="vtr.", body=r'\Reef[k\ae."mU.NE]{kämùnge} ')
        messages = [m for m in ipa_errors(bad) if "infix" in m]
        self.assertEqual(len(messages), 1, messages)
        good = ipa_entry(r'k\ae."m*u.N*E', grammar="vtr.", body=r'\Reef[k\ae."m*U.N*E]{kämùnge} ')
        self.assertEqual([m for m in ipa_errors(good) if "infix" in m], [])


class ReefEqualTests(unittest.TestCase):
    def test_reef_form_said_as_the_forest_one_is_an_error(self) -> None:
        entry = ipa_entry(r'"f\s{r}.tu', display=r"\cp{frr}tu", body=r'\Reef["frr.tu]{\cp{frr}tu} ')
        messages = [m for m in ipa_errors(entry) if "Forest" in m]
        self.assertEqual(len(messages), 1, messages)

    def test_reef_form_differing_only_in_braces_is_an_error(self) -> None:
        entry = ipa_entry(r'"sR\uU N', body=r'\Reef["sR\uU N]{x} ')
        self.assertEqual(len([m for m in ipa_errors(entry) if "Forest" in m]), 1)

    def test_reef_form_said_otherwise_passes(self) -> None:
        entry = ipa_entry(r'"tsam.kuk', body=r'\Reef["tsam.kUk]{x} ')
        self.assertEqual(ipa_errors(entry), [])


def colour_errors(*entries: str) -> list[str]:
    source = "\n".join(entries)
    macros = [macro for macro in walk(source, Path("t.tex"), 0, len(source)) if macro.complete]
    return [message for _, message in check_stress_colour(macros)]


def coloured(display: str, ipa: str, body: str = "") -> str:
    return rf"\Headword{{{display}}}{{\Pronunciation{{{ipa}}} {body}\Grammar{{n.}} x.}}"


class StressColourTests(unittest.TestCase):
    def test_colour_on_the_stressed_syllable_passes(self) -> None:
        for display, ipa in (
            (r"\cp{ku}ru", '"ku.Ru'),
            (r"A\cp{me}rika", 'a."mE.Ri.ka'),
            (r"Nì\cp{yu} \cp{Yor}kì", 'nI."ju "joR.kI'),
            (r"pi\cp{ak} si", r'pi."ak\textcorner{} si'),
            (r"\cp{teyng}la", '"tEjN.la'),
            (r"\cp{oe}ru", '"wE.Ru'),
            (r"tsa-\cp{hey}", r'\t{ts}a."hEj'),
            (r"horenley\cp{kek}yu", r'ho.""REn.lEj."kEk\textcorner.ju'),
            ("tsun", r"\t{ts}\uU n"),  # one syllable: no colour
            ("Anuk", r"a.n\uU k\textcorner"),  # no stress, no colour
        ):
            with self.subTest(display=display):
                self.assertEqual(colour_errors(coloured(display, ipa)), [])

    def test_a_stress_without_colour_is_an_error(self) -> None:
        messages = colour_errors(coloured("kuru", '"ku.Ru'))
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("'kuru'", messages[0])

    def test_coloured_word_of_one_syllable_is_an_error(self) -> None:
        self.assertEqual(len(colour_errors(coloured(r"\cp{tsar}", r"\t{ts}aR"))), 1)

    def test_word_of_one_syllable_in_a_phrase_is_coloured_where_stressed(self) -> None:
        for display, ipa, errors in (
            (r"\cp{fta} si", '"fta si', 0),
            ("fta si", "fta si", 0),
            ("fta si", '"fta si', 1),
            (r"\cp{fta} si", "fta si", 1),
            (r"a \cp{krr}", r'a "k\s{r}', 0),
        ):
            with self.subTest(display=display, ipa=ipa):
                self.assertEqual(len(colour_errors(coloured(display, ipa))), errors)

    def test_colour_without_a_stress_is_an_error(self) -> None:
        self.assertEqual(len(colour_errors(coloured(r"\cp{ku}ru", "ku.Ru"))), 1)

    def test_colour_on_another_syllable_or_part_of_one_is_an_error(self) -> None:
        for display, ipa in (
            (r"nì\cp{hon}a", 'nI."ho.na'),
            (r"nìol\cp{o'}", 'nI.o."loP'),
            (r"\cp{tey}ngla", '"tEjN.la'),
            (r"tsulfätun\cp{ay}", r'\t{ts}\uU l.f\ae.tu."naj'),
            (r"ho\cp{ren}ley\cp{kek}yu", r'ho.""REn.lEj."kEk\textcorner.ju'),
        ):
            with self.subTest(display=display):
                self.assertEqual(len(colour_errors(coloured(display, ipa))), 1)

    def test_forms_variants_and_reef_forms_are_checked(self) -> None:
        for body in (
            r'\Variant{ayfeyä}{\Pronunciation{aj."fE.jä}} ',
            r'\Reef["flEj.Ul]{fleyùl} ',
            r'\Form{nì\cp{hon}a}{nì-}{\Pronunciation{nI."ho.na} \Grammar{adv.} \Sense{x.}} ',
        ):
            with self.subTest(body=body):
                self.assertEqual(len(colour_errors(coloured(r"\cp{ho}na", '"ho.na', body))), 1)

    def test_variant_said_as_its_head_is_read_against_the_head(self) -> None:
        for body, errors in (
            (r"\Variant[imperf]{hona}{} ", 1),
            (r"\Variant[imperf]{\cp{ho}na}{} ", 0),
            (r"\Variant{Hona}{} ", 1),
            (r"\Variant{\cp{Ho}na}{} ", 0),
            (r"\Variant{zay}{} ", 0),  # spelled otherwise: not read
        ):
            with self.subTest(body=body):
                self.assertEqual(len(colour_errors(coloured(r"\cp{ho}na", '"ho.na', body))), errors)

    def test_variant_said_as_its_head_in_a_form_is_read_against_the_form(self) -> None:
        form = r"\Form{\cp{ho}na}{x}{\Pronunciation{\"ho.na} \Variant{hona}{} \Grammar{n.} \Sense{x.}} "
        form = form.replace(r"\"", '"')
        self.assertEqual(len(colour_errors(coloured(r"\cp{zo}la", '"zo.la', form))), 1)

    def test_reef_spelling_is_read_as_reef(self) -> None:
        body = r'\Reef["flEj.Ul]{\cp{fley}ùl} '
        self.assertEqual(colour_errors(coloured(r"\cp{fley}ul", r'"flEj.\uU l', body)), [])


def head_layout_errors(source: str) -> list[str]:
    macros = [macro for macro in walk(source, Path("t.tex"), 0, len(source)) if macro.complete]
    return [message for _, message in check_head_layout(macros)]


class HeadLayoutTests(unittest.TestCase):
    def test_head_macros_apart_pass(self) -> None:
        for head in (
            r'\Pronunciation{"ho.na} \Grammar{n.} \Category{fauna}',
            r'\Pronunciation{"ho.na} \Variant[perf]{x}{\Pronunciation{x}} \Grammar{vin.}',
            r'\Pronunciation{"ho.na} \Reef["ho.da]{x} \Grammar{n.}',
            r'\Pronunciation{"ho.na} \Grammar{n.} \Category{clan name}\Sense{, x.}',  # left to the macro
        ):
            with self.subTest(head=head):
                self.assertEqual(head_layout_errors(rf"\Headword{{hona}}{{{head} \Sense{{x.}}}}"), [])

    def test_head_macros_glued_or_tied_are_an_error(self) -> None:
        for head in (
            r'\Pronunciation{"ho.na}\Grammar{n.}',
            r'\Pronunciation{"ho.na}~\Grammar{n.}',
            r'\Pronunciation{"ho.na} \Variant[perf]{x}{\Pronunciation{x}}\Grammar{vin.}',
            r'\Pronunciation{"ho.na} \Grammar{n.}\emph{prod.}',
        ):
            with self.subTest(head=head):
                messages = head_layout_errors(rf"\Headword{{hona}}{{{head} \Sense{{x.}}}}")
                self.assertEqual(len(messages), 1, messages)

    def test_a_forms_head_is_read_too(self) -> None:
        entry = r'\Headword{hona}{\Pronunciation{"ho.na} \Grammar{n.} \Sense{x.} \Form{x}{y}{\Pronunciation{x}\Grammar{n.} \Sense{x.}}}'
        self.assertEqual(len(head_layout_errors(entry)), 1)

    def test_reef_form_after_the_word_type_is_an_error(self) -> None:
        entry = r'\Headword{hona}{\Pronunciation{"ho.na} \Grammar{n.} \Reef["ho.da]{x} \Sense{x.}}'
        messages = head_layout_errors(entry)
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("\\Reef", messages[0])


class IpaNoticeTests(unittest.TestCase):
    def test_stressed_and_one_syllable_words_pass(self) -> None:
        for ipa in ('"ka.ma', "kam", r'"Pa.sap\textcorner{} si', r'"P\uU m.\t{ts}a'):
            with self.subTest(ipa=ipa):
                self.assertEqual(shape_kinds(ipa_entry(ipa)), [])

    def test_word_without_stress_is_an_error(self) -> None:
        for ipa in ("ka.ma", r"tum.pa", r'"ka.ma ka.ma'):
            with self.subTest(ipa=ipa):
                entry = ipa_entry(ipa)
                messages = ipa_errors(entry)
                self.assertEqual(len(messages), 1, messages)
                self.assertIn("no stress", messages[0])
                self.assertEqual(shape_kinds(entry), [])
        body = r"\Reef[ka.ma]{kama} "
        self.assertEqual(len(ipa_errors(ipa_entry('"ka.ma', body=body))), 1)

    def test_reef_form_may_have_as_many_stresses_as_the_forest_one(self) -> None:
        body = r'\Reef{dankeltrrtrr} '
        forest = r'''"t'an.kEl."trr.trr'''
        self.assertEqual(ipa_errors(ipa_entry(forest, display="txankeltrrtrr", body=body)), [])
        body = r'\Reef["ka."ma.ma]{kamama} '
        self.assertEqual(len(ipa_errors(ipa_entry('"ka.ma.ma', body=body))), 1)

    def test_reef_form_needs_a_stress_only_when_the_forest_one_has_one(self) -> None:
        entry = (
            r"\Headword{\B{x}}{\Pronunciation[stress unknown]{ka.ma} "
            r"\Reef[ga.ma]{gama} \Grammar{n.} x.}"
        )
        self.assertEqual(ipa_errors(entry), [])

    def test_fragment_needs_no_stress(self) -> None:
        # a fragment ending in a dot is reported as a fragment only
        for ipa in (".ka.ma", "ka.ma.", "-ka.ma", "ka.ma-"):
            with self.subTest(ipa=ipa):
                self.assertEqual(shape_kinds(ipa_entry(ipa)), [])
                messages = ipa_errors(ipa_entry(ipa))
                self.assertEqual(messages, [m for m in messages if "fragment" in m])
                self.assertEqual(len(messages), ipa.startswith(".") or ipa.endswith("."))

    def test_affix_needs_no_stress_and_may_lack_a_vowel(self) -> None:
        self.assertEqual(shape_kinds(ipa_entry("al.m", display="<alm>", grammar="inf.")), [])
        self.assertEqual(ipa_errors(ipa_entry("al.m", display="<alm>", grammar="inf.")), [])

    def test_length_mark_is_no_notice(self) -> None:
        self.assertEqual(shape_kinds(ipa_entry('"sa:')), [])

    def test_soft_hyphen_is_a_notice(self) -> None:
        self.assertEqual(shape_kinds(ipa_entry(r"""pIm.\-"t'an""")), ["unusual mark"])

    def test_syllable_without_vowel_is_a_notice(self) -> None:
        self.assertEqual(shape_kinds(ipa_entry('"ka.m')), ["no vowel"])

    def test_hrh_has_no_vowel(self) -> None:
        self.assertEqual(shape_kinds(ipa_entry("hRh")), [])

    def test_stress_unknown_is_labelled(self) -> None:
        entry = r"\Headword{\B{x}}{\Pronunciation[stress unknown]{ka.ma} \Grammar{n.} x.}"
        self.assertEqual(shape_kinds(entry), [])
        self.assertEqual(ipa_errors(entry), [])

    def test_stress_unknown_with_a_stress_is_an_error(self) -> None:
        entry = r'\Headword{\B{x}}{\Pronunciation[stress unknown]{"ka.ma} \Grammar{n.} x.}'
        messages = ipa_errors(entry)
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("stress unknown", messages[0])

    def test_syllabic_consonants_are_vowels(self) -> None:
        self.assertEqual(shape_kinds(ipa_entry(r'"t\s{r}.t\s{l}')), [])


class IpaSyllableTests(unittest.TestCase):
    """The syllable dots of a one-piece word's IPA against the syllables the
    build's hyphenation rule gives its spelling."""

    def test_dots_where_the_rule_breaks_pass(self) -> None:
        for display, ipa in (
            ("tswayon", r'"\t{ts}wa.jon'),
            ("ikran", r'"ik.Ran'),
            ("pastu", r'"pa.stu'),
            ("txawew", '"t\'a.wEw'),
            ("kelku", r'"kEl.k\uU'),
            ("tute", '"tu.tE'),
            ("niä", r'ni"\ae'),  # a stress mark starts a syllable too
        ):
            with self.subTest(display=display):
                self.assertNotIn("syllables", ipa_kinds(ipa_entry(ipa, display=display)))

    def test_dots_elsewhere_are_noticed(self) -> None:
        for display, ipa, rule in (
            ("tswayon", r'"\t{ts}waj.on', "tswa.yon"),
            ("rangal", '"RaN.al', "ra.ngal"),
            ("pamuvan", '"pam.u.van', "pa.mu.van"),
        ):
            with self.subTest(display=display):
                findings = [m for kind, m in ipa_findings(ipa_entry(ipa, display=display)) if kind == "syllables"]
                self.assertEqual(len(findings), 1, findings)
                self.assertIn(rule, findings[0])

    def test_words_the_rule_does_not_read_are_left_alone(self) -> None:
        for display, ipa in (
            ("tìng mikyun", r'tIN "mi.kj\uU n'),  # two words
            ("-tsyìp", r".\t{ts}jIp\textcorner"),  # an affix
            ("saa", '"sa:'),  # a long sound the spelling writes twice
            ("x", '"ka.ma'),  # sounds the spelling does not spell
        ):
            with self.subTest(display=display):
                self.assertNotIn("syllables", ipa_kinds(ipa_entry(ipa, display=display)))

    def test_rule_syllables_have_no_shortest_side(self) -> None:
        self.assertEqual(syllables("ikran"), ["ik", "ran"])
        self.assertEqual(syllables("ayngal"), ["ay", "ngal"])
        self.assertEqual(syllables("ula"), ["u", "la"])
        self.assertEqual(rule_breaks("ula"), ())


class IpaSpellingTests(unittest.TestCase):
    def test_spelling_matching_its_ipa_passes(self) -> None:
        for display, ipa in (
            ("txawew", '"t\'a.wEw'),
            ("kxu", "k'u"),
            ("srung", r'"sR\uU N'),
            ("tsmukan", r'"\t{ts}m\uU .kan'),
            ("'ä'o", r'"P\ae.Po'),
            ("ngay", "Naj"),
            ("pxìrr", r"p'I\s{r}"),
            ("tìng mikyun", r'tIN "mi.kj\uU n'),
            ("-tsyìp", r".\t{ts}jIp\textcorner"),
            ("ke'u", r'"kE.Pu'),
            ("oeng", "wEN"),
            ("saa", "sa:"),
            ("ìì", "I:"),
            ("oìsss", 'o."Is:'),
            ("oìsss si", 'o."Is: si'),
            ("tuté", 'tu."tE'),
            ("oe", '"o.E'),
        ):
            with self.subTest(display=display):
                self.assertEqual(ipa_findings(ipa_entry(ipa, display=display)), [])

    def test_spelling_against_its_ipa_is_a_notice(self) -> None:
        findings = ipa_findings(ipa_entry('"la.Pang', display="la'ang"))
        self.assertEqual([kind for kind, _ in findings], ["spelling"])
        self.assertIn("'N'", findings[0][1])
        self.assertIn("'ng'", findings[0][1])

    def test_r_spelled_as_trill_is_a_notice(self) -> None:
        self.assertEqual(ipa_kinds(ipa_entry('"ra.wa', display="rawa")), ["spelling"])

    def test_reef_dialect_form_is_compared_with_its_own_ipa(self) -> None:
        for word, ipa in (
            ("kxùm", "gUm"),
            ("srùng", "sRUN"),
            ("tsyìp", r"\t{tS}Ip"),
            ("säsrùng", 'sE."sRUN'),
            (r"\cp{dùm}tsä'wll", r'"dUm.\t{ts}EP.w\s{l}'),
        ):
            with self.subTest(word=word):
                body = rf"\DialectForm{{rn}}{{{word}}}{{{ipa}}} "
                self.assertEqual(ipa_kinds(ipa_entry("ka", display="ka", body=body)), [])
        body = r"\Reef[gum]{kxùm} "
        self.assertEqual(ipa_kinds(ipa_entry("ka", display="ka", body=body)), ["spelling"])

    def test_u_with_grave_is_reef_only(self) -> None:
        self.assertEqual(ipa_kinds(ipa_entry("k'u", display="kxù")), ["spelling"])

    def test_variant_is_compared_with_its_own_ipa(self) -> None:
        body = r"\Variant{kxa}{\Pronunciation{ka}} "
        self.assertEqual(ipa_kinds(ipa_entry("ka", display="ka", body=body)), ["spelling"])
        body = r"\Variant{ka}{} "
        self.assertEqual(ipa_kinds(ipa_entry("ka", display="ka", body=body)), [])


def part_errors(*entries: str) -> list[str]:
    source = "\n".join(entries)
    macros = [
        macro
        for macro in walk(source, Path("t.tex"), 0, len(source))
        if macro.complete
    ]
    return [message for _, message in check_parts(macros)]


def structure_errors(*entries: str) -> list[str]:
    source = "\n".join(entries)
    macros = [
        macro
        for macro in walk(source, Path("t.tex"), 0, len(source))
        if macro.complete
    ]
    return [message for _, message in check_entry_structure(macros)]


def saying_errors(*entries: str) -> list[str]:
    return [message for _, message in check_sayings(family_macros(*entries))]


def kxu(body: str) -> str:
    return r"\Headword{\B{kxu}}{\Pronunciation{k'u} " + body + "}"


class PartTests(unittest.TestCase):
    def test_senses_uses_and_sub_uses_pass(self) -> None:
        self.assertEqual(
            part_errors(
                kxu(r"\Grammar{n.} \Sense{harm. \Use[of people]{x.} \Use{y.}}"),
                kxu(r"\Grammar{n.} \Sense{harm. \Use[idiom]{\B{kxu si}, harm.}}"),
                kxu(
                    r"\Sense{\Grammar{n.} harm. \Use[a]{x.} \Use[b]{y."
                    r" \SubUse[c]{z.} \SubUse{w.}}} \Sense{\Grammar{vtr.} harm."
                    r" \Use[idiom]{x.}}"
                    r" \SeeAlso{\N![kxu]{kxu}}"
                    r" \Derivatives{\Derivative{kxu}[kxu]{harm}}"
                ),
                kxu(r"\Grammar{n.} \Sense{harm.} \Sense{damage.}"),
                kxu(
                    r"\Grammar{vin.} \Sense{harm. \Use{x. \Variant*[agent.]{kxul}{\Pronunciation{k'ul}}}"
                    r" \Use{y.}}"
                ),
            ),
            [],
        )

    def test_a_lone_sense_passes(self) -> None:
        self.assertEqual(
            part_errors(
                kxu(r"\Grammar{n.} \Sense{harm.}"),
                kxu(r"\Grammar{n.} \Sense{harm. \Use[idiom]{x.}} \SeeAlso{\N![kxu]{kxu}}"),
            ),
            [],
        )

    def test_headword_or_form_without_a_sense_is_an_error(self) -> None:
        messages = part_errors(
            kxu(r"\Grammar{n.} harm."),
            kxu(
                r"\Grammar{n.} \Sense{harm.}"
                r" \Form{a}{\N![kxu]{kxu}}{\Pronunciation{a} \Grammar{n.} we.}"
            ),
        )
        self.assertEqual(len(messages), 2, messages)
        self.assertTrue(all("no \\Sense" in message for message in messages), messages)

    def test_text_between_the_head_and_a_sense_is_an_error(self) -> None:
        self.assertEqual(
            part_errors(kxu(r"\emph{prod.} \Grammar{n.} \Sense{harm.} \SeeAlso{\N![kxu]{kxu}}")),
            [],
        )
        messages = part_errors(
            kxu(r"\Grammar{n.} harm. \Sense{x.}"),
            kxu(r"\Grammar{n.} \Sense{x.} harm. \SeeAlso{\N![kxu]{kxu}}"),
            kxu(r"\Grammar{n.} \Sense{x.} harm."),
        )
        self.assertEqual(len(messages), 3, messages)
        self.assertTrue(all("outside every \\Sense" in m for m in messages), messages)

    def test_head_macro_after_the_first_sense_is_an_error(self) -> None:
        messages = part_errors(
            kxu(r"\Sense{harm.} \Grammar{n.}"),
            kxu(r"\Grammar{n.} \Sense{harm.} \Category{fauna}"),
        )
        self.assertEqual(len(messages), 2, messages)
        self.assertTrue(all("after the first \\Sense" in m for m in messages), messages)

    def test_label_or_list_in_a_lone_sense_is_an_error(self) -> None:
        messages = part_errors(
            kxu(r"\Grammar{n.} \Sense{\Category{fauna} harm.}"),
            kxu(r"\Grammar{vtr.} \Sense{\InfixPositions{1,2} harm.}"),
            kxu(r"\Grammar{n.} \Sense{harm. \SeeAlso{\N![kxu]{kxu}}}"),
        )
        self.assertEqual(len(messages), 3, messages)
        self.assertTrue(all("lone \\Sense" in m for m in messages), messages)
        # a list of one use, or of one of several senses, stays where it is
        self.assertEqual(
            part_errors(
                kxu(r"\Grammar{n.} \Sense{harm. \Use[idiom]{x. \SeeAlso{\N![kxu]{kxu}}}}"),
                kxu(r"\Grammar{n.} \Sense{harm. \SeeAlso{\N![kxu]{kxu}}} \Sense{damage.}"),
            ),
            [],
        )

    def test_gloss_in_an_unlabelled_first_use_is_an_error(self) -> None:
        messages = part_errors(kxu(r"\Grammar{n.} \Sense{\Use{harm.} \Use[idiom]{x.}}"))
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("unlabelled first \\Use", messages[0])
        self.assertEqual(
            part_errors(kxu(r"\Grammar{n.} \Sense{harm. \Use{x.} \Use{y.}}")),
            [],
        )

    def test_sense_without_a_gloss_of_its_own_is_an_error(self) -> None:
        messages = part_errors(
            kxu(r"\Grammar{n.} \Sense{\Use[physically]{harm.} \Use[fig.]{hurt.}}"),
            kxu(r"\Grammar{n.} \Sense{\Example*{x}{y}}"),
            kxu(r"\Sense{\Grammar{vin.} harm.} \Sense{\Grammar{vtr.} \Note{with \B{x}} \Example*{x}{y}}"),
        )
        self.assertEqual(len(messages), 3, messages)
        self.assertTrue(all("no gloss of its own" in m for m in messages), messages)
        self.assertEqual(
            part_errors(
                kxu(r"\Grammar{n.} \Sense{harm \Note{x}. \Use[fig.]{hurt.}}"),
                kxu(r"\Grammar{n.} \Category{flora} \Sense{\Note{x} harm. \Example*{x}{y}}"),
                kxu(r"\Grammar{n.} \Category{male name} \Sense{\N{kxu}. \Example*{x}{y}}"),
            ),
            [],
        )

    def test_entry_structure_rules(self) -> None:
        self.assertEqual(
            structure_errors(
                kxu(r"\Grammar{vin.} \Sense{harm. \Use[of people]{x.} \Use[idiom]{y.}}"),
                kxu(r"\Sense{\Grammar{vin.} harm.} \Sense{\Grammar{vtr.} hold out.}"),
                kxu(r"\Grammar{n.} \Sense{harm. \Use[with vtr.]{x.} \Use[conv. phrase]{y.}}"),
                kxu(r"\Grammar{pn.} \Sense{I. \Use[agentive]{\Variant*[agent.]{kxul}{} x.} \Use[topical]{y.}}"),
                kxu(r"\Sense{\Grammar{n.} harm.} \Sense{\Grammar{intj.} \Variant[abbr.]{KX}{} ouch.}"),
                kxu(r"\Grammar{num., adj.} \Sense{harm.}"),
            ),
            [],
        )
        messages = structure_errors(
            kxu(r"\Grammar{n.} \Sense{harm. \Use[of people]{} \Use[b]{y.}}"),
            kxu(r"\Grammar{n.} \Sense{harm. \Use{x.} \Use{y.}}"),
            kxu(r"\Grammar{n.} \Sense{harm. \Use[intj.]{x.} \Use[as vin.]{y.}}"),
            kxu(r"\Grammar{vtr., vin.} \Sense{harm.}"),
            kxu(r"\Sense{\Grammar{vin., modal} harm.} \Sense{\Grammar{n.} x.}"),
            kxu(r"\Grammar{n., intj.} \Sense{harm.}"),
            kxu(r"\Grammar{n.} \Sense{harm. \Example*{x}{y} \Variant[short]{kx}{} \Example*{x}{y}}"),
        )
        self.assertEqual(len(messages), 9, messages)
        messages = structure_errors(kxu(r"\Grammar{vin., vtr.} \Sense{harm.}"))
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("write vtr. alone", messages[0])

    def test_an_affix_stands_after_the_word_spelled_alike(self) -> None:
        word = r"\Headword{ke}{\Pronunciation{kE} \Grammar{adv.} \Sense{not.}}"
        affix = r"\Headword{ke-}{\Pronunciation{kE.} \Grammar{pref.} \Sense{un-.}}"
        self.assertEqual(structure_errors(word, affix), [])
        messages = structure_errors(affix, word)
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("before the word", messages[0])

    def test_a_clan_names_gloss_stands_on_its_own(self) -> None:
        head = r"\Headword{Kekunan}{\Pronunciation{x} \Grammar{n.} \Category{clan name}"
        self.assertEqual(structure_errors(head + r" \Sense{\N{Kekunan} \Note{clan of banshee riders}.}}"), [])
        messages = structure_errors(head + r"\Sense{, banshee riders.}}")
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("clan name", messages[0])
        # another word's comma form is the macro's
        self.assertEqual(structure_errors(r"\Headword{ma}{\Pronunciation{ma} \Grammar{part.}\Sense{, \emph{vocative marker}.}}"), [])

    def test_a_name_is_glossed_with_its_name(self) -> None:
        self.assertEqual(
            part_errors(
                kxu(r"\Grammar{n.} \Category{male name} \Sense{\N{kxu}.}"),
                kxu(r"\Grammar{n.} \Category{male name} \Sense{\N{kxu}.} \Etymology{\N![kxu]{kxu}}"),
                kxu(r"\Grammar{n.} \Category{male name} \Sense{\N{kxu}. \Example*{x}{y}}"),
            ),
            [],
        )
        messages = part_errors(
            kxu(r"\Grammar{n.} \Category{male name}"),
            kxu(r"\Grammar{n.} \Category{clan name} \Etymology{\N![kxu]{kxu}}"),
        )
        self.assertEqual(len(messages), 2, messages)
        self.assertTrue(all("its name as gloss" in m for m in messages), messages)
        messages = part_errors(kxu(r"\Grammar{n.} \Category{female name} \Sense{\Example*{x}{y}}"))
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("no gloss of its own", messages[0])

    def test_a_names_gloss_is_its_name(self) -> None:
        seze = (
            r"\Headword{\B{seze}}{\Pronunciation{x} \Grammar{n.} \Sense{\Category{flora} blue flower.}"
            r" \Sense{\Category{name} \N{Seze} \Note{a banshee}.}}"
        )
        self.assertEqual(
            part_errors(
                kxu(r"\Grammar{n.} \Category{name} \Sense{\N{kxu} \Note{a valley}.}"),
                seze,
                # a loan, or a name ruled so, keeps its English name as gloss
                kxu(r"\Grammar{n.} \Category{name, loan} \Sense{Berlin.}"),
                kxu(r"\Grammar{n.} \Category{male name, loan} \Sense{Jake.}"),
                r"\Headword{\B{Uniltaron}}{\Pronunciation{x} \Grammar{n.} \Category{name} \Sense{Dreamhunt.}}",
            ),
            [],
        )
        for entry in (
            kxu(r"\Grammar{n.} \Category{name} \Sense{Berlin.}"),
            kxu(r"\Grammar{n.} \Category{clan name} \Sense{\N{Kxa} \Note{a \N{Na'vi} clan}.}"),
            seze.replace(r"\N{Seze} \Note{a banshee}", "a banshee"),
        ):
            with self.subTest(entry=entry):
                messages = part_errors(entry)
                self.assertEqual(len(messages), 1, messages)
                self.assertIn("gloss is the name", messages[0])

    def test_a_clans_note_calls_it_a_navi_clan(self) -> None:
        for note in (
            r"l'Ona, a Forest \N{Na'vi} clan", r"a Reef \N{Na'vi} clan", r"a \N{Na'vi} clan",
            r"a \N{Na'vi} clan of traveling storytellers", r"the Ash People, a \N{Na'vi} clan",
        ):
            with self.subTest(note=note):
                entry = kxu(r"\Grammar{n.} \Category{clan name} \Sense{\N{kxu} \Note{" + note + "}.}")
                self.assertEqual(part_errors(entry), [])
        for sense in (
            r"\N{kxu} \Note{clan of traveling storytellers}.", r"\N{kxu} \Note{the l'Ona clan}.",
            r"\N{kxu}.", r"\N{kxu} \Note{a forest \N{Na'vi} clan}.",
        ):
            with self.subTest(sense=sense):
                messages = part_errors(kxu(r"\Grammar{n.} \Category{clan name} \Sense{" + sense + "}"))
                self.assertEqual(len(messages), 1, messages)
                self.assertIn("Na'vi clan", messages[0])
        messages = part_errors(
            kxu(r"\Grammar{n.} \Category{male name}. \Example*{x}{y}"),
        )
        self.assertTrue(any("outside every \\Sense" in m for m in messages), messages)

    def test_word_type_in_a_lone_sense_is_an_error(self) -> None:
        messages = part_errors(kxu(r"\Sense{\Grammar{n.} harm.}"))
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("belongs in the head", messages[0])

    def test_example_or_use_outside_every_sense_is_an_error(self) -> None:
        messages = part_errors(
            kxu(r"\Grammar{n.} \Sense{harm.} \Example*{x}{y}"),
            kxu(r"\Grammar{n.} \Sense{harm.} \Example{x}{y}{s}"),
            kxu(r"\Grammar{n.} \Sense{harm.} \Use[idiom]{x.}"),
        )
        self.assertEqual(len(messages), 3, messages)

    def test_sub_use_in_a_sense_is_an_error(self) -> None:
        messages = part_errors(
            kxu(
                r"\Grammar{n.} \Sense{harm.}"
                r" \Form{a}{\N![kxu]{kxu}}{\Pronunciation{a} \Grammar{n.}"
                r" \Sense{we. \SubUse[x]{y.} \SubUse[z]{w.}}}"
            ),
            kxu(r"\Grammar{n.} \Sense{harm. \SubUse[x]{y.} \SubUse[z]{w.}}"),
        )
        self.assertEqual(len(messages), 4, messages)
        self.assertTrue(all("must stand in \\Use" in m for m in messages), messages)

    def test_a_lone_use_or_sub_use_without_a_label_is_an_error(self) -> None:
        messages = part_errors(
            kxu(r"\Grammar{n.} \Sense{harm. \Use{x.}}"),
            kxu(r"\Grammar{n.} \Sense{harm. \Use{x.}} \Sense{damage.}"),
            kxu(r"\Grammar{n.} \Sense{harm. \Use[a]{x. \SubUse{x.}} \Use{y.}}"),
        )
        self.assertEqual(len(messages), 3)
        self.assertTrue(all("lone" in message for message in messages))

    def test_two_phrases_in_one_idiom_or_proverb_use_are_an_error(self) -> None:
        messages = part_errors(
            kxu(r"\Grammar{n.} \Sense{harm. \Use[idiom]{\Phrase{a}{x}. \Phrase{b}{y}.}}"),
            kxu(r"\Grammar{n.} \Sense{harm. \Use[proverb]{\SubUse[u]{\Phrase{a}{x}.} \SubUse[v]{\Phrase{b}{y}.}}}"),
            kxu(r"\Grammar{n.} \Sense{harm. \Use[conv. idiom]{\Phrase{a}{x}. \Phrase{b}{y}. \Phrase{c}{z}.}}"),
            kxu(r"\Grammar{n.} \Sense{harm. \Use[idiom, poetic]{\Phrase{a}{x}. \Phrase{b}{y}.}}"),
            kxu(r"\Grammar{n.} \Sense{harm. \Use[conv.]{\Phrase{a}{x}. \Phrase{b}{y}.}}"),
        )
        self.assertEqual(len(messages), 5)
        self.assertTrue(all("one saying" in message for message in messages))

    def test_one_phrase_a_use_or_phrases_of_a_construction_pass(self) -> None:
        self.assertEqual(
            part_errors(
                kxu(r"\Grammar{n.} \Sense{harm. \Use[idiom]{\Phrase{a}{x}. \Example*{A b.}{C.}} \Use[idiom]{\Phrase{b}{y}.}}"),
                kxu(r"\Grammar{n.} \Sense{harm. \Use[with the dative]{\Phrase{a}{x}. \Phrase{b}{y}.}}"),
                kxu(r"\Grammar{n.} \Sense{harm. \Use[with a n.]{\SubUse{\Phrase{a}{x}.} \SubUse{\Phrase{b}{y}.}}}"),
            ),
            [],
        )

    def test_a_saying_bare_in_another_entry_is_an_error(self) -> None:
        messages = saying_errors(
            kxu(r"\Grammar{n.} \Sense{harm. \Use[proverb]{\Example*{A b c.}{D.} \Example*{E a b c.}{F.}}}"),
            kxu(r"\Grammar{n.} \Sense{harm. \Example*{A b c.}{D.} \Example*{E a b c.}{F.}}"),
        )
        self.assertEqual(len(messages), 1)
        self.assertIn(r"\Use[proverb]", messages[0])

    def test_copies_of_a_saying_under_two_labels_are_an_error(self) -> None:
        messages = saying_errors(
            kxu(r"\Grammar{n.} \Sense{harm. \Use[idiom]{\Phrase{a b}{x}.}}"),
            kxu(r"\Grammar{n.} \Sense{harm. \Use[conv.]{\Phrase{a b}{x}.}}"),
        )
        self.assertEqual(len(messages), 1)
        self.assertIn("idiom", messages[0])
        self.assertIn("conv.", messages[0])

    def test_copies_of_a_saying_alike_or_in_another_use_pass(self) -> None:
        self.assertEqual(
            saying_errors(
                kxu(r"\Grammar{n.} \Sense{harm. \Use[idiom]{\Example*{A b c.}{D.}}}"),
                kxu(r"\Grammar{n.} \Sense{harm. \Use[idiom, poetic]{\Example*{A b c.}{D.}}}"),
                kxu(r"\Grammar{n.} \Sense{harm. \Use[shortened in an idiom]{\Example*{A b c.}{D.}}}"),
                # a copy that shows a case form or a construction stays in that use
                kxu(r"\Grammar{n.} \Sense{harm. \Use[dative]{\Example*{A b c.}{D.}} \Use[x]{y.}}"),
            ),
            [],
        )

    def test_word_type_in_the_head_and_a_sense_is_an_error(self) -> None:
        messages = part_errors(kxu(r"\Grammar{n.} \Sense{\Grammar{vtr.} harm.} \Sense{x.}"))
        self.assertEqual(len(messages), 1)
        self.assertIn("head", messages[0])

    def test_sense_without_word_type_under_a_head_without_one_is_an_error(self) -> None:
        messages = part_errors(kxu(r"\Sense{\Grammar{n.} harm.} \Sense{x.}"))
        self.assertEqual(len(messages), 1)
        self.assertIn("no \\Grammar", messages[0])

    def test_a_collective_noun_is_a_word_type(self) -> None:
        self.assertEqual(label_errors(kxu(r"\Grammar{collective n.} \Sense{x.}")), [])

    def test_a_time_noun_is_a_word_type(self) -> None:
        self.assertEqual(label_errors(kxu(r"\Grammar{time n.} \Sense{x.}")), [])
        self.assertEqual(label_errors(kxu(r"\Grammar{time n., adv.} \Sense{x.}")), [])
        self.assertEqual(
            part_errors(kxu(r"\Sense{\Grammar{time n.} x.} \Sense{\Grammar{adv.} y.}")), []
        )

    def test_senses_stand_in_the_order_of_their_word_types(self) -> None:
        self.assertEqual(
            part_errors(
                kxu(r"\Sense{\Grammar{vin.} x.} \Sense{\Grammar{vtr.} y.} \Sense{\Grammar{modal} z.}"),
                kxu(r"\Sense{\Grammar{vtr.} x.} \Sense{\Grammar{vtr.} y.} \Sense{\Grammar{intj., conv.} z.}"),
                kxu(r"\Sense{\Grammar{pn.} x.} \Sense{\Grammar{n., adv.} y.} \Sense{\Grammar{adj.} z.}"),
                # every kind of noun stands with n.
                kxu(r"\Sense{\Grammar{plural n.} x.} \Sense{\Grammar{n.} y.}"),
                kxu(r"\Sense{\Grammar{collective n.} x.} \Sense{\Grammar{n.} y.} \Sense{\Grammar{adj.} z.}"),
            ),
            [],
        )
        for body, later, earlier in (
            (r"\Sense{\Grammar{vtr.} x.} \Sense{\Grammar{vin.} y.}", "vin.", "vtr."),
            (r"\Sense{\Grammar{modal} x.} \Sense{\Grammar{vtr.} y.}", "vtr.", "modal"),
            (r"\Sense{\Grammar{adj.} x.} \Sense{\Grammar{n.} y.}", "n.", "adj."),
            (r"\Sense{\Grammar{n.} x.} \Sense{\Grammar{adv.} y.} \Sense{\Grammar{n.} z.}", "n.", "adv."),
            (r"\Sense{\Grammar{pref.} x.} \Sense{\Grammar{pn.} y.}", "pn.", "pref."),
            # a form's senses too
            (
                r"\Grammar{n.} \Sense{x.} \Form{kxuyu}{-yu}{\Pronunciation{k'u.ju} "
                r"\Sense{\Grammar{adj.} y.} \Sense{\Grammar{n.} z.}}",
                "n.", "adj.",
            ),
        ):
            messages = part_errors(kxu(body))
            self.assertEqual(len(messages), 1, messages)
            self.assertIn(f"typed {later} after one typed {earlier}", messages[0])

    def test_one_word_type_in_every_sense_is_an_error(self) -> None:
        messages = part_errors(kxu(r"\Sense{\Grammar{n.} harm.} \Sense{\Grammar{n.} x.}"))
        self.assertEqual(len(messages), 1)
        self.assertIn("belongs in the head", messages[0])

    def test_pronunciation_or_dialect_form_in_a_part_is_an_error(self) -> None:
        messages = part_errors(
            kxu(r"\Grammar{n.} \Sense{harm. \Use[a]{\Pronunciation{k'u} x.} \Use[b]{y.}}"),
            kxu(r"\Grammar{n.} \Sense{harm. \Use[a]{\Reef[k'U]{kxù} x.} \Use[b]{y.}}"),
        )
        self.assertEqual(len(messages), 2)

    def test_derivatives_in_a_part_is_an_error(self) -> None:
        messages = part_errors(
            kxu(
                r"\Grammar{n.} \Sense{harm. \Use[a]{x. \Derivatives{\Derivative{kxu}[kxu]{harm}}}"
                r" \Use[b]{y.}}"
            )
        )
        self.assertEqual(len(messages), 1)
        self.assertIn("\\Derivatives", messages[0])

    def test_etymology_in_a_part_is_an_error(self) -> None:
        messages = part_errors(
            kxu(r"\Grammar{n.} \Sense{harm. \Use[a]{x. \Etymology{\N![kxu]{kxu}}} \Use[b]{y.}}")
        )
        self.assertEqual(len(messages), 1)
        self.assertIn("whole headword", messages[0])

    def test_part_in_the_wrong_place_is_an_error(self) -> None:
        messages = part_errors(
            kxu(r"\Grammar{n.} \Sense{harm. \Use[a]{\Sense{x.} \Sense{y.}} \Use[b]{y.}}"),
            kxu(r"\Grammar{n.} \Sense{x.} \SubUse[a]{x.} \SubUse[b]{y.}"),
            r"\SubUse[a]{x.}",
        )
        self.assertEqual(len(messages), 5, messages)

    def test_case_uses_in_case_order_pass(self) -> None:
        self.assertEqual(
            part_errors(
                kxu(
                    r"\Grammar{pn.} \Sense{I. \Use[subjective]{x.} \Use[agentive]{x.}"
                    r" \Use[genitive]{x.} \Use[dative]{x.} \Use[patientive]{x.}"
                    r" \Use[topical]{x.}}"
                ),
                kxu(r"\Grammar{pn.} \Sense{I. \Use[genitive]{x.} \Use[idiom]{x.} \Use[dative]{x.}}"),
                kxu(
                    r"\Grammar{pn.} \Sense{I. \Use[genitive]{x.} \Use[dative]{x.}}"
                    r" \Form{a}{\N![kxu]{kxu}}{\Pronunciation{a} \Grammar{pn.} \Sense{we."
                    r" \Use[subjective]{x.} \Use[topical]{x.}}}"
                ),
            ),
            [],
        )

    def test_case_uses_out_of_case_order_are_an_error(self) -> None:
        messages = part_errors(
            kxu(
                r"\Grammar{pn.} \Sense{I. \Use[subjective]{x.} \Use[patientive]{x.}"
                r" \Use[genitive]{x.}}"
            ),
            kxu(r"\Grammar{pn.} \Sense{I. \Use[a]{x. \SubUse[dative]{y.} \SubUse[agentive]{z.}}"
                r" \Use[b]{y.}}"),
            kxu(r"\Grammar{pn.} \Sense{I. \Use[topical]{x.} \Use[dative]{y.}} \Sense{me.}"),
        )
        self.assertEqual(len(messages), 3)
        self.assertTrue(all("case order" in message for message in messages))

    def test_topic_as_a_case_label_is_an_error(self) -> None:
        messages = part_errors(kxu(r"\Grammar{pn.} \Sense{I. \Use[dative]{x.} \Use[topic]{y.}}"))
        self.assertEqual(len(messages), 1)
        self.assertIn("topical", messages[0])

    def test_a_capitalised_case_label_is_an_error_and_still_ordered(self) -> None:
        messages = part_errors(
            kxu(r"\Grammar{pn.} \Sense{I. \Use[Topic]{x.} \Use[Genitive]{y.}}")
        )
        self.assertEqual(len(messages), 3)
        self.assertIn("'topical' instead", messages[0])
        self.assertIn("'genitive' instead", messages[1])
        self.assertIn("case order", messages[2])

    def test_use_beside_a_sense_is_an_error(self) -> None:
        messages = part_errors(
            kxu(r"\Grammar{n.} \Sense{harm.} \Sense{damage.} \Use[idiom]{x.}")
        )
        self.assertEqual(len(messages), 1)
        self.assertIn("\\Use must stand in \\Sense", messages[0])

    def test_reference_in_a_use_label_is_walked(self) -> None:
        source = kxu(r"\Grammar{n.} \Sense{\Use[with \N![kxu]{kxu}]{x.} \Use[b]{y.}}")
        macros = list(walk(source, Path("t.tex"), 0, len(source)))
        reference = next(macro for macro in macros if macro.name == "N!")
        self.assertEqual(reference.parent.name, "Use")
        self.assertEqual(
            next(macro for macro in macros if macro.name == "Use").option,
            r"with \N![kxu]{kxu}",
        )



def label_errors(*entries: str) -> list[str]:
    source = "\n".join(entries)
    macros = [
        macro
        for macro in walk(source, Path("t.tex"), 0, len(source))
        if macro.complete
    ]
    return [message for _, message in check_labels(macros)]


def entry(head: str) -> str:
    return r"\Headword{\B{kxu}}{\Pronunciation{k'u} " + head + " harm.}"


class LabelTests(unittest.TestCase):
    def test_labels_from_the_lists_in_order_pass(self) -> None:
        self.assertEqual(
            label_errors(
                entry(r"\Grammar{n.}"),
                entry(r"\Grammar{n., adj.} \Category{fauna, nfp.}"),
                entry(r"\Grammar{adp.+}"),
                entry(r"\Grammar{n.} \Category{flora, loan}"),
                entry(r"\Grammar{n.} \Category{male name}, \emph{of a clan}"),
                entry(r"\Grammar{n.} \Category{name} \emph{of a sacred river}"),
                entry(r"\Grammar{n.} \Category{family name}"),
            ),
            [],
        )

    def test_target_type_in_a_derivative_line_makes_no_verb(self) -> None:
        # kxu (n.) listing kxu si (vin.): no infix places asked of kxu
        noun = (
            r"\Headword{\B{kxu}}{\Pronunciation{k'u} \Grammar{n.} \Sense{harm.}"
            r" \Derivatives{\Derivative{kxu si}{harm (\Grammar{vin.})}}}"
        )
        self.assertEqual(label_errors(noun), [])
        verb = r"\Headword{\B{kxu}}{\Pronunciation{k'u} \Grammar{vin.} \Sense{harm.}}"
        messages = label_errors(verb)
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("marks no infix place", messages[0])

    def test_label_off_the_list_is_an_error(self) -> None:
        for head, label in (
            (r"\Grammar{noun}", "'noun'"),
            (r"\Grammar{n.} \Category{n.}", "'n.'"),
            (r"\Grammar{fauna}", "'fauna'"),
            (r"\Grammar{onom.}", "'onom.'"),
            (r"\Grammar{n.,}", "''"),
        ):
            with self.subTest(head=head):
                messages = label_errors(entry(head))
                self.assertEqual(len(messages), 1)
                self.assertIn(label, messages[0])

    def test_labels_out_of_order_are_an_error(self) -> None:
        for head in (r"\Grammar{adj., n.}", r"\Grammar{n.} \Category{nfp., fauna}"):
            with self.subTest(head=head):
                messages = label_errors(entry(head))
                self.assertEqual(len(messages), 1)
                self.assertIn("order", messages[0])

    def test_same_label_twice_is_an_error(self) -> None:
        messages = label_errors(entry(r"\Grammar{n., n.}"))
        self.assertEqual(len(messages), 1)
        self.assertIn("twice", messages[0])

    def test_category_not_directly_after_grammar_is_an_error(self) -> None:
        for head in (r"\Grammar{n.} harm \Category{fauna}", r"\Category{fauna}"):
            with self.subTest(head=head):
                messages = label_errors(entry(head))
                self.assertEqual(len(messages), 1)
                self.assertIn("directly after", messages[0])

    def test_category_opening_a_sense_or_in_a_use_label_passes(self) -> None:
        self.assertEqual(
            label_errors(
                entry(r"\Grammar{n.} \Sense{\Category{flora} x.} \Sense{y.}"),
                entry(r"\Grammar{n.} \Use[\Category{military}]{x.} \Use{y.}"),
            ),
            [],
        )

    def test_labels_inside_a_gloss_or_translation_pass(self) -> None:
        self.assertEqual(
            label_errors(
                entry(r"\Grammar{n.} \Sense{x (\Category{coll.}). \Example{X.}{Y (\Category{coll.}).}{k}} \Sense{y.}"),
                entry(r"\Grammar{n.} \Derivatives{\Derivative{a}{after (\Grammar{conj.}), sad (\Category{nfp.})}}"),
            ),
            [],
        )

    def test_category_in_the_head_away_from_the_word_type_is_an_error(self) -> None:
        messages = label_errors(entry(r"\Grammar{n.} \Variant{x}{} \Category{flora} \Sense{y.}"))
        self.assertEqual(len(messages), 1)
        self.assertIn("directly after", messages[0])

    def test_infix_positions_read_the_heads_pronunciation(self) -> None:
        messages = label_errors(
            r"\Headword{\B{kxu}}{\Pronunciation{t*aron}"
            r" \Grammar{vtr.} \InfixPositions{1,2} hunt."
            r" \Use[a]{\Variant*{t*ar*on}{\Pronunciation{t*a.r*on}}} \Use[b]{y.}}"
        )
        self.assertEqual(len(messages), 1)
        self.assertIn("has its * in [1]", messages[0])

    def test_infix_positions_pass(self) -> None:
        self.assertEqual(
            label_errors(
                r"\Headword{\B{kxu}}{\Pronunciation{"
                r"P*aw.nIm} \Grammar{vtr.} \InfixPositions{1,1} avoid.}",
                r"\Headword{\B{kxu}}{\Pronunciation{t*a.r*on.ta}"
                r" \Pronunciation{ta.t*a.r*on} \Grammar{vtr.} \Category{nfp.} \InfixPositions{1,2} hunt.}",
                r"\Headword{\B{kxu}}{\Pronunciation{ta.ta.ta.ta.ta.ta.ta.ta.ta.t*a.ta.t*a}"
                r" \Grammar{vtr.} \InfixPositions{10,12} hunt.}",
            ),
            [],
        )

    def test_every_pronunciation_of_a_verb_marks_its_infix_places(self) -> None:
        for head in (
            r'\Pronunciation{t*a."r*on} \Pronunciation[coll.]{"tRon}',
            r'\Pronunciation{t*a."r*on} \Variant[coll.]{tron}{\Pronunciation{"tR*on}}',
        ):
            with self.subTest(head=head):
                messages = label_errors(rf"\Headword{{\B{{kxu}}}}{{{head} \Grammar{{vtr.}} hunt.}}")
                self.assertEqual(len(messages), 1)
                self.assertIn("every pronunciation of the word marks them", messages[0])

    def test_a_variant_holding_an_infix_marks_no_infix_place(self) -> None:
        self.assertEqual(
            label_errors(
                r'\Headword{\B{kxu}}{\Pronunciation{t*a."r*on} \Pronunciation[coll.]{"t*a.R*on}'
                r' \Variant[perf]{tolaron}{\Pronunciation{to.la."Ron}} \Grammar{vtr.} hunt.}'
            ),
            [],
        )

    def test_infix_dot_stands_before_its_syllables_nucleus(self) -> None:
        for ipa, wanted in (
            ('"P*aw.nIm', 0),
            ('"t*\\uU R.p*\\s{l}.t\'E', 0),
            ("ta*k.sjok", 1),
            ("t*a.ro*n", 1),
            ('"z*EN*.kE', 0),  # zenke, irregular, as its entry says
        ):
            with self.subTest(ipa=ipa):
                messages = label_errors(r"\Headword{x}{\Pronunciation{" + ipa + r"} \Grammar{n.} x.}")
                self.assertEqual(len(messages), wanted, messages)
                if wanted:
                    self.assertIn("nucleus", messages[0])

    def test_cdot_in_the_ipa_is_an_error(self) -> None:
        messages = label_errors(r"\Headword{x}{\Pronunciation{t$\cdot$a.ron} \Grammar{n.} x.}")
        self.assertEqual(len(messages), 1)
        self.assertIn("write an infix's place as *", messages[0])

    def test_verb_of_two_words_takes_its_positions_in_one(self) -> None:
        # tìsraw seykì: the positions count in seykì
        messages = label_errors(
            r"""\Headword{x}{\Pronunciation{tI."sRaw sEj."k*i} \Grammar{vtr.} \InfixPositions{2,2} x.}""",
            r"""\Headword{x}{\Pronunciation{lEw sä."p*i} \Grammar{vin.} \InfixPositions{2,2} x.}""",
        )
        self.assertEqual(messages, [])
        messages = label_errors(
            r"""\Headword{x}{\Pronunciation{"fta s*i} \Grammar{vin.} \InfixPositions{2,2} x.}"""
        )
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("names the syllables", messages[0])

    def test_verb_by_the_rule_needs_no_positions(self) -> None:
        # the last two syllables, or the one of a word of one syllable
        for ipa in ("P*al", '"P*a.k*u', r"""sNEj."k*\ae.P*i""", '"fta s*i', 't*IN "na.Ri'):
            with self.subTest(ipa=ipa):
                self.assertEqual(
                    label_errors(r"\Headword{x}{\Pronunciation{" + ipa + r"} \Grammar{vtr.} x.}"), []
                )

    def test_positions_the_rule_gives_are_an_error(self) -> None:
        for ipa, positions in (("P*al", "1,1"), ('"P*a.k*u', "1,2"), ('"fta s*i', "1,1")):
            with self.subTest(ipa=ipa):
                messages = label_errors(
                    r"\Headword{x}{\Pronunciation{" + ipa + r"} \Grammar{vtr.} \InfixPositions{"
                    + positions + "} x.}"
                )
                self.assertEqual(len(messages), 1, messages)
                self.assertIn("drop", messages[0])

    def test_verb_against_the_rule_without_positions_is_an_error(self) -> None:
        for ipa in ('"P*aw.nIm', r"""lEw s\ae."p*i""", '"swEj.l*u'):
            with self.subTest(ipa=ipa):
                messages = label_errors(r"\Headword{x}{\Pronunciation{" + ipa + r"} \Grammar{vtr.} x.}")
                self.assertEqual(len(messages), 1, messages)
                self.assertIn("\\InfixPositions", messages[0])
        self.assertEqual(
            label_errors(
                r"""\Headword{x}{\Pronunciation{"z*EN*.kE} \Grammar{vin., modal} x.}""",
                r"""\Headword{x}{\Pronunciation{t*a.ron} \Grammar{n.} x.}""",
            ),
            [],
        )

    def test_verb_without_infix_places_is_an_error(self) -> None:
        for ipa in ("t'aw", '"ta.Ron', '"fta si'):
            with self.subTest(ipa=ipa):
                messages = label_errors(r"\Headword{x}{\Pronunciation{" + ipa + r"} \Grammar{vtr.} x.}")
                self.assertEqual(len(messages), 1, messages)
                self.assertIn("infix", messages[0])

    def test_reef_dots_stand_where_the_forest_ones_do(self) -> None:
        for reef, wanted in (
            (r"""kä."m*U.N*E""", 0),
            (r"""kä."mU.NE""", 1),
            (r"""k*ä."mU.N*E""", 1),
        ):
            with self.subTest(reef=reef):
                messages = label_errors(
                    r"""\Headword{x}{\Pronunciation{kä."m*u.N*E} \Reef[""" + reef + r"]{x} \Grammar{vtr.} x.}"
                )
                self.assertEqual(len(messages), wanted, messages)
                if wanted:
                    self.assertIn("\\Reef", messages[0])

    def test_infix_positions_not_two_numbers_with_a_comma_are_an_error(self) -> None:
        for positions in ("12", "1", "1,2,3", "1,a", "1, 2", "0,1", ",", ""):
            with self.subTest(positions=positions):
                messages = label_errors(
                    r"\Headword{\B{kxu}}{\Pronunciation{t*a.r*on}"
                    r" \Grammar{vtr.} \InfixPositions{" + positions + "} hunt.}"
                )
                self.assertEqual(len(messages), 1)
                self.assertIn("separated by a comma", messages[0])

    def test_infix_dots_not_matching_the_positions_are_an_error(self) -> None:
        for ipa, digits in (
            ("ta.r*on", "1,2"),
            ("t*a.r*on", "1,1"),
            ("t*a.r*on", "11,11"),
        ):
            with self.subTest(ipa=ipa, digits=digits):
                messages = label_errors(
                    r"\Headword{\B{kxu}}{\Pronunciation{" + ipa + "}"
                    r" \Grammar{vtr.} \InfixPositions{" + digits + "} hunt.}"
                )
                self.assertEqual(len(messages), 1)
                self.assertIn("names the syllables", messages[0])

    def test_hand_written_label_after_the_pronunciation_is_an_error(self) -> None:
        for head in (
            r"\emph{n.}",
            r"\emph{inf. in}",
            r"~\emph{prod. vtr.}",
            r"\Reef[k'U]{kxù} \emph{n.}",
            r"\emph{prod.} \Grammar{n.}",
            r"\emph{dual} \Grammar{pref.}",
        ):
            with self.subTest(head=head):
                messages = label_errors(entry(head))
                self.assertEqual(len(messages), 1)
                self.assertIn("hand-written", messages[0])

    def test_hand_written_label_after_the_word_type_is_an_error(self) -> None:
        for head in (
            r"\Grammar{n.}~\ding{96}",
            r"\Grammar{n.}, \ding{246}",
            r"\Grammar{adj.} \textsc{lw}",
            r"\Grammar{n.}, {\textsc{lw}}",
            r"\Grammar{n.} \emph{male name}",
        ):
            with self.subTest(head=head):
                messages = label_errors(entry(head))
                self.assertEqual(len(messages), 1)
                self.assertIn("hand-written", messages[0])

    def test_free_text_after_the_word_type_passes(self) -> None:
        for head in (
            r"\Grammar{n.} \emph{term of affection for children}",
            r"\Grammar{n.} \Category{flora} \emph{atokirina}",
            r"\Grammar{n.} (\ding{43}~\N![x]{x})",
        ):
            with self.subTest(head=head):
                self.assertEqual(label_errors(entry(head)), [])

    def test_free_text_after_the_pronunciation_passes(self) -> None:
        for head in (
            r"\emph{or} \B{kxù} \Pronunciation{k'u} \Grammar{n.}",
            r"(\emph{gen.} \B{kxuyä}) \Grammar{n.}",
            r"\emph{n.s}",
        ):
            with self.subTest(head=head):
                self.assertEqual(label_errors(entry(head)), [])

    def test_label_missing_from_the_abbreviations_is_an_error(self) -> None:
        self.assertEqual(check_abbreviations(set(ALL_LABELS), set(ALL_SIGNS)), [])
        messages = check_abbreviations(set(ALL_LABELS) - {"n.", "flora", "adp.+"}, set(ALL_SIGNS))
        self.assertEqual(len(messages), 3)
        for label in ("'n.'", "'flora'", "'adp.+'"):
            self.assertTrue(any(label in message for message in messages))

    def test_a_row_for_a_label_the_entries_do_not_have_is_an_error(self) -> None:
        # a label row names a label of the lists; s.o. and the signs are
        # written rows, \Abbreviation*
        messages = check_abbreviations(set(ALL_LABELS) | {"fn"}, set(ALL_SIGNS) | {"s.o."})
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("'fn'", messages[0])
        self.assertIn("\\Abbreviation*", messages[0])

    def test_a_row_printed_as_written_is_one_of_a_closed_list(self) -> None:
        # a label starred, its italics typed by hand, escapes neither check
        messages = check_abbreviations(set(ALL_LABELS), set(ALL_SIGNS) | {"s.o.", r"\emph{fig.}"})
        self.assertEqual(len(messages), 1, messages)
        self.assertIn(r"\emph{fig.}", messages[0])

    def test_abbreviation_rows_are_read_as_labels_or_as_written(self) -> None:
        labels, written = abbreviation_rows(
            "\\begin{AbbreviationTable}{Labels}{2.9cm}\n"
            "  \\Abbreviation{adj.}{adjective}\n"
            "  \\Abbreviation{adp.+}{adposition that causes lenition}\n"
            "  \\Abbreviation*{s.o.}{someone}\n"
            "  \\Abbreviation* {\\ding{43}}{see \\dots}\n"
            "\\end{AbbreviationTable}\n"
        )
        self.assertEqual(labels, {"adj.": 2, "adp.+": 3})
        self.assertEqual(written, {"s.o.": 4, "\\ding{43}": 5})

    def test_abbreviation_rows_are_read_with_an_id_as_without(self) -> None:
        labels, written = abbreviation_rows(
            "\\Abbreviation<q7k2xm>{adj.}{adjective}\n"
            "\\Abbreviation{evid}{evidential (form), with \\N!{<ats>}}\n"
            "\\Abbreviation*<h3w9rt>{s.o.}{someone}\n"
        )
        self.assertEqual(labels, {"adj.": 1, "evid": 2})
        self.assertEqual(written, {"s.o.": 3})

    def test_a_row_whose_label_one_entry_uses_is_a_notice(self) -> None:
        source = "\n".join((
            r"\Headword{kxu}{\Pronunciation{k'u} \Grammar{n.} \Category{slang} \Sense{harm.}}",
            r"\Headword{ta}{\Pronunciation{ta} \Grammar{n.} \Sense{\Use[fig.]{from.} \Use[slang]{to.}}}",
        ))
        macros = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.complete]
        notices = list(abbreviation_notices({"n.": 1, "slang": 2, "fig.": 3, "vin.": 4}, Path("05_abbr.tex"), macros))
        found = {message.split("'")[1]: location.line for location, _, message in notices}
        # n. twice, slang twice (a category and a use label): none
        self.assertEqual(found, {"fig.": 3, "vin.": 4})
        self.assertEqual({kind for _, kind, _ in notices}, {"rarely used abbreviations"})
        self.assertTrue(any("once" in message for _, _, message in notices))
        self.assertTrue(any("no entry" in message for _, _, message in notices))


CODES = r"""
\DefineOrigin{a}{a}{film}
\DefineSite{b}{b}{blog}
\DefineOrigin{dh}{dh}{comics}
\DefineSite{ln}{ln}{forum}
"""


LINKED_CODES = r"""
\DefineSite{asgw}{asg\textsuperscript{w}}{link to the \href{https://tirea.learnnavi.org/dictionarydata/ASG.html}{list}}
\DefineSite{b}{b}{link to \href{https://naviteri.org/}{blog}}
\DefineSite{ln}{ln}{link to \href{https://learnnavi.org/}{LearnNa'vi}}
\DefineSite{pp}{pp}{link to the archived \href{https://web.archive.org/web/20261015034855/https://www.avatar.com/pandorapedia}{Pandorapedia}}
\DefineSite{web}{web}{link to another web page}
\DefineSite{wiki}{wiki}{link to the \href{https://wiki.learnnavi.org/}{wiki}}
"""


def source_errors(definitions: str, entries: str = "", codes: str = CODES) -> list[str]:
    source = codes + definitions + entries
    macros = [
        macro
        for macro in walk(source, Path("t.tex"), 0, len(source))
        if macro.complete
    ]
    return [message for _, message in check_sources(macros)]


def citing(*keys: str) -> str:
    """An entry whose block cites each key on a line of its own, so that no
    source is left uncited."""
    lines = " ".join(rf"\SourceFor{{{key}}}{{meaning}}" for key in keys)
    return r"\Headword{zz}{\Pronunciation{z} \Grammar{n.} \Sense{z.} \Sources{" + lines + "}}"


def example_errors(body: str) -> list[str]:
    source = r"\DefineSource{b-x}{b}{https://x/}{2010}" + entry(body)
    macros = [
        macro
        for macro in walk(source, Path("t.tex"), 0, len(source))
        if macro.complete
    ]
    return [message for _, message in check_examples(macros)]


NAMES = "\n".join((
    r"\Headword{Rini}{\Pronunciation{\"Ri.ni} \Grammar{n.} \Category{female name}}",
    r"\Headword{Sorewn}{\Pronunciation{\"so.REwn} \Grammar{n.} \Category{female name}}",
    r"\Headword{ikran}{\Pronunciation{\"ik.Ran} \Grammar{n.} \Sense{banshee.}}",
    r"\Headword{Toruk Makto}{\Pronunciation{\"to.Ruk \"mak.to} \Grammar{n.} \Sense{rider of Last Shadow.}}",
    r"\Headword{makto}{\Pronunciation{\"mak.to} \Grammar{vtr.} \Sense{ride.}}",
    r"\Headword{new}{\Pronunciation{nEw} \Grammar{vtr.} \Sense{want.}}",
    r"\Headword{ta}{\Pronunciation{ta} \Grammar{adp.} \Sense{from.}}",
    r"\Headword{me'}{\Pronunciation{mEP} \Grammar{adj.} \Sense{weak.}}",
))


def name_errors(body: str) -> list[str]:
    source = NAMES + "\n" + entry(body)
    macros = [macro for macro in walk(source, Path("t.tex"), 0, len(source)) if macro.complete]
    return [message for _, message in check_names(macros)]


def name_link_messages(text: str) -> tuple[list[str], list[str]]:
    """The errors and the notices on the \\N of an entry's sense."""
    heads = (
        r"\Headword{\cp{to}ruk}{\Pronunciation{x} \Grammar{n.}}" "\n"
        r"\Headword{kxa}{\Pronunciation{x} \Grammar{n.} \Form{\cp{ze}koyu}{}{\Pronunciation{x} \Grammar{n.}}}" "\n"
        r"\Headword{po}{\Pronunciation{x} \Grammar{pn.}}" "\n"
        r"\Headword{\cp{ze}ko}{\Pronunciation{x} \Grammar{n.}}" "\n"
        r"\Headword[zeko2]{ze\cp{ko}}{\Pronunciation{x} \Grammar{vtr.}}" "\n"
    )
    path = Path("t.tex")
    source = heads + r"\Headword{ta}{\Pronunciation{x} \Grammar{adp.} \Sense{" + text + "}}\n"
    macros = [macro for macro in walk(source, path, 0, len(source)) if macro.complete]
    return (
        [message for _, message in check_name_links(macros, [(path, source)])],
        [message for _, _, message in unstressed_names(macros, [(path, source)])],
    )


class NameLinkTests(unittest.TestCase):
    """\\N links to its word's entry and shows its stress."""

    def test_linked_and_stressed_names_pass(self) -> None:
        for text in (
            r"\N{toruk}", r"\N*{toruk}", r"\N[toruk]{\cp{To}ruk}", r"\N*[po]{pol}",
            r"\N[zeko]{zeko}", r"\N[zeko2]{zeko}", r"\N{zekoyu}", r"\N{\cp{Na'}viteri}", r"\N{txe}",
        ):
            with self.subTest(text=text):
                self.assertEqual(name_link_messages(text), ([], []))

    def test_names_that_do_not_link_or_show_their_stress_are_errors(self) -> None:
        for text, wanted in (
            (r"\N{Toruk}", "but for capitals"),
            (r"\N{zeko}", "several heads"),
            (r"\N[toruk]{toruk}", "drop it"),
            (r"\N{\cp{to}ruk}", "drop the"),
            (r"\N[toruk]{Toruk}", "colour the stressed syllable"),
            (r"\N[tarok]{tarokìl}", "no headword or form"),
        ):
            with self.subTest(text=text):
                errors, _ = name_link_messages(text)
                self.assertEqual(len(errors), 1, errors)
                self.assertIn(wanted, errors[0])

    def test_a_name_without_entry_or_stress_is_a_notice(self) -> None:
        errors, notices = name_link_messages(r"\N{Na'viteri}")
        self.assertEqual(errors, [])
        self.assertEqual(len(notices), 1)
        self.assertEqual(name_link_messages(r"\N{oel}"), ([], []))

    def test_a_label_may_hold_an_anchor(self) -> None:
        source = r"[said of \N[toruk]{\cp{To}ruk}, coll.]{x}"
        self.assertEqual(bracketed_label(source, 0, len(source)), (1, len(source) - 4, len(source) - 3))

    def test_an_anchor_is_no_part_of_a_gloss(self) -> None:
        self.assertEqual(gloss_words(r"used with \N[toruk]{\cp{To}ruk}"), "used with toruk")
        self.assertEqual(name_errors(r"\Sense{x \N[Rini]{\cp{Ri}nil}.}"), [])
        self.assertEqual(first_letter(r"\N[toruk]{\cp{To}ruk} flies."), "T")


class NameTests(unittest.TestCase):
    """Na'vi in English text is \\N{..}: a headword's spelling, or Na'vi, bare
    in an entry's English text (a gloss, a note, a use label, a translation, a
    derivative's gloss, a literal reading), but for English words spelled like
    one."""

    def test_bare_names_in_english_text_are_errors(self) -> None:
        for body, wanted in (
            (r"\Sense{x. \Example{Rini new.}{Rini wants.}{k}}", r"\N{Rini}"),
            (r"\Sense{x. \Example*{Rini.}{It is Rini's.}}", r"\N{Rini}"),
            (r"\Sense{x. \Example{Newey Sorewn'ite.}{Newey, daughter of Sorewn.}{k}}", r"\N{Sorewn}"),
            (r"\Sense{x. \Example{Oe.}{I am Sorewn'ite.}{k}}", r"\N{Sorewn'ite}"),
            (r"\Sense{x. \Example{Oe.}{I speak Na'vi.}{k}}", r"\N{Na'vi}"),
            (r"\Sense{x \Literally{Rini's way}.}", r"\N{Rini}"),
            (r"\Sense{x.} \Derivatives{\Derivative{tute}{the Na'vi people}}", r"\N{Na'vi}"),
            (r"\Sense{x. \Example{Oe.}{the \emph{Rini}.}{k}}", r"\N*{Rini}"),
            (r"\Sense{Rini's sister.}", r"\N{Rini}"),
            (r"\Sense{a banshee, ikran.}", r"\N{ikran}"),
            (r"\Sense{x \Note{ride an Ikran}.}", r"\N{Ikran}"),
            (r"\Sense{x. \Use[with Toruk Makto]{y.}}", r"\N{Toruk Makto}"),
        ):
            with self.subTest(body=body):
                messages = name_errors(body)
                self.assertEqual(len(messages), 1, messages)
                self.assertIn(wanted, messages[0])

    def test_wrapped_names_and_na_vi_text_pass(self) -> None:
        for body in (
            r"\Sense{x. \Example{Rini new.}{\N{Rini} wants it; it is \N{Rini}'s.}{k}}",
            r"\Sense{x. \Example{Oe.}{I am \N{Sorewn'ite}, I speak \N{Na'vi}.}{k}}",
            r"\Sense{x. \Example{Oe.}{the language: \B{lì'fya leNa'vi}, \N!{Rini}.}{k}}",
            r"\Sense{a new way, \N{ikran}; \N{Toruk Makto}'s.}",  # new: English
            r"\Sense{uni\-del\-ta tree, ``excuse me''.}",  # ta in a word, me' before a quote
            r"\Sense{x. \Example{Oe.}{Rinine and Rinis.}{k}}",  # other words
            r"\Sense{x. \Example{Oe.}{He said `\N{Rini}'.}{k}}",
            r"\Sense{x. \Example{Oe.}{Be my \N*{Rini}.}{k}}",
        ):
            with self.subTest(body=body):
                self.assertEqual(name_errors(body), [], body)

    def test_a_closing_quote_is_no_ending(self) -> None:
        messages = name_errors(r"\Sense{x. \Example{Oe.}{He said `Rini'.}{k}}")
        self.assertEqual(len(messages), 1, messages)
        self.assertTrue(messages[0].startswith("'Rini' bare"), messages)


class SourceTests(unittest.TestCase):
    def test_entry_sources(self) -> None:
        definition = r"\DefineSource{b-x}{b}{https://x/}{2010}\DefineSource{b-y}{b}{https://y/}{2010}"
        head = r"\Pronunciation{x} \Grammar{n.} \Sense{a.}"
        passing = (
            r"\Headword{x}{" + head + r" \Sources{\SourceFor{b-x}{spelling, meaning}"
            r" \SourceFor{b-y}{stress, Reef, variant}}}",
            # a key both an example's and a line's, or an example's only
            r"\Headword{x}{\Pronunciation{x} \Grammar{n.} \Sense{a. \Example{Kaltxì.}{Hello.}{b-y}}"
            r" \Sources{\SourceFor{b-x}{spelling} \SourceFor{b-y}{meaning}}}",
            r"\Headword{x}{\Pronunciation{x} \Grammar{n.} \Sense{a. \Example{Kaltxì.}{Hello.}{b-y}}"
            r" \Sources{\SourceFor{b-x}{spelling}}}",
        )
        for entry in passing:
            with self.subTest(entry=entry):
                self.assertEqual(source_errors(definition, entry), [])
        failing = {
            "unknown reason 'origin'": r"\Sources{\SourceFor{b-x}{spelling} \SourceFor{b-y}{origin}}",
            "twice in the block": r"\Sources{\SourceFor{b-x}{spelling} \SourceFor{b-x}{stress} \SourceFor{b-y}{form}}",
            "with a colon": r"\Sources{\SourceFor{b-x}{spelling} \SourceFor{b-y}{variant: syìm}}",
            "no reasons": r"\Sources{\SourceFor{b-x}{spelling} \SourceFor{b-y}{}}",
            "an empty reason": r"\Sources{\SourceFor{b-x}{spelling,} \SourceFor{b-y}{stress}}",
            "holds only": r"\Sources{\SourceFor{b-x}{spelling} text \SourceFor{b-y}{stress}}",
            "stands last": r"\Sources{\SourceFor{b-x}{spelling} \SourceFor{b-y}{stress}} \SeeAlso{y}",
        }
        for wanted, sources in failing.items():
            with self.subTest(wanted):
                messages = source_errors(definition, r"\Headword{x}{" + head + " " + sources + "}")
                self.assertEqual(len(messages), 1, messages)
                self.assertIn(wanted, messages[0])
        with self.subTest("in a part"):
            messages = source_errors(
                definition, r"\Headword{x}{\Pronunciation{x} \Grammar{n.} \Sense{a. \Example{Kaltxì.}{Hello.}{b-y} \Sources{\SourceFor{b-x}{meaning}}}}"
            )
            self.assertEqual(len(messages), 1, messages)
            self.assertIn("headword's or a form's body", messages[0])
        with self.subTest("outside"):
            messages = source_errors(
                definition,
                r"\Headword{x}{\Pronunciation{x} \Grammar{n.} \Sense{a. \Example{Kaltxì.}{Hello.}{b-y}}} \SourceFor{b-x}{meaning}",
            )
            self.assertEqual(len(messages), 1, messages)
            self.assertIn("outside", messages[0])
        with self.subTest("a key only \\SourceFor cites is cited; an unknown one is not defined"):
            messages = source_errors(definition, r"\Headword{x}{" + head + r" \Sources{\SourceFor{b-x}{meaning} \SourceFor{b-z}{stress}}}")
            self.assertEqual(len(messages), 2, messages)
            self.assertIn("'b-z' is not defined", messages[0])
            self.assertIn("'b-y' is never cited", messages[1])

    def test_form_sources(self) -> None:
        definition = r"\DefineSource{b-x}{b}{https://x/}{2010}\DefineSource{b-y}{b}{https://y/}{2010}"
        head = r"\Pronunciation{x} \Grammar{adj.} \Sense{a.}"
        form_head = r"\Pronunciation{nI.x} \Grammar{adv.} \Sense{b.}"
        sources = r"\Sources{\SourceFor{b-x}{spelling, meaning} \SourceFor{b-y}{stress}}"

        def entry(form_body: str, after: str = "") -> str:
            return r"\Headword{x}{" + head + r" \Form{nìx}{nì-}{" + form_head + " " + form_body + "} " + after + sources + "}"

        # a form's own block, last in its body, may name the form's first
        # appearance; a key may stand in both blocks
        for form_body in (
            r"\Sources{\SourceFor{b-y}{meaning, word type, stress}}",
            r"\Sources{\SourceFor{b-y}{spelling} \SourceFor{b-x}{meaning}}",
            # the page gives the form and nothing more
            r"\Sources{\SourceFor{b-y}{spelling}}",
        ):
            with self.subTest(form_body=form_body):
                self.assertEqual(source_errors(definition, entry(form_body)), [])
        with self.subTest("the derivatives before the headword's block"):
            self.assertEqual(
                source_errors(
                    definition,
                    entry(r"\Sources{\SourceFor{b-y}{spelling}}", r"\Derivatives{\Derivative{y}{y}} "),
                ),
                [],
            )
        failing = {
            "stands last in the form": r"\Sources{\SourceFor{b-y}{spelling}} \Note{x}",
            "twice in the block": r"\Sources{\SourceFor{b-y}{spelling} \SourceFor{b-y}{stress}}",
            "with a colon": r"\Sources{\SourceFor{b-y}{meaning: nìx}}",
            "the block already says": r"\Sources{\SourceFor{b-y}{meaning, form}}",
            "unknown reason": r"\Sources{\SourceFor{b-y}{origin}}",
        }
        for wanted, form_body in failing.items():
            with self.subTest(wanted):
                messages = source_errors(definition, entry(form_body))
                self.assertEqual(len(messages), 1, messages)
                self.assertIn(wanted, messages[0])
        with self.subTest("two blocks in a form"):
            messages = source_errors(
                definition, entry(r"\Sources{\SourceFor{b-y}{spelling}} \Sources{\SourceFor{b-x}{meaning}}")
            )
            self.assertEqual(len(messages), 1, messages)
            self.assertIn("a second \\Sources in the body", messages[0])
        with self.subTest("in a form's sense"):
            messages = source_errors(
                definition,
                r"\Headword{x}{" + head + r" \Form{nìx}{nì-}{\Pronunciation{nI.x} \Grammar{adv.} \Sense{b."
                r" \Sources{\SourceFor{b-y}{spelling}}}} " + sources + "}",
            )
            self.assertEqual(len(messages), 1, messages)
            self.assertIn("not in a part", messages[0])

    SCOPE_DEFINITIONS = r"\DefineSource{b-x}{b}{https://x/}{2010}\DefineSource{b-y}{b}{https://y/}{2010}"
    # a variant, a Reef form, a colloquial pronunciation and a phrase, in
    # that order
    SCOPE_HEAD = (
        r"\Pronunciation{x} \Pronunciation[coll.]{tsa.x} \Variant{y\cp{a}}{\Pronunciation{ya}}"
        r" \Reef[x]{xr} \Grammar{n.} \Sense{a. \Use[idiom]{\Phrase{x ma}{x too}.}}"
    )
    PLAIN = r"\Sources{\SourceFor{b-x}{spelling, meaning}}"

    def scope_errors(self, blocks: str, head: str = SCOPE_HEAD, after_head: str = "") -> list[str]:
        """The errors of an entry's blocks, but for a key left uncited."""
        messages = source_errors(
            self.SCOPE_DEFINITIONS, r"\Headword{x}{" + head + " " + after_head + blocks + "}"
        )
        return [message for message in messages if "is never cited" not in message]

    def test_spelled_scopes(self) -> None:
        passing = {
            "each spelled kind, in the order of its part": self.PLAIN
            + r" \Sources[pronunciation: tsa.x]{\SourceFor{b-y}{spelling}}"
            r" \Sources[variant: ya]{\SourceFor{b-y}{stress}}"
            r" \Sources[Reef: xr]{\SourceFor{b-y}{spelling}}"
            r" \Sources[phrase: x ma]{\SourceFor{b-y}{usage}}",
            "a variant's first spelling": self.PLAIN
            + r" \Sources[variant: ya]{\SourceFor{b-y}{spelling, stress}}",
            "a variant's meaning, word type and register": self.PLAIN
            + r" \Sources[variant: ya]{\SourceFor{b-y}{meaning, word type, register}}",
            "scoped blocks without a plain one": r"\Sources[variant: ya]{\SourceFor{b-x}{stress}}",
            "spaces round the scope": self.PLAIN + r" \Sources[ variant:  ya ]{\SourceFor{b-y}{stress}}",
        }
        for name, blocks in passing.items():
            with self.subTest(name):
                self.assertEqual(self.scope_errors(blocks), [])
        with self.subTest("a starred variant"):
            head = r"\Pronunciation{x} \Variant*[gen.]{xä}{\Pronunciation{x}} \Grammar{n.} \Sense{a.}"
            self.assertEqual(
                self.scope_errors(self.PLAIN + r" \Sources[variant: xä]{\SourceFor{b-y}{stress}}", head), []
            )
        with self.subTest("a variant in a form: its block ends the form's body"):
            form = (
                r"\Form{nìx}{nì-}{\Pronunciation{nI.x} \Variant{nìy}{\Pronunciation{nI.y}} \Grammar{adv.} \Sense{b.}"
                r" \Sources{\SourceFor{b-y}{spelling}} \Sources[variant: nìy]{\SourceFor{b-y}{stress}}} "
            )
            self.assertEqual(self.scope_errors(self.PLAIN, after_head=form), [])
            moved = form.replace(r" \Sources[variant: nìy]{\SourceFor{b-y}{stress}}", "")
            messages = self.scope_errors(self.PLAIN + r" \Sources[variant: nìy]{\SourceFor{b-y}{stress}}", after_head=moved)
            self.assertEqual(len(messages), 1, messages)
            self.assertIn("matches no \\Variant", messages[0])
        failing = {
            "unknown kind 'gloss'": r"\Sources[gloss: a]{\SourceFor{b-y}{meaning}}",
            "unknown kind 'ya'": r"\Sources[ya]{\SourceFor{b-y}{meaning}}",
            "names no ": r"\Sources[variant:]{\SourceFor{b-y}{meaning}}",
            "matches no \\Variant": r"\Sources[variant: yy]{\SourceFor{b-y}{stress}}",
            "matches no \\Reef": r"\Sources[Reef: ya]{\SourceFor{b-y}{stress}}",
            "matches no \\Phrase": r"\Sources[phrase: x]{\SourceFor{b-y}{usage}}",
            "matches no colloquial \\Pronunciation": r"\Sources[pronunciation: x]{\SourceFor{b-y}{stress}}",
            "in the order of their parts": r"\Sources[Reef: xr]{\SourceFor{b-y}{spelling}} \Sources[variant: ya]{\SourceFor{b-y}{stress}}",
            "the same scope": r"\Sources[variant: ya]{\SourceFor{b-y}{stress}} \Sources[variant:ya]{\SourceFor{b-x}{stress}}",
            "the plain block stands first": r"\Sources[variant: ya]{\SourceFor{b-y}{stress}} \Sources{\SourceFor{b-x}{meaning}}",
            "stands last in the entry": r"\Sources[variant: ya]{\SourceFor{b-y}{stress}} \SeeAlso{y}",
            "with a colon": r"\Sources[variant: ya]{\SourceFor{b-y}{stress: ya}}",
            "twice in the block": r"\Sources[variant: ya]{\SourceFor{b-y}{stress} \SourceFor{b-y}{meaning}}",
        }
        for wanted, blocks in failing.items():
            with self.subTest(wanted):
                messages = self.scope_errors(blocks)
                self.assertEqual(len(messages), 1, messages)
                self.assertIn(wanted, messages[0])
        with self.subTest("a spelling two parts share"):
            head = (
                r"\Pronunciation{x} \Variant[gen.]{xä}{\Pronunciation{x}} \Variant[dat.]{xä}{\Pronunciation{x}}"
                r" \Grammar{n.} \Sense{a.}"
            )
            messages = self.scope_errors(r"\Sources[variant: xä]{\SourceFor{b-y}{stress}}", head)
            self.assertEqual(len(messages), 1, messages)
            self.assertIn("matches 2 \\Variant", messages[0])
        with self.subTest("in a part"):
            head = r"\Pronunciation{x} \Grammar{n.} \Sense{a. \Example{Kaltxì.}{Hello.}{b-x} \Sources[variant: ya]{\SourceFor{b-y}{stress}}}"
            messages = self.scope_errors("", head)
            self.assertEqual(len(messages), 1, messages)
            self.assertIn("not in a part", messages[0])

    def test_described_scopes(self) -> None:
        passing = {
            "a sense": self.PLAIN + r" \Sources[sense: a]{\SourceFor{b-y}{meaning, word type}}",
            "a use, its text with commas": self.PLAIN
            + r" \Sources[use: partitive, sometimes interchangeable with the genitive]{\SourceFor{b-y}{usage}}",
            "a note": self.PLAIN + r" \Sources[note: x almost always pronounced in three syllables]{\SourceFor{b-y}{usage}}",
            "text the spelled kinds would not match": self.PLAIN
            + r" \Sources[sense: no such sense]{\SourceFor{b-y}{meaning}}",
            "in any order among the spelled ones": self.PLAIN
            + r" \Sources[note: last]{\SourceFor{b-y}{usage}}"
            r" \Sources[variant: ya]{\SourceFor{b-y}{stress}}"
            r" \Sources[sense: a]{\SourceFor{b-y}{meaning}}"
            r" \Sources[Reef: xr]{\SourceFor{b-y}{spelling}}",
            "two of a kind, of other texts": self.PLAIN
            + r" \Sources[use: one]{\SourceFor{b-y}{usage}} \Sources[use: two]{\SourceFor{b-y}{usage}}",
        }
        for name, blocks in passing.items():
            with self.subTest(name):
                self.assertEqual(self.scope_errors(blocks), [])
        with self.subTest("a sense of a form, in the form's body"):
            form = (
                r"\Form{nìx}{nì-}{\Pronunciation{nI.x} \Grammar{adv.} \Sense{b.}"
                r" \Sources{\SourceFor{b-y}{spelling}} \Sources[sense: b]{\SourceFor{b-y}{meaning}}} "
            )
            self.assertEqual(self.scope_errors(self.PLAIN, after_head=form), [])
        failing = {
            "unknown kind 'subuse'": r"\Sources[subuse: x]{\SourceFor{b-y}{usage}}",
            "unknown kind 'gloss'": r"\Sources[gloss: a]{\SourceFor{b-y}{meaning}}",
            "names no sense": r"\Sources[sense: ]{\SourceFor{b-y}{meaning}}",
            "the same scope": r"\Sources[use: a  b]{\SourceFor{b-y}{usage}} \Sources[use: a b]{\SourceFor{b-x}{usage}}",
            "with a colon": r"\Sources[sense: a]{\SourceFor{b-y}{meaning: a}}",
            "the plain block stands first": r"\Sources[note: a]{\SourceFor{b-y}{usage}} \Sources{\SourceFor{b-x}{meaning}}",
        }
        for wanted, blocks in failing.items():
            with self.subTest(wanted):
                messages = self.scope_errors(blocks)
                self.assertEqual(len(messages), 1, messages)
                self.assertIn(wanted, messages[0])
        with self.subTest("the unknown kind's message names every kind"):
            message = self.scope_errors(r"\Sources[gloss: a]{\SourceFor{b-y}{meaning}}")[0]
            for kind in ("variant", "Reef", "phrase", "pronunciation", "sense", "use", "note"):
                self.assertIn(kind, message)

    # a block of every kind, LINES standing for the lines it holds: the
    # headword's blocks, then a form after the headword's parts
    EVERY_BLOCK = {
        "plain": (r"\Sources{LINES}", ""),
        "form": (PLAIN, r"\Form{nìx}{nì-}{\Pronunciation{nI.x} \Grammar{adv.} \Sense{b.} \Sources{LINES}} "),
        "variant": (r"\Sources[variant: ya]{LINES}", ""),
        "Reef": (r"\Sources[Reef: xr]{LINES}", ""),
        "pronunciation": (r"\Sources[pronunciation: tsa.x]{LINES}", ""),
        "phrase": (r"\Sources[phrase: x ma]{LINES}", ""),
        "sense": (r"\Sources[sense: a]{LINES}", ""),
        "use": (r"\Sources[use: idiom]{LINES}", ""),
        "note": (r"\Sources[note: x too]{LINES}", ""),
    }

    def block_errors(self, kind: str, lines: str) -> list[str]:
        """The errors of an entry whose block of that kind holds the lines."""
        blocks, after_head = self.EVERY_BLOCK[kind]
        return self.scope_errors(blocks.replace("LINES", lines), after_head=after_head.replace("LINES", lines))

    def test_a_colon_reason_is_an_error_in_every_block(self) -> None:
        for kind in self.EVERY_BLOCK:
            with self.subTest(kind):
                messages = self.block_errors(kind, r"\SourceFor{b-y}{stress: ya}")
                self.assertEqual(len(messages), 1, messages)
                self.assertIn("'stress: ya' with a colon", messages[0])
                self.assertIn("scoped block", messages[0])

    def test_a_block_names_not_its_own_parts_kind(self) -> None:
        for kind, word in {
            "form": "form",
            "variant": "variant",
            "Reef": "Reef",
            "pronunciation": "colloquial pronunciation",
        }.items():
            with self.subTest(kind):
                messages = self.block_errors(kind, rf"\SourceFor{{b-y}}{{stress, {word}}}")
                self.assertEqual(len(messages), 1, messages)
                self.assertIn(f"{word!r}", messages[0])
                self.assertIn("the block already says", messages[0])
        with self.subTest("another part's kind word stays"):
            self.assertEqual(self.block_errors("variant", r"\SourceFor{b-y}{Reef}"), [])

    def test_empty_reasons_are_an_error_in_every_block(self) -> None:
        for kind in self.EVERY_BLOCK:
            for lines, shown in ((r"\SourceFor{b-y}{}", "{}"), (r"\SourceFor{b-y}{ }", "{ }")):
                with self.subTest(kind=kind, written=shown):
                    messages = self.block_errors(kind, lines)
                    self.assertEqual(len(messages), 1, messages)
                    self.assertIn(f"\\SourceFor{{b-y}}{shown}: no reasons", messages[0])
                    self.assertIn("is dropped", messages[0])

    def test_the_old_reasons_are_unknown_in_every_block(self) -> None:
        self.assertNotIn("first appearance", SOURCE_REASONS)
        self.assertNotIn("correction", SOURCE_REASONS)
        for kind in self.EVERY_BLOCK:
            for reasons, old in (("first appearance", "first appearance"), ("stress, correction", "correction")):
                with self.subTest(kind=kind, reason=old):
                    messages = self.block_errors(kind, rf"\SourceFor{{b-y}}{{{reasons}}}")
                    self.assertEqual(len(messages), 1, messages)
                    self.assertIn(f"unknown reason {old!r}", messages[0])
                    self.assertNotIn(old, messages[0].split(";", 1)[1])

    def test_a_variant_without_a_block_is_a_notice(self) -> None:
        source = CODES + self.SCOPE_DEFINITIONS + (
            r"\Headword{x}{\Pronunciation{x} \Variant{ya}{\Pronunciation{ya}} \Variant{yb}{\Pronunciation{yb}}"
            r" \Variant*[gen.]{xä}{\Pronunciation{x}} \Grammar{n.} \Sense{a.}"
            r" \Form{nìx}{nì-}{\Pronunciation{nI.x} \Variant{nìy}{\Pronunciation{nI.y}} \Grammar{adv.} \Sense{b.}}"
            r" \Sources{\SourceFor{b-x}{spelling, variant}}"
            r" \Sources[variant: ya]{\SourceFor{b-y}{stress}}}"
        )
        macros = [macro for macro in walk(source, Path("t.tex"), 0, len(source)) if macro.complete]
        notices = [(kind, message) for _, kind, message in source_notices(macros)]
        # a plain block's variant is no block of the variant's own
        self.assertEqual([kind for kind, _ in notices], ["variants without sources"] * 3, notices)
        self.assertIn("\\Sources[variant: yb]", notices[0][1])
        self.assertIn("\\Sources[variant: xä]", notices[1][1])
        self.assertIn("\\Sources[variant: nìy]", notices[2][1])
        self.assertIn("nìx's", notices[2][1])

    def test_cited_sources_pass(self) -> None:
        self.assertEqual(
            source_errors(
                r"\DefineSource{b-x}{b}{https://x/}{2010}"
                r"\DefineSource[dh]{dh}{}{}{2010}",
                r"\Example{Kaltxì.}{Hello.}{b-x} \Example{Kaltxì ma tsmukan.}{Hello brother.} [a]{b-x}"
                r" \Example*{Kaltxì ma tsmuke.}{Hello sister.}" + citing("dh"),
            ),
            [],
        )

    def test_unknown_or_empty_key_is_an_error(self) -> None:
        messages = source_errors(
            r"\DefineSource{b-x}{b}{https://x/}{2010}",
            r"\Example{Kaltxì.}{Hello.}{b-x} \Example{Kaltxì.}{Hello.}{b-y}" + citing(" "),
        )
        self.assertEqual(len(messages), 2)
        self.assertIn("'b-y'", messages[0])
        self.assertIn("empty", messages[1])

    def test_source_never_cited_is_an_error(self) -> None:
        messages = source_errors(r"\DefineSource{b-x}{b}{https://x/}{2010}")
        self.assertEqual(len(messages), 1)
        self.assertIn("never cited", messages[0])

    def test_same_url_and_origin_twice_is_an_error(self) -> None:
        messages = source_errors(
            r"\DefineSource{b-x}{b}{https://x/}{2010}\DefineSource{b-y}{b}{https://x/}{2010}"
            r"\DefineSource[dh]{dh}{}{}{2010}\DefineSource[dh]{dh2}{}{}{2010}",
            citing("b-x", "b-y", "dh", "dh2"),
        )
        self.assertEqual(len(messages), 2)
        for message in messages:
            self.assertIn("same URL", message)

    def test_mails_of_a_wiki_section_share_its_url(self) -> None:
        def mails(
            *keys_and_dates: tuple[str, str], site: str = "wiki", url: str = "https://x/#Mails"
        ) -> list[str]:
            return source_errors(
                "".join(
                    rf"\DefineSource{{{key}}}{{{site}}}{{{url}}}{{{written}}}"
                    for key, written in keys_and_dates
                ),
                citing(*(key for key, _ in keys_and_dates)),
                CODES + r"\DefineSite{wiki}{wiki}{wiki}",
            )

        first, second = ("wiki-x-2010-01-20", "2010-01-20"), ("wiki-x-2010-01-21", "2010-01-21")
        # with and without the section's own key, for its undated mails
        self.assertEqual(mails(first, second), [])
        self.assertEqual(mails(("wiki-x", "2010-01-10"), first, second), [])
        for wrong in (
            [first, ("wiki-y-2010-01-21", "2010-01-21")],  # another section's key
            [first, ("wiki-x-2010-01-21", "2010-01-22")],  # a day that is not its date
            [("wiki-x", "2010-01-10"), ("wiki-x-mail", "2010-01-21")],  # no day
        ):
            with self.subTest(wrong=wrong):
                messages = mails(*wrong)
                self.assertEqual(len(messages), 1)
                self.assertIn("same URL", messages[0])
        # a whole wiki page and another site's pages have one source each
        for messages in (
            mails(first, second, url="https://x/"),
            mails(("b-x-2010-01-20", "2010-01-20"), ("b-x-2010-01-21", "2010-01-21"), site="b"),
        ):
            self.assertEqual(len(messages), 1)
            self.assertIn("same URL", messages[0])

    def test_key_defined_twice_is_an_error(self) -> None:
        messages = source_errors(
            r"\DefineSource{b-x}{b}{https://x/}{2010}\DefineSource[a]{b-x}{b}{https://x/}{2010}",
            citing("b-x"),
        )
        self.assertEqual(len(messages), 1)
        self.assertIn("twice", messages[0])

    def test_unknown_or_misplaced_code_is_an_error(self) -> None:
        messages = source_errors(
            r"\DefineSource{b-x}{b}{https://x/}{2010}"
            r"\DefineSource{a-y}{a}{https://y/}{2010}"
            r"\DefineSource{q-z}{q}{https://z/}{2010}",
            r"\Example{Oe.}{Me.}[b]{b-x} \Example{Kaltxì.}{Hello.}[q]{b-x}" + citing("a-y", "q-z"),
        )
        self.assertEqual(len(messages), 4, messages)
        self.assertIn("origin 'a' used as a site", messages[0])
        self.assertIn("unknown code 'q'", messages[1])
        self.assertIn("site 'b' used as an origin", messages[2])
        self.assertIn("\\Example has an unknown code 'q'", messages[3])

    def test_origin_is_named_at_the_citation(self) -> None:
        macros = [
            macro
            for macro in walk(r"\Example{Tsun tivam.}{It's ok.} [a] {b-x}", Path("t.tex"), 0, 39)
            if macro.complete
        ]
        self.assertEqual([(m.option, m.arguments[-1].text) for m in macros], [("a", "b-x")])
        messages = source_errors(
            r"\DefineSource[a]{b-x}{b}{https://x/}{2010}\DefineSource[dh]{dh}{}{}{2010}",
            citing("b-x") + r"\Example{Oe.}{Me.}[a]{dh}",
        )
        self.assertEqual(len(messages), 2, messages)
        self.assertIn("a citation names the origin", messages[0])
        self.assertIn("gives its own", messages[1])

    def test_a_line_has_one_origin_wherever_it_is_quoted(self) -> None:
        definition = r"\DefineSource{b-x}{b}{https://x/}{2010}\DefineSource{b-y}{b}{https://y/}{2010}"
        self.assertEqual(
            source_errors(definition, r"\Example{Tsun tivam.}{Fine.}[a]{b-x} \Example{Tsun tivam!}{Fine.}[a]{b-y}"),
            [],
        )
        messages = source_errors(definition, r"\Example{Tsun tivam.}{Fine.}[a]{b-x} \Example{Tsun tivam.}{Fine.}{b-y}")
        self.assertEqual(len(messages), 2, messages)
        for message in messages:
            self.assertIn("one origin", message)

    def test_a_sources_url_lies_on_its_sites_host(self) -> None:
        messages = source_errors(
            r"\DefineSite{yt}{yt}{link to a \href{https://www.youtube.com/}{video}}"
            r"\DefineSource{yt-a}{yt}{https://www.youtube.com/watch?v=a}{2010}"
            r"\DefineSource{yt-b}{yt}{https://vimeo.com/b}{2010}",
            citing("yt-a", "yt-b"),
        )
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("'yt-b'", messages[0])
        self.assertIn("www.youtube.com", messages[0])

    def test_ln_takes_all_of_learnnavi_org_but_the_hosts_other_sites_link(self) -> None:
        messages = source_errors(
            r"\DefineSource{ln-a}{ln}{https://forum.learnnavi.org/language-updates/a/}{2010}"
            r"\DefineSource{ln-b}{ln}{https://files.learnnavi.org/docs/b.pdf}{2010}"
            r"\DefineSource{ln-c}{ln}{https://learnnavi.org/c/}{2010}"
            r"\DefineSource{ln-d}{ln}{https://wiki.learnnavi.org/D}{2010}"
            r"\DefineSource{ln-e}{ln}{https://tirea.learnnavi.org/e.html}{2010}"
            r"\DefineSource{ln-f}{ln}{https://notlearnnavi.org/f/}{2010}"
            r"\DefineSource{wiki-g}{wiki}{https://wiki.learnnavi.org/G}{2010}",
            citing("ln-a", "ln-b", "ln-c", "ln-d", "ln-e", "ln-f", "wiki-g"),
            LINKED_CODES,
        )
        self.assertEqual(len(messages), 3, messages)
        self.assertIn("'ln-d'", messages[0])
        self.assertIn("'wiki'", messages[0])
        self.assertIn("'ln-e'", messages[1])
        self.assertIn("'asgw'", messages[1])
        self.assertIn("'ln-f'", messages[2])
        self.assertIn("learnnavi.org", messages[2])

    def test_an_archived_page_counts_as_on_the_site_it_was_archived_from(self) -> None:
        archive = "https://web.archive.org/web/20100330233922/"
        codes = LINKED_CODES.replace(
            r"\DefineSite{web}",
            r"\DefineSite{ppa}{ppa}{link to the archived "
            r"\href{https://web.archive.org/web/20160315090625/http://www.pandorapedia.com/}{old one}}"
            "\n" r"\DefineSite{web}",
        )
        keys = {
            "ln-a": ("ln", archive + "http://www.learnnavi.org/docs/a.pdf"),
            "ln-b": ("ln", archive + "http://eanaeltu.learnnavi.org/dicts/b.pdf"),
            "b-c": ("b", archive + "https://naviteri.org/2010/06/c/"),
            "wiki-d": ("wiki", archive + "https://wiki.learnnavi.org/D"),
            "pp-e": ("pp", archive + "https://www.avatar.com/pandorapedia/e"),
            "ppa-f": ("ppa", archive + "http://pandorapedia.com/navi/f"),
            # another site's page, archived or not
            "ln-g": ("ln", archive + "http://www.example.org/g"),
            "ln-h": ("ln", archive + "https://wiki.learnnavi.org/H"),
            "b-i": ("b", archive + "https://learnnavi.org/i"),
            "pp-j": ("pp", archive + "http://pandorapedia.com/navi/j"),
            # a site that links an archive takes archived pages only
            "pp-k": ("pp", "https://www.avatar.com/pandorapedia/k"),
        }
        messages = source_errors(
            "".join(rf"\DefineSource{{{key}}}{{{site}}}{{{url}}}{{2010}}" for key, (site, url) in keys.items()),
            citing(*keys),
            codes,
        )
        self.assertEqual(len(messages), 5, messages)
        for message, (key, host) in zip(messages, (
            ("ln-g", "learnnavi.org"), ("ln-h", "'wiki'"), ("b-i", "naviteri.org"),
            ("pp-j", "avatar.com"), ("pp-k", "web.archive.org"),
        )):
            self.assertIn(repr(key), message)
            self.assertIn(host, message)

    def test_web_takes_no_page_on_a_host_another_site_links(self) -> None:
        messages = source_errors(
            r"\DefineSource{web-example-a}{web}{https://www.example.org/a}{2010}"
            r"\DefineSource{web-lemondrop-b}{web}{https://web.archive.org/web/2010/http://www.lemondrop.com/b}{2010}"
            r"\DefineSource{web-naviteri-c}{web}{https://naviteri.org/2011/01/c/}{2010}"
            r"\DefineSource{web-naviteri-d}{web}{https://web.archive.org/web/2011/https://naviteri.org/d/}{2010}"
            r"\DefineSource{web-forum-e}{web}{https://forum.learnnavi.org/language-updates/e/}{2010}"
            r"\DefineSource{web-avatar-f}{web}{https://web.archive.org/web/2020/https://www.avatar.com/f}{2010}",
            citing("web-example-a", "web-lemondrop-b", "web-naviteri-c", "web-naviteri-d", "web-forum-e", "web-avatar-f"),
            LINKED_CODES,
        )
        self.assertEqual(len(messages), 4, messages)
        for message, (key, site) in zip(messages, (
            ("web-naviteri-c", "b"), ("web-naviteri-d", "b"), ("web-forum-e", "ln"), ("web-avatar-f", "pp"),
        )):
            self.assertIn(repr(key), message)
            self.assertIn(repr(site), message)

    def test_brackets_and_apostrophes_in_a_forum_url_are_escaped(self) -> None:
        messages = source_errors(
            r"\DefineSource{ln-a}{ln}{https://forum.learnnavi.org/language-updates/%27a%27-%28b%29/}{2010}"
            r"\DefineSource{ln-c}{ln}{https://forum.learnnavi.org/language-updates/'c'-(d)/}{2010}",
            citing("ln-a", "ln-c"),
        )
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("'ln-c'", messages[0])

    def test_one_sentence_under_two_keys_is_a_notice(self) -> None:
        source = (
            CODES + r"\DefineSource{b-x}{b}{https://x/}{2010}\DefineSource{b-y}{b}{https://y/}{2010}"
            r"\Example{Kaltxì.}{Hello.}{b-x} \Example{Kaltxì!}{Hello.}{b-y} \Example{Oe.}{Me.}{b-x}"
        )
        macros = [macro for macro in walk(source, Path("t.tex"), 0, len(source)) if macro.complete]
        notices = [message for _, _, message in source_notices(macros)]
        self.assertEqual(len(notices), 1, notices)
        self.assertIn("'b-x', 'b-y'", notices[0])

    def test_code_defined_twice_is_an_error(self) -> None:
        messages = source_errors(r"\DefineOrigin{b}{b}{again}")
        self.assertEqual(len(messages), 1)
        self.assertIn("'b'", messages[0])

    def test_site_without_url_or_neither_code_is_an_error(self) -> None:
        messages = source_errors(
            r"\DefineSource{b-x}{b}{}{2010}\DefineSource{x}{}{}{2010}\DefineSource{y}{}{https://y/}{2010}",
            citing("b-x", "x", "y"),
        )
        self.assertEqual(len(messages), 3)
        self.assertIn("no URL", messages[0])
        self.assertIn("neither", messages[1])
        self.assertIn("no site", messages[2])

    def test_codes_out_of_alphabetical_order_are_an_error(self) -> None:
        messages = source_errors(r"\DefineOrigin{vf}{vf}{magazine}\DefineOrigin{ugo}{ugo}{blog}")
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("'ugo'", messages[0])
        self.assertIn("'vf'", messages[0])
        self.assertEqual(source_errors(r"\DefineOrigin{ugo}{ugo}{blog}\DefineOrigin{vf}{vf}{magazine}"), [])

    def test_key_not_starting_with_its_site_is_an_error(self) -> None:
        messages = source_errors(
            r"\DefineSource{ln-x}{b}{https://naviteri.org/2011/01/x/}{2010}"
            r"\DefineSource{b-y}{b}{https://naviteri.org/2011/01/y/}{2010}"
            r"\DefineSource[dh]{dh}{}{}{2010}",
            citing("ln-x", "b-y", "dh"),
        )
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("'ln-x'", messages[0])
        self.assertIn("b-", messages[0])

    def test_comment_key_is_its_posts_key_with_the_id(self) -> None:
        post = r"\DefineSource{b-x}{b}{https://naviteri.org/2011/05/x/}{2010}"
        other = r"\DefineSource{b-x-2}{b}{https://naviteri.org/2011/09/x/}{2010}"
        thread = r"\DefineSource{ln-t}{ln}{https://forum.learnnavi.org/language-updates/t/}{2010}"
        cited = ("b-x", "b-x-2", "ln-t")
        self.assertEqual(
            source_errors(
                post + other + thread
                + r"\DefineSource{b-x-2-1143}{b}{https://naviteri.org/2011/09/x/comment-page-1/#comment-1143}{2010}"
                + r"\DefineSource{b-x-2-1144}{b}{https://naviteri.org/2011/09/x/comment-page-1/#comment-1144}{2010}"
                + r"\DefineSource{ln-t-56}{ln}{https://forum.learnnavi.org/language-updates/t/msg56/#msg56}{2010}"
                + r"\DefineSource{ln-u-57}{ln}{https://forum.learnnavi.org/language-updates/u/msg57/#msg57}{2010}",
                citing(*cited, "b-x-2-1143", "b-x-2-1144", "ln-t-56", "ln-u-57"),
            ),
            [],
        )
        messages = source_errors(
            post + other + thread
            + r"\DefineSource{b-w}{b}{https://naviteri.org/2026/01/w/}{2010}"
            + r"\DefineSource{b-x-1143}{b}{https://naviteri.org/2011/09/x/comment-page-1/#comment-1143}{2010}"
            + r"\DefineSource{ln-t-msg56}{ln}{https://forum.learnnavi.org/language-updates/t/msg56/#msg56}{2010}"
            + r"\DefineSource{b-x-9}{b}{https://naviteri.org/2026/01/w/#comment-9}{2010}",
            citing(*cited, "b-w", "b-x-1143", "ln-t-msg56", "b-x-9"),
        )
        self.assertEqual(len(messages), 3, messages)
        self.assertIn("'b-x-2-1143'", messages[0])
        self.assertIn("'ln-t-56'", messages[1])
        self.assertIn("'b-w-9'", messages[2])

    def test_urls_not_shaped_as_their_sites_are_an_error(self) -> None:
        self.assertEqual(
            source_errors(
                r"\DefineSource{ln-t}{ln}{https://forum.learnnavi.org/language-updates/t/}{2010}"
                r"\DefineSource{ln-t-56}{ln}{https://forum.learnnavi.org/language-updates/t/msg56/#msg56}{2010}"
                r"\DefineSource{b-x}{b}{https://naviteri.org/2016/05/x/}{2010}"
                r"\DefineSource{b-x-7}{b}{https://naviteri.org/2016/05/x/comment-page-1/#comment-7}{2010}"
                r"\DefineSource{b-y}{b}{https://naviteri.org/2017/05/y/}{2010}"
                r"\DefineSource{b-y-8}{b}{https://naviteri.org/2017/05/y/#comment-8}{2010}"
                r"\DefineSource{b-z}{b}{https://web.archive.org/web/2010/http://x.com/a}{2010}",
                citing("ln-t", "ln-t-56", "b-x", "b-x-7", "b-y", "b-y-8", "b-z"),
            ),
            [],
        )
        messages = source_errors(
            r"\DefineSource{ln-t}{ln}{https://forum.learnnavi.org/language-updates/t}{2010}"
            r"\DefineSource{ln-u-56}{ln}{https://forum.learnnavi.org/language-updates/u/msg56}{2010}"
            r"\DefineSource{b-x}{b}{https://naviteri.org/2013/04/x/}{2010}"
            r"\DefineSource{b-x-7}{b}{https://naviteri.org/2013/04/x/#comment-7}{2010}"
            r"\DefineSource{b-z}{b}{https://web.archive.org/web/2010/http://x.com:80/a}{2010}"
            r"\DefineSource{ln-v-57}{ln}{https://forum.learnnavi.org/language-updates/v/msg57/#msg578}{2010}",
            citing("ln-t", "ln-u-56", "b-x", "b-x-7", "b-z", "ln-v-57"),
        )
        self.assertEqual(len(messages), 5, messages)
        self.assertIn("ends in /", messages[0])
        self.assertIn("msg56/#msg56", messages[1])
        self.assertIn("comment-page-1/", messages[2])
        self.assertIn(":80", messages[3])
        self.assertIn("msg57/#msg57", messages[4])

    def test_unsourced_copy_of_a_sourced_example_is_an_error(self) -> None:
        definition = r"\DefineSource{b-x}{b}{https://x/}{2010}"
        self.assertEqual(
            source_errors(definition, r"\Example{Kaltxì.}{Hello.}{b-x} \Example*{Kaltxì ma tsmuke.}{Hello sister.}"),
            [],
        )
        messages = source_errors(
            definition,
            r"\Example{Tìran hufwe.}{It's breezy.}{b-x} \Example*{tìran hufwe}{it's breezy.}"
            r" \Example*{Srake srätx (ngat) txo …?}{Would you mind?}"
            r" \Example{Srake srätx (ngat) txo …?}{Would you mind?}{b-x}",
        )
        self.assertEqual(len(messages), 2, messages)
        for message in messages:
            self.assertIn("'b-x'", message)


class SourceDateTests(unittest.TestCase):
    """\\DefineSource's date, its fourth argument: a day, a month or a year,
    c. or by before any, each read as the interval it stands for."""

    def test_each_form_is_an_interval(self) -> None:
        for text, earliest, latest in (
            ("2010-01-30", date(2010, 1, 30), date(2010, 1, 30)),
            ("2010-02", date(2010, 2, 1), date(2010, 2, 28)),
            ("2012-02", date(2012, 2, 1), date(2012, 2, 29)),
            ("2010", date(2010, 1, 1), date(2010, 12, 31)),
            # c. widens it by one step of its precision
            ("c. 2010", date(2009, 1, 1), date(2011, 12, 31)),
            ("c. 2010-05", date(2010, 4, 1), date(2010, 6, 30)),
            ("c. 2010-01", date(2009, 12, 1), date(2010, 2, 28)),
            ("c. 2010-05-02", date(2010, 4, 25), date(2010, 5, 9)),
            # by: from the beginning of time to the end of the date
            ("by 2010-03-04", date.min, date(2010, 3, 4)),
            ("by 2010-03", date.min, date(2010, 3, 31)),
            ("by 2010", date.min, date(2010, 12, 31)),
        ):
            with self.subTest(text):
                self.assertEqual(date_interval(text), (earliest, latest))

    def test_anything_else_is_no_date(self) -> None:
        for text in (
            "2010-1-30", "2010-1", "10", "30.01.2010", "2010/01", "c.2010", "ca. 2010", "c.  2010",
            "by  2010", "about 2010", "c. by 2010", "by c. 2010", " 2010", "2010 ", "2010-01-30T12",
        ):
            with self.subTest(text):
                with self.assertRaisesRegex(ValueError, "not a date"):
                    date_interval(text)

    def test_an_impossible_date_is_none(self) -> None:
        for text in ("2010-02-30", "2010-13", "2010-00", "2010-04-31", "c. 2011-02-29", "by 2010-00-10", "0000"):
            with self.subTest(text):
                with self.assertRaisesRegex(ValueError, "no such date"):
                    date_interval(text)

    def test_a_definitions_date_is_checked(self) -> None:
        for written in ("2010-01-30", "c. 2010-05", "by 2010", " 2010 "):
            with self.subTest(written):
                self.assertEqual(
                    source_errors(rf"\DefineSource{{b-x}}{{b}}{{https://x/}}{{{written}}}", citing("b-x")), []
                )
        for written, wanted in (("2010-1", "not a date"), ("2010-02-30", "no such date"), ("circa 2010", "not a date")):
            with self.subTest(written):
                messages = source_errors(rf"\DefineSource{{b-x}}{{b}}{{https://x/}}{{{written}}}", citing("b-x"))
                self.assertEqual(len(messages), 1, messages)
                self.assertIn(f"source 'b-x': date {written!r}", messages[0])
                self.assertIn(wanted, messages[0])

    def test_every_definition_is_dated(self) -> None:
        # an empty date is an error, no longer a notice of the changeover
        for definition in (r"\DefineSource{b-x}{b}{https://x/}{}", r"\DefineSource{b-x}{b}{https://x/}{ }"):
            with self.subTest(definition):
                messages = source_errors(definition, citing("b-x"))
                self.assertEqual(len(messages), 1, messages)
                self.assertIn("source 'b-x' has no date", messages[0])
        with self.subTest("print and film without a URL too"):
            messages = source_errors(r"\DefineSource[dh]{dh}{}{}{}", citing("dh"))
            self.assertEqual(len(messages), 1, messages)
            self.assertIn("source 'dh' has no date", messages[0])

    def test_a_definition_without_its_date_is_missing_an_argument(self) -> None:
        macros = [m for m in walk(r"\DefineSource{b-x}{b}{https://x/}", Path("t.tex"), 0, 33)]
        self.assertEqual([m.complete for m in macros], [False])


# Sources of every date form, each line's key named by its date in a test:
# w 2010-01-30, x 2011, y c. 2012-05 (April to June 2012), z by 2013-03-04,
# v 2012-06-15, s 2014-02-01.
HISTORY_DEFINITIONS = "".join(
    rf"\DefineSource{{b-{name}}}{{b}}{{https://x/{name}}}{{{written}}}"
    for name, written in (
        ("w", "2010-01-30"), ("x", "2011"), ("y", "c. 2012-05"), ("z", "by 2013-03-04"), ("v", "2012-06-15"), ("s", "2014-02-01"),
    )
)
HISTORY_HEAD = (
    r"\Pronunciation{x} \Variant{ya}{\Pronunciation{ya}} \Grammar{n.}"
    r" \Sense{a. \Use[idiom]{b.}}"
)


def history_errors(blocks: str, head: str = HISTORY_HEAD) -> list[str]:
    """The errors of an entry with these blocks, but for keys left uncited."""
    messages = source_errors(HISTORY_DEFINITIONS, r"\Headword{x}{" + head + " " + blocks + "}")
    return [message for message in messages if "is never cited" not in message]


def history_macros(entries: str) -> list[Macro]:
    source = CODES + HISTORY_DEFINITIONS + entries
    return [macro for macro in walk(source, Path("t.tex"), 0, len(source)) if macro.complete]


class SourceHistoryTests(unittest.TestCase):
    """A block's lines as the dated record of what each source added (plain
    reasons) or replaced (X changed), in date order."""

    def assert_one_error(self, blocks: str, wanted: str, head: str = HISTORY_HEAD) -> None:
        messages = history_errors(blocks, head)
        self.assertEqual(len(messages), 1, messages)
        self.assertIn(wanted, messages[0])

    def test_every_reason_of_the_table(self) -> None:
        plain = (
            "spelling, explained, etymology, meaning, word type, pronunciation, stress, "
            "colloquial pronunciation, Reef, variant, form, usage, register"
        )
        changed = ", ".join(
            f"{part} changed"
            for part in (
                "spelling", "etymology", "meaning", "word type", "pronunciation", "stress",
                "colloquial pronunciation", "Reef", "variant", "form", "usage", "register",
            )
        )
        confirmed = ", ".join(f"{part} confirmed" for part in plain.split(", "))
        self.assertEqual(
            history_errors(
                rf"\Sources{{\SourceFor{{b-w}}{{{plain}}} \SourceFor{{b-x}}{{{plain.replace('spelling, ', '').replace('pronunciation, stress, ', '')}, {changed}, {confirmed}}}}}"
            ),
            [],
        )
        self.assertEqual(history_errors(r"\Sources{\SourceFor{b-w}{spelling, meaning} \SourceFor{b-x}{unchecked}}"), [])
        with self.subTest("explained has no changed"):
            self.assert_one_error(
                r"\Sources{\SourceFor{b-w}{spelling, explained} \SourceFor{b-x}{explained changed}}",
                "unknown reason 'explained changed'",
            )

    def test_reasons_stand_in_the_tables_order(self) -> None:
        for reasons in (
            "meaning, explained", "meaning changed, usage", "meaning confirmed, meaning",
            "stress changed, meaning changed", "meaning confirmed, stress changed", "stress confirmed, meaning confirmed",
        ):
            with self.subTest(reasons):
                self.assert_one_error(
                    rf"\Sources{{\SourceFor{{b-w}}{{spelling, meaning, stress}} \SourceFor{{b-x}}{{{reasons}}}}}",
                    "in the table's order",
                )

    def test_unchecked_stands_alone(self) -> None:
        self.assert_one_error(
            r"\Sources{\SourceFor{b-w}{spelling} \SourceFor{b-x}{unchecked, meaning}}", "'unchecked' stands alone"
        )

    def test_a_copy_follows_the_lost_pages_line(self) -> None:
        # the lost page's line first, giving what its text gave; the page
        # still showing its wording after it, a copy alone or with what it
        # adds itself, never counted as only repeating that line
        for reasons in ("copy", "usage, copy", "usage, meaning changed, spelling confirmed, copy"):
            with self.subTest(reasons):
                self.assertEqual(
                    history_errors(
                        rf"\Sources{{\SourceFor{{b-w}}{{spelling, meaning}} \SourceFor{{b-x}}{{{reasons}}}}}"
                    ),
                    [],
                )

    def test_a_copy_needs_an_earlier_line_in_its_block(self) -> None:
        for name, blocks in {
            "alone on the first line": r"\Sources{\SourceFor{b-w}{copy} \SourceFor{b-x}{meaning}}",
            "with what it adds, first": r"\Sources{\SourceFor{b-w}{spelling, copy}}",
            "the earlier line in another block": r"\Sources{\SourceFor{b-w}{spelling}}"
            r" \Sources[variant: ya]{\SourceFor{b-x}{spelling, copy}}",
        }.items():
            with self.subTest(name):
                self.assert_one_error(blocks, "'copy' with no line before it in the block")

    def test_a_copy_never_stands_with_unchecked(self) -> None:
        # the lost page is no unchecked source: its line gives what its text
        # gave, and the copy is the evidence for it
        for reasons in ("unchecked, copy", "copy, unchecked"):
            with self.subTest(reasons):
                self.assert_one_error(
                    rf"\Sources{{\SourceFor{{b-w}}{{spelling}} \SourceFor{{b-x}}{{{reasons}}}}}",
                    "'copy' never stands with 'unchecked'",
                )

    def test_a_copy_stands_last_after_confirmed(self) -> None:
        for reasons in ("copy, meaning confirmed", "copy, meaning", "copy, meaning changed"):
            with self.subTest(reasons):
                self.assert_one_error(
                    rf"\Sources{{\SourceFor{{b-w}}{{spelling, meaning}} \SourceFor{{b-x}}{{{reasons}}}}}",
                    "in the table's order, the plain parts, the changed ones, the confirmed ones, copy",
                )

    def test_a_copy_alone_gives_no_part(self) -> None:
        # unlike an unchecked line, a copy of the lost page's wording is not
        # where a part was first stated: that is the lost page's own line
        self.assert_one_error(
            r"\Sources{\SourceFor{b-w}{spelling} \SourceFor{b-x}{copy} \SourceFor{b-y}{meaning changed}}",
            "'meaning changed' with no line before it giving 'meaning'",
        )

    def test_spelling_stress_and_pronunciation_are_plain_once_in_a_block(self) -> None:
        for part in ("spelling", "stress", "pronunciation"):
            with self.subTest(part):
                self.assert_one_error(
                    rf"\Sources{{\SourceFor{{b-w}}{{spelling, {part}}} \SourceFor{{b-x}}{{{part}}}}}".replace(
                        "spelling, spelling", "spelling"
                    ),
                    f"a second plain {part!r} in the block",
                )
        with self.subTest("the other parts add"):
            self.assertEqual(
                history_errors(
                    r"\Sources{\SourceFor{b-w}{spelling, meaning, usage} \SourceFor{b-x}{meaning, usage}"
                    r" \SourceFor{b-y}{meaning}}"
                ),
                [],
            )
        with self.subTest("once in each block"):
            self.assertEqual(
                history_errors(
                    r"\Sources{\SourceFor{b-w}{spelling, stress}}"
                    r" \Sources[variant: ya]{\SourceFor{b-x}{spelling, stress}}"
                ),
                [],
            )
        with self.subTest("a change after the plain line"):
            self.assertEqual(
                history_errors(r"\Sources{\SourceFor{b-w}{spelling, stress} \SourceFor{b-x}{stress changed}}"), []
            )

    def test_a_change_follows_the_parts_first_statement(self) -> None:
        self.assert_one_error(
            r"\Sources{\SourceFor{b-w}{spelling} \SourceFor{b-x}{meaning changed}}",
            "'meaning changed' with no line before it giving 'meaning'",
        )
        with self.subTest("the plain line after it"):
            self.assert_one_error(
                r"\Sources{\SourceFor{b-w}{spelling, meaning changed} \SourceFor{b-x}{meaning}}",
                "'meaning changed' with no line before it giving 'meaning'",
            )
        with self.subTest("the plain line in another block"):
            self.assert_one_error(
                r"\Sources{\SourceFor{b-w}{spelling, meaning}}"
                r" \Sources[variant: ya]{\SourceFor{b-x}{spelling} \SourceFor{b-y}{meaning changed}}",
                "'meaning changed' with no line before it giving 'meaning'",
            )
        with self.subTest("an unchecked line before it"):
            self.assertEqual(
                history_errors(r"\Sources{\SourceFor{b-w}{unchecked} \SourceFor{b-x}{meaning changed}}"), []
            )

    def test_a_block_names_not_its_own_parts_change(self) -> None:
        self.assert_one_error(
            r"\Sources{\SourceFor{b-w}{spelling}} \Sources[variant: ya]{\SourceFor{b-w}{spelling}"
            r" \SourceFor{b-x}{variant changed}}",
            "the block already says",
        )

    def test_a_confirmation_follows_a_line_giving_its_part(self) -> None:
        # a text of Frommer's confirms what an earlier page not his own gave,
        # part by part, as X changed follows a plain X
        for part in (
            "spelling", "explained", "etymology", "meaning", "word type", "pronunciation", "stress",
            "colloquial pronunciation", "Reef", "variant", "form", "usage", "register",
        ):
            with self.subTest(part):
                self.assertEqual(
                    history_errors(
                        rf"\Sources{{\SourceFor{{b-w}}{{{part}}} \SourceFor{{b-x}}{{{part} confirmed}}}}"
                    ),
                    [],
                )
        with self.subTest("several parts, with what the page gives first"):
            self.assertEqual(
                history_errors(
                    r"\Sources{\SourceFor{b-w}{spelling, meaning, stress}"
                    r" \SourceFor{b-x}{word type, usage, spelling confirmed, meaning confirmed, stress confirmed}}"
                ),
                [],
            )
        with self.subTest("after a changed line"):
            self.assertEqual(
                history_errors(
                    r"\Sources{\SourceFor{b-w}{spelling, stress} \SourceFor{b-x}{stress changed}"
                    r" \SourceFor{b-y}{stress confirmed}}"
                ),
                [],
            )
        with self.subTest("an unchecked line before it"):
            self.assertEqual(
                history_errors(r"\Sources{\SourceFor{b-w}{unchecked} \SourceFor{b-x}{word type, meaning confirmed}}"),
                [],
            )
        with self.subTest("word type as X before it"):
            self.assertEqual(
                history_errors(
                    r"\Sources{\SourceFor{b-w}{spelling, word type as adv.} \SourceFor{b-x}{word type confirmed}}"
                ),
                [],
            )

    def test_a_confirmation_needs_an_earlier_line_giving_its_part(self) -> None:
        for name, (blocks, wanted) in {
            "no line gives the part": (
                r"\Sources{\SourceFor{b-w}{spelling} \SourceFor{b-x}{meaning confirmed}}",
                "'meaning confirmed' with no line before it giving 'meaning'",
            ),
            "the part given after it": (
                r"\Sources{\SourceFor{b-w}{spelling, stress confirmed} \SourceFor{b-x}{stress}}",
                "'stress confirmed' with no line before it giving 'stress'",
            ),
            "the part given on its own line only": (
                r"\Sources{\SourceFor{b-w}{spelling} \SourceFor{b-x}{usage, usage confirmed}}",
                "'usage confirmed' with no line before it giving 'usage'",
            ),
            "the part given in another block": (
                r"\Sources{\SourceFor{b-w}{spelling, meaning}}"
                r" \Sources[variant: ya]{\SourceFor{b-x}{spelling} \SourceFor{b-y}{meaning confirmed}}",
                "'meaning confirmed' with no line before it giving 'meaning'",
            ),
            "a copy alone gives no part": (
                r"\Sources{\SourceFor{b-w}{spelling} \SourceFor{b-x}{copy} \SourceFor{b-y}{meaning confirmed}}",
                "'meaning confirmed' with no line before it giving 'meaning'",
            ),
        }.items():
            with self.subTest(name):
                self.assert_one_error(blocks, wanted)

    def test_a_confirmation_never_stands_on_a_blocks_first_line(self) -> None:
        for reasons in ("spelling, meaning confirmed", "spelling confirmed"):
            with self.subTest(reasons):
                self.assert_one_error(
                    rf"\Sources{{\SourceFor{{b-w}}{{{reasons}}} \SourceFor{{b-x}}{{meaning}}}}",
                    "never on a block's first line",
                )

    def test_a_block_names_not_its_own_parts_confirmation(self) -> None:
        self.assert_one_error(
            r"\Sources{\SourceFor{b-w}{spelling}} \Sources[variant: ya]{\SourceFor{b-w}{spelling}"
            r" \SourceFor{b-x}{variant confirmed}}",
            "the block already says",
        )

    def test_a_confirmed_word_type_names_no_label(self) -> None:
        self.assert_one_error(
            r"\Sources{\SourceFor{b-w}{spelling, word type as adv.} \SourceFor{b-x}{word type as adv. confirmed}}",
            "gives 'word type confirmed', without its label",
        )

    def test_the_plain_confirmed_is_an_error(self) -> None:
        # it said Frommer confirmed the word, not which part: each line now
        # names the parts its page confirms
        for reasons in ("confirmed", "meaning, confirmed", "word type as adv., confirmed"):
            with self.subTest(reasons):
                self.assert_one_error(
                    rf"\Sources{{\SourceFor{{b-w}}{{spelling, meaning}} \SourceFor{{b-x}}{{{reasons}}}}}",
                    "the plain 'confirmed' is gone",
                )

    def test_lines_stand_in_date_order(self) -> None:
        for name, blocks in {
            "dated in order": r"\Sources{\SourceFor{b-w}{spelling} \SourceFor{b-x}{meaning} \SourceFor{b-v}{usage}}",
            "overlapping, either way: c. 2012-05 and 2012-06-15": r"\Sources{\SourceFor{b-v}{spelling}"
            r" \SourceFor{b-y}{meaning}}",
            "by a date, before an earlier one": r"\Sources{\SourceFor{b-z}{spelling} \SourceFor{b-w}{meaning}}",
            "each block on its own": r"\Sources{\SourceFor{b-x}{spelling}} \Sources[variant: ya]{\SourceFor{b-w}{spelling}}",
        }.items():
            with self.subTest(name):
                self.assertEqual(history_errors(blocks), [])
        for name, blocks in {
            "a year after its day": r"\Sources{\SourceFor{b-x}{spelling} \SourceFor{b-w}{meaning}}",
            "a c. month after an earlier year": r"\Sources{\SourceFor{b-y}{spelling} \SourceFor{b-x}{meaning}}",
            "a day after a by date": r"\Sources{\SourceFor{b-s}{spelling} \SourceFor{b-z}{meaning}}"
            r" \Sources[sense: a]{\SourceFor{b-w}{meaning}}",
        }.items():
            with self.subTest(name):
                messages = history_errors(blocks)
                self.assertEqual(len(messages), 1, messages)
                self.assertIn("date order", messages[0])
        with self.subTest("reported once, at the line out of place"):
            messages = history_errors(
                r"\Sources{\SourceFor{b-v}{spelling} \SourceFor{b-x}{meaning} \SourceFor{b-w}{usage}}"
            )
            self.assertEqual(len(messages), 2, messages)
            self.assertIn(r"\SourceFor{b-v} (2012-06-15) stands before \SourceFor{b-x} (2011)", messages[0])
            self.assertIn(r"\SourceFor{b-x} (2011) stands before \SourceFor{b-w} (2010-01-30)", messages[1])

    def test_every_entry_is_held_to_the_history_rules(self) -> None:
        # plain stress twice, a change without its plain line, lines out of
        # date order: errors in every entry, an old form anywhere in it
        # exempting none, itself an error
        breaking = (
            r"\Sources{\SourceFor{b-x}{spelling, stress} \SourceFor{b-w}{stress, meaning changed}}"
        )
        history = ("a second plain 'stress'", "'meaning changed' with no line before it", "date order")

        def found(messages: list[str]) -> list[str]:
            return [wanted for wanted in history for message in messages if wanted in message]

        self.assertEqual(found(history_errors(breaking)), list(history), history_errors(breaking))
        for name, (blocks, head, old) in {
            "first appearance": (
                breaking + r" \Sources[variant: ya]{\SourceFor{b-v}{first appearance}}", HISTORY_HEAD,
                "unknown reason 'first appearance'",
            ),
            "correction": (
                breaking + r" \Sources[sense: a]{\SourceFor{b-v}{correction}}", HISTORY_HEAD,
                "unknown reason 'correction'",
            ),
            "empty reasons": (
                breaking + r" \Sources[variant: ya]{\SourceFor{b-v}{}}", HISTORY_HEAD, "no reasons",
            ),
            "in a form of the entry": (
                breaking,
                HISTORY_HEAD + r" \Form{nìx}{nì-}{\Pronunciation{nI.x} \Grammar{adv.} \Sense{b.}"
                r" \Sources{\SourceFor{b-v}{first appearance}}}",
                "unknown reason 'first appearance'",
            ),
        }.items():
            with self.subTest(name):
                messages = history_errors(blocks, head)
                self.assertEqual(found(messages), list(history), messages)
                self.assertEqual(len([message for message in messages if old in message]), 1, messages)
                self.assertEqual(len(messages), 4, messages)
        with self.subTest("a block of first appearance and correction"):
            messages = history_errors(
                r"\Sources{\SourceFor{b-w}{first appearance, meaning, stress} \SourceFor{b-x}{stress, correction}}"
            )
            self.assertEqual(len(messages), 3, messages)
            self.assertIn("unknown reason 'first appearance'", messages[0])
            self.assertIn("unknown reason 'correction'", messages[1])
            self.assertIn("a second plain 'stress'", messages[2])


class SourceWordTypeAsTests(unittest.TestCase):
    """word type as X: the page calls the word X, the entry prints another
    word type. A plain word type but for the label."""

    def assert_one_error(self, blocks: str, wanted: str, head: str = HISTORY_HEAD) -> None:
        messages = history_errors(blocks, head)
        self.assertEqual(len(messages), 1, messages)
        self.assertIn(wanted, messages[0])

    def test_any_label_of_the_pages_passes(self) -> None:
        for label in ("adv.", "pro.", "conj.", "conv.", "imp.", "expression", "ord. num.", "v.dat."):
            with self.subTest(label):
                self.assertEqual(
                    history_errors(
                        rf"\Sources{{\SourceFor{{b-w}}{{spelling, word type as {label}}}"
                        rf" \SourceFor{{b-x}}{{meaning, word type confirmed}}}}"
                    ),
                    [],
                )

    def test_it_stands_where_word_type_stands(self) -> None:
        self.assertEqual(
            history_errors(
                r"\Sources{\SourceFor{b-w}{spelling, explained, etymology, meaning, word type as adv.,"
                r" pronunciation, stress, usage}}"
            ),
            [],
        )
        for reasons in ("word type as adv., meaning", "stress, word type as adv.", "usage, word type as adv."):
            with self.subTest(reasons):
                self.assert_one_error(rf"\Sources{{\SourceFor{{b-w}}{{{reasons}}}}}", "in the table's order")

    def test_it_counts_as_word_type_for_a_later_change(self) -> None:
        self.assertEqual(
            history_errors(
                r"\Sources{\SourceFor{b-w}{spelling, word type as adv.} \SourceFor{b-x}{word type changed}}"
            ),
            [],
        )
        with self.subTest("a later plain word type adds, as after a plain one"):
            self.assertEqual(
                history_errors(r"\Sources{\SourceFor{b-w}{word type as adv.} \SourceFor{b-x}{word type}}"), []
            )

    def test_it_is_an_error_where_the_entry_prints_that_word_type(self) -> None:
        self.assert_one_error(
            r"\Sources{\SourceFor{b-w}{spelling, word type as n.}}", "the entry prints n. itself"
        )
        head = r"\Pronunciation{x} \Sense{\Grammar{adv.} a.} \Sense{\Grammar{conj.} b.}"
        with self.subTest("the word type of one of its senses"):
            self.assert_one_error(
                r"\Sources{\SourceFor{b-w}{spelling, word type as conj.}}", "the entry prints conj. itself", head
            )
        with self.subTest("a sense's block may say it of the other sense"):
            self.assertEqual(
                history_errors(r"\Sources[sense: a]{\SourceFor{b-w}{meaning, word type as conj.}}", head), []
            )
        with self.subTest("not where no sense has another"):
            self.assert_one_error(
                r"\Sources[sense: a]{\SourceFor{b-w}{meaning, word type as n.}}", "the entry prints n. itself"
            )
        with self.subTest("one label of several"):
            self.assert_one_error(
                r"\Sources{\SourceFor{b-w}{word type as adv.}}", "the entry prints adv. itself",
                r"\Pronunciation{x} \Grammar{n., adv.} \Sense{a.}",
            )
        with self.subTest("a variant is held to its own, where it prints one"):
            variant = r"\Pronunciation{x} \Variant{ya}{\Pronunciation{ya} \Grammar{n., adv.}} \Grammar{conj.} \Sense{a.}"

            def block(label: str) -> str:
                return rf"\Sources[variant: ya]{{\SourceFor{{b-w}}{{spelling, word type as {label}}}}}"

            self.assert_one_error(block("adv."), "the entry prints adv. itself", variant)
            self.assertEqual(history_errors(block("conj."), variant), [])
            self.assertEqual(history_errors(r"\Sources{\SourceFor{b-w}{word type as adv.}}", variant), [])
        with self.subTest("a word type named within a sense is not the sense's"):
            self.assertEqual(
                history_errors(
                    r"\Sources{\SourceFor{b-w}{word type as adv.}}",
                    r"\Pronunciation{x} \Grammar{n.} \Sense{evening; \Grammar{adv.} in the evening.}",
                ),
                [],
            )
        with self.subTest("a label in a gloss is not the entry's"):
            self.assertEqual(
                history_errors(
                    r"\Sources{\SourceFor{b-w}{word type as adv.}}",
                    r"\Pronunciation{x} \Grammar{n.} \Sense{a.}"
                    r" \Derivatives{\Derivative{y}{late (\Grammar{adv.})}}",
                ),
                [],
            )

    def test_a_form_is_held_to_its_own_word_type(self) -> None:
        def form(grammar: str, label: str) -> str:
            return (
                HISTORY_HEAD + rf" \Form{{nìx}}{{nì-}}{{\Pronunciation{{nI.x}} {grammar}\Sense{{b.}}"
                rf" \Sources{{\SourceFor{{b-w}}{{spelling, word type as {label}}}}}}}"
            )

        self.assertEqual(history_errors("", form(r"\Grammar{adv.} ", "n.")), [])
        self.assert_one_error("", "the entry prints adv. itself", form(r"\Grammar{adv.} ", "adv."))
        with self.subTest("its headword's where it prints none"):
            self.assertEqual(history_errors("", form("", "adv.")), [])
            self.assert_one_error("", "the entry prints n. itself", form("", "n."))

    def test_it_names_a_label_and_no_change(self) -> None:
        for reason, wanted in (
            ("word type as", "names no word type"),
            ("word type as adv. changed", "'word type changed'"),
            ("meaning as adv.", "unknown reason"),
        ):
            with self.subTest(reason):
                self.assert_one_error(
                    rf"\Sources{{\SourceFor{{b-w}}{{meaning, word type}} \SourceFor{{b-x}}{{{reason}}}}}", wanted
                )


class SourceUnknownTests(unittest.TestCase):
    """\\SourceUnknown{stress}: a printed part no page gives, last in its
    block."""

    def assert_one_error(self, blocks: str, wanted: str) -> None:
        messages = history_errors(blocks)
        self.assertEqual(len(messages), 1, messages)
        self.assertIn(wanted, messages[0])

    def test_it_names_parts_last_in_a_block(self) -> None:
        for name, blocks in {
            "after the sources": r"\Sources{\SourceFor{b-w}{spelling} \SourceUnknown{stress}}",
            "several parts": r"\Sources{\SourceFor{b-w}{spelling} \SourceUnknown{etymology, stress}}",
            "a label": r"\Sources{\SourceFor{b-w}{spelling}} \Sources[variant: ya]{\SourceFor{b-w}{spelling} \SourceUnknown{label}}",
            "a piece of a part": r"\Sources{\SourceFor{b-w}{spelling, meaning} \SourceUnknown[probably]{meaning}}",
            "alone in its block": r"\Sources[variant: ya]{\SourceUnknown{stress}}",
            "alone in the plain block": r"\Sources{\SourceUnknown{spelling, meaning}}",
            # the page marks another stress than the printed one
            "a part with a source too": r"\Sources{\SourceFor{b-w}{spelling, stress} \SourceUnknown{stress}}",
            "two pieces of one part": r"\Sources{\SourceFor{b-w}{spelling} \SourceUnknown[probably]{meaning}"
            r" \SourceUnknown[perhaps]{meaning}}",
            "the part and a piece of another": r"\Sources{\SourceFor{b-w}{spelling} \SourceUnknown{stress}"
            r" \SourceUnknown[perhaps]{meaning}}",
        }.items():
            with self.subTest(name):
                self.assertEqual(history_errors(blocks), [])

    def test_every_plain_part_may_be_unknown(self) -> None:
        for part in SOURCE_PARTS:
            with self.subTest(part):
                self.assertEqual(
                    history_errors(rf"\Sources{{\SourceFor{{b-w}}{{explained}} \SourceUnknown{{{part}}}}}"), []
                )

    def test_anything_else_is_no_part(self) -> None:
        for argument, wanted in (
            ("sound", "unknown part 'sound'"),
            ("stress changed", "unknown part 'stress changed'"),
            ("confirmed", "unknown part 'confirmed'"),
            ("word type as adv.", "unknown part 'word type as adv.'"),
            ("", "names no part"),
            (" ", "names no part"),
            ("stress,", "an empty part"),
            ("stress, stress", "'stress' twice"),
        ):
            with self.subTest(argument):
                self.assert_one_error(
                    rf"\Sources{{\SourceFor{{b-w}}{{spelling}} \SourceUnknown{{{argument}}}}}", wanted
                )
        with self.subTest("an empty piece"):
            self.assert_one_error(
                r"\Sources{\SourceFor{b-w}{spelling} \SourceUnknown[]{meaning}}", "names no piece"
            )

    def test_a_part_is_named_unknown_once(self) -> None:
        for lines in (
            r"\SourceUnknown{stress} \SourceUnknown{stress}",
            r"\SourceUnknown{etymology, stress} \SourceUnknown{stress}",
            r"\SourceUnknown[probably]{meaning} \SourceUnknown[probably]{meaning}",
        ):
            with self.subTest(lines):
                self.assert_one_error(rf"\Sources{{\SourceFor{{b-w}}{{spelling}} {lines}}}", "named unknown already")
        with self.subTest("once in each block"):
            self.assertEqual(
                history_errors(
                    r"\Sources{\SourceFor{b-w}{spelling} \SourceUnknown{stress}}"
                    r" \Sources[variant: ya]{\SourceUnknown{stress}}"
                ),
                [],
            )

    def test_it_stands_last(self) -> None:
        self.assert_one_error(
            r"\Sources{\SourceFor{b-w}{spelling} \SourceUnknown{stress} \SourceFor{b-x}{meaning}}",
            "stands last in its block",
        )

    def test_a_block_names_not_its_own_part_unknown(self) -> None:
        self.assert_one_error(r"\Sources[variant: ya]{\SourceUnknown{variant}}", "the block already says")

    def test_it_takes_no_part_in_the_history(self) -> None:
        # it gives no part: a change still needs the plain line before it, and
        # a copy the lost page's
        self.assert_one_error(
            r"\Sources{\SourceFor{b-w}{spelling} \SourceFor{b-x}{meaning changed} \SourceUnknown{meaning}}",
            "'meaning changed' with no line before it giving 'meaning'",
        )
        self.assert_one_error(
            r"\Sources{\SourceFor{b-w}{copy} \SourceUnknown{meaning}}", "'copy' with no line before it in the block"
        )

    def test_it_stands_in_a_block_only(self) -> None:
        messages = history_errors(r"\SourceUnknown{stress} \Sources{\SourceFor{b-w}{spelling}}")
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("\\SourceUnknown outside \\Sources", messages[0])

    def test_a_key_is_no_part(self) -> None:
        # the key-and-reasons shape of \SourceFor: text after the marker
        self.assertTrue(
            any(
                "holds only" in message
                for message in history_errors(r"\Sources{\SourceFor{b-w}{spelling} \SourceUnknown{stress}{x}}")
            )
        )


class SourceNoticeTests(unittest.TestCase):
    """The notices of a source line: each unchecked line, the owner's
    worklist, and each part named as of unknown source."""

    ENTRIES = (
        r"\Headword{x}{\Pronunciation{x} \Variant{ya}{\Pronunciation{ya}} \Grammar{n.} \Sense{a.}"
        r" \Form{nìx}{nì-}{\Pronunciation{nI.x} \Grammar{adv.} \Sense{b.} \Sources{\SourceFor{b-x}{spelling}}}"
        r" \Sources{\SourceFor{b-w}{spelling, meaning} \SourceFor{b-x}{stress}}"
        r" \Sources[variant: ya]{\SourceFor{b-x}{spelling}}}"
        r" \Headword{y}{\Pronunciation{y} \Grammar{n.} \Sense{b.}"
        r" \Sources{\SourceFor{b-w}{spelling, meaning} \SourceFor{b-x}{unchecked}}}"
    )

    def test_each_unchecked_line_is_a_notice(self) -> None:
        notices = [
            (kind, message) for _, kind, message in source_notices(history_macros(self.ENTRIES))
            if kind == "unchecked lines"
        ]
        self.assertEqual(len(notices), 1, notices)
        self.assertIn("y", notices[0][1])
        self.assertIn(r"\SourceFor{b-x}{unchecked}", notices[0][1])

    def test_each_unknown_source_is_a_notice_of_its_own_kind(self) -> None:
        macros = history_macros(
            r"\Headword{x}{\Pronunciation{x} \Variant{ya}{\Pronunciation{ya}} \Grammar{n.} \Sense{a.}"
            r" \Sources{\SourceFor{b-w}{spelling} \SourceUnknown{etymology, stress} \SourceUnknown[probably]{meaning}}"
            r" \Sources[variant: ya]{\SourceUnknown{label}}}"
        )
        self.assertEqual(
            [(kind, message) for _, kind, message in source_notices(macros)],
            [
                ("parts of unknown source", r"x: \SourceUnknown{etymology, stress}: printed, and no page gives it"),
                ("parts of unknown source", r"x: \SourceUnknown[probably]{meaning}: printed, and no page gives it"),
                ("parts of unknown source", r"x [variant: ya]: \SourceUnknown{label}: printed, and no page gives it"),
            ],
        )

    def test_a_copy_is_no_notice(self) -> None:
        macros = history_macros(
            r"\Headword{y}{\Pronunciation{y} \Grammar{n.} \Sense{b.}"
            r" \Sources{\SourceFor{b-w}{spelling, meaning} \SourceFor{b-x}{copy} \SourceFor{b-y}{usage, copy}}}"
        )
        self.assertEqual([message for _, _, message in source_notices(macros)], [])


class RegressionEntrySourceTests(unittest.TestCase):
    """The sty regression document's converted entry, as the validator reads
    it, passes; the entry once left unconverted, its old forms kept, fails
    with an error for each."""

    PATH = Path(__file__).resolve().parent / "sty_regression" / "entries.tex"
    UNCONVERTED = (
        r"\Headword{ppu}{"
        r"  \Pronunciation{p} \Variant{ppuv}{\Pronunciation{p}} \Grammar{n.}"
        r"  \Sense{thirteenth gloss. \Source{zz-x}}"
        r"  \Sources{"
        r"    \SourceFor{zz-x}{first appearance, meaning, stress}"
        r"    \SourceFor{k}{stress, correction}"
        r"  }"
        r"  \Sources[variant: ppuv]{\SourceFor{k}{}}"
        r"}"
    )

    def test_each_old_form_of_the_unconverted_entry_fails(self) -> None:
        text = self.PATH.read_text(encoding="utf-8")
        self.assertNotIn("first appearance", text)
        self.assertNotIn("correction", text)
        self.assertNotIn("\\Source{", text)
        self.assertNotIn("\\Source[", text)
        self.assertIsNone(re.search(r"\\SourceFor\{[^{}]*\}\{\s*\}", text))
        source = strip_comments(text).replace("\\end{Chapter}", self.UNCONVERTED + "\n\\end{Chapter}")
        macros = [m for m in walk(source, Path("entries.tex"), 0, len(source)) if m.complete]
        ppu = next(m for m in macros if m.name == "Headword" and anchor_of(m) == "ppu")
        messages = [message for macro, message in check_sources(macros) if ppu.start <= macro.start < ppu.end]
        for old in ("unknown reason 'first appearance'", "unknown reason 'correction'", "\\SourceFor{k}{}: no reasons"):
            with self.subTest(old):
                self.assertEqual(len([message for message in messages if old in message]), 1, messages)
        with self.subTest("held to the history rules as well: stress plain twice"):
            self.assertEqual(len([message for message in messages if "a second plain 'stress'" in message]), 1, messages)
        self.assertEqual(len(messages), 4, messages)
        with self.subTest("a \\Source in the text"):
            markup = [message for _, message in check_hand_markup(Path("29_t.tex"), self.UNCONVERTED)]
            self.assertEqual(len([message for message in markup if message.startswith("\\Source in the text")]), 1, markup)

    def test_the_converted_entry_passes(self) -> None:
        source = strip_comments(self.PATH.read_text(encoding="utf-8"))
        macros = [m for m in walk(source, Path("entries.tex"), 0, len(source)) if m.complete]
        heads = {anchor_of(m): m for m in macros if m.name == "Headword"}

        def within(macro: Macro, name: str) -> bool:
            return heads[name].start <= macro.start < heads[name].end

        self.assertEqual([message for macro, message in check_sources(macros) if within(macro, "ppk")], [])
        with self.subTest("the entry naming parts of unknown source"):
            self.assertEqual([message for macro, message in check_sources(macros) if within(macro, "ppl")], [])
            unknown = [message for _, kind, message in source_notices(macros) if kind == "parts of unknown source"]
            self.assertEqual(len(unknown), 3, unknown)
        unchecked = [message for _, kind, message in source_notices(macros) if kind == "unchecked lines"]
        self.assertEqual(len(unchecked), 1, unchecked)
        self.assertTrue(unchecked[0].startswith("ppk: \\SourceFor{zz-audio}{unchecked}"), unchecked)
        with self.subTest("the converted entry is held to the new rules"):
            # its first line's source dated after the next one's
            broken = source.replace("{2010-01-30}", "{2013-01-30}")
            macros = [m for m in walk(broken, Path("entries.tex"), 0, len(broken)) if m.complete]
            messages = [message for macro, message in check_sources(macros) if within(macro, "ppk")]
            self.assertEqual(len(messages), 1, messages)
            self.assertIn("date order", messages[0])


class ExampleTests(unittest.TestCase):
    def test_examples_pass(self) -> None:
        for body in (
            r"\Example{Kaltxì.}{Hello.}{b-x}",
            r"\Example{Oe new kivä. | Oel new futa kivä.}{I want to go.}{b-x}",
            r"\Example{Ut {|} Ayrina'.}{Seeds | Of the tree.}{b-x}",
            r"\Example*{Kaltxì.}{Hello.}[hi there]",
            r"\emph{n.} sentence \Literally{word thread}.",
            r"sail (\emph{lit. and fig.})",
            r"\Example{Ke lu.}{It's not.}{b-x}[it is not]",
            r"\Example{Ke lu.}{It's not, i.e. \emph{s.t.\slash s.o.}}{b-x}",
        ):
            with self.subTest(body=body):
                self.assertEqual(example_errors(body), [])

    def test_marks_typed_between_sentences_and_lines_pass(self) -> None:
        for body in (
            r"\Example{Kaltxì! Oe new.}{Hello! I want. Yes.}{b-x}",
            r"\Example{Srake? -- Kehe.}{Is it? -- No.}{b-x}",
            r"\Example{Ut {|} Ayrina'.}{Seeds | Of the tree.}{b-x}",
            r"\Example{Ut / ayut.}{Seed/seeds.}{b-x}",
            r"\Example{Tse … za'u.}{Well … it comes.}{b-x}",
            r"\Example{Ut.}{A seed (cf. French \emph{graine}).}{b-x}",  # after an abbreviation
        ):
            with self.subTest(body=body):
                self.assertEqual(example_errors(body), [])

    def test_verse_broken_in_the_navi_is_broken_in_the_translation(self) -> None:
        for body, errors in (
            (r"\Sense{x. \Example{Ut {|} Ayrina'.}{Seeds | Of the tree.}{b-x}}", 0),
            (r"\Sense{x. \Example{Ut {|} Ayrina'.}{Seeds of the tree.}{b-x}}", 1),
            # a saying rendered by its meaning: its reading takes the lines
            (r"\Sense{x. \Use[proverb]{\Example{Ut {|} Ayrina'.}{\emph{growth}.}{b-x}[seeds | of the tree]}}", 0),
            (r"\Sense{x. \Use[proverb]{\Example{Ut {|} Ayrina'.}{\emph{growth}.}{b-x}[seeds of the tree]}}", 1),
            (r"\Sense{x. \Use[idiom]{\Example{Ut {|} Ayrina'.}{Growth is slow.}{b-x}}}", 0),
        ):
            with self.subTest(body=body):
                messages = [m for m in example_errors(body) if "{|}" in m]
                self.assertEqual(len(messages), errors, messages)

    def test_marks_slipped_between_sentences_and_lines_are_errors(self) -> None:
        for body, wanted in (
            (r"\Example{Kaltxì!~Oe new.}{Hello! I want.}{b-x}", "tie"),
            (r"\Example{Kaltxì!}{Hello.~I want.}{b-x}", "tie"),
            (r"\Example{Kaltxì.~'Awa.}{Hello. One.}{b-x}", "tie"),
            (r"\Example{Kaltxì.~Ìlä.}{Hello.~``Yes.''}{b-x}", "tie"),
            (r"\Example{Ut ayrina'.}{Seeds, | Of the tree.}{b-x}", "|"),
            (r"\Example{Ut /{} Ayrina'.}{Seeds /{} Of the tree.}{b-x}", "/{}"),
            (r"\Example{Tse \ldots za'u.}{Well.}{b-x}", "\\ldots"),
            (r"\Example{Tse.}{Well \dots it comes.}{b-x}", "\\dots"),
            (r"\Example{Tse \ldots{} za'u.}{Well \dots{} it comes \ldots}{b-x}", "…"),
            (r"\Example{Tse . . . za'u.}{Well . . . it comes.}{b-x}", "…"),
        ):
            with self.subTest(body=body):
                messages = example_errors(body)
                self.assertGreaterEqual(len(messages), 1, messages)
                self.assertTrue(any(wanted in m for m in messages), messages)

    def test_dashes_as_ruled_pass(self) -> None:
        for body in (
            r"\Example{Srake? -- Kehe.}{Is it? -- No.}{b-x}",
            r"\Example{Kä li! -- Slä… -- Nemrey!}{Go! -- But… -- Run!}{b-x}",
            r"\Example{Ke tsun nulkrr--txew lok.}{We can't wait--time is up.}{b-x}",
            r"\Example{Fìtrrmì letsranten--Trr 'Rrtayä--new oe.}{On this day--Earth Day--I want.}{b-x}",
        ):
            with self.subTest(body=body):
                self.assertEqual(example_errors(body), [])

    def test_dashes_otherwise_are_errors(self) -> None:
        for body in (
            r"\Example{Srake?--Kehe.}{Is it? -- No.}{b-x}",
            r"\Example{Srake? -- Kehe.}{Is it?---No.}{b-x}",
            r"\Example{Srake?~Kehe.}{Is it? -- No.}{b-x}",
            r"\Example{Ke tsun nulkrr -- txew lok.}{We can't wait--time is up.}{b-x}",
            r"\Example{A: Srake? -- B: Kehe.}{Is it? -- No.}{b-x}",
            r"\Example{Tsat fpe' -- lu sìltsan.}{That ends--it's good.}{b-x}",  # after a glottal stop
        ):
            with self.subTest(body=body):
                messages = example_errors(body)
                self.assertEqual(len(messages), 1, messages)

    def test_quotes_as_ruled_pass(self) -> None:
        for body in (
            r"\Sense{in yellow, ``yellow-ly.''}",
            r"\Sense{x. \Example{Oe.}{She said, ``no.''}{b-x}}",
            r"\Sense{``know s.o.'s `deal.'''}",
            r"\Sense{x, ``Wow! Whoa!''}",
            r"\Sense{x. \Use[conv.]{\Example{Oe.}{Not at all!}{b-x}}}",
            r"\Sense{x. \Example{Oe.}{He said ``no'' twice.}{b-x}}",
        ):
            with self.subTest(body=body):
                self.assertEqual(example_errors(body), [])

    def test_quotes_otherwise_are_errors(self) -> None:
        for body, wanted in (
            (r"\Sense{in yellow, `yellow-ly.'}", "double"),
            (r"\Sense{in yellow, ``yellow-ly''.}", "inside"),
            (r"\Sense{x, ``Wow! Whoa!''.}", "inside"),
            (r"\Sense{x. \Example{Oe.}{``Not at all!''}{b-x}}", "whole translation"),
            (r"\Sense{x. \Example{Oe.}{``Forgive me.''}{b-x}[may I have forgiveness]}", "whole translation"),
        ):
            with self.subTest(body=body):
                messages = example_errors(body)
                self.assertEqual(len(messages), 1, messages)
                self.assertIn(wanted, messages[0])

    def test_the_period_of_an_italic_phrase_after_its_brace(self) -> None:
        for body, errors in (
            (r"\Sense{\emph{to form the trial of a n.}, three.}", 0),
            (r"\Sense{\emph{to turn adj.s into abstract n.s}.}", 0),
            (r"\Sense{\emph{to make s.o. do s.t.}}", 0),
            (r"\Sense{\emph{used loosely for the spawn of s.t. bigger}.}", 0),
            (r"\Sense{\emph{used loosely for the spawn of s.t. bigger.}}", 1),
            (r"\Sense{\emph{to turn adj.s into abstract n.s.}}", 1),
        ):
            with self.subTest(body=body):
                messages = [m for m in example_errors(body) if "brace" in m]
                self.assertEqual(len(messages), errors, messages)

    def test_notes_in_a_translation_as_ruled(self) -> None:
        for body, errors in (
            (r"\Example{Oe.}{Get going \Note{endearing}!}{b-x}", 0),
            (r"\Example{Oe.}{only those [vegetables] that are bitter.}{b-x}", 0),
            (r"\Example{Oe.}{I wish she were here. (But I know she's not.)}{b-x}", 0),
            (r"\Example{Oe.}{Get going! \Note{endearing}}{b-x}", 1),
            (r"\Example{Oe.}{Bad result. \Note{x}.}{b-x}", 1),
            (r"\Example{Oe.}{How old are you? [formal and stiff]}{b-x}", 0),  # words: not told apart
            (r"\Example{Oe.}{You speak falsely [i.e. you are a liar].}{b-x}", 1),
            (r"\Example{Oe.}{bones [\emph{Julius Caesar}].}{b-x}", 1),
        ):
            with self.subTest(body=body):
                messages = [m for m in example_errors(body) if "note" in m]
                self.assertEqual(len(messages), errors, messages)

    def test_literal_readings_as_ruled_pass(self) -> None:
        for body in (
            r"\Sense{x. \Example{Oe.}{Step back!}{b-x}[move away you all]}",
            r"\Sense{x. \Example*{Oe.}{Step back!}[(like a) tapirus in the clouds]}",
            r"\Sense{x. \Example{Oe.}{Go.}[a]{b-x}[go to \N{Eywa}]}",
            r"\Sense{extreme shyness \Literally{(like) a touched helicoradian}.}",
            r"\Sense{x. \Example{Oe.}{I.}{b-x}[I myself]}",
            # a reading of a word inside the sentence stays there
            r"\Sense{x. \Example{Oe.}{He used a thousand \Literally{\on{512}} beads.}{b-x}}",
        ):
            with self.subTest(body=body):
                self.assertEqual(example_errors(body), [])

    def test_literal_readings_otherwise_are_errors(self) -> None:
        for body, wanted in (
            (r"\Sense{x. \Example{Oe.}{Step back! \Literally{move away}}{b-x}}", "argument"),
            (r"\Sense{x. \Example{Oe.}{Step back!}{b-x}[Move away]}", "lower case"),
            (r"\Sense{x. \Example{Oe.}{Step back!}{b-x}[``move away'']}", "quotes"),
            (r"\Sense{x. \Example{Oe.}{Step back!}{b-x}[move away!]}", "mark"),
            (r"\Sense{shyness \Literally{``a touched helicoradian''}.}", "quotes"),
        ):
            with self.subTest(body=body):
                messages = example_errors(body)
                self.assertEqual(len(messages), 1, messages)
                self.assertIn(wanted, messages[0])

    def test_navi_in_a_translation_may_be_upright_or_italic(self) -> None:
        # \N or \N* is the author's choice; the validator does not guess
        # from the words before it whether a word is named
        for body in (
            r"\Example{Oe.}{I want to eat \N{teylu}.}{b-x}",
            r"\Example{Oe.}{The word \N*{mì} changes it.}{b-x}",
            r"\Example{Oe.}{But as for pronunciation one says \N*{tìomumì}.}{b-x}",
            r"\Example{Oe.}{I want to eat \N*{teylu}.}{b-x}",
        ):
            with self.subTest(body=body):
                self.assertEqual(example_errors(body), [])

    def test_notes_stand_before_the_examples(self) -> None:
        for body, errors in (
            (r"\Sense{by \Note{also \N!{lisre}}. \Example{Oe.}{I.}{b-x}}", 0),
            (r"\Sense{x. \Example{Oe.}{I \Note{me}.}{b-x}}", 0),  # a note in a translation
            (r"\Sense{by. \Example{Oe.}{I.}{b-x} \Note{also \N!{lisre}}}", 1),
        ):
            with self.subTest(body=body):
                messages = [m for m in example_errors(body) if "before the examples" in m]
                self.assertEqual(len(messages), errors, messages)

    def test_the_translation_follows_the_navis_case(self) -> None:
        for body, errors in (
            (r"\Example{Oel pot ke spaw.}{I don't believe him.}{b-x}", 0),
            (r"\Example{na aysangek afkew}{like mighty trunks.}{b-x}", 0),
            (r"\Example{Payìl a lipx tskxeti ripx.}{\emph{persistent effort pays}.}{b-x}", 0),
            (r"\Example{sìlpey oe}{I hope.}{b-x}", 0),
            (r"\Example{Zama Lì'u Amip.}{\on{64} new words.}{b-x}", 0),
            (r"\Example{Ayutralur lu frrnesyul.}{the trees have buds.}{b-x}", 1),
            (r"\Example{zawr (a) mì na'rìng}{Old news.}{b-x}", 1),
            (r"\Example{oel pot ke spaw.}{I don't believe him.}{b-x}", 1),
        ):
            with self.subTest(body=body):
                messages = [m for m in example_errors(body) if "case" in m or "capital" in m]
                self.assertEqual(len(messages), errors, messages)

    def test_renderings_and_alternatives_as_ruled(self) -> None:
        for body, errors in (
            (r"\Example{Sweylu txo nga kivä. | Nga sweylu txo kivä.}{You should go.}{b-x}", 0),
            (r"\Example{Oe pähem kay/maw trrpxìvi amrr.}{I'll be there in five/ten minutes.}{b-x}", 0),
            (r"\Example{Sweylu txo nga kivä./Nga sweylu txo kivä.}{You should go.}{b-x}", 1),
            (r"\Example{Oe.}{I want to go. \emph{or} I'd like to go.}{b-x}", 1),
        ):
            with self.subTest(body=body):
                messages = [m for m in example_errors(body) if "|" in m or "or}" in m]
                self.assertEqual(len(messages), errors, messages)

    def test_a_tie_in_an_entry_is_an_error(self) -> None:
        for body, errors in (
            (r"\Sense{replace s.t.~with s.t. else.}", 1),
            (r"\Sense{x \Note{e.g.~\Spoken{ki}{ki}}.}", 1),
            (r"\Sense{x. \Example{trr lefpom}{good day (cf.~French).}{b-x}}", 1),
            (r"\Sense{replace s.t. with s.t. else.}", 0),
        ):
            with self.subTest(body=body):
                messages = [m for m in example_errors(body) if "tie" in m]
                self.assertEqual(len(messages), errors, messages)

    def test_an_ellipsis_written_otherwise_than_as_one_mark_is_an_error(self) -> None:
        messages = example_errors(r"\Use[idiom]{\Phrase{ken \ldots ken}{despite \ldots{} and}.}")
        self.assertEqual(len(messages), 2, messages)
        self.assertEqual(example_errors(r"\Use[idiom]{\Phrase{ken … ken}{despite … and}.}"), [])

    def test_one_sentence_twice_in_an_entry_or_form_is_an_error(self) -> None:
        self.assertEqual(
            example_errors(
                r"\Sense{\Example{Kaltxì.}{Hello.}{b-x}"
                r" \Example{Kaltxì ma tsmuke.}{Hello, sister.}{b-x}}"
                r" \Form{fì\cp{kxu}}{fì-}{\Sense{\Example{Kaltxì.}{Hello.}{b-x}}}"
                r" \Form{tsa\cp{kxu}}{tsa-}{\Sense{\Example{Kaltxì.}{Hello.}{b-x}}}"
            ),
            [],
        )
        for body in (
            r"\Sense{\Example{Kaltxì.}{Hello.}{b-x} \Use[x]{\Example{Kaltxì.}{Hello.}{b-x}}}",
            r"\Form{fì\cp{kxu}}{fì-}{\Sense{\Example{Kaltxì.}{Hello.}{b-x} \Example*{Kaltxì}{Hi.}}}",
        ):
            with self.subTest(body=body):
                messages = example_errors(body)
                self.assertEqual(len(messages), 1, messages)
                self.assertIn("twice", messages[0])

    def test_copies_of_one_sentence_that_differ_are_an_error(self) -> None:
        form = r" \Form{{{0}\cp{{kxu}}}}{{{0}-}}{{\Sense{{{1}}}}}"
        same = r"\Example{Kaltxì!}{Hi.}{b-x}"
        self.assertEqual(example_errors(form.format("fì", same) + form.format("tsa", same)), [])
        for other in (
            r"\Example{Kaltxì!}{Hello.}{b-x}",
            r"\Example{Kaltxì}{Hi.}{b-x}",
            r"\Example{Kaltxì!}{Hi.}{b-y}",
            r"\Example{Kaltxì!}{Hi.}{b-x}[hello]",
        ):
            with self.subTest(other=other):
                messages = example_errors(form.format("fì", same) + form.format("tsa", other))
                self.assertEqual(len(messages), 1, messages)
                self.assertIn("copies", messages[0])

    def test_example_without_its_word_is_an_error(self) -> None:
        def errors(body: str) -> list[str]:
            source = entry(body)
            macros = [macro for macro in walk(source, Path("t.tex"), 0, len(source)) if macro.complete]
            return [message for _, message in check_placement(macros)]

        for body in (
            r"\Sense{\Example{Kxu lu.}{It's harm.}{b-x}}",
            r"\Sense{\Example{Fìkxut ke new oe.}{I don't want this harm.}{b-x}}",
            r"\Sense{\Use[can be left out]{\Example{Lu.}{It is.}{b-x}}}",
            r"\Form{fì\cp{kxu}}{fì-}{\Sense{\Example{Lu kxu.}{It's harm.}{b-x}}}",
            r"\Sense{\Example{Kxu lu.}{It's harm.}{b-x} \Note{\B{kxu} left out} \Example{Lu.}{It is.}{b-x}}",
            r"\Sense{\Use[after the clause, as \B{a fì'ul}]{\Example{Lu a fì'ul.}{It is.}{b-x}}}",
            r"\Sense{\Example{Lu.}{It is \Note{\N!{kxu} left out}.}{b-x}}",
            r"\Reef{gu} \Sense{\Example{Gu lu.}{It's harm.}{b-x}}",
        ):
            with self.subTest(body=body):
                self.assertEqual(errors(body), [])
        for body in (
            r"\Sense{\Example{Kaltxì.}{Hello.}{b-x}}",
            r"\Sense{\Example{Kaltxì.}{It is left out.}{b-x}}",
            r"\Sense{\Use[can be left out]{\Example{Lu.}{It is.}{b-x}} \Example{Kaltxì.}{Hello.}{b-x}}",
        ):
            with self.subTest(body=body):
                messages = errors(body)
                self.assertEqual(len(messages), 1, messages)
                self.assertIn("'kxu'", messages[0])

    def test_cut_translated_otherwise_than_its_whole_is_an_error(self) -> None:
        def errors(whole: str, cut: str = "I'm very good.", key: str = "b-x") -> list[str]:
            source = entry(
                r"\Form{fì\cp{kxu}}{fì-}{\Sense{\Example{Oe lu sìltsan nìtxan.}{" + cut + "}{" + key + "}}}"
                r" \Form{tsa\cp{kxu}}{tsa-}{\Sense{\Example{Oe lu sìltsan nìtxan, ma tsmukan.}{" + whole + "}{b-x}}}"
            )
            macros = [macro for macro in walk(source, Path("t.tex"), 0, len(source)) if macro.complete]
            return [message for _, message in check_cuts(macros)]

        self.assertEqual(errors("I'm very good, brother."), [])
        messages = errors("I'm fine, brother.")
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("'oe lu sìltsan nìtxan'", messages[0])
        # another source's sentence is no cut
        self.assertEqual(errors("I'm fine, brother.", key="b-y"), [])
        # quotation marks are no words of the translation
        self.assertEqual(errors("I'm ``very good, brother.''", cut="I'm ``very good.''"), [])
        # a meaning in \emph is no translation of the words, as the cut or as the whole
        self.assertEqual(errors("I'm fine, brother.", cut=r"\emph{said of \N{oneself}} \Note{coll.}."), [])
        self.assertEqual(errors(r"\emph{said to a brother}."), [])

    def test_empty_field_is_an_error(self) -> None:
        for body in (r"\Example{ }{Hello.}{b-x}", r"\Example*{Kaltxì.}{}"):
            with self.subTest(body=body):
                messages = example_errors(body)
                self.assertEqual(len(messages), 1)
                self.assertIn("empty", messages[0])

    def test_link_in_an_entry_is_an_error(self) -> None:
        for body, name in (
            (r"\B{Kaltxì.} Hello. \LINK{https://x/}{b}", "\\LINK"),
            (r"\B{Kaltxì.} Hello. {\color{blue}\href{https://x/}{\textsc{b}}}", "\\href"),
        ):
            with self.subTest(body=body):
                messages = example_errors(body)
                self.assertEqual(len(messages), 1)
                self.assertIn(name, messages[0])

    def test_hand_joined_renderings_are_an_error(self) -> None:
        for body in (
            r"\Example{Oe new kivä. \emph{or} Oel new futa kivä.}{I want to go.}{b-x}",
            r"\Example{Oe new kivä.\slash Oel new futa kivä.}{I want to go.}{b-x}",
            r"\Example{Oe new kivä. \B{Oel new futa kivä.}}{I want to go.}{b-x}",
        ):
            with self.subTest(body=body):
                self.assertEqual(len(example_errors(body)), 1)

    def test_slash_in_the_english_is_an_error(self) -> None:
        for body in (
            r"\Example{Kaltxì.}{Hi\slash Hello.}{b-x}",
            r"\Example{Kaltxì.}{Hello.}{b-x}[hi\slash hello]",
        ):
            with self.subTest(body=body):
                messages = example_errors(body)
                self.assertEqual(len(messages), 1)
                self.assertIn("/", messages[0])

    def test_hand_written_literal_is_an_error(self) -> None:
        for body in (
            r"\Example{Kaltxì.}{Hello. [lit.: hi]}{b-x}",
            r"\emph{n.} sentence, \emph{lit.}: word thread.",
            r"\emph{n.} a thousand (lit. 512) beads",
            r"\emph{n.} sail [lit: wind cloth]",
            r"\emph{n.} sail [Lit.: wind cloth]",
        ):
            with self.subTest(body=body):
                messages = example_errors(body)
                self.assertEqual(len(messages), 1)
                self.assertIn("\\Literally", messages[0])

    def test_topic_naming_the_case_is_an_error(self) -> None:
        for body in (
            r"\emph{vin.} wait for (\emph{with the topic}).",
            r"\emph{vin.} be afraid (\emph{with the topic} of).",
            r"\emph{vin.} feel empathy (for, \emph{or the topic}).",
            r"\emph{vin.} agree (\emph{with the thing agreed upon in the topic}).",
            r"\emph{vin.} admit. \Use[with the topic]{\Example{Po.}{He.}{b-x}}",
            r"\emph{suf.} \emph{to mark the topic case of a n.}",
            r"\emph{conj.} that (\emph{to introduce a topic subordinate clause})",
            r"from. \Derivatives{\Derivative{furia}[fu\-ri\-a]{that (\emph{topic})}}",
            r"\emph{adj.} worthy (With the Topic).",
        ):
            with self.subTest(body=body):
                messages = example_errors(body)
                self.assertEqual(len(messages), 1)
                self.assertIn("topical", messages[0])

    def test_topic_as_the_english_word_passes(self) -> None:
        for body in (
            r"\emph{vin.} wait for (\emph{with the topical}).",
            r"\emph{conj.} that (\emph{to introduce a topical subordinate clause})",
            r"\emph{n.} matter (subject), topic.",
            r"\emph{n.} word. \Example{Po.}{We thank you for your teachings about these topics.}{b-x}",
            r"\emph{n.} word. \Example{Po.}{I am interested in the topic.}{b-x}",
            r"\emph{n.} word. \Example*{Po.}{Hi.}[with the topic]",
        ):
            with self.subTest(body=body):
                self.assertEqual(example_errors(body), [])

    def test_navi_word_ending_in_lit_passes(self) -> None:
        self.assertEqual(
            example_errors(r"\Example{Fmi mi\-vak\-to pa'\-lit!}{Try.}{b-x} \B{Stxe\-lit.}"),
            [],
        )


ENTRIES = r"""
\Headword{\B{'en}}{\Pronunciation{PEn} \Variant[dual]{men}{} \Variant[trial]{pxen}{} \Grammar{n.} guess.}
\Headword{\B{pxen}}{\Pronunciation{p'En} \Grammar{vtr.} turn.}
\Headword{\B{\cp{tsa}'u}}{\Pronunciation{"tsa.Pu} \Variant[short pl., agent.]{sal}{\Pronunciation{sal}} \Grammar{n.} that.}
\Headword{\B{tseng}}{\Pronunciation{tsEN} \Variant{\cp{tse}nge}{\Pronunciation{"tsE.NE}} \Grammar{n.} place.}
\Headword{\B{tsatseng}}{\Pronunciation{"tsa.tsEN} \Variant{tsa\cp{tseng}}{\Pronunciation{tsa."tsEN}} \Grammar{adv.} there.}
"""


def variant_errors(*extra: str, entries: str = ENTRIES) -> list[str]:
    source = entries + "\n".join(extra)
    macros = [
        macro
        for macro in walk(source, Path("t.tex"), 0, len(source))
        if macro.complete
    ]
    return [message for _, message in check_variants(macros)]


def redirects_of(*entries: str) -> set[tuple[str, str, str]]:
    """The redirects the build generates over these entries: each spelling,
    the anchor it names and its labels."""
    source = "\n".join(entries)
    macros = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.complete]
    return {
        (derived_anchor(redirect.display), redirect.target, redirect.labels)
        for redirect in generated_redirects(macros)
    }


SHORT_PLURAL_ENTRIES = ENTRIES + r"""
\Headword{\B{\cp{ku}ru}}{\Pronunciation{"ku.Ru} \Grammar{n.} queue.}
\Headword{\B{\cp{hu}ru}}{\Pronunciation{"hu.Ru} \Grammar{n.} pot.}
"""


class VariantTests(unittest.TestCase):
    def test_declared_variants_pass(self) -> None:
        self.assertEqual(variant_errors(), [])

    def test_variants_get_their_redirects_with_the_labels_they_print(self) -> None:
        # tsatseng is spelled like its headword; tsenga stands between tseng
        # and tsenge, which would else stand right beside it
        self.assertEqual(
            redirects_of(ENTRIES, r"\Headword{\B{tsenga}}{\Pronunciation{x} \Grammar{n.} x.}"),
            {
                ("men", "'en", "dual"), ("pxen", "'en", "trial"),
                ("sal", "tsa'u", "short pl., agent."), ("tsenge", "tseng", ""),
            },
        )

    def test_short_plural_spelled_like_a_headword_gets_its_redirect(self) -> None:
        self.assertIn(("huru", "kuru", "short pl."), redirects_of(SHORT_PLURAL_ENTRIES))

    def test_a_time_noun_has_a_short_plural(self) -> None:
        entries = SHORT_PLURAL_ENTRIES.replace(
            r'\Pronunciation{"ku.Ru} \Grammar{n.}', r'\Pronunciation{"ku.Ru} \Grammar{time n., adv.}'
        )
        self.assertNotEqual(entries, SHORT_PLURAL_ENTRIES)
        self.assertIn(("huru", "kuru", "short pl."), redirects_of(entries))

    def test_plural_with_optional_ay_is_an_error(self) -> None:
        entries = ENTRIES.replace(
            r"\Variant[short pl., agent.]{sal}{\Pronunciation{sal}}",
            r"""\Variant[pl.]{(ay)\cp{sa}'u}{\Pronunciation{aj."sa.Pu} \Pronunciation{"sa.Pu}}"""
            r" \Variant[short pl., agent.]{sal}{\Pronunciation{sal}}",
        )
        messages = variant_errors(entries=entries)
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("short pl.", messages[0])

    def test_short_plural_spelled_like_a_form_or_an_affix_gets_its_redirect(self) -> None:
        entries = ENTRIES + r"""
\Headword{\B{\cp{kxa}ra}}{\Pronunciation{"k'a.Ra} \Grammar{n.} x.}
\Headword{\B{\cp{ka}ru}}{\Pronunciation{"ka.Ru} \Grammar{vtr.} y.
  \Form{\cp{ka}ra}{-a}{\Pronunciation{"ka.Ra} \Grammar{adj.} \Sense{z.}}}
\Headword{\B{txi}}{\Pronunciation{t'i} \Grammar{n.} x.}
\Headword{\B{-ti}}{\Pronunciation{.ti} \Grammar{suf.} y.}
"""
        found = redirects_of(entries)
        self.assertIn(("kara", "kxara", "short pl."), found)
        self.assertIn(("ti", "txi", "short pl."), found)

    def test_short_plural_given_as_a_variant_is_redirected_once(self) -> None:
        variant = r"\Variant[short pl.]{\cp{hu}ru}{}"
        source = SHORT_PLURAL_ENTRIES.replace(
            r'\Pronunciation{"ku.Ru} \Grammar{n.}', r'\Pronunciation{"ku.Ru} ' + variant + r" \Grammar{n.}"
        )
        macros = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.complete]
        found = [
            (redirect.kind, redirect.labels) for redirect in generated_redirects(macros)
            if derived_anchor(redirect.display) == "huru"
        ]
        self.assertEqual(found, [("variant", "short pl.")])

    def test_nouns_that_do_not_lenite_or_are_no_count_nouns_get_no_short_plural(self) -> None:
        # 'll does not lenite; a name and an uncountable noun take no plural
        entries = ENTRIES + r"""
\Headword{\B{\cp{'ll}ngo}}{\Pronunciation{"Pll.No} \Grammar{n.} x.}
\Headword{\B{\cp{ll}ngo}}{\Pronunciation{"ll.No} \Grammar{adj.} y.}
\Headword{\B{\cp{Txa}ra}}{\Pronunciation{"t'a.Ra} \Grammar{n.} \Category{male name}}
\Headword{\B{\cp{pa}ra}}{\Pronunciation{"pa.Ra} \Grammar{uncountable n.} y.}
\Headword{\B{\cp{ta}ra}}{\Pronunciation{"ta.Ra} \Grammar{vtr.} y.}
\Headword{\B{\cp{fa}ra}}{\Pronunciation{"fa.Ra} \Grammar{vtr.} y.}
"""
        self.assertFalse([r for r in redirects_of(entries) if r[2] == "short pl."])

    def test_variant_outside_an_entry_is_an_error(self) -> None:
        messages = variant_errors(
            r"\Variant{tsenge}{}",
            r"\Sense{fil \Variant{fìl}{}}",
        )
        self.assertEqual(len(messages), 2)
        self.assertTrue(all("entry" in message for message in messages))

    def test_variant_body_holding_more_than_pronunciations_is_an_error(self) -> None:
        for body in (r"\Pronunciation{t} \Grammar{n.}", r"\I{t}", "guess"):
            with self.subTest(body=body):
                messages = variant_errors(
                    entries=r"\Headword{\B{tseng}}{\Pronunciation{t} \Variant{tseng}{"
                    + body
                    + r"} \Grammar{n.} place.}",
                )
                self.assertIn("\\Pronunciation", "".join(messages))

    def test_variant_body_with_dialect_form_passes(self) -> None:
        self.assertEqual(
            variant_errors(
                entries=r"\Headword{\B{tseng}}{\Pronunciation{t} \Variant{tseng}{"
                r"\Pronunciation{tE} \Reef[t]{tsèng}} \Grammar{n.} place.}",
            ),
            [],
        )

    def test_empty_variant_word_is_an_error(self) -> None:
        messages = variant_errors(
            entries=r"\Headword{\B{tseng}}{\Pronunciation{t} \Variant{ }{} \Grammar{n.} place.}",
        )
        self.assertEqual(len(messages), 1)
        self.assertIn("empty", messages[0])

    def test_regular_number_form_is_an_error(self) -> None:
        for label in ("dual", "trial", "pl.", "short pl.", "short pl., agent."):
            with self.subTest(label=label):
                messages = variant_errors(
                    entries=ENTRIES.replace(r"\Variant[dual]{men}", rf"\Variant*[{label}]{{men}}"),
                )
                self.assertEqual(len(messages), 1)
                self.assertIn("'men'", messages[0])
                self.assertIn("number form", messages[0])

    def test_regular_variant_printed_under_a_number_label_is_an_error(self) -> None:
        messages = variant_errors(
            entries=ENTRIES.replace(r"\Variant[trial]{pxen}{}", r"\Variant*{pxen}{}"),
        )
        self.assertEqual(len(messages), 1)
        self.assertIn("'pxen'", messages[0])
        self.assertIn("number form", messages[0])

    def test_regular_variant_gets_no_redirect(self) -> None:
        entries = ENTRIES.replace(r"\Variant[dual]{men}", r"\Variant*[dat.]{men}")
        self.assertEqual(variant_errors(entries=entries), [])
        self.assertFalse([r for r in redirects_of(entries) if r[0] == "men"])

    def test_regular_variant_label_off_the_list_is_an_error(self) -> None:
        messages = variant_errors(
            entries=ENTRIES.replace(r"\Variant[dual]{men}", r"\Variant*[duel]{men}"),
        )
        self.assertEqual(len(messages), 1)
        self.assertIn("'duel'", messages[0])

    def test_variant_spelled_like_its_headword_gets_no_redirect_one_like_another_does(self) -> None:
        # tsa\cp{tseng} spells its headword, pxen another
        found = {spelling for spelling, _, _ in redirects_of(ENTRIES)}
        self.assertNotIn("tsatseng", found)
        self.assertIn("pxen", found)

    OR_AFTER_LABEL = (
        r"\Headword{\B{tute}}{\Pronunciation{t} \Variant*[dat.]{mesute}{} "
        r"\Variant{meste}{} \Variant*[top.]{pxesute}{} \Grammar{n.} person.}"
    )
    # a headword between tute and its variants, so that they keep their redirects
    MEMBER = r"\Headword{\B{kem}}{\Pronunciation{kEm} \Grammar{n.} deed.}"

    def test_or_variant_takes_the_label_of_the_labelled_variant_before_it(self) -> None:
        self.assertEqual(variant_errors(entries=self.OR_AFTER_LABEL), [])
        self.assertIn(("meste", "tute", "dat."), redirects_of(self.OR_AFTER_LABEL, self.MEMBER))

    def test_or_variant_takes_no_label_across_other_text(self) -> None:
        entries = self.OR_AFTER_LABEL.replace(r" \Variant{meste}", r" \Grammar{n.} \Variant{meste}")
        self.assertIn(("meste", "tute", ""), redirects_of(entries, self.MEMBER))

    def test_or_variant_takes_no_label_from_a_colloquial_one(self) -> None:
        entries = r"\Headword{\B{omum}}{\Pronunciation{t} \Variant[coll.]{kemum}{} \Variant{komum}{} \Grammar{vtr.} know.}"
        self.assertEqual(variant_errors(entries=entries), [])
        self.assertLessEqual(
            {("kemum", "omum", "coll."), ("komum", "omum", "")}, redirects_of(entries, self.MEMBER)
        )

    def test_label_off_the_list_is_an_error(self) -> None:
        messages = variant_errors(entries=ENTRIES.replace("[dual]", "[duel]"))
        self.assertEqual(len(messages), 1)
        self.assertIn("'duel'", messages[0])

    def test_labels_out_of_order_are_an_error(self) -> None:
        messages = variant_errors(entries=ENTRIES.replace("[short pl., agent.]", "[agent., short pl.]"))
        self.assertEqual(len(messages), 1)
        self.assertIn("order", messages[0])

    def test_variant_pronounced_like_its_head_takes_no_pronunciation(self) -> None:
        tute = (
            r'\Headword{\cp{tu}te}{\Pronunciation{"tu.tE} \Variant{\cp{tu}té}{BODY} \Grammar{n.} \Sense{x.}'
            r' \Form{\cp{tu}tepe}{-pe}{\Pronunciation{"tu.tE.pE} \Variant{\cp{tu}tépe}{FORM} \Grammar{n.}}}'
        )
        for body, form, wanted in (
            (r'\Pronunciation{"tu.tE}', "", 1),
            ("", r'\Pronunciation{"tu.tE.pE}', 1),
            ("", "", 0),
            (r'\Pronunciation{tu."tE}', r'\Pronunciation{tu."tE.pE}', 0),
        ):
            with self.subTest(body=body, form=form):
                messages = variant_errors(entries=ENTRIES + tute.replace("BODY", body).replace("FORM", form))
                self.assertEqual(len(messages), wanted, messages)
                if wanted:
                    self.assertIn("pronounced like its head", messages[0])

    def test_sibling_variants_stand_in_case_order(self) -> None:
        def run(*labels: str) -> list[str]:
            words = ("sal", "sat", "sar", "sey", "sari")
            variants = " ".join(rf"\Variant[{label}]{{{word}}}{{}}" for label, word in zip(labels, words))
            entries = ENTRIES.replace(r"\Variant[short pl., agent.]{sal}{\Pronunciation{sal}}", variants)
            return variant_errors(entries=entries)

        self.assertEqual(run("short pl., agent.", "short pl., dat.", "short pl., pat.", "short pl., top."), [])
        messages = run("short pl., agent.", "short pl., pat.", "short pl., dat.")
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("'dat.'", messages[0])
        self.assertIn("case order", messages[0])
        # a variant of other labels starts a run of its own
        self.assertEqual(run("short pl., pat.", "pl., agent.", "pl., dat."), [])
        self.assertEqual(run("short, agent.", "short, pat.", "short, pat.", "short, top."), [])

    def test_variant_label_missing_from_the_abbreviations_is_an_error(self) -> None:
        messages = check_abbreviations(set(ALL_LABELS) - {"dual", "perf"}, set(ALL_SIGNS))
        self.assertEqual(len(messages), 2)

    def test_sign_missing_from_the_abbreviations_is_an_error(self) -> None:
        # the relation lists' symbols, a form's, lenition's and lit.
        messages = check_abbreviations(set(ALL_LABELS), set(ALL_SIGNS) - {"<", "=", r"$\triangleright$", "lit."})
        self.assertEqual(len(messages), 4, messages)
        self.assertTrue(any(r"\Etymology" in message for message in messages))
        self.assertTrue(any("lit." in message for message in messages))


# futa and its colloquial fta, spelled like the headword fta
FUTA = (
    r"""\Headword{\B{\cp{fu}ta}}{\Pronunciation{"fu.ta} \Variant[coll.]{fta}{\Pronunciation{fta}} \Grammar{conj.} that.}"""
    "\n"
    r"""\Headword{\B{fta}}{\Pronunciation{fta} \Grammar{vtr.} pass.}"""
)


class HomographVariantTests(unittest.TestCase):
    """A variant spelled like another headword is redirected; one that is
    that headword's own word is a \\Variant*, without."""

    def test_variant_spelled_like_another_headword_is_redirected(self) -> None:
        self.assertEqual(variant_errors(entries=FUTA), [])
        self.assertIn(("fta", "futa", "coll."), redirects_of(FUTA))

    def test_variant_spelled_like_another_headword_is_redirected_whatever_its_uses(self) -> None:
        uses = FUTA.replace(r"\Grammar{vtr.} pass.}", r"\Grammar{vtr.} \Sense{\Use[coll.]{dare.} \Use[b]{pass.}}}")
        self.assertIn(("fta", "futa", "coll."), redirects_of(uses))

    def test_starred_variant_spelled_like_another_headword_is_not(self) -> None:
        starred = FUTA.replace(r"\Variant[coll.]", r"\Variant*[coll.]")
        self.assertEqual(variant_errors(entries=starred), [])
        self.assertNotIn(("fta", "futa", "coll."), redirects_of(starred))

    def test_variant_spelled_like_its_own_headword_is_not_redirected(self) -> None:
        self.assertNotIn(("tsatseng", "tsatseng", ""), redirects_of(ENTRIES))

    def test_plus_is_read_and_is_an_error(self) -> None:
        macro = next(walk(r"\Variant+[coll.]{fta}{}", Path("t.tex"), 0, 22))
        self.assertEqual((macro.name, macro.plus, macro.option), ("Variant", True, "coll."))
        messages = variant_errors(entries=FUTA.replace(r"\Variant[coll.]", r"\Variant+[coll.]"))
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("drop the +", messages[0])


# 'en declares the trial pxen, spelled like the headword pxen
DECLARED = ENTRIES.replace(r"\Variant[trial]{pxen}{} \Grammar{n.}", r"\Redirects[trial]{pxen} \Grammar{n.}")


class DeclaredRedirectTests(unittest.TestCase):
    """\\Redirects[labels]{display} in a head: one more redirect to the entry."""

    def test_redirects_reads_its_labels_and_display(self) -> None:
        source = r"\Redirects[trial]{pxen}"
        macros = list(walk(source, Path("t.tex"), 0, len(source)))
        self.assertEqual([macro.name for macro in macros], ["Redirects"])
        self.assertEqual((macros[0].option, macros[0].arguments[0].text), ("trial", "pxen"))
        self.assertTrue(macros[0].complete)

    def test_declared_redirect_passes_and_is_generated(self) -> None:
        self.assertEqual(variant_errors(entries=DECLARED), [])
        self.assertIn(("pxen", "'en", "trial"), redirects_of(DECLARED))

    def test_declared_redirect_of_the_own_headword_is_an_error(self) -> None:
        messages = variant_errors(entries=DECLARED.replace(r"\Redirects[trial]{pxen}", r"\Redirects{'en}"))
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("own headword", messages[0])

    def test_declared_redirect_the_build_makes_anyway_is_an_error(self) -> None:
        for entries in (
            # men, a variant with its own redirect
            DECLARED.replace(r"\Redirects[trial]{pxen}", r"\Redirects[dual]{men}"),
            # huru, kuru's short plural
            SHORT_PLURAL_ENTRIES.replace(
                r'\Pronunciation{"ku.Ru} \Grammar{n.}', r'\Pronunciation{"ku.Ru} \Redirects[short pl.]{\cp{hu}ru} \Grammar{n.}'
            ),
        ):
            with self.subTest(entries=entries):
                messages = variant_errors(entries=entries)
                self.assertEqual(len(messages), 1, messages)
                self.assertIn("makes this redirect itself", messages[0])

    def test_declared_redirect_of_a_form_the_build_makes_anyway_is_an_error(self) -> None:
        # pamrel stands between pam and pamtsyìp, which keeps its redirect
        source = PAMREL + "\n" + pam(
            form(r"\cp{pam}tsyìp"),
            head=r"\Pronunciation{pam} \Redirects{\cp{pam}tsyìp} \Grammar{n.} \Sense{sound.}",
        )
        messages = [m for m in variant_errors(entries=TSYIP + source) if "\\Redirects" in m]
        self.assertTrue(messages)
        self.assertTrue(all("makes this redirect itself" in m for m in messages), messages)

    def test_declared_short_plural_under_other_labels_passes(self) -> None:
        entries = SHORT_PLURAL_ENTRIES.replace(
            r'\Pronunciation{"ku.Ru} \Grammar{n.}', r'\Pronunciation{"ku.Ru} \Redirects[coll.]{\cp{hu}ru} \Grammar{n.}'
        )
        self.assertEqual(variant_errors(entries=entries), [])

    def test_declared_redirect_label_off_the_list_is_an_error(self) -> None:
        messages = variant_errors(entries=DECLARED.replace("[trial]{pxen}", "[triel]{pxen}"))
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("'triel'", messages[0])

    def test_declared_redirect_outside_an_entry_is_an_error(self) -> None:
        messages = variant_errors(r"\Redirects{pxen}")
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("inside an entry", messages[0])

    def test_declared_redirect_after_the_word_type_is_an_error(self) -> None:
        source = r"\Headword{'en}{\Pronunciation{PEn} \Grammar{n.} \Redirects[trial]{pxen} \Sense{guess.}}"
        macros = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.complete]
        messages = [message for _, message in check_head_layout(macros)]
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("\\Redirects after the head's \\Grammar", messages[0])


class HandRedirectTests(unittest.TestCase):
    def test_redirect_in_a_letter_is_an_error(self) -> None:
        for source in (
            r"\begin{Chapter}{F}{F}" "\n" r"\Redirect[short pl.]{pil}[fil]" "\n" r"\end{Chapter}",
            r"\Redirect{fil}" "\n" r"\begin{Chapter}{F}{F}\end{Chapter}",
        ):
            with self.subTest(source=source):
                messages = [m for _, m in check_hand_markup(Path("14_f.tex"), source)]
                self.assertEqual(len(messages), 1, messages)
                self.assertIn("redirects are generated", messages[0])

    def test_redirects_and_redirect_outside_a_letter_pass(self) -> None:
        self.assertEqual(
            [m for _, m in check_hand_markup(Path("14_f.tex"), r"\begin{Chapter}{F}{F}\Redirects{pil}\end{Chapter}")], []
        )
        self.assertEqual([m for _, m in check_hand_markup(Path("00_dict.tex"), r"\Redirect{fil}")], [])


TSYIP = r"""\Headword{\B{\mbox{-tsyìp}}}{\Pronunciation{.tsjIp} \Grammar{suf.} \Sense{diminutive.}}
"""


def form_errors(*entries: str) -> list[str]:
    """Every check a \\Form takes part in, over the -tsyìp entry and these."""
    source = TSYIP + "\n".join(entries)
    macros = [
        macro
        for macro in walk(source, Path("t.tex"), 0, len(source))
        if macro.complete
    ]
    found = []
    for check in (check_heads, check_parts, check_labels, check_relations, check_forms):
        found += [message for _, message in check(macros)]
    found += [message for _, message in check_lists(macros)]
    return found


def pam(body: str = "", head: str = r"\Pronunciation{pam} \Grammar{n.} \Sense{sound.}") -> str:
    return r"\Headword{\B{pam}}{" + head + " " + body + "}"


def form(display: str = "pamtsyìp", body: str = r"""\Pronunciation{"pam.tsjIp} \Grammar{n.} \Sense{small sound.}""",
         affixes: str = r"\N![-tsyìp]{\mbox{-tsyìp}}") -> str:
    return rf"\Form{{{display}}}{{{affixes}}}{{{body}}}"


class FormTests(unittest.TestCase):
    def test_form_with_pronunciation_word_type_examples_and_use_passes(self) -> None:
        body = (
            r"""\Pronunciation{"pam.tsjIp} \Grammar{n.} \Category{fauna} \Sense{small sound."""
            r" \Example*{Pamtsyìp.}{A little sound.} \Use[proverb]{\Example*{x}{y}}}"
            r" \SeeAlso{\N![-tsyìp]{\mbox{-tsyìp}}}"
        )
        self.assertEqual(form_errors(pam(form(body=body))), [])

    def test_form_pronunciation_does_not_count_for_the_headword(self) -> None:
        messages = form_errors(pam(form(), head=r"\Grammar{n.} sound."))
        self.assertTrue(any("'pam' has no \\Pronunciation" in m for m in messages))

    def test_form_without_pronunciation_or_word_type_is_an_error(self) -> None:
        for body, missing in (
            (r"\Grammar{n.} \Sense{small sound.}", "\\Pronunciation"),
            (r"""\Pronunciation{"pam.tsjIp} \Sense{small sound.}""", "\\Grammar"),
            (r"""\Pronunciation{"pam.tsjIp}""", "has no \\Grammar"),
            (r"""\Grammar{n.} \Pronunciation{"pam.tsjIp} \Sense{small sound.}""", "\\Grammar before"),
        ):
            with self.subTest(missing=missing):
                messages = form_errors(pam(form(body=body)))
                self.assertEqual(len(messages), 1, messages)
                self.assertIn("pamtsyìp", messages[0])
                self.assertIn(missing, messages[0])

    def test_form_outside_an_entry_body_is_an_error(self) -> None:
        messages = form_errors(pam(r"\Use[x]{" + form() + "}"))
        self.assertTrue(any("\\Form must stand in" in m for m in messages), messages)

    def test_etymology_or_derivatives_in_a_form_is_an_error(self) -> None:
        body = r"""\Pronunciation{"pam.tsjIp} \Grammar{n.} small. \Etymology{\N![pam]{pam}}"""
        messages = form_errors(pam(form(body=body)))
        self.assertTrue(any("belongs to the whole headword" in m for m in messages), messages)

    def test_use_in_a_form_is_an_error(self) -> None:
        body = r"""\Pronunciation{"pam.tsjIp} \Grammar{n.} small. \Use[x]{y.} \Use[z]{w.}"""
        messages = form_errors(pam(form(body=body)))
        self.assertTrue(any("\\Use must stand in" in m for m in messages), messages)

    def test_affixes_must_be_references_to_affix_entries(self) -> None:
        for affixes in ("", r"\N![pam]{pam}", r"tsyìp"):
            with self.subTest(affixes=affixes):
                messages = form_errors(pam(form(affixes=affixes)))
                self.assertEqual(len(messages), 1, messages)
                self.assertIn("affix", messages[0])

    # ma + 'itan: a form built with a word, not an affix
    ITAN = r"""\Headword{\B{'itan}}{\Pronunciation{"Pi.tan} \Grammar{n.} \Sense{son.} %s}"""

    def ma(self, affixes: str = r"\N!['itan]{'itan}") -> str:
        return (
            r"\Headword{\B{ma}}{\Pronunciation{ma} \Grammar{part.} \Sense{vocative.} "
            + form("maitan", body=r"""\Pronunciation{ma."i.tan} \Grammar{ph.} \Sense{my son.}""", affixes=affixes)
            + "}"
        )

    def test_form_built_with_another_headword_passes_when_it_lists_the_form(self) -> None:
        itan = self.ITAN % r"\Derivatives{\Derivative{maitan}[maitan]{my son}}"
        self.assertEqual(form_errors(self.ma(), itan), [])

    def test_word_in_a_form_needs_the_form_under_its_derivatives(self) -> None:
        messages = form_errors(self.ma(), self.ITAN % "")
        self.assertTrue(any("'itan" in m and "Derivatives" in m for m in messages), messages)

    def test_derivative_may_name_a_form_and_is_sorted_by_its_word(self) -> None:
        def derivative_errors(items: str) -> list[str]:
            source = self.ma() + "\n" + self.ITAN % (r"\Derivatives{" + items + "}")
            source += "\n" + r"\Headword{\B{'itanay}}{\Pronunciation{x} \Grammar{n.} x.}"
            macros = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.complete]
            return [message for _, message in check_derivatives(macros, headword_keys(macros))]

        maitan = r"\Derivative{maitan}[maitan]{my son}"
        itanay = r"\Derivative{'itanay}['itanay]{x}"
        self.assertEqual(derivative_errors(itanay + maitan), [])
        messages = derivative_errors(maitan + itanay)
        self.assertTrue(any("out of order" in m for m in messages), messages)

    def test_form_naming_its_own_headword_in_its_affixes_is_an_error(self) -> None:
        messages = form_errors(self.ma(r"\N![ma]{ma}"))
        self.assertTrue(any("own headword" in m for m in messages), messages)

    def test_form_anchor_is_a_target_in_its_entry(self) -> None:
        self.assertEqual(
            form_errors(
                pam(form() + r" \Derivatives{\Derivative{fpamtsyìp}[fpamtsyìp]{x}}"),
                r"\Headword{\B{fpamtsyìp}}{\Pronunciation{fpam} \Grammar{n.} \Sense{x.}"
                r" \Etymology{f-, pamtsyìp}}",
                r"\Headword{\B{\mbox{f-}}}{\Pronunciation{f} \Grammar{pref.} \Sense{x.}}",
            ),
            [],
        )

    def test_forms_come_after_the_uses_and_before_the_lists(self) -> None:
        for body in (
            form() + r" \Use[idiom]{x.}",
            r"\SeeAlso{\N![-tsyìp]{\mbox{-tsyìp}}} " + form(),
        ):
            with self.subTest(body=body):
                messages = form_errors(pam(body))
                self.assertTrue(any("\\Form" in m and "order" in m for m in messages), messages)

    def test_forms_in_grapheme_order_pass_and_out_of_order_are_an_error(self) -> None:
        a = form("pamtsyìp")
        b = form("pamyu", affixes=r"\N![-tsyìp]{\mbox{-tsyìp}}")
        self.assertEqual(form_errors(pam(a + " " + b)), [])
        messages = form_errors(pam(b + " " + a))
        self.assertTrue(any("'pamtsyìp'" in m and "order" in m for m in messages), messages)

    def test_form_spelled_like_a_headword_is_an_error(self) -> None:
        spelled = r"\Form{\cp{pam}tsyìp}{\N![-tsyìp]{x}}{\Pronunciation{pam} \Grammar{n.} \Sense{x.}}"
        self.assertEqual(form_errors(pam(spelled)), [])
        messages = form_errors(
            pam(spelled),
            r"\Headword{\B{pamtsyìp}}{\Pronunciation{pam} \Grammar{n.} \Sense{x.}}",
        )
        self.assertTrue(any("'pamtsyìp'" in m and "headword" in m for m in messages), messages)

    def test_form_word_type_does_not_make_its_headword_an_affix(self) -> None:
        body = r"""\Pronunciation{"pam.tsjIp} \Grammar{suf.} small."""
        source = TSYIP + pam(form(body=body))
        macros = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.complete]
        self.assertNotIn("pam", affix_entries(macros))

    SENSES = (
        r"""\Pronunciation{"pam.tsjIp}"""
        r" \Sense{\Grammar{n.} small sound. \Example*{x}{y}}"
        r" \Sense{\Grammar{adv.} softly. \Use[idiom]{\Example*{x}{y}} \Use[proverb]{\Example*{x}{y}}}"
    )

    def test_form_with_senses_passes(self) -> None:
        self.assertEqual(form_errors(pam(form(body=self.SENSES))), [])

    def test_form_sense_without_word_type_is_an_error(self) -> None:
        body = r"""\Pronunciation{"pam.tsjIp} \Sense{\Grammar{n.} small.} \Sense{softly.}"""
        messages = form_errors(pam(form(body=body)))
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("\\Sense has no \\Grammar", messages[0])

    def test_lone_sense_in_a_form_is_an_error(self) -> None:
        body = r"""\Pronunciation{"pam.tsjIp} \Sense{\Grammar{n.} small.}"""
        messages = form_errors(pam(form(body=body)))
        self.assertTrue(any("lone \\Sense" in m for m in messages), messages)

    def test_form_sense_word_type_does_not_count_for_the_headword(self) -> None:
        messages = form_errors(pam(form(body=self.SENSES), head=r"\Pronunciation{pam} sound."))
        self.assertTrue(any("'pam' has no \\Grammar" in m for m in messages), messages)

    def test_form_is_its_own_word_in_the_lists_kept_apart(self) -> None:
        # a See also to a form beside an Etymology to its headword names two words
        tsyey = (
            r"\Headword{\B{tsyey}}{\Pronunciation{tsjEj} \Grammar{n.} bite."
            r" \Form{tsyeytsyìp}{\N![-tsyìp]{x}}{\Pronunciation{tsjEj}"
            r" \Grammar{n.} tiny bite. \SeeAlso{\N![pamtsyìp]{x}}}"
            r" \SeeAlso{\N![pam]{pam}} \Derivatives{\Derivative{fpam}[fpam]{x}}}"
        )
        fpam = (
            r"\Headword{\B{fpam}}{\Pronunciation{fpam} \Grammar{n.} \Sense{x.}"
            r" \Etymology{\N![tsyey]{x} \N![pam]{pam}} \SeeAlso{\N![pamtsyìp]{x}}}"
        )
        messages = form_errors(
            pam(form() + r" \SeeAlso{\N![tsyey]{x}} \Derivatives{\Derivative{fpam}[fpam]{x}}"),
            tsyey, fpam,
        )
        self.assertFalse([m for m in messages if "stands in two" in m], messages)

    def test_variant_spelled_like_its_form_gets_no_redirect(self) -> None:
        body = (
            r"""\Pronunciation{"pam.tsjIp} \Variant{pam\cp{tsyìp}}{\Pronunciation{pam."tsjIp}}"""
            r" \Grammar{n.} small sound."
        )
        source = TSYIP + pam(rf"\Form{{\cp{{pam}}tsyìp}}{{\N![-tsyìp]{{x}}}}{{{body}}}") + "\n" + PAMREL
        macros = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.complete]
        self.assertEqual([message for _, message in check_variants(macros)], [])
        self.assertEqual(
            [(r.kind, r.target) for r in generated_redirects(macros)], [("form", "pamtsyìp")]
        )

    def test_infix_positions_in_a_form_count_its_own_pronunciation(self) -> None:
        body = r"""\Pronunciation{"z*Ej.ko} \Grammar{vtr.} \InfixPositions{1,1} \Sense{heal.}"""
        self.assertEqual(form_errors(pam(form(body=body))), [])


# a headword between pam and pamtsyìp (r before ts)
PAMREL = r"""\Headword{\B{\cp{pam}rel}}{\Pronunciation{"pam.REl} \Grammar{n.} \Sense{writing.}}"""
# pamtsyìp's head with its short variant pamtsìp
SHORT_FORM_BODY = (
    r"""\Pronunciation{"pam.tsjIp} \Variant[short]{pamtsìp}{\Pronunciation{pam.tsIp}}"""
    r" \Grammar{n.} small sound."
)


def form_redirects(*extra: str, body: str = "") -> set[tuple[str, str, str]]:
    """The redirects generated over pam with the form pamtsyìp, and these lines."""
    spelled = form(r"\cp{pam}tsyìp", body=body) if body else form(r"\cp{pam}tsyìp")
    return redirects_of(TSYIP + pam(spelled), *extra)


class FormRedirectTests(unittest.TestCase):
    def test_form_with_a_headword_between_gets_its_redirect(self) -> None:
        self.assertEqual(form_redirects(PAMREL), {("pamtsyìp", "pamtsyìp", "")})

    def test_headwords_naming_each_other_as_variants_is_an_error(self) -> None:
        krra = r"""\Headword{\B{\cp{krr}a}}{\Pronunciation{"krr.a} \Variant{a \cp{krr}}{\Pronunciation{a "krr}} \Grammar{conj.} \Sense{when.}}"""
        akrr = r"""\Headword{\B{a \cp{krr}}}{\Pronunciation{a "krr} \Variant{\cp{krr}a}{\Pronunciation{"krr.a}} \Grammar{conj.} \Sense{when.}}"""
        source = akrr + "\n" + krra
        macros = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.complete]
        messages = [message for _, message in check_variants(macros)]
        self.assertEqual(len([m for m in messages if "each other" in m]), 1, messages)

    def test_headword_naming_another_as_variant_one_way_passes(self) -> None:
        krra = r"""\Headword{\B{\cp{krr}a}}{\Pronunciation{"krr.a} \Variant{a \cp{krr}}{\Pronunciation{a "krr}} \Grammar{conj.} \Sense{when.}}"""
        akrr = r"""\Headword{\B{a \cp{krr}}}{\Pronunciation{a "krr} \Grammar{conj.} \Sense{when.}}"""
        source = akrr + "\n" + krra
        macros = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.complete]
        messages = [message for _, message in check_variants(macros)]
        self.assertFalse([m for m in messages if "each other" in m], messages)

    def test_form_beside_its_headword_gets_no_redirect(self) -> None:
        # nothing stands between pam and where pamtsyìp would go
        self.assertEqual(form_redirects(), set())

    def test_redirect_of_another_form_of_the_headword_does_not_stand_between(self) -> None:
        # pamrel, a form of pam too, has its redirect dropped beside pam as well
        pamrel_form = form(r"\cp{pam}rel", body=r"""\Pronunciation{"pam.REl} \Grammar{n.} \Sense{writing.}""")
        self.assertEqual(redirects_of(TSYIP + pam(pamrel_form + " " + form(r"\cp{pam}tsyìp"))), set())

    def test_form_of_another_letter_gets_its_redirect(self) -> None:
        # fìpam would stand in the f chapter, far from pam
        fipam = form(r"fì\cp{pam}", body=r"""\Pronunciation{fI."pam} \Grammar{n.} \Sense{this sound.}""",
                     affixes=r"\N![-tsyìp]{\mbox{-tsyìp}}")
        self.assertEqual(redirects_of(TSYIP + pam(fipam)), {("fìpam", "fìpam", "")})

    def test_headwords_and_redirects_sort_across_files(self) -> None:
        # pamrel, in another file, stands between pam and pamtsyìp all the same
        macros = [
            m
            for path, text in ((Path("p.tex"), TSYIP + pam(form(r"\cp{pam}tsyìp"))), (Path("q.tex"), PAMREL))
            for m in walk(text, path, 0, len(text))
            if m.complete
        ]
        self.assertEqual([derived_anchor(r.display) for r in generated_redirects(macros)], ["pamtsyìp"])

    def test_variant_in_a_form_redirects_to_the_form(self) -> None:
        self.assertIn(("pamtsìp", "pamtsyìp", "short"), form_redirects(PAMREL, body=SHORT_FORM_BODY))


PAMA = r"""\Variant[coll.]{pama}{\Pronunciation{"pa.ma}}"""


def variant_redirects(variants: str, *extra: str) -> set[tuple[str, str, str]]:
    """The redirects generated over pam with these variants in its head, and
    these lines after it."""
    head = r"\Pronunciation{pam} " + variants + r" \Grammar{n.} \Sense{sound.}"
    return redirects_of(TSYIP + pam(head=head), *extra)


class VariantBesideItsHeadwordTests(unittest.TestCase):
    def test_head_variant_beside_its_headword_gets_no_redirect(self) -> None:
        # pama sorts right after pam, pamrel after it, labelled or not
        self.assertEqual(variant_redirects(PAMA, PAMREL), set())
        self.assertEqual(variant_redirects(PAMA.replace("[coll.]", ""), PAMREL), set())

    def test_head_variant_past_a_headword_gets_its_redirect(self) -> None:
        # pamrel stands between pam and pamu
        variant = r"""\Variant[coll.]{pamu}{\Pronunciation{"pa.mu}}"""
        self.assertEqual(variant_redirects(variant, PAMREL), {("pamu", "pam", "coll.")})

    def test_head_variant_past_another_redirect_gets_its_redirect(self) -> None:
        # pamo, a variant of tsyo, stands between pam and pamu
        tsyo = r"""\Headword{\B{tsyo}}{\Pronunciation{tsjo} \Variant{pamo}{\Pronunciation{"pa.mo}} \Grammar{n.} \Sense{thing.}}"""
        variant = r"""\Variant[coll.]{pamu}{\Pronunciation{"pa.mu}}"""
        self.assertEqual(variant_redirects(variant, tsyo), {("pamo", "tsyo", ""), ("pamu", "pam", "coll.")})

    def test_redirect_of_another_variant_of_the_headword_does_not_stand_between(self) -> None:
        # pama's redirect is pam's own: pamo stands beside pam too
        variants = PAMA + r""" \Variant[short]{pamo}{\Pronunciation{"pa.mo}}"""
        self.assertEqual(variant_redirects(variants, PAMREL), set())

    def test_variant_beside_its_headword_spelled_like_another_keeps_its_redirect(self) -> None:
        variant = r"""\Variant[coll.]{pama}{\Pronunciation{"pa.ma}}"""
        pama = r"""\Headword{\B{pama}}{\Pronunciation{"pa.ma} \Grammar{n.} \Sense{x.}}"""
        self.assertEqual(variant_redirects(variant, pama), {("pama", "pam", "coll.")})

    def test_form_variant_beside_the_headword_gets_no_redirect(self) -> None:
        self.assertEqual(form_redirects(body=SHORT_FORM_BODY), set())


NGA_FORMS = (
    r"""\Form{ay\cp{nga}}{ay+}{\Pronunciation{aj."Na} \Variant[gen.]{ay\cp{nge}yä}{\Pronunciation{aj."NE.jä}} \Grammar{pn.} \Sense{you all.}}"""
)
NGA = (
    r"""\Headword{\B{nga}}{\Pronunciation{Na} \Variant[gen.]{\cp{nge}yä}{\Pronunciation{"NE.jä}} \Grammar{pn.} \Sense{you.} """
    + NGA_FORMS + "}\n"
    # ngay stands between nga and ngeyä, which keeps its redirect
    + r"""\Headword{\B{ngay}}{\Pronunciation{Naj} \Grammar{adj.} \Sense{true.}}""" + "\n"
)
PO = (
    r"""\Headword{\B{po}}{\Pronunciation{po} \Grammar{pn.} \Sense{he, she.} """
    r"""\Form{ay\cp{fo}}{ay+}{\Pronunciation{aj."fo} \Grammar{pn.} \Sense{they.}}}""" + "\n"
)
OE = (
    r"""\Headword{\B{\cp{o}e}}{\Pronunciation{"o.E} \Grammar{pn.} \Sense{I.} """
    r"""\Form{\cp{mo}e}{me+}{\Pronunciation{"mo.E} \Grammar{pn.} \Sense{we two.}}}""" + "\n"
)
THING = (
    r"""\Headword{\B{'u}}{\Pronunciation{Pu} \Variant[pl.]{ay\cp{u}}{\Pronunciation{aj."u}} \Grammar{n.} \Sense{thing.}}""" + "\n"
)
THAT = (
    # tsat stands between tsar and tsaw, which keeps its redirect
    r"""\Headword{\B{tsat}}{\Pronunciation{tsat} \Grammar{pn.} \Sense{that.}}""" + "\n"
    r"""\Headword{\B{tsaw}}{\Pronunciation{tsaw} \Variant[short, dat.]{tsar}{\Pronunciation{tsaR}} """
    r"""\Variant[short pl., dat.]{sar}{\Pronunciation{saR}} \Grammar{pn.} \Sense{that.}}""" + "\n"
)
SAR = r"""\Headword{\B{sar}}{\Pronunciation{saR} \Grammar{vtr.} \Sense{use.}}""" + "\n"
PERSON = (
    r"""\Headword{\B{tu\cp{tam}pe}}{\Pronunciation{tu."tam.pE} \Variant[pl.]{ay\cp{stam}pe}{\Pronunciation{aj."stam.pE}} """
    r"""\Grammar{inter.} \Sense{who?}}""" + "\n"
)


class RegularNumberFormTests(unittest.TestCase):
    """A number form the reader finds by taking its prefix off has no redirect."""

    def test_number_form_with_its_prefix_on_the_headword_gets_no_redirect(self) -> None:
        # nor its case variant, ay+ on ngeyä
        self.assertEqual(redirects_of(NGA), {("ngeyä", "nga", "gen.")})

    def test_lenited_number_form_gets_no_redirect(self) -> None:
        self.assertEqual(redirects_of(PO), set())

    def test_contracted_number_form_gets_its_redirect(self) -> None:
        # me+ and oe give moe, not meoe
        self.assertEqual(redirects_of(OE), {("moe", "moe", "")})

    def test_numeral_built_with_a_number_prefix_gets_its_redirect(self) -> None:
        # mevol is sixteen, not the dual of vol
        vol = (
            r"""\Headword{\B{vol}}{\Pronunciation{vol} \Grammar{num., adj.} \Sense{eight.} """
            r"""\Form{\cp{me}vol}{me+}{\Pronunciation{"mE.vol} \Grammar{num., adj.} \Sense{sixteen.}}}""" + "\n"
        )
        self.assertEqual(redirects_of(vol), {("mevol", "mevol", "")})

    def test_regular_plural_variant_gets_no_redirect(self) -> None:
        self.assertEqual(redirects_of(THING), set())

    def test_short_plural_of_a_variant_gets_no_redirect(self) -> None:
        # sar is tsar lenited
        self.assertEqual(redirects_of(THAT), {("tsar", "tsaw", "short, dat.")})

    def test_regular_number_form_spelled_like_another_word_gets_its_redirect(self) -> None:
        self.assertEqual(
            redirects_of(THAT, SAR), {("tsar", "tsaw", "short, dat."), ("sar", "tsaw", "short pl., dat.")}
        )

    def test_plural_on_another_stem_gets_its_redirect(self) -> None:
        self.assertEqual(redirects_of(PERSON), {("aystampe", "tutampe", "pl.")})

    def test_dual_of_a_fraction_gets_no_redirect(self) -> None:
        # mefan is the plain dual of pan, two-thirds, lenited: no cardinal
        pan = (
            r"""\Headword{\B{pan}}{\Pronunciation{pan} \Grammar{num., n.} \Sense{third.} """
            r"""\Form{me\cp{fan}}{me+}{\Pronunciation{mE."fan} \Grammar{num., n.} \Sense{two-thirds.}}}""" + "\n"
        )
        self.assertEqual(redirects_of(pan), set())


# kinä takes its factor and rest forms as variants; kilvan stands between ki-
# and kinä, -hin sorts under h
SEVEN = (
    r"""\Headword{\B{\cp{ki}lvan}}{\Pronunciation{"kil.van} \Grammar{n.} \Sense{river.}}""" + "\n"
    r"""\Headword{\B{\cp{ki}nä}}{\Pronunciation{"ki.nä} \Variant[factor]{ki-}{\Pronunciation{ki.}} """
    r"""\Variant[rest]{-hin}{\Pronunciation{."hin}} \Grammar{num., adj.} \Sense{seven.}}""" + "\n"
)
# mrr's factor and rest forms are spelled like it and sort right beside it:
# hyphens do not count
FIVE = (
    r"""\Headword{\B{mrr}}{\Pronunciation{mrr} \Variant[factor]{mrr-}{\Pronunciation{mrr.}} """
    r"""\Variant[rest]{-mrr}{\Pronunciation{."mrr}} \Grammar{num., adj.} \Sense{five.}}""" + "\n"
    r"""\Headword{\B{mrr\cp{pxì}}}{\Pronunciation{mrr."p'I} \Grammar{num., n.} \Sense{one-fifth.}}""" + "\n"
)


def number_form_errors(*lines: str) -> list[str]:
    source = "".join(lines)
    macros = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.complete]
    return [message for _, message in check_variants(macros)]


class NumberAffixVariantTests(unittest.TestCase):
    """A number's factor and rest forms are its variants, spelled as affixes."""

    def test_factor_and_rest_variants_get_their_redirects(self) -> None:
        self.assertEqual(number_form_errors(SEVEN), [])
        self.assertEqual(redirects_of(SEVEN), {("ki-", "kinä", "factor"), ("-hin", "kinä", "rest")})

    def test_factor_variant_spelled_like_the_affix_headword_is_redirected_unless_starred(self) -> None:
        ki = r"""\Headword{\B{ki-}}{\Pronunciation{ki.} \Grammar{pref.} \Sense{x.}}""" + "\n"
        self.assertEqual(number_form_errors(SEVEN, ki), [])
        self.assertIn(("ki-", "kinä", "factor"), redirects_of(SEVEN, ki))
        # me+ under mune: the prefix's own word, starred
        starred = SEVEN.replace(r"\Variant[factor]", r"\Variant*[factor]")
        self.assertEqual(number_form_errors(starred, ki), [])
        self.assertNotIn(("ki-", "kinä", "factor"), redirects_of(starred, ki))

    def test_factor_and_rest_variants_beside_their_number_get_no_redirect(self) -> None:
        self.assertEqual(redirects_of(FIVE), set())

    def test_affix_pronunciation_of_a_factor_or_rest_variant_is_no_fragment(self) -> None:
        self.assertEqual(ipa_errors(SEVEN, FIVE), [])

    def test_affix_pronunciation_of_another_variant_is_a_fragment(self) -> None:
        entry = SEVEN.replace(r"\Variant[rest]", r"\Variant[coll.]")
        messages = [m for m in ipa_errors(entry) if "fragment" in m]
        self.assertEqual(len(messages), 1, messages)
        self.assertIn('."hin', messages[0])

    def test_suffix_in_a_use_as_a_suffix_has_an_affix_pronunciation(self) -> None:
        # -sena under sähena: a leading dot and no stress, as a suffix's headword
        entry = (
            r"""\Headword{sä\cp{he}na}{\Pronunciation{sä."hE.na} \Grammar{n.} \Sense{container."""
            r""" \Use[as a suffix, unprod.]{\Variant[short]{-sena}{\Pronunciation{.sE.na}}"""
            r""" \emph{on n.s to form n.s for an object that carries s.t.}}}}"""
        )
        self.assertEqual(ipa_errors(entry), [])
        elsewhere = entry.replace("sä\\cp{he}na", "sä\\cp{he}nax")
        messages = [m for m in ipa_errors(elsewhere) if "fragment" in m]
        self.assertEqual(len(messages), 1, messages)

    def test_word_built_with_a_factor_or_rest_variant_needs_no_derivative(self) -> None:
        # kipxì is ki- and -pxì, vohin vo- and -hin; kivol a form of vol, ki- on it
        source = SEVEN.replace(
            r"\Sense{seven.}",
            r"\Sense{seven. \Use[factor, to form higher numbers or fractions]{\N!{kivol}, 56; \N!{kipxì}, 1/7.}"
            r" \Use[rest, to form higher numbers]{\N!{vohin}, 15.}}",
        ) + (
            r"""\Headword{\B{-pxì}}{\Pronunciation{."p'I} \Grammar{num., suf.} \Sense{fraction.}}""" "\n"
            r"""\Headword{\B{ki\cp{pxì}}}{\Pronunciation{ki."p'I} \Grammar{num., n.} \Sense{one-seventh.} """
            r"""\Etymology{kinä, -pxì}}""" "\n"
            r"""\Headword{\B{vol}}{\Pronunciation{vol} \Variant[factor]{vo-}{\Pronunciation{vo.}} """
            r"""\Grammar{num., adj.} \Sense{eight.}}""" "\n"
            r"""\Headword{\B{vo\cp{hin}}}{\Pronunciation{vo."hin} \Grammar{num., adj.} \Sense{fifteen.} """
            r"""\Etymology{vol, kinä}}""" "\n"
            r"""\Headword{\B{ki\cp{vo}hin}}{\Pronunciation{ki.vo."hin} \Grammar{num., adj.} \Sense{sixty-three.} """
            r"""\Etymology{kinä, vol, kinä}}""" "\n"
        )
        macros = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.complete]
        self.assertEqual([message for _, message in check_relations(macros)], [])
        self.assertEqual([message for _, message in check_lists(macros)], [])

    def test_number_lists_no_number_as_derivative(self) -> None:
        source = SEVEN.replace(
            r"\Sense{seven.}", r"\Sense{seven.} \Derivatives{\Derivative{vohin}{fifteen}}"
        ) + (
            r"""\Headword{\B{vol}}{\Pronunciation{vol} \Grammar{num., adj.} \Sense{eight.}}""" "\n"
            r"""\Headword{\B{vo\cp{hin}}}{\Pronunciation{vo."hin} \Grammar{num., adj.} \Sense{fifteen.} """
            r"""\Etymology{vol, kinä}}""" "\n"
        )
        macros = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.complete]
        messages = [message for _, message in check_relations(macros)]
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("a number lists no number", messages[0])

    def test_power_of_eight_lists_the_powers_built_on_it(self) -> None:
        source = (
            r"""\Headword{\B{zam}}{\Pronunciation{zam} \Grammar{num., adj.} \Sense{sixty-four.} """
            r"""\Derivatives{\Derivative{zazam}{4096}}}""" "\n"
            r"""\Headword{\B{\cp{za}zam}}{\Pronunciation{"za.zam} \Grammar{num., adj.} \Sense{4096.} \Etymology{zam}}""" "\n"
            r"""\Headword{\B{\cp{vo}zam}}{\Pronunciation{"vo.zam} \Grammar{num., adj.} \Sense{512.} \Etymology{zam}}""" "\n"
        )
        macros = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.complete]
        messages = [message for _, message in check_relations(macros)]
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("does not list 'vozam'", messages[0])

    def test_word_not_a_number_repeats_no_etymology_target(self) -> None:
        messages = list_errors(r" \Etymology{tìng, tìng}")
        self.assertTrue(any("repeats within the list" in m for m in messages), messages)

    def test_word_built_with_the_number_itself_lists_its_derivative(self) -> None:
        # Vospxìkin ends in kin, not in the rest form -hin
        source = SEVEN + (
            r"""\Headword{\B{Vos\cp{pxì}kin}}{\Pronunciation{vos."p'I.kin} \Grammar{n.} \Sense{July.} """
            r"""\Etymology{kinä}}""" "\n"
        )
        macros = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.complete]
        messages = [message for _, message in check_relations(macros)]
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("does not list 'Vospxìkin'", messages[0])


def case_variant_errors(head: tuple[str, str], variant: str) -> list[str]:
    source = rf"\Headword{{\B{{{head[0]}}}}}{{{head[1]} \Grammar{{pn.}} \Sense{{he. \Use[x]{{{variant}}}}}}}"
    macros = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.complete]
    return [message for _, message in check_variants(macros) if "as expected" in message]


class RegularCaseVariantTests(unittest.TestCase):
    """A case form spelled and said as its word with the ending is not given."""

    PO = ("po", r"\Pronunciation{po}")
    OHE = ("ohe", r"""\Pronunciation{"o.hE}""")
    OE = ("oe", r"""\Pronunciation{"o.E}""")

    def test_case_variant_spelled_and_said_as_expected_is_an_error(self) -> None:
        for head, variant in (
            (self.PO, r"\Variant*[agent.]{pol}{\Pronunciation{pol}}"),
            (self.PO, r"\Variant*[dat.]{por}{\Pronunciation{poR}}"),
            (self.PO, r"""\Variant*[dat.]{\cp{po}ru}{\Pronunciation{"po.Ru}}"""),
            (self.PO, r"\Variant*[pat.]{pot}{\Pronunciation{pot}}"),
            (self.PO, r"""\Variant*[pat.]{\cp{po}ti}{\Pronunciation{"po.ti}}"""),
            (self.PO, r"""\Variant*[top.]{\cp{po}ri}{\Pronunciation{"po.Ri}}"""),
            (self.PO, r"""\Variant*[gen.]{\cp{po}ä}{\Pronunciation{"po.ä}}"""),
            (self.OHE, r"""\Variant*[agent.]{\cp{o}hel}{\Pronunciation{"o.hEl}}"""),
            (self.OHE, r"""\Variant*[gen.]{\cp{o}heyä}{\Pronunciation{"o.hE.jä} \Reef{\cp{o}heyä}}"""),
            (self.OHE, r"""\Variant[dat.]{\cp{o}heru}{\Pronunciation{"o.hE.Ru}}"""),
        ):
            with self.subTest(variant=variant):
                messages = case_variant_errors(head, variant)
                self.assertEqual(len(messages), 1, messages)
                self.assertIn("drop it", messages[0])

    def test_case_variant_said_otherwise_passes(self) -> None:
        self.assertEqual(case_variant_errors(self.OE, r"\Variant*[agent.]{oel}{\Pronunciation{wEl}}"), [])
        self.assertEqual(
            case_variant_errors(self.OE, r"""\Variant*[dat.]{\cp{oe}ru}{\Pronunciation{"wE.Ru}}"""), []
        )

    def test_case_variant_spelled_otherwise_passes(self) -> None:
        self.assertEqual(
            case_variant_errors(self.PO, r"""\Variant[gen.]{\cp{pe}yä}{\Pronunciation{"pE.jä}}"""), []
        )

    def test_variant_with_another_label_beside_its_case_passes(self) -> None:
        self.assertEqual(
            case_variant_errors(self.PO, r"\Variant[short, agent.]{pol}{\Pronunciation{pol}}"), []
        )


def homograph_errors(*entries: str) -> list[str]:
    source = "\n".join(entries)
    macros = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.complete]
    return [message for _, message in check_homographs(macros)]


def word(display: str, number: int | None = None, anchor: str | None = None) -> str:
    superscript = rf"\textsuperscript{{\on{{{number}}}}}" if number else ""
    written = f"[{anchor}]" if anchor is not None else ""
    return rf"\Headword{written}{{{display}{superscript}}}{{\I{{x}} \Grammar{{n.}} x.}}"


class HomographTests(unittest.TestCase):
    def test_homographs_without_typed_numbers_pass(self) -> None:
        self.assertEqual(
            homograph_errors(
                word(r"\B{\cp{tu}te}"),
                word(r"\B{tu\cp{te}}", anchor="tute2"),
                # a redirect the build generates, numbered with them
                r"\Headword{\B{x}}{\I{x} \Variant{tute}{} \Grammar{n.} x.}",
            ),
            [],
        )

    def test_generated_redirect_spelled_like_a_headword_but_read_otherwise_is_an_error(self) -> None:
        messages = homograph_errors(word(r"\B{fil}"), r"\Headword{\B{x}}{\I{x} \Variant{fil/pil}{} \Grammar{n.} x.}")
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("'fil/pil'", messages[0])

    def test_typed_number_is_an_error(self) -> None:
        for source in (
            word(r"\B{au}", 1, anchor="au3"),
            r"\N![au]{au\textsuperscript{\on{1}}}",
            r"\Derivatives{\Derivative{au}[au\textsuperscript{\on{1}}]{x}}",
        ):
            with self.subTest(source=source):
                messages = homograph_errors(word(r"\B{au}"), word(r"\B{au}", anchor="au2"), source)
                self.assertEqual(len(messages), 1, messages)
                self.assertIn("generated", messages[0])

    def test_spelling_alike_beyond_markup_is_an_error(self) -> None:
        # the build numbers words whose displays read alike, not alternatives
        messages = homograph_errors(word(r"\B{fil}"), word(r"\B{fil/pil}"))
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("'fil/pil'", messages[0])

    def test_words_sharing_several_spellings_are_reported_once(self) -> None:
        # s and f do not lenite: no short plural redirect joins them
        messages = homograph_errors(word(r"\B{fil/sil}"), word(r"\B{sil/fil/x}"))
        self.assertEqual(len(messages), 1, messages)

    def test_affix_and_word_are_not_homographs(self) -> None:
        self.assertEqual(homograph_errors(word(r"\B{eyk}"), word(r"‹\B{eyk}›")), [])

    def test_affixes_spelled_alike_are_homographs(self) -> None:
        # za- (toward) and za- (64): the newer one's anchor ends in its
        # number, not in its mark, and is an affix all the same
        self.assertEqual(homograph_errors(word("za-"), word("za-", anchor="za-2")), [])
        self.assertEqual(homograph_errors(word("-pe"), word("-pe", anchor="-pe2")), [])

    def test_words_reading_alike_but_told_apart_are_an_error(self) -> None:
        # a written anchor without the affix mark makes pe+ a word, not an
        # affix, though the build reads the two displays alike and numbers them
        messages = homograph_errors(word("pe+"), word("pe+", anchor="pe2"))
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("reads like", messages[0])


class HomographKeyTests(unittest.TestCase):
    def test_markup_case_and_soft_hyphens_are_dropped(self) -> None:
        self.assertEqual(homograph_key(r"\B{\cp{Tu}\-te}"), "tute")
        self.assertEqual(homograph_key(r"\B{\mbox{-t}}"), "-t")
        self.assertEqual(homograph_key(r"‹\B{eyk}›"), "‹eyk›")
        self.assertEqual(homograph_key(r"ohe  ay\-nge "), "ohe aynge")


def anchor_errors(*entries: str) -> list[str]:
    source = "\n".join(entries)
    macros = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.complete]
    return [message for _, message in check_anchors(macros)]


class AnchorTests(unittest.TestCase):
    def test_derived_anchor_is_the_spelling(self) -> None:
        for display, anchor in (
            (r"\B{t\cp{ì}n}", "tìn"),
            (r"\B{sä\-fpìl}", "säfpìl"),
            (r"\B{\cp{Ey}wa}", "Eywa"),
            (r"\B{\mbox{-pe}}", "-pe"),
            (r"\B{\mbox{fne-}}", "fne-"),
            (r"\B{pe}\texttt{+}", "pe+"),
            (r"‹\B{eyk}›", "<eyk>"),
            (r"\B{'on  si}", "'on si"),
        ):
            with self.subTest(display=display):
                self.assertEqual(derived_anchor(display), anchor)

    def test_a_head_without_an_anchor_has_the_derived_one(self) -> None:
        source = word(r"\B{t\cp{ì}n}") + r"\Headword{\B{x}}{\Form{\cp{t}ìn\cp{tsyìp}}{\N!{-tsyìp}}{y}}"
        macros = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.complete]
        self.assertEqual(
            [anchor_of(m) for m in macros if m.name in ("Headword", "Form")], ["tìn", "x", "tìntsyìp"]
        )
        self.assertEqual(macros[0].arguments[1].text, r"\B{t\cp{ì}n}")

    def test_a_written_anchor_stands_in_brackets(self) -> None:
        source = word(r"\B{tute}", anchor="tute2") + r"\Form[tute3]{tute}{\N!{-tsyìp}}{y}"
        macros = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.complete]
        self.assertEqual([anchor_of(m) for m in macros if m.name in ("Headword", "Form")], ["tute2", "tute3"])

    def test_links_to_derived_and_written_anchors_pass(self) -> None:
        self.assertEqual(
            anchor_errors(
                word(r"\B{ke\cp{lu}tral}"),
                word(r"\B{kelutral}", anchor="kelutral2"),
                r"\Headword{\B{x}}{\Sense{\N!{kelutral}, \N![kelutral2]{ke\-lu\-tral}.}}",
            ),
            [],
        )

    def test_heads_deriving_the_same_anchor_are_an_error(self) -> None:
        messages = anchor_errors(word(r"\B{ke\cp{lu}tral}"), word(r"\B{kelutral}"))
        self.assertEqual(len(messages), 2, messages)
        self.assertTrue(all("[kelutral2]" in message for message in messages), messages)

    def test_written_anchor_where_the_derived_one_is_free_is_an_error(self) -> None:
        for anchor in ("kelutral2", "kelutral"):
            with self.subTest(anchor=anchor):
                messages = anchor_errors(word(r"\B{kelutral}", anchor=anchor))
                self.assertEqual(len(messages), 1, messages)
                self.assertIn("drop", messages[0])

    def test_head_of_two_parts_may_write_its_anchor(self) -> None:
        # tì- + <us>: a circumfix, its spelling no name
        self.assertEqual(
            anchor_errors(r"\Headword{tì-}{x}", r"\Headword[tì-<us>]{tì- + <us>}{x}"),
            [],
        )

    def test_link_to_a_missing_target_is_an_error(self) -> None:
        messages = anchor_errors(word(r"\B{tìn}"), r"\Headword{\B{x}}{\Sense{\N![tIn]{tìn}.}}")
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("'tIn'", messages[0])

    def test_link_to_a_redirect_is_an_error(self) -> None:
        messages = anchor_errors(
            r"\Headword{\B{fil}}{\I{x} \Redirects[short pl.]{pil} \Grammar{n.} x.}",
            r"\Headword{\B{x}}{\Sense{\N!{pil}.}}",
        )
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("redirect", messages[0])

    def test_link_with_an_empty_target_is_an_error(self) -> None:
        messages = anchor_errors(r"\Headword{\B{x}}{\Sense{\N![ ]{tìn}.}}")
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("empty target", messages[0])


class PronunciationOrderTests(unittest.TestCase):
    def test_pronunciation_settles_diphthongs(self) -> None:
        source = (
            r"\Headword{\B{txaw}}{\Pronunciation{t'aw} \Grammar{adj.} raw.}"
            r"\Headword{\B{txa\-wew}}{\Pronunciation{t'a.wEw} \Grammar{n.} hunt.}"
        )
        keys = headword_keys(list(walk(source, Path("t.tex"), 0, len(source))))
        self.assertLess(keys["txawew"], keys["txaw"])


def headword_entry(display: str, ipa: str, body: str = "") -> str:
    return rf"\Headword{{\B{{{display}}}}}{{\Pronunciation{{{ipa}}} {body}\Grammar{{n.}} x.}}" + "\n"


# kxu stands in another file and holds the variants and the form whose
# redirects the tests sort.
KXU = headword_entry(
    "kxu", "k'u",
    r'\Variant{mawup}{\Pronunciation{"ma.wup}} \Variant{mawik}{} '
    r'\Form{ma\cp{wat}yu}{kxu}{\Pronunciation{"ma.wat.ju} \Grammar{n.} x.} ',
)


def sorted_entries(*texts: str) -> list[tuple[str, str | None]]:
    """The headwords and generated redirects of these files, each its own
    file, as the build sorts them: each named by its spelling, with the IPA
    its key was taken from."""
    macros = [
        macro
        for index, text in enumerate(texts)
        for macro in walk(text, Path(f"{index}.tex"), 0, len(text))
        if macro.complete
    ]
    redirects = generated_redirects(macros)
    keys = entry_keys(macros, redirects)
    return [
        (derived_anchor(entry.display) if entry in redirects else anchor_of(entry), keys[entry][1])
        for entry in sorted(keys, key=lambda entry: keys[entry][0])
    ]


MAW = headword_entry("maw", "maw")
MAWAT = headword_entry(r"\cp{ma}wat", '"ma.wat')


class EntryKeyTests(unittest.TestCase):
    """The build sorts headwords and redirects itself, across the files."""

    def test_headwords_sort_in_grapheme_order_across_files(self) -> None:
        self.assertEqual(
            [name for name, _ in sorted_entries(MAW, headword_entry("ma", "ma"))], ["ma", "maw"]
        )

    def test_split_vowel_pair_sorts_before_the_diphthong(self) -> None:
        self.assertEqual([name for name, _ in sorted_entries(MAW + MAWAT)], ["mawat", "maw"])

    def test_redirect_takes_the_ipa_of_the_variant_or_form_it_stands_for(self) -> None:
        # [ma.wup], [ma.wat.ju]: a and w in two syllables, before maw; mawik
        # has no pronunciation: aw reads as a diphthong
        self.assertEqual(
            sorted_entries(KXU, MAW),
            [
                ("kxu", "k'u"), ("mawatyu", r'"ma.wat\textcorner.ju'), ("mawup", r'"ma.w\uU p\textcorner'), ("maw", "maw"),
                ("mawik", None),
            ],
        )

    def test_declared_redirect_takes_the_ipa_of_the_reef_form_it_names(self) -> None:
        reef = headword_entry("kxu", "k'u", r'\Reef["ma.wap]{mawap} \Redirects{mawap} ')
        self.assertEqual(sorted_entries(reef, MAW), [("kxu", "k'u"), ("mawap", r'"ma.wap\textcorner'), ("maw", "maw")])

    def test_affix_capital_and_headword_ties(self) -> None:
        # a word before a prefix before a suffix; lowercase before capitalised
        source = "".join(
            headword_entry(display, "x") for display in ("-tsa", "Tsa", "tsa-", "tsa")
        )
        self.assertEqual([name for name, _ in sorted_entries(source)], ["tsa", "Tsa", "tsa-", "-tsa"])


class HyphenationRuleTests(unittest.TestCase):
    def test_a_lone_consonant_starts_the_syllable(self) -> None:
        self.assertEqual(hyphenated("txana"), "txa-na")
        self.assertEqual(hyphenated("tsafnetxonìri"), "tsa-fne-txo-nì-ri")

    def test_two_consonants_split_unless_they_make_an_onset(self) -> None:
        self.assertEqual(hyphenated("lì'fya"), "lì'-fya")

    def test_reef_sh_and_ch_are_one_consonant(self) -> None:
        self.assertEqual(syllables("nìshep"), ["nì", "shep"])
        self.assertEqual(syllables("mawupchìp"), ["ma", "wup", "chìp"])
        self.assertEqual(syllables("cheychìp"), ["chey", "chìp"])
        self.assertEqual(syllables("takshokx"), ["tak", "shokx"])
        self.assertEqual(hyphenated("tsamsiyu"), "tsam-si-yu")
        self.assertEqual(hyphenated("teyngta"), "teyng-ta")
        self.assertEqual(hyphenated("pastu"), "pa-stu")

    def test_ejectives_ts_and_ng_are_one_consonant(self) -> None:
        self.assertEqual(hyphenated("ikran"), "ik-ran")
        self.assertEqual(hyphenated("pxasìkx"), "pxa-sìkx")
        self.assertEqual(hyphenated("tsatseng"), "tsa-tseng")
        self.assertEqual(hyphenated("ayngal"), "ay-ngal")

    def test_a_diphthong_before_a_vowel_splits(self) -> None:
        self.assertEqual(hyphenated("txawew"), "txa-wew")
        self.assertEqual(hyphenated("ngeyä"), "nge-yä")
        self.assertEqual(hyphenated("kxawm"), "kxawm")

    def test_a_diphthong_before_ll_or_rr_gives_it_the_onset(self) -> None:
        self.assertEqual(hyphenated("fkxakewll"), "fkxa-ke-wll")
        self.assertEqual(hyphenated("atawrrpa"), "ata-wrr-pa")

    def test_ll_and_rr_after_a_consonant_are_syllables(self) -> None:
        self.assertEqual(hyphenated("'llngo"), "'ll-ngo")
        self.assertEqual(hyphenated("takrra"), "ta-krra")
        self.assertEqual(hyphenated("pamrelluke"), "pam-rel-lu-ke")

    def test_vowels_meeting_break(self) -> None:
        self.assertEqual(hyphenated("kaltxì"), "kal-txì")
        self.assertEqual(hyphenated("fìtseng"), "fì-tseng")
        self.assertEqual(hyphenated("lefpomtokx"), "le-fpom-tokx")
        self.assertEqual(hyphenated("meoauniaea"), "me-o-a-u-ni-a-ea")
        self.assertEqual(hyphenated("oeru"), "oe-ru")
        self.assertEqual(hyphenated("Oena"), "Oe-na")
        self.assertEqual(hyphenated("hoeta"), "ho-e-ta")

    def test_a_break_leaves_two_letters_on_each_side(self) -> None:
        self.assertEqual(rule_breaks("ohe"), ())
        self.assertEqual(hyphenated("tìkan"), "tì-kan")
        self.assertEqual(hyphenated("eyawra"), "eyaw-ra")
        self.assertEqual(hyphenated("ätxäle"), "ätxä-le")
        self.assertEqual(hyphenated("fì-tsyìp"), "fì-tsyìp")

    def test_capitals_and_accented_letters(self) -> None:
        self.assertEqual(hyphenated("'Ìnglìsì"), "'Ìng-lì-sì")
        self.assertEqual(hyphenated("Eywa"), "Ey-wa")


class SoftHyphenTests(unittest.TestCase):
    def errors(self, source: str) -> list[str]:
        return [message for _, message in check_hand_markup(Path("t.tex"), source)]

    def test_soft_hyphen_in_navi_is_an_error(self) -> None:
        for source in (
            r"\Headword{\B{tu\-te}}{x}",
            r"\Example{Oe new ki\-vä.}{I want to go.}{b-x}",
            r"\Example*{Oe new ki\-vä.}{I want to go.}",
            r"\N![tute]{tu\-te}",
            r"\Derivatives{\Derivative{tute}[tu\-te]{person}}",
            r"\Variant[pl.]{ay\-'ll\-ngo}{}",
            r"\Redirects[pl.]{ay\-'ll\-ngo}",
            r"\Form{pam\cp{tsyìp}\-}{\N!{kxu}}{x}",
            r"""\Reef["Pa.vUn]{\cp{'a}\-vùn}""",
            r"the name \N{Ney\-ti\-ri} in a gloss",
            r"a word \B{kif\-ey} in a gloss",
        ):
            with self.subTest(source=source):
                self.assertEqual(len(self.errors(source)), source.count("\\-"), source)

    def test_soft_hyphen_in_english_and_ipa_is_left_alone(self) -> None:
        self.assertEqual(self.errors(r"\Example{Oe.}{a dream\-walker}{b-x}"), [])
        self.assertEqual(self.errors(r"\Sense{(tree)\-trunk.}"), [])
        self.assertEqual(self.errors(r"""\Pronunciation{"tu.\-tE}"""), [])

    def test_mbox_in_navi_is_an_error(self) -> None:
        for source in (
            r"\Headword{\B{\mbox{-ti}}}{x}",
            r"\Example{Oeti 'ampi rä'ä, ma \mbox{skxawng}!}{Don't touch me, you moron!}{b-x}",
            r"\N![a-]{\mbox{-a}}",
            r"the ending \B{\mbox{-ti}} in a note",
            r"`indefinite \N{\mbox{-o}}'",
        ):
            with self.subTest(source=source):
                messages = self.errors(source)
                self.assertEqual(len(messages), 1, messages)
                self.assertIn("\\mbox", messages[0])

    def test_hyp_in_navi_is_an_error(self) -> None:
        messages = self.errors(r"\Example{Fìsyulang aean\hyp{}na\hyp{}ta'leng.}{x}{b-x}")
        self.assertEqual(len([m for m in messages if "Na'vi" in m]), 2, messages)
        self.assertIn("\\hyp", messages[0])

    def test_mbox_in_english_is_left_alone(self) -> None:
        self.assertEqual(self.errors(r"\Sense{a \mbox{well-known} sound.}"), [])

    def test_hyp_in_english_is_an_error(self) -> None:
        for source in (r"\Sense{a well\hyp{}known sound.}", r"\Example{Oe.}{a well\hyp{}known sound}{b-x}"):
            with self.subTest(source=source):
                messages = self.errors(source)
                self.assertEqual(len(messages), 1, messages)
                self.assertIn("plain -", messages[0])
        self.assertEqual(self.errors(r"\Sense{a well-known sound.}"), [])

    def test_em_group_is_an_error(self) -> None:
        messages = self.errors(r"\Sense{drop ({\em of a liquid}).}")
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("\\emph", messages[0])
        self.assertEqual(self.errors(r"\Sense{drop (\emph{of a liquid}).}"), [])

    def test_hand_set_source_mark_is_an_error(self) -> None:
        messages = self.errors(r"\Sense{the act of riding an ikran.~\textsc{\cb{dh}}}")
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("\\cb", messages[0])
        self.assertIn("\\Sources", messages[0])
        self.assertNotIn("\\Source{", messages[0])

    def test_a_source_in_the_text_is_an_error_anywhere(self) -> None:
        for path, source in (
            ("t.tex", r"\Sense{the act of riding an ikran. \Source{dh}}"),
            ("t.tex", r"\Headword{x}{\Pronunciation{x} \Grammar{n.} \Category{male name} \Source[a]{dh}}"),
            ("29_t.tex", r"\begin{Chapter}{T}{T} \Headword{x}{\Pronunciation{x} \Grammar{n.} \Sense{a. \Source {dh}}} \end{Chapter}"),
            ("01_front.tex", r"as the film has it \Source{dh}."),
        ):
            with self.subTest(source=source):
                messages = [message for _, message in check_hand_markup(Path(path), source)]
                self.assertEqual(len(messages), 1, messages)
                self.assertTrue(messages[0].startswith("\\Source in the text"), messages)
                self.assertIn("\\Sources", messages[0])
        with self.subTest("a block and its lines are no \\Source"):
            self.assertEqual(self.errors(r"\Sources{\SourceFor{dh}{spelling}} \Sources[variant: x]{\SourceFor{dh}{stress}}"), [])

    def test_hand_set_pointing_hand_before_a_reference_is_an_error(self) -> None:
        for source in (
            r"\Sense{pretend (\emph{used with} \ding{43}~\N!{tsnì}).}",
            r"\Sense{one (\emph{base}: \ding{43} \B{'aw-}).}",
            r"\Use[often with \ding{43} ‹\N![<äng>]{äng}›]{lonely.}",
        ):
            with self.subTest(source=source):
                messages = self.errors(source)
                self.assertEqual(len(messages), 1, messages)
                self.assertIn("\\SeeAlso", messages[0])
        self.assertEqual(self.errors(r"\Example{Yak si nìskien.}{Turn to the right.~\ding{43}}{b-x}"), [])


class EqualDisplayTests(unittest.TestCase):
    def test_a_display_equal_to_its_targets_is_an_error(self) -> None:
        messages = reference_errors(r"\N![tseng]{tseng}")
        self.assertEqual(len(messages), 1, messages)
        self.assertIn(r"write \N!{tseng}", messages[0])
        messages = reference_errors(r"\Derivatives{\Derivative{tseng}[tseng]{place}}")
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("leave it empty", messages[0])

    def test_colour_in_the_target_does_not_set_a_display_apart(self) -> None:
        # the target \B{\cp{tu}te} prints tute in a reference
        self.assertEqual(len(reference_errors(r"\N![tute]{tute}")), 1)

    def test_a_display_set_apart_from_its_targets_passes(self) -> None:
        self.assertEqual(reference_errors(r"\N![tseng]{tseng,}"), [])
        self.assertEqual(reference_errors(r"\N![tseng]{tsenge}"), [])

    def test_a_display_spelling_its_target_in_other_markup_is_an_error(self) -> None:
        # compared by spelling, as the build reads a display, not as text
        for body, advice in (
            (r"\N![tute]{tu\cp{te}}", r"write \N!{tute}"),
            (r"\N![tseng]{\N{tseng}}", r"write \N!{tseng}"),
            (r"\Derivatives{\Derivative{tseng}[ts{}eng]{place}}", "leave it empty"),
        ):
            with self.subTest(body=body):
                messages = reference_errors(body)
                self.assertEqual(len(messages), 1, messages)
                self.assertIn(advice, messages[0])


def display_errors(source: str) -> list[str]:
    macros = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.complete]
    return [message for _, message in check_displays(macros)]


class SignatureTests(unittest.TestCase):
    """Entry signatures: displays without \\B or hand-set affix marks,
    \\Derivative's bracketed display, markup an entry no longer takes."""

    def test_head_display_without_bold_and_marks_passes(self) -> None:
        self.assertEqual(
            display_errors(
                r"\Headword{t\cp{ì}n}{x} \Headword{ay+}{x} \Headword{<eyk>}{x}"
                r" \Headword{-tsyìp}{x} \N![-pe]{pe+} \Redirects{pe+}"
            ),
            [],
        )

    def test_bold_in_a_head_display_is_an_error(self) -> None:
        for source in (r"\Headword{\B{tìn}}{x}", r"\Variant{\B{tsenge}}{}", r"\Reef[ga]{\B{ga}}"):
            with self.subTest(source=source):
                messages = display_errors(source)
                self.assertEqual(len(messages), 1, messages)
                self.assertIn("drop the \\B", messages[0])

    def test_hand_set_affix_marks_are_an_error(self) -> None:
        for source in (
            r"\Headword{ay\texttt{+}}{x}",
            r"\Headword{‹eyk›}{x}",
            r"\Redirects{‹eiy›}",
            r"\N![-pe]{pe\texttt{+}}",
            r"\Derivatives{\Derivative{fne-}[fne\texttt{-}]{x}}",
        ):
            with self.subTest(source=source):
                messages = display_errors(source)
                self.assertEqual(len(messages), 1, messages)
                self.assertIn("as its anchor spells them", messages[0])

    def test_hand_typed_or_between_variants_of_one_label_is_an_error(self) -> None:
        head = r"\Headword{oe}{\Use[dative]{\Variant*[dat.]{oer}{} %s \Variant*[dat.]{oeru}{}}}"
        self.assertEqual(display_errors(head % ""), [])
        messages = display_errors(head % r"\emph{or}")
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("drop the \\emph{or}", messages[0])

    def test_derivative_reads_its_display_in_brackets(self) -> None:
        for source, display in (
            (r"\Derivative{eyktan}{leader}", ""),
            (r"\Derivative{takrra}[takrra/akrrta]{since}", "takrra/akrrta"),
            (r"\Derivative[form]{talun}[{taluna]}]{because}", "taluna]"),
        ):
            with self.subTest(source=source):
                macro = next(walk(source, Path("t.tex"), 0, len(source)))
                self.assertTrue(macro.complete)
                self.assertEqual([a.text for a in macro.arguments][1:], [display, source.rsplit("{", 1)[1][:-1]])

    def test_markup_an_entry_no_longer_takes_is_an_error(self) -> None:
        for markup, expected in (
            (r"s.o.\slash s.t.", "\\slash"),
            (r"\Sense{\N!{trr}\FormMark\N!{fìtrr}}", "\\FormMark"),
            (r"with ‹\N![<äp>]{äp}›", "‹›"),
            (r"with \N!{<äp>}›", "‹›"),
        ):
            with self.subTest(markup=markup):
                inside = r"\begin{Chapter}{F}{F}" + markup + r"\end{Chapter}"
                messages = [m for _, m in check_hand_markup(Path("t.tex"), inside)]
                self.assertEqual(len(messages), 1, messages)
                self.assertIn(expected, messages[0])
                # outside a letter's chapter, as in the front matter, \slash stays
                self.assertEqual(
                    [m for _, m in check_hand_markup(Path("t.tex"), r"user\slash reader")], []
                )

    def test_escaped_url_is_an_error(self) -> None:
        messages = source_errors(r"\DefineSource{b-x}{b}{https://x/a\_b\#c}{2010}" + citing("b-x"))
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("write _ for \\_", messages[0])

    def test_percent_in_a_url_starts_no_comment(self) -> None:
        line = r"\DefineSource{b-x}{b}{https://x/a%20b}{2010} % a comment"
        self.assertEqual(strip_comments(line), r"\DefineSource{b-x}{b}{https://x/a%20b}{2010} ")
        self.assertEqual(strip_comments(r"\SourceFor{b-x}{spelling} % a comment"), "\\SourceFor{b-x}{spelling} ")

    def test_period_typed_after_a_label_is_an_error(self) -> None:
        messages = label_errors(r"\Headword{Neytiri}{\Pronunciation{nEj.ti.Ri} \Grammar{n.} \Category{female name}.}")
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("closes itself", messages[0])


def mark_errors(source: str) -> list[str]:
    macros = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.complete]
    return [message for _, message in check_marks(macros)]


def check_hand_markup_messages(source: str) -> list[str]:
    return [message for _, message in check_hand_markup(Path("t.tex"), source)]


def chapter_markup(markup: str) -> list[str]:
    return check_hand_markup_messages(r"\begin{Chapter}{T}{T}" + markup + r"\end{Chapter}")


class HandMarkupTests(unittest.TestCase):
    """Marks a macro sets: typed by hand they are errors; the macros'
    arguments are checked."""

    def test_closed_u_in_free_text_ipa_is_written_plain(self) -> None:
        messages = chapter_markup(r'\Sense{x \Note{e.g.~\I{i."vo.m\uU m}}}')
        self.assertEqual(len(messages), 1, messages)
        self.assertIn(r"\uU", messages[0])
        self.assertEqual(chapter_markup(r'\Sense{x \Note{e.g.~\I{i."vo.mum}}}'), [])
    def test_free_text_ipa_in_entries_is_checked(self) -> None:
        for markup, expected in (
            (r"\Sense{x \Note{said \I{ki.vol}}}", "no stress"),
            (r'\Sense{x \Note{said \I{"ki. vol}}}', "after a syllable dot"),
            (r'\Sense{x \Note{said \I{k"i.vol}}}', "does not start a syllable"),
            (r'\Sense{x \Note{said \I{"tsin}}}', "one syllable"),
            (r'\Sense{x \Note{said \I{"ki.q}}}', "not among"),
        ):
            with self.subTest(markup=markup):
                messages = chapter_markup(markup)
                self.assertEqual(len(messages), 1, messages)
                self.assertIn(expected, messages[0])
        # a fragment, a single sound, a word of one syllable, two stressed words
        for markup in (
            r'\Sense{x \Note{before case endings \I{"wE-}, \I{aj."wE-}}}',
            r"\Sense{x \Use[linguistic]{the sound \I{P}.}}",
            r"\Sense{x \Note{shortened to \I{spi}}}",
            r'\Sense{x \Note{said \I{aj."nan.taN saj."Ri.ti}}}',
        ):
            with self.subTest(markup=markup):
                self.assertEqual(chapter_markup(markup), [])
        # the front matter's \I is not an entry's
        self.assertEqual(check_hand_markup_messages(r"See \I{ki.vol}."), [])

    def test_bold_word_before_its_ipa_is_spoken(self) -> None:
        messages = chapter_markup(r'\Sense{x \Note{e.g. \B{kivol} \I{"ki.vol}}}')
        self.assertEqual(len(messages), 1, messages)
        self.assertIn(r"\Spoken{word}{IPA}", messages[0])
        self.assertEqual(chapter_markup(r'\Sense{x \Note{\B{säpi} is shortened to \I{spi}}}'), [])

    def test_letter_heading_may_name_both_u(self) -> None:
        self.assertEqual(check_hand_markup_messages(r"\begin{Chapter}{U}{U \I{u/U}}\end{Chapter}"), [])

    def test_marks_typed_by_hand_are_errors(self) -> None:
        for markup, expected in (
            (r"\Sense{(+\emph{control}) touch.}", "\\Control"),
            (r"\Sense{they (3\textsuperscript{rd} person plural).}", "\\Ordinal"),
            (r"\Sense{one-seventh, \frac{1}{7}.}", "\\Fraction"),
            (r"\Sense{\on{56} (decimal), \on{70} (octal).}", "\\Numeral"),
            (r"\Sense{in ‹1› \emph{to form the past}.}", "\\InfixSlot"),
            (r"\Sense{in pre-‹1›}", "\\InfixSlot"),
            (r"\Use[\Category{flora}]{x}", "\\Use[flora]"),
            (r"\Sense{turner; \ding{96} twisted lily.}", "\\ding"),
            (r"\Sense{x.} \\", "\\\\"),
            (r"\Example{A.}{B.}{k} \emph{or} \Example{C.}{D.}{k}", "two examples"),
            (r"\Example*{A.}{B.}/\Example{C.}{D.}{k}", "two examples"),
            (r"\Derivative{mawkrra}{after (\emph{conj.})}", "listed label"),
            (r"\Sense{Grace (\emph{name}).}", "listed label"),
            (r"\Pronunciation{kE.} \emph{prod.} \Grammar{pref.}", "listed label"),
            (r"\Sense{\textup{x}.}", "\\textup"),
            (r"\Sense{be afraid (\emph{with the topical} for what of).}", "\\Note"),
            (r"\Pronunciation{o.E} (\emph{coll. pronounced as:} \I{wE-}) \Grammar{pn.}", "\\Note"),
            (r"\Use[\Control{+}]{taste.}", "\\Control"),
            (r"\Sense{`O, \emph{name}'.}", "\\Placeholder"),
            (r"\Sense{no (… \emph{noun}).}", "\\Placeholder"),
            (r"\Example{Oe.}{the word \emph{\N{teylu}}.}{k}", "\\N*"),
            (r"\Example{Oe.}{the words \emph{ \N{zìsìt} \N{amip}}.}{k}", "\\N*"),
        ):
            with self.subTest(markup=markup):
                messages = chapter_markup(markup)
                self.assertEqual(len(messages), 1, messages)
                self.assertIn(expected, messages[0])

    def test_see_in_an_entry_is_an_error(self) -> None:
        # the pointing hand stands only in a \SeeAlso list
        for markup in (
            r"\Sense{force \Note{used with \See{\N!{tsnì}}}.}",
            r"\Sense{one. \Note{base: \See{\N!{ki-}}, rest: \See{\N!{-hin}}}}",
            r"\Sense{x. \Use[to form conj.s]{\See{\N!{alu}, \N!{krra}}}}",
        ):
            with self.subTest(markup=markup):
                messages = chapter_markup(markup)
                self.assertTrue(messages and all("\\SeeAlso" in message for message in messages), messages)
        self.assertEqual(
            chapter_markup(r"\Sense{one. \Note{base: \N!{ki-}, rest: \N!{-hin}}} \SeeAlso{kinä}"), []
        )

    def test_curly_quotes_are_errors(self) -> None:
        for markup in (r"\Example{Oe.}{he’d teach me.}{k}", r"\Sense{the Na’vi.}", "\\Sense{a “word”.}"):
            with self.subTest(markup=markup):
                messages = chapter_markup(markup)
                self.assertTrue(messages and all("straight" in message for message in messages), messages)
        self.assertEqual(chapter_markup(r"\Example{Oe.}{he'd teach me ``now''.}{k}"), [])

    def test_commands_off_the_list_are_errors(self) -> None:
        for markup, name, reason in (
            (r"\Sense{x \textbf{y}.}", "\\textbf", "not a command"),
            (r"\Sense{and so on \dots}", "\\dots", "not a command"),
            (r"\Example{Oe.}{the word ``No\"el''}{k}", '\\"', "not a command"),
            (r"\Use[to express]{\B{nari si} \texttt{+} \Placeholder{root verb}}", "\\texttt", "not a command"),
            (r"\Sense{a sound like \ae.}", "\\ae", "outside IPA"),
            (r"\Sense{see \LINK{https://x/}{there}.}", "\\LINK", "not a command"),
            (r"\Sense{drop \em of a liquid.}", "\\em", "\\emph"),
            (r"\Sense{the square, $x^2$.}", "math", "\\$"),
        ):
            with self.subTest(markup=markup):
                messages = chapter_markup(markup)
                self.assertEqual(len(messages), 1, messages)
                self.assertIn(name, messages[0])
                self.assertIn(reason, messages[0])

    def test_listed_commands_pass(self) -> None:
        self.assertEqual(
            chapter_markup(
                r"\Headword{x}{\Pronunciation{tsa.äP\textcorner} \Pronunciation[coll.]{v\~{o}.sun}"
                r" \Reef[rr]{x} \Grammar{n.} \Sense{\emph{x}, \textsc{see}, one-two …"
                r" \Example{Oe.}{a cap for \$\on{16}, a dream\-walker.}{k} \I{ä} \N{y} \N*{z}"
                r' \B{\cp{y}} \Spoken{kivol}{"ki.vol} \Note{x}}}'
            ),
            [],
        )

    def test_italic_title_of_mixed_words_passes(self) -> None:
        self.assertEqual(chapter_markup(r"\Example{Oe.}{Welcome to the \emph{\N{Na'viteri} blog}.}{k}"), [])
        self.assertEqual(chapter_markup(r"\Example{Oe.}{the word \N*{teylu}.}{k}"), [])

    def test_marks_set_by_macros_pass(self) -> None:
        self.assertEqual(
            chapter_markup(
                r"\Sense{\Control{+} touch \Note{used with \N!{x}}. 'O, \Placeholder{name}' \Ordinal{3},"
                r" \Fraction{1}{7}, \Numeral{56}, \Scientific{equidirus hoplites}"
                r' \Phrase{lu fkoru}{to be confused} \Spoken{kivol}{"ki.vol}'
                r" \Example{A | [coll.] B}{C.}{k} \Example{D.}{E (\Category{coll.}).}{k}}"
            ),
            [],
        )

    def test_notes_by_hand_left_to_other_tickets_pass(self) -> None:
        # "or" in a translation; a bracket of variants; a letter's heading
        self.assertEqual(
            chapter_markup(
                r"\Example{A.}{B (\emph{or}: C).}{k}"
                r" (\emph{forms:} \Variant[short, agent.]{tsal}{\Pronunciation{tsal}})"
            ),
            [],
        )
        self.assertEqual(
            check_hand_markup_messages(r"\begin{Chapter}{K}{K \I{k} (\emph{KeK})}\end{Chapter}"), []
        )

    def test_placeholder_stands_in_a_phrase_or_english(self) -> None:
        self.assertEqual(
            mark_errors(
                r"\Phrase{lu fkoru tìkin a \Placeholder{verb}}{need to \Placeholder{verb}}"
                r" \Sense{`O, \Placeholder{name}'. \Example{Lu.}{Need to \Placeholder{verb}.}{k}}"
            ),
            [],
        )
        for source in (
            r"\Sense{x. \Example{Lu \Placeholder{verb}.}{Need.}{k}}",
            r"\Sense{x \B{lu \Placeholder{verb}}.}",
        ):
            with self.subTest(source=source):
                messages = mark_errors(source)
                self.assertEqual(len(messages), 1, messages)
                self.assertIn("in Na'vi", messages[0])

    def test_macro_arguments_are_checked(self) -> None:
        for source, expected in (
            (r"\Control{x}", "+ or -"),
            (r"\Ordinal{third}", "a number"),
            (r"\Numeral{5x}", "a number"),
            (r"\Fraction{one}{7}", "two numbers"),
            (r"\Headword{<alm>}{\Pronunciation{al.m} \Grammar{inf.} \InfixSlot{one}}", "a slot"),
            (r"\Headword{x}{\Pronunciation{x} \Grammar{n.} \InfixSlot{1}}", "not inf."),
            (r"\Sense{x \Spoken{kivol}{[ki.vol]}}", "brackets"),
            (r"\Sense{x \Spoken{kivol}{ki.vol*}}", "nucleus"),
            (r'\Sense{x \Spoken{niä}{ni"ä}}', "syllable dot"),
            (r'\Sense{x \Spoken{kivol}{"ki. vol}}', "after a syllable dot"),
            (r'\Sense{x \Spoken{sempul}{"sEm.p\uU l}}', r"write u"),
            (r"\Sense{x \Spoken{mehawntsyokx}{mawn.tsjok'}}", r"write \Spoken*"),
            (r'\Sense{x \Spoken{sìn peyì}{sIm.pE."jI}}', r"'n' against 'm'"),
            (r'\Sense{x \Spoken*{kivol}{"ki.vol}}', "drop the star"),
            (r'\Sense{x \Spoken*{mehawnven}{mawn. "vEn}}', "after a syllable dot"),
            (r"\Sense{x \Spoken{don}{don}}", "not among the Forest sounds"),
            (r"\Sense{x \Spoken[Reef]{tsun}{ts\uU n}}", "Reef says u or U"),
            (r"\Sense{x \Use[idiom, !stress change!]{y}}", "no ! in a label"),
            (r"\Derivatives{\Derivative{fteke}{\Note{requires \N!{<iv>}} so that not}}", "holds a reference"),
        ):
            with self.subTest(source=source):
                messages = mark_errors(source)
                self.assertEqual(len(messages), 1, messages)
                self.assertIn(expected, messages[0])
        self.assertEqual(
            mark_errors(
                r"\Headword{<alm>}{\Pronunciation{al.m} \Grammar{inf.} \InfixSlot{pre-1}"
                r" \Sense{\Control{-} x \Ordinal{12}, \Numeral{4096}, \Fraction{1}{7}.}}"
            ),
            [],
        )
        # a Reef word without [Reef]: Reef's sounds and Reef's spelling; an
        # option other than [Reef], the word then read as Forest
        for source, expected in (
            (r"\Sense{x \Spoken{chal}{tSal}}", r"where the word is said in Reef, \Spoken[Reef]"),
            (r"\Sense{x \Spoken[reef]{don}{don}}", "must be [Reef]"),
        ):
            with self.subTest(source=source):
                self.assertTrue(any(expected in message for message in mark_errors(source)))
        # spelled out, in Forest, or in Reef with [Reef], its u tense or lax;
        # departing, with the star
        for source in (
            r'\Sense{x \Note{e.g. \Spoken{kintrr\cp{am}}{kin.trr."am}}}',
            r"\Sense{x \Spoken{Sempul Lì'fyayä}" r'{"sEm.pul "lIP.fja.jä}}',
            r"\Sense{x \Spoken[Reef]{tsun}{tsun} and \Spoken[Reef]{tsùn}{tsUn}}",
            r"\Sense{x \Note{\Spoken[Reef]{chal}{tSal}}}",
            r"\Sense{x \Note{\Spoken*{mehawn\cp{tsyokx}}" r"""{mawn."tsjok'}}}""",
        ):
            with self.subTest(source=source):
                self.assertEqual(mark_errors(source), [])

    def test_bold_phrase_and_mention_are_noticed(self) -> None:
        source = (
            r"\Headword{ta}{\Pronunciation{ta} \Grammar{adp.} \Sense{from."
            r" \B{lu fkoru yayayr}, to be confused. \B{trram} \B{ta}}}"
        )
        notices = [(kind, message) for _, kind, message in bold_notices(Path("t.tex"), source, {"trram": "trram", "ta": "ta"})]
        self.assertEqual([kind for kind, _ in notices], ["bold phrase", "bold mention"])
        self.assertIn("\\N!{trram}", notices[1][1])

    def test_bold_word_before_a_label_is_no_phrase(self) -> None:
        source = r"\Headword{'aw}{\Pronunciation{Paw} \Grammar{num.} \Sense{one. \Note{base: \B{'aw-}, rest: \N!{-aw}}}}"
        self.assertEqual(list(bold_notices(Path("t.tex"), source, {})), [])

    def test_italic_english_word_spelled_like_a_headword_is_noticed(self) -> None:
        # a Na'vi word in \emph is an error (check_names); an English one may be either
        source = (
            r"\begin{Chapter}{T}{T \I{t} (\emph{tìftang})}"
            r"\Headword{ta}{\Pronunciation{ta} \Grammar{adp.} \Sense{from."
            r" \Example{Oe.}{Use \emph{var} like \emph{new}, \N*{ikran}; \emph{really}.}{k}}}"
            r"\end{Chapter}"
        )
        notices = list(italic_notices(Path("t.tex"), source, {"ikran", "new", "var", "ta", "tìftang"}))
        self.assertEqual(len(notices), 1, notices)
        _, kind, message = notices[0]
        self.assertEqual(kind, "italic Na'vi")
        self.assertIn("\\N*{new}", message)


class FrontMatterTests(unittest.TestCase):
    """Markup that prints wrong anywhere, and leftovers in comments."""

    def test_markup_that_prints_wrong_is_an_error(self) -> None:
        for markup, expected in (
            # the index's command: indents a paragraph, sets no item
            (r"\begin{itemize}\item a \subitem b\end{itemize}", "\\subitem"),
            # a line break ending the paragraph: an empty line, badness 10000
            ("\\begin{tabular}{l}a\\end{tabular} \\\\\n\nNote", "\\end{tabular}"),
            # the tie set over the bracket
            (r"\I{\t{[ts}Un]}", "\\t{"),
        ):
            with self.subTest(markup=markup):
                messages = check_hand_markup_messages(markup)
                self.assertEqual(len(messages), 1, messages)
                self.assertIn(expected, messages[0])

    def test_the_same_written_right_passes(self) -> None:
        for markup in (
            r"\begin{itemize}\item a \begin{itemize}\item b\end{itemize}\end{itemize}",
            "\\begin{tabular}{l}a \\\\\n\\end{tabular}\n\n\\medskip\nNote",
            r"\I{tsUn}",
        ):
            with self.subTest(markup=markup):
                self.assertEqual(check_hand_markup_messages(markup), [])

    def test_front_matter_markup_a_macro_sets_is_an_error(self) -> None:
        for markup, expected in (
            # numbers are generated; a reference prints its target's
            (r"e.g. \B{pxen\textsuperscript{\on{2}}} \emph{trial}", "homograph number"),
            (r"\B{pum} \I{pum} (\textsc{rn:} \B{pùm} \I{pUm})", "\\Reef"),
            (r"\include{03_ipa}", "\\input"),
        ):
            with self.subTest(markup=markup):
                messages = check_hand_markup_messages(markup)
                self.assertEqual(len(messages), 1, messages)
                self.assertIn(expected, messages[0])

    def test_a_hyphenated_example_breaks_as_the_build_does(self) -> None:
        source = (
            r"\B{fayhilvanit} breaks as \B{fay-hil-van-it}, \B{ter-kup} as it should; "
            r"*\B{ay-ya-yo-l} is a counter-example, \B{-ti} and \B{tì-} affixes."
        )
        messages = check_hand_markup_messages(source)
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("fay-hil-va-nit", messages[0])
        # a letter's entries are not examples of the rule
        self.assertEqual(chapter_markup(r"\Sense{\Example{fay-hil-van-it}{x.}{k}}"), [])

    def test_a_commented_out_input_include_or_end_is_an_error(self) -> None:
        source = "\n".join((
            r"\input{06_a} % the letters",
            r"% \include{01_intro}",
            r"%\input{37_change}",
            r"  % \end{document}",
            r"\% \input{x}",
            r"% the letters",
        ))
        found = list(check_leftovers(Path("00_dict.tex"), source))
        self.assertEqual([location.line for location, _ in found], [2, 3, 4], found)
        self.assertIn("leftover", found[0][1])


def head_comment_errors(*lines: str) -> list[tuple[int, str]]:
    source = "\n".join((r"\begin{Chapter}{K}{K}", *lines, r"\end{Chapter}"))
    return [(location.line, message) for location, message in check_head_comments(Path("18_k.tex"), source)]


class HeadCommentTests(unittest.TestCase):
    def test_the_displayed_spelling_above_each_head_passes(self) -> None:
        self.assertEqual(head_comment_errors(
            "  % Kiri",
            r"  \Headword{\cp{Ki}ri}{\Pronunciation{x} \Grammar{n.} \Sense{x.}}",
            "",
            "  % ‹eyk›",
            r"  \Headword{<eyk>}{\Pronunciation{x} \Grammar{inf.} \Sense{x.}}",
            "",
            "  % tì- + ‹us›",
            r"  \Headword[tì-<us>]{tì- + <us>}{\Pronunciation{x} \Grammar{circumfix} \Sense{x.}}",
            "",
            "  % ay+",
            r"  \Headword{ay+}{\Pronunciation{x} \Grammar{pref.} \Sense{x.}}",
            "",
            "  % tute",
            r"  \Headword[tute2]{tute}{\Pronunciation{x} \Grammar{n.} \Sense{x.}}",
        ), [])

    def test_a_missing_or_other_comment_is_an_error(self) -> None:
        found = head_comment_errors(
            r"  \Headword{\cp{Ki}ri}{\Pronunciation{x} \Grammar{n.} \Sense{x.}}",
            "",
            "  % kiri",
            r"  \Headword{\cp{Ki}ri}{\Pronunciation{x} \Grammar{n.} \Sense{x.}}",
            "",
            "  % tute 2",
            r"  \Headword[tute2]{tute}{\Pronunciation{x} \Grammar{n.} \Sense{x.}}",
            "",
            "  % srak / srake",
            r"  \Headword{srak}{\Pronunciation{x} \Grammar{part.} \Sense{x.}}",
            "",
            "  %",
            r"  \Headword{fil}{\Pronunciation{x} \Grammar{n.} \Sense{x.}}",
            "",
            "  %'aku",
            r"  \Headword{'aku}{\Pronunciation{x} \Grammar{n.} \Sense{x.}}",
        )
        self.assertEqual([line for line, _ in found], [2, 5, 8, 11, 14, 17], found)
        self.assertIn("% Kiri", found[0][1])
        self.assertIn("% tute", found[2][1])


def layout_errors(*lines: str, end: str = "\n") -> list[tuple[int, str]]:
    """The layout errors of a letter holding lines, its Chapter's begin on line 1."""
    source = "\n".join((r"\begin{Chapter}{K}{K}", *lines, r"\end{Chapter}")) + end
    return [(location.line, message) for location, message in check_source_layout(Path("18_k.tex"), source)]


# A letter laid out as the reference states: one blank line round each entry,
# two spaces per open brace, each part on a line of its own.
LAID_OUT = (
    "",
    "  % kame",
    r"  \Headword{\cp{ka}me}{",
    r'    \Pronunciation{"ka.mE}',
    r"    \Grammar{vtr.}",
    r"    \Sense{see. \Note{spiritually}.",
    r"      \Example{Oel ngati kameie.}{I see you.}{k}",
    r"      \Use[idiom]{",
    r"        \Example{Kame.}{See.}{k}[see]",
    r"      }",
    r"    }",
    r"    \Sense{understand.}",
    r"    \Form{\cp{ka}mie}{-ie-}{",
    r"      \Pronunciation{x}",
    r"      \Grammar{vtr.}",
    r"      \Sense{see, as a wish.",
    r"        \Example{Kameie.}{I see.}{k}",
    r"      }",
    r"    }",
    r"    \Form{\cp{ka}mo}{-o}{",
    r"      \Pronunciation{x}",
    r"      \Grammar{vtr.}",
    r"      \Sense{see sometime.}",
    r"    }",
    r"    \Etymology{ka, me}",
    r"    \Derivatives{",
    r"      \Derivative{tìkameie}{understanding}",
    r"    }",
    r"    \SeeAlso{nume}",
    r"    \Sources{",
    r"      \SourceFor{k}{spelling, meaning}",
    r"      \SourceFor{k2}{colloquial pronunciation, variant}",
    r"    }",
    r"  }",
    "",
    "  % kan",
    r"  \Headword{kan}{",
    r"    \Pronunciation{x}",
    r"    \Grammar{vtr.}",
    r"  }",
    "",
)


class SourceLayoutTests(unittest.TestCase):
    def test_a_letter_laid_out_as_stated_passes(self) -> None:
        self.assertEqual(layout_errors(*LAID_OUT), [])

    def test_tabs_trailing_and_double_spaces_are_errors(self) -> None:
        lines = list(LAID_OUT)
        lines[4] = lines[4] + " "
        lines[5] = lines[5].replace(". ", ".  ")
        lines[6] = "\t  " + lines[6].lstrip()
        found = layout_errors(*lines)
        self.assertEqual([line for line, _ in found], [6, 7, 8], found)
        self.assertIn("trailing", found[0][1])
        self.assertIn("two spaces", found[1][1])
        self.assertIn("tab", found[2][1])

    def test_a_space_just_inside_a_brace_is_an_error(self) -> None:
        lines = list(LAID_OUT)
        lines[11] = r"    \Sense{ understand.}"
        lines[24] = r"    \Etymology{ka, me }"
        lines[26] = r"      \Derivative{tìkameie}{understanding} % { a comment }"
        found = layout_errors(*lines)
        self.assertEqual([line for line, _ in found], [13, 26], found)
        self.assertIn("space just inside a brace", found[0][1])
        # a control space before a brace is a space that prints
        lines = list(LAID_OUT)
        lines[11] = r"    \Sense{understand\ }"
        self.assertEqual(layout_errors(*lines), [])

    def test_an_indent_not_two_spaces_per_open_brace_is_an_error(self) -> None:
        lines = list(LAID_OUT)
        lines[8] = "  " + lines[8]
        lines[10] = lines[10][2:]
        lines[1] = lines[1][2:]
        found = layout_errors(*lines)
        self.assertEqual([line for line, _ in found], [3, 10, 12], found)
        self.assertIn("indented 10 spaces, not 8", found[1][1])

    def test_a_part_after_other_text_on_its_line_is_an_error(self) -> None:
        for line, macro in (
            (r"    \Sense{see. \Example{Kame.}{See.}{k}}", "Example"),
            (r"    \Sense{\Use[idiom]{see.}}", "Use"),
            (r"    \Sense{see.} \SeeAlso{nume}", "SeeAlso"),
            (r"    \Pronunciation{x} \Grammar{vtr.} \Sense{see.}", "Grammar"),
            (r"    \Pronunciation{x} \Variant{kam}{\Pronunciation{kam}}", "Variant"),
            (r"    \Grammar{vtr.} \Sense{see.}", "Sense"),
            (r"    \Form{\cp{ka}mo}{-o}{\Pronunciation{x} \Sense{see.} \SeeAlso{nume}}", "Pronunciation"),
            (r"    \Form{\cp{ka}mo}{-o}{\Sense{see.}}", "Sense"),
            (r"    \Sense{\Use[idiom]{\SubUse[x]{see.}}}", "Use"),
        ):
            with self.subTest(line):
                lines = list(LAID_OUT)
                lines[11] = line
                found = layout_errors(*lines)
                self.assertEqual([number for number, _ in found], [13], found)
                self.assertIn(f"\\{macro} after other text", found[0][1])

    def test_a_part_closed_after_other_text_is_an_error(self) -> None:
        lines = list(LAID_OUT)
        lines[8:10] = [lines[8] + "}"]
        lines[25:27] = [r"      \Derivative{tìkameie}{understanding}}"]
        found = layout_errors(*lines)
        self.assertEqual([line for line, _ in found], [10, 27], found)
        self.assertIn("closing brace", found[0][1])

    def test_an_argument_spanning_lines_may_close_after_text(self) -> None:
        lines = list(LAID_OUT)
        lines[6:7] = [r"      \Example{Oel ngati", r"        kameie.}{I see you.}{k}"]
        lines[27:28] = [r"      \Derivative{tìkameie}{understanding,", r"        insight}"]
        self.assertEqual(layout_errors(*lines), [])

    def test_two_closing_braces_on_a_line_are_an_error(self) -> None:
        lines = list(LAID_OUT)
        lines[17:19] = ["      }}"]
        found = layout_errors(*lines)
        self.assertEqual([line for line, _ in found], [19], found)

    def test_blank_lines_stand_once_between_entries_only(self) -> None:
        inside = list(LAID_OUT)
        inside.insert(11, "")
        self.assertEqual([line for line, _ in layout_errors(*inside)], [13])
        twice = list(LAID_OUT)
        twice.insert(34, "")
        found = layout_errors(*twice)
        self.assertEqual([line for line, _ in found], [37], found)
        self.assertIn("two blank lines", found[0][1])
        none = list(LAID_OUT)
        del none[34]
        found = layout_errors(*none)
        self.assertEqual([line for line, _ in found], [36], found)
        self.assertIn("blank line", found[0][1])

    def test_the_file_ends_with_one_newline(self) -> None:
        self.assertEqual([line for line, _ in layout_errors(*LAID_OUT, end="")], [43])
        self.assertEqual([line for line, _ in layout_errors(*LAID_OUT, end="\n\n")], [44])

    def test_a_file_without_a_letter_is_not_checked(self) -> None:
        self.assertEqual(list(check_source_layout(Path("00_dict.tex"), "x  y \n\n\n")), [])


class MainTests(unittest.TestCase):
    """A run over a repository's .tex files: the errors main reports itself,
    the notices switch and the abbreviations table."""

    ENTRY = "\n".join((
        "",
        "  % kxu",
        r"  \Headword{kxu}{",
        r"    \Pronunciation{k'u}",
        r"    \Reef{gu}",
        r"    \Grammar{n.}",
        r"    \Sense{harm.}",
        "  }",
        "",
        "  % ta",
        r"  \Headword{ta}{",
        r"    \Pronunciation{ta}",
        r"    \Grammar{adp.}",
        r"    \Sense{from, unlike \B{kxu}.}",
        "  }",
        "",
    ))
    ROWS = frozenset(ALL_LABELS)

    @staticmethod
    def row_id(number: int) -> str:
        """The ID of the table's row of that number."""
        return "rw" + "".join(ID_ALPHABET[number // 32**place % 32] for place in (3, 2, 1, 0))

    def run_main(
        self, letter: str, *arguments: str, rows: frozenset[str] = ROWS, files: dict[str, str] | None = None,
        edit: Callable[[str], str] = lambda table: table,
    ) -> tuple[int, str]:
        """main on a repository of the letter, the Abbreviations chapter with
        rows, each with an ID (row_id), as edit leaves it, and files."""
        with tempfile.TemporaryDirectory() as folder:
            repository = Path(folder)
            for name, text in (files or {}).items():
                (repository / name).write_text(text, encoding="utf-8")
            table = "".join(
                rf"\Abbreviation<{MainTests.row_id(number)}>{{{row}}}{{x}}" + "\n" for number, row in enumerate(sorted(rows))
            )
            table += "".join(
                rf"\Abbreviation*<{MainTests.row_id(number)}>{{{sign}}}{{x}}" + "\n"
                for number, sign in enumerate(sorted(ALL_SIGNS), len(rows))
            )
            table = edit(table)
            (repository / "05_abbr.tex").write_text(
                "x\n" + r"\begin{AbbreviationTable}{Labels}{2cm}" + "\n" + table + r"\end{AbbreviationTable}" + "\n",
                encoding="utf-8",
            )
            (repository / "10_t.tex").write_text(
                r"\begin{Chapter}{T}{T}" + "\n" + letter + "\n" + r"\end{Chapter}" + "\n", encoding="utf-8"
            )
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                status = main(list(arguments), repository)
        return status, output.getvalue()

    def test_a_sound_repository_passes_and_counts_its_notices(self) -> None:
        status, output = self.run_main(self.ENTRY)
        self.assertEqual(status, 0, output)
        self.assertIn("Dictionary validation passed", output)
        # the fixture's table rows are labels no entry uses: notices too
        self.assertIn("rarely used abbreviations, 1 bold mention; run with --notices", output)
        self.assertNotIn("notice: ", output)

    def test_notices_switch_lists_each_notice(self) -> None:
        status, output = self.run_main(self.ENTRY, "--notices")
        self.assertEqual(status, 0, output)
        self.assertIn(r"10_t.tex:15: notice: \B{kxu} is spelled like 'kxu'", output)

    SOURCES = "\n".join((
        r"\DefineSite{b}{b}{blog}",
        r"\DefineSource{b-x}{b}{https://x/}{2010}",
        r"\DefineSource{b-y}{b}{https://y/}{2010-01-30}",
        "",
    ))
    SOURCED_ENTRY = "\n".join((
        "",
        "  % kxu",
        r"  \Headword{kxu}{",
        r"    \Pronunciation{k'u}",
        r"    \Reef{gu}",
        r"    \Grammar{n.}",
        r"    \Sense{harm.}",
        r"    \Sources{",
        r"      \SourceFor{b-x}{spelling, meaning}",
        r"      \SourceFor{b-y}{meaning changed}",
        "    }",
        "  }",
        "",
        "  % ta",
        r"  \Headword{ta}{",
        r"    \Pronunciation{ta}",
        r"    \Grammar{adp.}",
        r"    \Sense{from.}",
        "  }",
        "",
        "  % fo",
        r"  \Headword{fo}{",
        r"    \Pronunciation{fo}",
        r"    \Grammar{pn.}",
        r"    \Sense{they.}",
        r"    \Sources{",
        r"      \SourceFor{b-y}{spelling, meaning}",
        "    }",
        "  }",
        "",
    ))

    def test_a_converted_repository_passes_with_no_changeover_line(self) -> None:
        status, output = self.run_main(self.SOURCED_ENTRY, files={"05_sources.tex": self.SOURCES})
        self.assertEqual(status, 0, output)
        self.assertNotIn("Changeover", output)
        self.assertNotIn("notice: ", output)
        status, output = self.run_main(self.SOURCED_ENTRY, "--notices", files={"05_sources.tex": self.SOURCES})
        self.assertEqual(status, 0, output)
        self.assertNotIn("Changeover", output)

    def test_an_undated_definition_fails_the_run(self) -> None:
        sources = self.SOURCES.replace(r"{https://x/}{2010}", r"{https://x/}{}")
        status, output = self.run_main(self.SOURCED_ENTRY, files={"05_sources.tex": sources})
        self.assertEqual(status, 1, output)
        self.assertIn("05_sources.tex:2: error: source 'b-x' has no date", output)
        self.assertIn("Dictionary validation failed with 1 error(s)", output)

    def test_each_old_form_fails_the_run(self) -> None:
        entry = (
            self.SOURCED_ENTRY.replace(r"{b-x}{spelling, meaning}", r"{b-x}{first appearance, meaning}")
            .replace(r"{b-y}{meaning changed}", r"{b-y}{correction}")
            .replace(r"\Sense{from.}", r"\Sense{from. \Source{b-y}}")
            .replace(r"{b-y}{spelling, meaning}", r"{b-y}{}")
        )
        status, output = self.run_main(entry, files={"05_sources.tex": self.SOURCES})
        self.assertEqual(status, 1, output)
        self.assertIn(r"10_t.tex:10: error: \SourceFor{b-x}: unknown reason 'first appearance'", output)
        self.assertIn(r"10_t.tex:11: error: \SourceFor{b-y}: unknown reason 'correction'", output)
        self.assertIn(r"10_t.tex:19: error: \Source in the text", output)
        self.assertIn(r"10_t.tex:28: error: \SourceFor{b-y}{}: no reasons", output)
        self.assertNotIn("Changeover", output)

    def test_one_way_see_also_is_an_error(self) -> None:
        entry = self.ENTRY.replace(r"\Sense{from, unlike \B{kxu}.}", "\\Sense{from.}\n    \\SeeAlso{kxu}")
        status, output = self.run_main(entry)
        self.assertEqual(status, 1, output)
        self.assertIn(r"10_t.tex:16: error: \SeeAlso 'kxu' does not list 'ta'", output)

    def test_unknown_argument_is_a_usage_error(self) -> None:
        status, output = self.run_main(self.ENTRY, "--all")
        self.assertEqual(status, 2)
        self.assertIn("usage", output)

    def test_macro_missing_an_argument_is_an_error(self) -> None:
        status, output = self.run_main(self.ENTRY + "\n" + r"\Spoken{tsa}")
        self.assertEqual(status, 1, output)
        self.assertIn(r"10_t.tex:18: error: \Spoken is missing an argument", output)

    def test_empty_anchor_is_an_error(self) -> None:
        status, output = self.run_main(self.ENTRY + "\n" + r"\Headword[]{x}{\Pronunciation{ta} \Grammar{n.}}")
        self.assertEqual(status, 1, output)
        self.assertIn(r"10_t.tex:18: error: \Headword has an empty anchor", output)

    def test_label_missing_from_the_abbreviations_table_is_an_error(self) -> None:
        status, output = self.run_main(self.ENTRY, rows=self.ROWS - {"dual"})
        self.assertEqual(status, 1, output)
        # reported at the table's start
        self.assertIn("05_abbr.tex:2: error: label 'dual' is missing", output)

    def test_leftovers_are_checked(self) -> None:
        status, output = self.run_main(self.ENTRY, files={"00_dict.tex": "\\input{10_t}\n% \\end{document}\n"})
        self.assertEqual(status, 1, output)
        self.assertIn("00_dict.tex:2: error: ", output)


class PunctuationTests(unittest.TestCase):
    """Slips of punctuation a rule can see: doubled end marks, a mark after an
    example or a relation list, a space before a mark, i.e. without its
    period, a period in a number, brackets and quotes that do not pair."""

    def test_slips_are_errors(self) -> None:
        for markup, expected in (
            (r"\Example{Kempe leren?}{What's happenin'?.}{k}", "?."),
            (r"\Example{Tewti!}{Wow!.}{k}", "!."),
            (r"\Sense{x. \Example{Oe.}{I.}{k}.}", "after an example"),
            (r"\Sense{x. \Example*{oe}{I}.}", "after an example"),
            (r"\Sense{x.} \SeeAlso{zum}.", "after a relation list"),
            (r"\Sense{x.} \SeeAlso{zum};", "after a relation list"),
            (r"\Sense{powerful .}", "space before"),
            (r"\Example{Oe.}{I , you.}{k}", "space before"),
            (r"\Sense{a, b ; c.}", "space before"),
            (r"\Example{Oe.}{fall (i.e, ``consequences'').}{k}", "i.e.,"),
            (r"\Sense{say (e.g, hello).}", "e.g.,"),
            (r"\Sense{\on{512}, \on{1.000}.}", "period between digits"),
            (r"\Sense{others (forms:) a, b).}", "bracket"),
            (r"\Sense{others (a, b.}", "bracket"),
            (r"\Example{Oe.}{``How are you?'}{k}", "``"),
            (r"\Sense{`s.o. looks good.}", "`"),
            (r"\Use[with (x]{y.}", "bracket"),
            (r"\Derivative{x}{a (b}", "bracket"),
        ):
            with self.subTest(markup=markup):
                messages = chapter_markup(markup)
                self.assertEqual(len(messages), 1, messages)
                self.assertIn(expected, messages[0])

    def test_sound_punctuation_passes(self) -> None:
        for markup in (
            r"\Example{Kempe leren?}{What's happenin'?}{k} \Example{Oe.}{I.}{k}",
            r"\Example{Oe.}{``Wow!''.}{k}",
            r"\Sense{x \Note{y}. \Example{Oe.}{I (or: me).}{k}} \SeeAlso{zum}",
            r"\Sense{i.e., that one; e.g. this.}",
            r"\Sense{\on{10,000}, \on{1000}, 1.5.}",
            r"\Example{Oe.}{Hmm . . . well.}{k}",
            r"\Example{Oe.}{the word `zum' (``hole'').}{k}",
            r"\Sense{(\Note{x}) y (z (w)).}",
            r"\Pronunciation{nI.'mun .} \Grammar{adv.} \Sense{x.}",
            r"\Example{Fnu, fnu, wäpan wä ku {|} Uo tsaìpxa.}{Quiet | Behind.}{k}",
            r"\SubUse[x]{\Example{a}{`five'}{k}, \emph{or} \Example{b}{`five'}{k}}",
        ):
            with self.subTest(markup=markup):
                self.assertEqual(chapter_markup(markup), [])

    def test_outside_the_letters_passes(self) -> None:
        self.assertEqual(check_hand_markup_messages(r"\Sense{powerful .} Wow!."), [])


def final_mark_findings(source: str) -> list[str]:
    macros = [m for m in walk(source, Path("t.tex"), 0, len(source)) if m.complete]
    return [message for _, message in check_final_marks(macros)]


class FinalMarkTests(unittest.TestCase):
    """A gloss, a use's or sub-use's body before its first example or use,
    and a translation end in . ? or !: else an error."""

    def test_gloss_without_a_final_mark_is_an_error(self) -> None:
        for body in (
            r"\Sense{designer}",
            r"\Sense{sorrow \Example{Oe.}{I.}{k}}",
            r"\Sense{noise \Note{sound that is startling} \Example{Oe.}{I.}{k}}",
            r"\Sense{x. \Use[idiom]{shine (of the sun) \Example{Oe.}{I.}{k}}}",
            r"\Sense{x. \Use[idiom]{\Phrase{na fkxen}{to go to waste \Literally{`like food'}}}}",
            r"\Sense{x. \Use[with \N!{a}]{\Phrase{krr a | a krr}{when}}}",
            r"\Sense{x. \Example{Oe.}{You should have gone \Literally{`it would'}}{k}}",
            r"\Sense{x. \Example*{oe}{I}}",
            r"\Sense{hiss (at s.o.) \Example{Oe.}{I.}{k}}",
            r"\Sense{\Grammar{pn.} \emph{short for} \N!{a} \emph{with adp.s} \Example{Oe.}{I.}{k}}",
        ):
            with self.subTest(body=body):
                findings = final_mark_findings(entry(body))
                self.assertEqual(len(findings), 1, findings)

    def test_gloss_with_a_final_mark_passes(self) -> None:
        for body in (
            r"\Sense{designer.}",
            r"\Sense{which kind?}",
            r"\Sense{``Well done!''}",
            r"\Sense{then \Note{for counterfactuals}.}",
            r"\Sense{x. \Note{y}}",
            r"\Sense{x \Literally{y}.}",
            r"\Sense{x (y).}",
            r"\Sense{delta tree, \Scientific{magellum triangulare}.}",
            r"\Sense{sorrow. \Example{Oe.}{I.}{k}}",
            r"\Sense{x. \Example{Oe.}{``I.''}{k} \Example{Oe.}{I? \Literally{me}}{k}}",
            r"\Sense{\Grammar{adj.} \Use[idiom]{\Example{Oe.}{I.}{k}}}",
            r"\Sense{x. \Use[with verbs]{\Phrase{a}{b}, c; \Phrase{d}{e}.}}",
            r"\Sense{x. \Phrase{tsavur}{that story}.}",
            r"\Sense{x. \Example{Oe.}{How old are you? [formal]}{k} \Example{Oe.}{Once upon a time …}{k}}",
            r"\Sense{x; \N!{a}, y; etc. \SeeAlso{-am}}",
            r"\Sense{the dative case: \Example{Oe.}{I.}{k}}",
            r"\Sense{x. \Use[as]{\B{a}, \B{b}, \N!{c}}}",
            r"\Sense{x. \Use[in comparisons]{as \Grammar{adj.} as \Grammar{n.} \Example{Oe.}{I.}{k}}}",
            r"\Sense{x. \Example{Oe.}{yes, but…}{k}}",
            r"\Sense{x. \Example{Oe.}{`five o'clock' \Literally{fifth hour}}{k}}",
            r"\Sense{x. \Example{Oe.}{``… but that is for another time''}{k}}",
        ):
            with self.subTest(body=body):
                self.assertEqual(final_mark_findings(entry(body)), [])

    def test_a_translation_in_a_name_entry_is_read(self) -> None:
        findings = final_mark_findings(
            r"\Headword{Rini}{\Pronunciation{Ri.ni} \Grammar{n.} \Category{female name}"
            r"\Sense{, Rini \Example{Oe.}{I am Rini}{k}}}"
        )
        self.assertEqual(len(findings), 1, findings)

    def test_names_and_label_only_senses_pass(self) -> None:
        self.assertEqual(
            final_mark_findings(
                r"\Headword{Rini}{\Pronunciation{Ri.ni} \Grammar{n.} \Category{female name}\Sense{, Rini}}"
                + entry(r"\Sense{\Grammar{adj.}}")
            ),
            [],
        )


def family_macros(*entries: str) -> list[Macro]:
    source = "\n".join(entries)
    return [macro for macro in walk(source, Path("t.tex"), 0, len(source)) if macro.complete]


def family_errors(*entries: str) -> list[str]:
    return [message for _, message in check_label_families(family_macros(*entries))]


def family_notices(*entries: str) -> list[tuple[str, str]]:
    return [(kind, message) for _, kind, message in label_notices(family_macros(*entries))]


def head(display: str, labels: str, body: str = "x.") -> str:
    return r"\Headword{" + display + r"}{\Pronunciation{x} " + labels + " " + body + "}"


class HeadwordsLikeFormsTests(unittest.TestCase):
    PE = head("-pe", r"\Grammar{suf.} \Category{prod.}")
    TU = head("-tu", r"\Grammar{suf.} \Category{unprod.}")
    PAM = head("pam", r"\Grammar{n.}", r"\Sense{sound.} \Form{\cp{pam}pe}{-pe}{\Grammar{inter.} \Sense{which sound?}}"
               r" \Form{\cp{pam}tu}{-tu}{\Grammar{n.} \Sense{sounder.}}")

    TSAMPE = head(r"\cp{tsam}pe", r"\Grammar{inter.}", r"\Sense{which war?} \Etymology{tsam, -pe}")

    def like_forms(self, *entries: str) -> list[str]:
        return [m for m in family_errors(*entries) if "FORM_STAYS" in m]

    def test_headword_of_one_word_and_a_productive_affix_building_forms_is_an_error(self) -> None:
        messages = self.like_forms(self.PE, self.TU, self.PAM, self.TSAMPE)
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("'tsampe'", messages[0])
        self.assertIn("form of 'tsam'", messages[0])
        self.assertNotIn("headwords like forms", [kind for kind, _ in family_notices(self.PE, self.TU, self.PAM, self.TSAMPE)])

    def test_the_same_headword_ruled_a_stay_or_written_a_form_passes(self) -> None:
        with mock.patch("validate_dictionary.FORM_STAYS", frozenset({"tsampe"})):
            self.assertEqual(self.like_forms(self.PE, self.TU, self.PAM, self.TSAMPE), [])
        tsam = head("tsam", r"\Grammar{n.}", r"\Sense{war.} \Form{\cp{tsam}pe}{-pe}{\Grammar{inter.} \Sense{which war?}}")
        self.assertEqual(self.like_forms(self.PE, self.TU, self.PAM, tsam), [])

    def test_unproductive_affix_two_words_or_a_ruled_stay_pass(self) -> None:
        tsamtu = head(r"\cp{tsam}tu", r"\Grammar{n.}", r"\Sense{warrior.} \Etymology{tsam, -tu}")
        two = head(r"\cp{tsam}pampe", r"\Grammar{inter.}", r"\Sense{x.} \Etymology{tsam, pam, -pe}")
        stay = head(r"\cp{puk}tsyìp", r"\Grammar{n.}", r"\Sense{booklet.} \Etymology{puk, -tsyìp}")
        tsyip = head("-tsyìp", r"\Grammar{suf.} \Category{prod.}")
        pam = head("pam", r"\Grammar{n.}", r"\Sense{sound.} \Form{\cp{pam}tsyìp}{-tsyìp}{\Grammar{n.} \Sense{small sound.}}")
        self.assertEqual(self.like_forms(self.PE, self.TU, self.PAM, tsamtu, two), [])
        self.assertEqual(self.like_forms(tsyip, pam, stay), [])


class LabelFamilyTests(unittest.TestCase):
    def test_v_is_the_word_type_of_si_only(self) -> None:
        self.assertEqual(family_errors(head("si", r"\Grammar{v.} \Category{unprod.}")), [])
        messages = family_errors(head(r"\cp{txur}plltxe", r"\Grammar{v.}"))
        self.assertEqual(len(messages), 1)
        self.assertIn("v.", messages[0])
        self.assertIn("txurplltxe", messages[0])

    def test_ord_num_alone_is_an_error(self) -> None:
        messages = family_errors(head(r"\cp{'aw}ve", r"\Grammar{ord. num.}"))
        self.assertEqual(len(messages), 1)
        self.assertIn("ord. num., adj.", messages[0])
        self.assertEqual(family_errors(head("muve", r"\Grammar{ord. num., adj.}")), [])

    def test_a_categorys_row_in_a_derivative_gloss_is_an_error(self) -> None:
        messages = family_errors(
            head("'al", r"\Grammar{vtr.}", r"\Sense{waste.} \Derivatives{\Derivative{le'al}{wasteful (not for people)}}")
        )
        self.assertEqual(len(messages), 1)
        self.assertIn("nfp.", messages[0])
        self.assertEqual(
            family_errors(
                head("'al", r"\Grammar{vtr.}", r"\Sense{waste.} \Derivatives{\Derivative{le'al}{wasteful (\Category{nfp.})}}")
            ),
            [],
        )

    def test_a_form_of_si_may_be_typed_v(self) -> None:
        self.assertEqual(
            family_errors(head("si", r"\Grammar{v.}", r"\Form{s\cp{o}li}{<ol>}{\Grammar{v.} \Sense{did.}}")), []
        )

    def test_a_word_type_in_a_note_asks_for_grammar(self) -> None:
        messages = family_errors(head("x", r"\Grammar{n.}", r"\Sense{evening \Note{adv.}.}"))
        self.assertEqual(len(messages), 1)
        self.assertIn(r"\Grammar{adv.}", messages[0])

    def test_v_in_a_sense_or_a_form_is_an_error_too(self) -> None:
        self.assertEqual(
            len(family_errors(head("tul", r"\Grammar{n.}", r"\Sense{\Grammar{v.} run.}"))), 1
        )
        self.assertEqual(
            len(family_errors(head("tul", r"\Grammar{n.}", r"\Form{tu\cp{lol}}{<ol>}{\Grammar{v.} \Sense{ran.}}"))),
            1,
        )

    def test_num_alone_is_the_word_type_of_the_human_figures_only(self) -> None:
        self.assertEqual(
            family_errors(
                head("'eyt", r"\Grammar{num.}"),
                head("nayn", r"\Grammar{num.}"),
                head("kew", r"\Grammar{num.}"),
                head("vol", r"\Grammar{num., adj.}"),
                head("mawl", r"\Grammar{num., n.}"),
            ),
            [],
        )
        messages = family_errors(head(r"\cp{pu}kap", r"\Grammar{num.}"))
        self.assertEqual(len(messages), 1)
        self.assertIn("pukap", messages[0])
        self.assertIn("num., adj.", messages[0])

    def test_scientific_name_stands_under_flora_fauna_or_funga(self) -> None:
        self.assertEqual(
            family_errors(
                head("ikran", r"\Grammar{n.} \Category{fauna}", r"\Sense{banshee, \Scientific{x}.}"),
                head("rìk", r"\Grammar{n.}", r"\Sense{\Use[flora]{leaf, \Scientific{x}.} \Use[b]{y.}}"),
                head("rìk", r"\Grammar{n.}", r"\Sense{\Use[\Category{funga}]{y, \Scientific{x}.} \Use[b]{y.}}"),
                head("mìnyu", r"\Grammar{n.}", r"\Sense{turner.} \Sense{\Category{flora} lily, \Scientific{x}.}"),
                head("ewll", r"\Grammar{n.} \Category{flora}", r"\Form{ewl\cp{lo}}{-o}{\Sense{some plant, \Scientific{x}.}}"),
                head("'ewll", r"\Grammar{n.}", r"\Sense{plant.} \Derivatives{\Derivative{tìhawnuwll}{spartan, \Scientific{x}}}"),
            ),
            [],
        )
        messages = family_errors(head("tìhawnuwll", r"\Grammar{n.}", r"\Sense{spartan, \Scientific{x}.}"))
        self.assertEqual(len(messages), 1)
        self.assertIn("tìhawnuwll", messages[0])
        self.assertIn("flora", messages[0])

    def test_a_categorys_row_in_words_is_an_error(self) -> None:
        for body, label in (
            (r"\Sense{old \Note{not for people}.}", "nfp."),
            (r"\Sense{beautiful \Note{inner beauty, only for people}.}", "ofp."),
            (r"\Sense{\Use[only for people]{x.} \Use[b]{y.}}", "ofp."),
            (r"\Sense{nebula \Note{astronomical}.}", "astr."),
            (r"\Sense{be amazing \Note{slang}.}", "slang"),
            (r"\Sense{understood \Note{conv.}.}", "conv."),
            (r"\Sense{x. \Example{X.}{\Note{mil.} Y.}{k}}", "military"),
            (r"\Sense{I (\Ordinal{1} person singular; deferential or ceremonial).}", "hon."),
            (r"\Sense{he (deferential form).}", "hon."),
            (r"\Sense{excuse me \Note{said to attract s.o.'s attention in honorific language}.}", "hon."),
        ):
            with self.subTest(body=body):
                messages = family_errors(head("x", r"\Grammar{adj.}", body))
                self.assertEqual(len(messages), 1, messages)
                self.assertIn("says the label", messages[0])
                self.assertIn(label, messages[0])

    def test_notes_that_only_mention_a_label_pass(self) -> None:
        self.assertEqual(
            family_errors(
                head("x", r"\Grammar{adj.}", r"\Sense{dim \Note{of a person}, stupid.}"),
                head("x", r"\Grammar{n.}", r"\Sense{x \Note{name of a sacred river}.}"),
                head("x", r"\Grammar{n.} \Category{nfp.}", r"\Sense{\Use[flora]{leaf.} \Use[b]{y.}}"),
                head("x", r"\Grammar{vin.}", r"\Sense{\Use[of astronomical bodies rising]{rise.} \Use[b]{y.}}"),
                head("x", r"\Grammar{n.}", r"\Sense{honorific language \Note{as in ceremonial speech}.}"),
                head("x", r"\Grammar{pn.} \Category{hon.}", r"\Sense{I (\Ordinal{1} person singular).}"),
            ),
            [],
        )

    def test_hon_on_a_derivative_line_is_its_own_bracket(self) -> None:
        self.assertEqual(
            family_errors(
                head(
                    "oe",
                    r"\Grammar{pn.}",
                    r"\Sense{I.} \Derivatives{\Derivative{ohe}{I (\Ordinal{1} person singular) (\Category{hon.})}}",
                )
            ),
            [],
        )

    def test_a_lower_case_headword_with_a_name_category_is_an_error(self) -> None:
        self.assertEqual(
            family_errors(
                head(r"Tsu'\cp{tey}", r"\Grammar{n.} \Category{male name}"),
                head(r"\cp{O}langi", r"\Grammar{n.} \Category{clan name}"),
                head(r"\cp{Mo}'ara", r"\Grammar{n.}", r"\Sense{gathering place.} \Sense{\Category{name} a valley.}"),
                head(r"\cp{Fran}se", r"\Grammar{uncountable n.} \Category{language name, loan}"),
                # a common word whose other sense is a name
                head(r"\cp{se}ze", r"", r"\Sense{\Grammar{n.} a flower.} \Sense{\Grammar{n.} \Category{name} x.}"),
            ),
            [],
        )
        messages = family_errors(head(r"\cp{swo}tulu", r"\Grammar{n.} \Category{name}"))
        self.assertEqual(len(messages), 1)
        self.assertIn("lower case", messages[0])
        self.assertIn("swotulu", messages[0])
        # a language's name too, and in a sense
        for entry in (
            head(r"\cp{fran}se", r"\Grammar{uncountable n.} \Category{language name}"),
            head(r"\cp{fran}se", "", r"\Sense{\Grammar{uncountable n.} \Category{language name} x.}"),
        ):
            with self.subTest(entry=entry):
                messages = family_errors(entry)
                self.assertEqual(len(messages), 1)
                self.assertIn("lower case", messages[0])

    def test_every_affix_is_marked_productive_or_not(self) -> None:
        self.assertEqual(
            family_errors(
                head("fì-", r"\Grammar{pref.} \Category{prod.}"),
                head("me+", r"\Grammar{pref.} \Category{prod., dual}"),
                head("sna-", r"\Grammar{pref.}", r"\Sense{\Category{prod.} x.} \Sense{\Category{unprod.} y.}"),
                head("nì-", r"\Grammar{pref.}", r"\Sense{\Use[prod., on adj.s]{x.} \Use[unprod., on others]{y.}}"),
                head("tul", r"\Grammar{vin.}", "run."),
            ),
            [],
        )
        messages = family_errors(head("-yu", r"\Grammar{suf.}", "agent."))
        self.assertEqual(len(messages), 1)
        self.assertIn("-yu", messages[0])
        self.assertIn("prod.", messages[0])

    def test_dem_pn_and_prop_n_are_off_the_list(self) -> None:
        for grammar in ("dem. pn.", "prop. n."):
            with self.subTest(grammar=grammar):
                messages = label_errors(entry(r"\Grammar{" + grammar + "}"))
                self.assertEqual(len(messages), 1)
                self.assertIn(repr(grammar), messages[0])

    def test_a_form_typed_unlike_most_forms_of_its_affix_is_a_notice(self) -> None:
        def form(display: str, grammar: str) -> str:
            return r"\Form{" + display + r"}{-ve}{\Grammar{" + grammar + r"} \Sense{x.}}"

        entries = [
            head("mune", r"\Grammar{num., adj.}", form("muve", "ord. num., adj.")),
            head("pxey", r"\Grammar{num., adj.}", form("pxeyve", "ord. num., adj.")),
            head("tsìng", r"\Grammar{num., adj.}", form("tsìve", "ord. num., adj.")),
        ]
        self.assertEqual(family_notices(*entries), [])
        notices = family_notices(*entries, head("'aw", r"\Grammar{num., adj.}", form("'awve", "ord. num.")))
        self.assertEqual(len(notices), 1)
        self.assertEqual(notices[0][0], "forms typed unlike their affix")
        self.assertIn("'awve", notices[0][1])
        self.assertIn("ord. num., adj.", notices[0][1])

    def test_an_affix_without_a_clear_majority_raises_no_notice(self) -> None:
        def form(display: str, grammar: str) -> str:
            return r"\Form{" + display + r"}{-o}{\Grammar{" + grammar + r"} \Sense{x.}}"

        self.assertEqual(
            family_notices(
                head("a", r"\Grammar{n.}", form("ao", "pn., n.")),
                head("b", r"\Grammar{n.}", form("bo", "pn., n.")),
                head("c", r"\Grammar{n.}", form("co", "adv.")),
                head("d", r"\Grammar{n.}", form("do", "n.")),
            ),
            [],
        )
        # three of five: no clear family either
        self.assertEqual(
            family_notices(
                head("a", r"\Grammar{n.}", form("ao", "n., adv.")),
                head("b", r"\Grammar{n.}", form("bo", "n., adv.")),
                head("c", r"\Grammar{n.}", form("co", "n., adv.")),
                head("d", r"\Grammar{n.}", form("do", "pn.")),
                head("e", r"\Grammar{n.}", form("eo", "adv.")),
            ),
            [],
        )


def wording_errors(*entries: str) -> list[str]:
    return [message for _, message in check_wording(family_macros(*entries))]


def wording_notices_of(*entries: str) -> list[tuple[str, str]]:
    return [(kind, message) for _, kind, message in wording_notices(family_macros(*entries))]


class WordingTests(unittest.TestCase):
    """One thing said one way across like entries."""

    def assertOneError(self, entry: str, *words: str) -> None:
        messages = wording_errors(entry)
        self.assertEqual(len(messages), 1, messages)
        for word in words:
            self.assertIn(word, messages[0])

    def test_a_digit_in_english_stands_in_on(self) -> None:
        for sense, errors in (
            (r"\Sense{zero, \on{0}. \Example{Oe.}{I'm \on{24} years old.}{k-k}}", 0),
            (r"\Sense{x, \Numeral{8}, \Fraction{1}{8}, \Ordinal{3}. \Example{Oe.}{At \on{4}:\on{50}.}{k-k}}", 0),
            (r"\Sense{zero, 0.}", 1),
            (r"\Sense{x. \Example{Oe.}{I'm 24 years old.}{k-k}}", 1),
            (r"\Sense{x. \Example{Oe.}{the \on{18},\on{000} beads.}{k-k}}", 1),
            (r"\Sense{x. \Example{Oe.}{a \on{1.000} beads.}{k-k}}", 1),
        ):
            with self.subTest(sense=sense):
                messages = [m for m in wording_errors(head("x", r"\Grammar{n.}", sense)) if "digit" in m or "\\on" in m]
                self.assertEqual(len(messages), errors, messages)

    def test_the_ruled_forms_pass(self) -> None:
        self.assertEqual(
            wording_errors(
                head("<am>", r"\Grammar{inf.} \InfixSlot{1}", r"\Sense{\emph{to form the past tense}.}"),
                head("<äng>", r"\Grammar{inf.} \InfixSlot{2}", r"\Sense{\emph{to indicate negative feelings of the speaker}.}"),
                head("tul", r"\Grammar{vin.}", r"\Sense{run, go \Note{used with \N!{ne}}. \Example{Tul.}{To run is good.}{k-k}}"),
                head("ohe", r"\Grammar{pn.}", r"\Sense{I (\Ordinal{1} person singular; deferential or ceremonial).}"),
                head("x", r"\Grammar{n.}", r"\Sense{gray thing \Note{i.e. a color}, e.g. ash; Skypeople, a Skyperson, the \N{Omatikaya}.}"),
                head("x", r"\Grammar{n.}", r"\Sense{\Use[idiom]{x.} \Use[fig.]{y.} \Use[of the weather]{z.}}"),
                head("-o", r"\Grammar{suf.}", r"\Sense{\emph{on n.s to mark indefiniteness}.}"),
                head("x", r"\Grammar{n.}", r"\Sense{the clan. \Example{Omatikaya.}{the \N{Omatikaya}.}{k-k}}"),
            ),
            [],
        )

    def test_an_infix_function_in_brackets_or_with_to_indicate_a_tense_is_an_error(self) -> None:
        self.assertOneError(head("<ay>", r"\Grammar{inf.} \InfixSlot{1}", r"\Sense{(to form the future tense).}"), "<ay>", r"\emph{to")
        self.assertOneError(head("<ìm>", r"\Grammar{inf.} \InfixSlot{1}", r"\Sense{\emph{to indicate approximate past}.}"), "to form the")

    def test_a_verb_gloss_with_to_is_an_error(self) -> None:
        self.assertOneError(head("txìmya si", r"\Grammar{vin.}", r"\Sense{to fart.}"), "to fart", "bare")
        self.assertEqual(wording_errors(head("nìftär", r"\Grammar{adv.}", r"\Sense{to the left.}")), [])
        messages = wording_errors(
            head("txìmya si", r"\Grammar{vin.}", r"\Sense{fart.}"),
            head("txìm", r"\Grammar{n.}", r"\Sense{butt.} \Derivatives{\Derivative{txìmya si}{to fart}}"),
        )
        self.assertEqual(len(messages), 1, messages)

    def test_a_losing_spelling_in_english_text_is_an_error(self) -> None:
        for text, word in (
            ("grey stone", "grey"), ("a pretence", "pretence"), ("clan that specialises", "specialises"),
            ("travellers", "travellers"), ("Sky People", "Sky People"), ("a Sky Person", "Sky Person"), ("skypeople", "skypeople"),
            (r"a pseudo\hyp{}vowel", "pseudo"), ("the Omaticaya clan", "Omaticaya"), ("the Omaticaya's", "Omaticaya"),
            ("clan specialising in", "specialising"),
        ):
            with self.subTest(text=text):
                self.assertOneError(head("x", r"\Grammar{n.}", r"\Sense{" + text + ".}"), word)

    def test_abbreviation_forms_are_errors(self) -> None:
        for text, word in (
            (r"x \Note{i.e., y}", "i.e.,"), ("x; e.g., y", "e.g.,"), ("x, e.g.: y", "e.g.:"),
        ):
            with self.subTest(text=text):
                self.assertOneError(head("x", r"\Grammar{pn.}", r"\Sense{" + text + ".}"), word)

    def test_a_losing_use_label_is_an_error(self) -> None:
        for label, ruled in (
            ("idioms", "idiom"), ("proverbial expression", "proverb"), ("conv. phrase", "conv."),
            ("metaphorically", "fig."), ("of weather", "of the weather"), ("locally", "local"),
            ("of telling time", "to tell time"), ("colloquially", "coll."), ("idiom, conv.", "conv. idiom"),
            ("phrase", "conv."), ("set phrase", "conv."), ("rhyming expression", "proverb"),
        ):
            with self.subTest(label=label):
                self.assertOneError(head("x", r"\Grammar{n.}", r"\Sense{\Use[" + label + r"]{x.} \Use[b]{y.}}"), repr(ruled))

    def test_a_word_type_spelled_out_in_an_affix_gloss_or_pron_is_an_error(self) -> None:
        self.assertOneError(head("fì-", r"\Grammar{pref.}", r"\Sense{\emph{on nouns} this.}"), "n.s")
        self.assertOneError(head("nì-", r"\Grammar{pref.}", r"\Sense{\Use[prod., on pron.s to mean]{x.} \Use[b]{y.}}"), "pn.")

    def test_a_note_after_the_final_period_is_an_error(self) -> None:
        self.assertOneError(head("pamrel si", r"\Grammar{vin.}", r"\Sense{write. \Note{allows for double dative}}"), "before")
        self.assertEqual(wording_errors(head("x", r"\Grammar{vtr.}", r"\Sense{advise s.o. \Note{used with \N!{tsnì}}.}")), [])
        # only the sense's own gloss is read, not a phrase in a use below it
        self.assertEqual(
            wording_errors(head("lu", r"\Grammar{vin.}", r"\Sense{be. \Use[idiom]{\Phrase{a}{b}. \Note{c} \Example{X.}{Y.}{k-k}}}")), []
        )

    def test_a_spelled_out_placeholder_is_a_notice(self) -> None:
        notices = wording_notices_of(head("x", r"\Grammar{vtr.}", r"\Sense{expect something bad.}"))
        self.assertEqual([kind for kind, _ in notices], ["placeholders"])
        self.assertIn("s.t.", notices[0][1])
        self.assertEqual(wording_notices_of(head("x", r"\Grammar{vtr.}", r"\Sense{x. \Example{X.}{I want something.}{k-k}}")), [])
        # a note inside a translation is translation text
        self.assertEqual(
            wording_notices_of(head("x", r"\Grammar{n.}", r"\Sense{x. \Example{X.}{Y. \Note{something went wrong}.}{k-k}}")), []
        )

    def test_an_abstract_or_instance_note_worded_otherwise_is_a_notice(self) -> None:
        notices = wording_notices_of(head("tìx", r"\Grammar{n.}", r"\Sense{hope \Note{abstract idea}.}"))
        self.assertEqual([kind for kind, _ in notices], ["abstract and instance notes"])
        self.assertEqual(wording_notices_of(head("tìx", r"\Grammar{n.}", r"\Sense{hope \Note{abstract concept}.}")), [])


def reef_form_errors(*entries: str) -> list[str]:
    source = "\n".join(entries)
    macros = [macro for macro in walk(source, Path("t.tex"), 0, len(source)) if macro.complete]
    return [message for _, message in check_reef_forms(macros)]


def reef_head(display: str, ipa: str, reef: str = "", rest: str = "") -> str:
    return rf"\Headword{{{display}}}{{\Pronunciation{{{ipa}}} {reef}\Grammar{{n.}} \Sense{{x.}}{rest}}}"


PUK = reef_head("puk", r"p\uU k\textcorner", r"\Reef[pUk]{pùk} ")


class ReefGlottalStopTests(unittest.TestCase):
    def test_head_with_a_glottal_stop_between_identical_vowels_needs_a_reef_form(self) -> None:
        messages = reef_form_errors(reef_head(r"me\cp{'em}", 'mE."PEm'))
        self.assertEqual(len(messages), 1, messages)
        self.assertIn(r"glottal stop between vowels and no \Reef", messages[0])

    def test_its_reef_form_keeps_the_stop_and_writes_the_pair(self) -> None:
        for display, ipa, reef in (
            (r"me\cp{'em}", 'mE."PEm', r"""\Reef[mE."PEm]{me\cp{'em}} """),
            (r"rä\cp{'ä}", r'R\ae."P\ae', r"""\Reef[Rä."Pä]{rä\cp{'ä}} """),
        ):
            with self.subTest(display=display):
                self.assertEqual(reef_form_errors(reef_head(display, ipa, reef)), [])

    def test_reef_form_leaving_out_the_stop_between_identical_vowels_is_an_error(self) -> None:
        entry = reef_head(r"me\cp{'em}", 'mE."PEm', r"""\Reef[mE."Em]{me\cp{em}} """)
        messages = reef_form_errors(entry)
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("leaves out the glottal stop between identical vowels", messages[0])

    def test_reef_form_takes_a_stop_between_identical_vowels_as_optional(self) -> None:
        entry = reef_head(r"me\cp{'em}", 'mE."PEm', r"""\Reef{me\cp{'em}} """)
        self.assertEqual(reef_form_errors(entry), [])
    def test_u_and_lax_u_are_different_vowels(self) -> None:
        good = reef_head(r"\cp{ku}'up", r'"k\uU.P\uU p\textcorner', r"""\Reef["ku.Up]{\cp{ku}ùp} """)
        self.assertEqual(reef_form_errors(good), [])
        bad = reef_head(r"\cp{ku}'up", r'"k\uU.P\uU p\textcorner', r"""\Reef["ku.\optP Up]{\cp{ku}'ùp} """)
        self.assertEqual(len(reef_form_errors(bad)), 2)

    def test_a_form_and_a_variant_are_read_too(self) -> None:
        entry = reef_head(
            "x", "x", "",
            r""" \Form{\cp{la}'ape}{-pe}{\Pronunciation{"la.Pa.pE} \Variant{pe\cp{la}'a}{\Pronunciation{pE."la.Pa}} \Grammar{inter.} \Sense{x.}}""",
        )
        self.assertEqual(len(reef_form_errors(entry)), 2)

    def test_head_with_a_stop_between_other_vowels_needs_a_reef_form(self) -> None:
        messages = reef_form_errors(reef_head(r"\cp{fra}'u", '"fRa.Pu'))
        self.assertEqual(len(messages), 1, messages)
        self.assertIn(r"glottal stop between vowels and no \Reef", messages[0])

    def test_its_reef_form_leaves_the_stop_out_of_spelling_and_ipa(self) -> None:
        good = reef_head(r"\cp{fra}'u", '"fRa.Pu', r"""\Reef["fRa.u]{\cp{fra}u} """)
        self.assertEqual(reef_form_errors(good), [])
        for reef in (
            r"""\Reef["fRa.Pu]{\cp{fra}'u} """,
            r"""\Reef["fRa.\optP u]{\cp{fra}'u} """,
            r"""\Reef["fRa.\optP u]{\cp{fra}u} """,
        ):
            with self.subTest(reef=reef):
                self.assertGreaterEqual(len(reef_form_errors(reef_head(r"\cp{fra}'u", '"fRa.Pu', reef))), 1)

    def test_the_vowels_beside_the_stop_count(self) -> None:
        good = reef_head(r"nì\cp{'aw}", 'nI."Paw', r"""\Reef[nI."aw]{nì\cp{aw}} """)
        self.assertEqual(reef_form_errors(good), [])

    def test_pseudo_vowels_do_not_count_for_the_stop(self) -> None:
        self.assertEqual(reef_form_errors(reef_head(r"trr\cp{'ong}", r't\s{r}."PoN')), [])
        bad = reef_head(r"\cp{txll}'u", r""""t'\s{l}.Pu""", r"""\Reef["dll.\optP u]{\cp{dll}'u} """)
        self.assertEqual(len(reef_form_errors(bad)), 1)

    def test_stop_after_a_consonant_or_at_an_edge_passes(self) -> None:
        for display, ipa in ((r"tan\cp{'i}", 'tan."Pi'), ("'a'", "PaP"), (r"\cp{lì'}fya", '"lIP.fja')):
            with self.subTest(display=display):
                self.assertEqual(reef_form_errors(reef_head(display, ipa)), [])


class ReefSpellingTests(unittest.TestCase):
    def test_reef_form_in_its_heads_letters_as_reef_says_them_passes(self) -> None:
        for display, reef, ipa in (
            ("puk", "pùk", r"pUk"), ("tsun", "tsun", r"tsun"), ("Anuk", "Anùk", r"a.nUk"),
            ("txon", "don", "don"), ("syaw", "shaw", "Saw"), ("tsyal", "chal", r"tSal"),
            (r"a\cp{txkxe}", r"ad\cp{ge}", 'ad."gE'), ("kxitx", "gitx", "git'"), ("spxam", "spxam", "sp'am"),
            (r"tìkan\cp{kxa}", r"tìkan·\cp{ga}", 'tI.kan."ga'),
        ):
            with self.subTest(display=display):
                entry = reef_head(display, "x", rf"\Reef[{ipa}]{{{reef}}} ")
                self.assertEqual(reef_form_errors(entry), [])

    def test_reef_form_in_other_letters_is_an_error(self) -> None:
        for display, reef in (
            (r"kaw\cp{no}mum", r"kaw\cp{no}nùm"), (r"\cp{txum}nga'", r"\cp{dù}nga'"), (r"\cp{kur}fyan", r"\cp{kùr}fya"),
        ):
            with self.subTest(display=display):
                messages = reef_form_errors(reef_head(display, "x", rf"\Reef[x]{{{reef}}} "))
                self.assertEqual(len(messages), 1, messages)
                self.assertIn("spelled", messages[0])

    def test_reef_form_not_spelled_as_reef_says_it_is_an_error(self) -> None:
        for display, reef, ipa in (("txon", "txon", "don"), ("syaw", "syaw", "Saw"), ("kxitx", "gid", "git'")):
            with self.subTest(reef=reef):
                messages = reef_form_errors(reef_head(display, "x", rf"\Reef[{ipa}]{{{reef}}} "))
                self.assertEqual(len(messages), 1, messages)
                self.assertIn("as Reef says it", messages[0])

    def test_named_exception_passes(self) -> None:
        form = r' \Form{pe\cp{kxi}num}{pe+}{\Pronunciation{x} \Reef[pE.E."gi.nUm]{pee\cp{gi}nùm} \Grammar{inter.} \Sense{x.}}'
        self.assertEqual(reef_form_errors(reef_head("x", "x", "", form)), [])

    def test_the_usual_pronunciation_first_keeps_the_spelling_of_a_later_one(self) -> None:
        usual, spelled = r'\Pronunciation{t*Im "mik.jun} ', r'\Pronunciation{t*IN "mik.jun} '
        reef = r"\Reef{tìng \cp{mik}yun} "

        def entry(said: str) -> str:
            return rf"\Headword{{tìng \cp{{mik}}yun}}{{{said}{reef}\Grammar{{vin.}} \Sense{{x.}}}}"

        self.assertEqual(reef_form_errors(entry(usual + spelled)), [])
        self.assertEqual(ipa_kinds(entry(usual + spelled)), [])
        for said in (usual, usual + spelled.replace("{t*IN", "[coll.]{t*IN")):
            with self.subTest(said=said):
                messages = reef_form_errors(entry(said))
                self.assertTrue(any("as Reef says it" in message for message in messages), messages)
                self.assertEqual(ipa_kinds(entry(said)), ["spelling", "spelling"])


class ReefRaisedDotTests(unittest.TestCase):
    """A raised dot in a Reef spelling parts n and g where they are two
    sounds, the g Reef's for kx: tìkan·gan beside ng [N]."""

    IPA = """tI.kan."k'an"""

    def errors(self, reef: str, ipa: str, display: str = r"tìkan\cp{kxan}") -> list[str]:
        source = reef_head(display, self.IPA, rf"\Reef[{ipa}]{{{reef}}} ")
        macros = [macro for macro in walk(source, Path("t.tex"), 0, len(source)) if macro.complete]
        return [message for check in (check_reef_forms, check_stress_colour) for _, message in check(macros)]

    def test_it_parts_n_and_g(self) -> None:
        self.assertEqual(self.errors(r"tìkan·\cp{gan}", 'tI.kan."gan'), [])
        entry = reef_head(r"tìkan\cp{kxan}", self.IPA, r'\Reef{tìkan·\cp{gan}} ')
        self.assertEqual(ipa_findings(entry), [])
        self.assertEqual(ipa_errors(entry), [])

    def test_n_and_g_not_parted_are_ng(self) -> None:
        messages = self.errors(r"tìkan\cp{gan}", 'tI.kan."gan')
        self.assertTrue(any("as Reef says it" in message for message in messages), messages)
        self.assertEqual(len(mark_errors(r'\Sense{x \Spoken[Reef]{tìkangan}{tI.kan."gan}}')), 1)

    def test_ng_itself_takes_no_dot(self) -> None:
        for display, reef, ipa in (
            (r"pxa\cp{ngang}", r"ba\cp{ngang}", 'ba."NaN'), (r"\cp{txan}ngal", r"\cp{dan}ngal", '"dan.Nal'),
            (r"\cp{txing}kxe", r"\cp{ding}ge", '"diN.gE'),
        ):
            with self.subTest(display=display):
                entry = reef_head(display, "x", rf"\Reef[{ipa}]{{{reef}}} ")
                self.assertEqual(reef_form_errors(entry), [])

    def test_n_and_g_so_parted_are_not_ng(self) -> None:
        messages = self.errors(r"tìkan·\cp{gan}", 'tI.ka."Nan')
        self.assertTrue(any("as Reef says it" in message for message in messages), messages)

    def test_it_stands_between_n_and_g_only(self) -> None:
        for reef in (r"tì·kan\cp{gan}", r"tìkan\cp{g·an}", r"tìkan··\cp{gan}"):
            with self.subTest(reef):
                messages = self.errors(reef, 'tI.kan."gan')
                self.assertTrue(any("raised dot" in message for message in messages), messages)

    def test_it_stands_outside_the_stressed_syllable(self) -> None:
        messages = self.errors(r"tìkan\cp{·gan}", 'tI.kan."gan')
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("colour that syllable", messages[0])

    def test_a_forest_spelling_has_none(self) -> None:
        kinds = [kind for kind, _ in ipa_findings(reef_head(r"tan·\cp{gan}", 'tan."gan'))]
        self.assertIn("spelling", kinds)

    def test_a_reef_word_in_free_text_takes_it(self) -> None:
        self.assertEqual(mark_errors(r'\Sense{x \Spoken[Reef]{tìkan·gan}{tI.kan."gan}}'), [])
        self.assertEqual(len(mark_errors(r'\Sense{x \Spoken[Reef]{tìkan·gan}{tI.ka."Nan}}')), 1)
        messages = mark_errors(r'\Sense{x \Spoken[Reef]{tì·kanan}{tI.ka."nan}}')
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("raised dot", messages[0])


class ReefDerivedTests(unittest.TestCase):
    def test_form_keeping_its_heads_lax_u_needs_a_reef_form(self) -> None:
        form = r" \Form{pukpe}{-pe}{\Pronunciation{puk.pE} \Grammar{inter.} \Sense{x.}}"
        messages = reef_form_errors(PUK[:-1] + form + "}")
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("'pukpe'", messages[0])
        good = form.replace(r"\Grammar", r"\Reef[pUk.pE]{pùkpe} \Grammar")
        self.assertEqual(reef_form_errors(PUK[:-1] + good + "}"), [])

    def test_variant_keeping_its_heads_lax_u_needs_a_reef_form(self) -> None:
        variant = r"\Variant{pepuk}{\Pronunciation{pE.puk}} "
        entry = reef_head("puk", r"p\uU k\textcorner", r"\Reef[pUk]{pùk} " + variant)
        self.assertEqual(len(reef_form_errors(entry)), 1)

    def test_form_without_the_lax_syllable_passes(self) -> None:
        # tùlkun: the form's closed u is the tense one
        form = r" \Form{kunpe}{-pe}{\Pronunciation{kun.pE} \Reef{kunpe} \Grammar{inter.} \Sense{x.}}"
        entry = reef_head(r"\cp{tul}kun", r'"t\uU l.k\uU n', r'\Reef["tUl.kun]{\cp{tùl}kun} ', form)
        self.assertEqual(reef_form_errors(entry), [])

    def test_phrase_on_a_word_with_a_reef_form_needs_its_own(self) -> None:
        for phrase, ipa in (("puk si", r"p\uU k\textcorner{} s*i"), ("puk a yur", r"p\uU k\textcorner{} a j\uU R")):
            with self.subTest(phrase=phrase):
                messages = reef_form_errors(PUK, reef_head(phrase, ipa))
                self.assertEqual(len(messages), 1, messages)
                self.assertIn("'puk'", messages[0])
        good = reef_head("puk si", r"p\uU k\textcorner{} s*i", r"\Reef[pUk s*i]{pùk si} ")
        self.assertEqual(reef_form_errors(PUK, good), [])

    def test_phrase_on_other_words_passes(self) -> None:
        phrase = reef_head("pukä si", r'"pu.k\ae{} s*i', r'\Reef["pu.kä s*i]{pukä si} ')
        self.assertEqual(reef_form_errors(PUK, phrase), [])

    def test_reef_form_of_a_derived_word_keeps_the_lax_u(self) -> None:
        tense = reef_head(r"tì\cp{puk}", r'tI."p\uU k\textcorner', r'\Reef[tI."puk]{tì\cp{puk}} ', r" \Etymology{puk}")
        messages = reef_form_errors(PUK, tense)
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("no lax U", messages[0])

    def test_headword_derived_from_a_lax_word_needs_a_reef_form(self) -> None:
        derived = reef_head(r"tì\cp{puk}", r'tI."p\uU k\textcorner', "", r" \Etymology{puk}")
        messages = reef_form_errors(PUK, derived)
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("\\Etymology", messages[0])
        good = reef_head(r"tì\cp{puk}", r'tI."p\uU k\textcorner', r'\Reef[tI."pUk]{tì\cp{pùk}} ', r" \Etymology{puk}")
        self.assertEqual(reef_form_errors(PUK, good), [])

    def test_headword_that_lost_the_lax_syllable_passes(self) -> None:
        derived = reef_head(r"\cp{pu}kan", '"pu.kan', "", r" \Etymology{puk}")
        self.assertEqual(reef_form_errors(PUK, derived), [])

    def test_muwintxu_alone_need_not_keep_the_lax_u_of_munge(self) -> None:
        # Frommer's u/ù list has mùnge, kämùnge, zamùnge, sämùnge, but muwìntxu.
        munge = reef_head(r"\cp{mu}nge", '"mu.NE', r'\Reef["mU.NE]{\cp{mù}nge} ')
        muwintxu = reef_head(
            r"muwìn\cp{txu}", """mu.wIn."t'u""", r"""\Reef[mu.wIn."du]{muwìn\cp{du}} """, r" \Etymology{munge}"
        )
        self.assertEqual(reef_form_errors(munge, muwintxu), [])
        other = reef_head(r"mu\cp{wan}", 'mu."wan', r'\Reef[mu."wan]{mu\cp{wan}} ', r" \Etymology{munge}")
        messages = reef_form_errors(munge, other)
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("no lax U", messages[0])


class ReefSaidOtherwiseTests(unittest.TestCase):
    def test_head_with_sy_or_tsy_needs_a_reef_form(self) -> None:
        for display, ipa in (("syawm", "sjawm"), ("tsyal", r"\t{ts}jal"), (r"\cp{pam}tsyìp", r'"pam.\t{ts}jIp\textcorner')):
            with self.subTest(display=display):
                messages = reef_form_errors(reef_head(display, ipa))
                self.assertEqual(len(messages), 1, messages)
                self.assertIn("Reef says", messages[0])

    def test_its_reef_form_passes(self) -> None:
        self.assertEqual(reef_form_errors(reef_head("syawm", "sjawm", r"\Reef[Sawm]{shawm} ")), [])

    def test_head_with_an_ejective_starting_a_syllable_needs_a_reef_form(self) -> None:
        for display, ipa, said in (
            ("txon", "t'on", "[d]"), (r"hol\cp{pxay}", """hol."p'aj""", "[b]"), (r"a\cp{txkxe}", """at'."k'E""", "[g]"),
        ):
            with self.subTest(display=display):
                messages = reef_form_errors(reef_head(display, ipa))
                self.assertEqual(len(messages), 1, messages)
                self.assertIn(said, messages[0])
        self.assertEqual(reef_form_errors(reef_head("txon", "t'on", r"\Reef[don]{don} ")), [])

    def test_ejective_after_a_consonant_or_closing_a_word_passes(self) -> None:
        for display, ipa in (("spxam", "sp'am"), ("'awkx", "Pawk'"), (r"\cp{wopx}til", """"wop'.til""")):
            with self.subTest(display=display):
                self.assertEqual(reef_form_errors(reef_head(display, ipa)), [])

    def test_reef_form_keeping_an_ejective_reef_voices_is_an_error(self) -> None:
        for reef, ipa in ((r"atx\cp{ge}", """at'."gE"""), (r"ad\cp{kxe}", """ad."k'E""")):
            with self.subTest(reef=reef):
                entry = reef_head(r"a\cp{txkxe}", """at'."k'E""", rf"\Reef[{ipa}]{{{reef}}} ")
                self.assertEqual(len(reef_form_errors(entry)), 1)
        entry = reef_head(r"a\cp{txkxe}", """at'."k'E""", r'\Reef[ad."gE]{ad\cp{ge}} ')
        self.assertEqual(reef_form_errors(entry), [])

    def test_head_with_a_closed_u_or_an_unstressed_ae_needs_a_reef_form(self) -> None:
        for display, ipa, reef in (
            ("tsun", r"\t{ts}\uU n", r"\Reef[tsun]{tsun} "),
            (r"sä\cp{nu}me", r's\ae."nu.mE', r'\Reef[sä."nu.mE]{sä\cp{nu}me} '),
        ):
            with self.subTest(display=display):
                self.assertEqual(len(reef_form_errors(reef_head(display, ipa))), 1)
                self.assertEqual(reef_form_errors(reef_head(display, ipa, reef)), [])

    def test_reef_form_keeping_the_forest_u_is_an_error(self) -> None:
        entry = reef_head("tsun", r"\t{ts}\uU n", r"\Reef[ts\uU n]{tsun} ")
        self.assertEqual(len(reef_form_errors(entry)), 1)

    def test_stressed_ae_and_open_u_pass(self) -> None:
        for display, ipa in ((r"\cp{wä}te", r'"w\ae.tE'), ("'u", "Pu"), ("kä", r"k\ae")):
            with self.subTest(display=display):
                self.assertEqual(reef_form_errors(reef_head(display, ipa)), [])

    def test_s_and_y_in_two_syllables_pass(self) -> None:
        self.assertEqual(reef_form_errors(reef_head(r"\cp{tìs}yì", '"tIs.jI')), [])

    def test_reef_form_keeping_the_forest_cluster_is_an_error(self) -> None:
        messages = reef_form_errors(reef_head("syuk", r"sj\uU k\textcorner", r"\Reef[sjUk]{syùk} "))
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("[S]", messages[0])


class ReefUnstressedAeTests(unittest.TestCase):
    def test_unstressed_ae_is_written_plain(self) -> None:
        entry = ipa_entry('sä."mu.NE', body=r'\Reef[s\ae."mU.NE]{sä\cp{mù}nge} ')
        messages = [m for m in ipa_errors(entry) if "unstressed" in m]
        self.assertEqual(len(messages), 1, messages)
        good = ipa_entry('sä."mu.NE', body=r'\Reef{sä\cp{mù}nge} ')
        self.assertEqual(ipa_errors(good), [])

    def test_unstressed_ae_before_a_consonant_passes(self) -> None:
        good = ipa_entry('Räp."tum', body=r'\Reef{räp\cp{tùm}} ')
        self.assertEqual(ipa_errors(good), [])

    def test_stressed_ae_stays(self) -> None:
        good = ipa_entry('tsul."fä', body=r'\Reef{tsùl\cp{fä}} ')
        self.assertEqual(ipa_errors(good), [])
        bad = ipa_entry('tsul."fä', body=r'\Reef[tsUl."f\aeE]{tsùl\cp{fä}} ')
        self.assertEqual(len([m for m in ipa_errors(bad) if "stressed" in m]), 1)

    def test_word_of_one_syllable_keeps_ae(self) -> None:
        bad = ipa_entry('kä puk', body=r'\Reef[k\aeE{} pUk]{kä pùk} ')
        self.assertEqual(len([m for m in ipa_errors(bad) if "stressed" in m]), 1)

    def test_the_first_ae_of_one_word_stays(self) -> None:
        # rä'ä, don't: its first ä is unstressed and stays ä
        good = ipa_entry('Rä."Pä', display=r"rä\cp{'ä}", body=r"""\Reef[R\ae."Pä]{rä\cp{'ä}} """)
        self.assertEqual(ipa_errors(good), [])
        with self.subTest("no other word's"):
            bad = ipa_entry('Rä."pä', display=r"rä\cp{pä}", body=r'\Reef[R\ae."pä]{rä\cp{pä}} ')
            self.assertEqual(len([m for m in ipa_errors(bad) if "unstressed" in m]), 1)

    def test_forest_pronunciation_takes_no_pair(self) -> None:
        messages = ipa_errors(ipa_entry(r's\aeE."mu.NE'))
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("Forest", messages[0])


class LineBreakTests(unittest.TestCase):
    """The line breaks between macros stand one way (misplaced_breaks), with
    IDs and without."""

    @staticmethod
    def errors(*body: str) -> list[list[tuple[int, str]]]:
        lines = ("", "  % ka", r"  \Headword<2a2a2a>{ka}{", *body, "  }", "")
        return [layout_errors(*[re.sub(r"<\w{6}>", "", line) if plain else line for line in lines]) for plain in (False, True)]

    def check(self, line: int, message: str, *body: str) -> None:
        for errors in self.errors(*body):
            self.assertEqual([number for number, _ in errors], [line], errors)
            self.assertIn(message, errors[0][1])

    def test_each_macro_of_a_head_starts_a_line(self) -> None:
        message = "after other text on its line"
        self.check(5, message, r"    \Pronunciation{x} \Reef[y]{y}")
        self.check(5, message, r"    \Pronunciation{x} \Variant<6a6a6a>[coll.]{kar}{\Pronunciation{y}} \Grammar{n.}")
        self.check(6, message, r"    \Form<3a3a3a>{kaa}{}{", r"      \Pronunciation{x} \Note{rare}", r"    }")
        good = (
            r"    \Pronunciation{x}", r"    \Variant<6a6a6a>[coll.]{kar}{\Pronunciation{y} \Reef[z]{z}}",
            r"    \Form<3a3a3a>{kaa}{}{", r"      \Grammar{n.}", r"      \Sense<4a4a4a>{\Category{coll.} x.}", r"    }",
        )
        self.assertEqual(self.errors(*good), [[], []])

    def test_the_text_goes_on_from_the_opening(self) -> None:
        for opening in (r"\Use<5a5a5a>[dat.]{\Variant<6a6a6a>[short]{kar}{}", r"\Use<5a5a5a>[dat.]{"):
            with self.subTest(opening):
                self.check(6, "\\Use's text goes on", r"    \Sense<4a4a4a>{x.", "      " + opening, r"        to him.", r"        \Example*<7a7a7a>{Ka.}{X.}", r"      }", r"    }")

    def test_a_body_of_one_line_closes_on_it(self) -> None:
        self.check(5, "\\Sense's body of one line", r"    \Sense<4a4a4a>{x.", r"    }")
        self.assertEqual(self.errors(r"    \Sense<4a4a4a>{", r"      \Example*<7a7a7a>{Ka.}{X.}", r"    }"), [[], []])


def id_errors(*lines: str, retired: str | None = None, require: bool = False) -> tuple[list[tuple[int, str]], IdReport]:
    """The ID errors of a letter holding lines, its Chapter's begin on line 1,
    and the report."""
    text = "\n".join((r"\begin{Chapter}{K}{K}", *lines, r"\end{Chapter}")) + "\n"
    source = strip_comments(text)
    path = Path("18_k.tex")
    macros = [macro for macro in walk(blank_ids(source), path, 0, len(source)) if macro.complete]
    report = check_ids([(path, source, macros)], retired, require)
    return [(location.line, message) for location, message in report.errors], report


# LAID_OUT with an ID for each of its parts, where the assigner puts them
WITH_IDS = (
    "",
    "  % kame",
    r"  \Headword<2a2a2a>{\cp{ka}me}{",
    r'    \Pronunciation{"ka.mE}',
    r"    \Variant<3a3a3a>[coll.]{\cp{ka}mie}{}",
    r"    \Grammar{vtr.}",
    r"    \Sense<4a4a4a>{see. \Note{spiritually}.",
    r"      \Example<5a5a5a>{Oel ngati kameie.}{I see you.}{k}",
    r"      \Use<2b2b2b>[idiom]{",
    r"        \Example<6a6a6a>{Kame.}{See.}{k}[see]",
    r"      }",
    r"    }",
    r"    \Sense<7a7a7a>{understand.}",
    r"    \Form<8a8a8a>{\cp{ka}mie}{-ie-}{",
    r"      \Pronunciation{x}",
    r"      \Grammar{vtr.}",
    r"      \Sense<9a9a9a>{see, as a wish.",
    r"        \Example<5a5a5a>{Oel ngati kameie!}{I see you.}{k}",
    r"      }",
    r"    }",
    r"    \Etymology{ka, me}",
    r"    \Sources{",
    r"      \SourceFor{k}{first appearance, meaning}",
    r"    }",
    r"  }",
    "",
)


class IdTests(unittest.TestCase):
    """The IDs of the letters: written where they belong, well formed, one
    to an item but for a sentence's copies, none retired; missing ones
    counted, or errors when required."""

    def test_ids_where_they_belong_pass_every_check(self) -> None:
        errors, report = id_errors(*WITH_IDS)
        self.assertEqual(errors, [])
        self.assertEqual((report.items, report.missing), (10, 0))
        self.assertEqual(layout_errors(*WITH_IDS), [])
        self.assertEqual(head_comment_errors(*WITH_IDS[1:]), [])
        text = "\n".join((r"\begin{Chapter}{K}{K}", *WITH_IDS, r"\end{Chapter}")) + "\n"
        self.assertEqual(list(check_hand_markup(Path("18_k.tex"), blank_ids(strip_comments(text)))), [])

    def test_ids_change_nothing_else_reads(self) -> None:
        with_ids = "\n".join(WITH_IDS)
        plain = re.sub(r"<\w{6}>", "", with_ids)
        self.assertNotIn("<", plain)

        def read(text: str) -> list[tuple[str, int, tuple[str, ...]]]:
            source = blank_ids(strip_comments(text))
            return [
                (macro.name, macro.start, tuple(" ".join(argument.text.split()) for argument in macro.arguments))
                for macro in walk(source, Path("18_k.tex"), 0, len(source))
            ]

        # the same macros, the same arguments but for spaces where IDs stood
        self.assertEqual(
            [(name, arguments) for name, _, arguments in read(with_ids)],
            [(name, arguments) for name, _, arguments in read(plain)],
        )
        self.assertEqual(len(blank_ids(with_ids)), len(with_ids))
        self.assertEqual(blank_ids(with_ids).count("\n"), with_ids.count("\n"))

    def test_a_missing_id_is_counted_or_an_error_when_required(self) -> None:
        lines = [re.sub("<[67]a[67]a[67]a>", "", line) for line in WITH_IDS]
        errors, report = id_errors(*lines)
        self.assertEqual(errors, [])
        self.assertEqual(report.missing, 2)
        errors, report = id_errors(*lines, require=True)
        self.assertEqual(len(errors), 2, errors)
        self.assertIn(r"\Example without an ID", errors[0][1])
        self.assertIn(r"\Sense without an ID", errors[1][1])

    def test_an_id_not_well_formed_is_an_error(self) -> None:
        for bad in ("2A2a2a", "2a2a2", "2a2a2a2", "1a2a2a", "oa2a2a", "la2a2a", "2a 2a2"):
            with self.subTest(bad):
                errors, _ = id_errors(*[line.replace("2a2a2a", bad) for line in WITH_IDS])
                self.assertEqual(len(errors), 1, errors)
                self.assertEqual(errors[0][0], 4)
                self.assertIn("6 characters of 23456789abcdefghijkmnpqrstuvwxyz", errors[0][1])

    def test_an_id_out_of_place_is_an_error(self) -> None:
        for old, new, message in (
            # after a macro that has none
            (r"\Etymology{ka", r"\Etymology<7b7b7b>{ka", r"after \Etymology: only a headword, form, variant, sense, use, sub-use or example"),
            (r"\Use<2b2b2b>[idiom]", r"\Use[idiom]<2b2b2b>", r"\Use<2b2b2b>, before its [..]"),
            (r"\Pronunciation{x}", r"\Pronunciation<7b7b7b>{x}", r"after \Pronunciation: only"),
            # not straight after the name and star
            (r"\Variant<3a3a3a>[coll.]", r"\Variant[coll.]<3a3a3a>", r"\Variant<3a3a3a>, before its [..]"),
            (r"\Variant<3a3a3a>[coll.]", r"\Variant<3a3a3a>*[coll.]", r"\Variant*<3a3a3a>, before its [..]"),
            (r"\Sense<7a7a7a>", r"\Sense <7a7a7a>", r"\Sense<7a7a7a>, before its [..]"),
        ):
            with self.subTest(new):
                lines = [line.replace(old, new) for line in WITH_IDS]
                self.assertNotEqual(lines, list(WITH_IDS))
                errors, _ = id_errors(*lines)
                self.assertEqual(len(errors), 1, errors)
                self.assertIn("ID", errors[0][1])
                self.assertIn(message, errors[0][1])
        # an infix's own < > is no ID
        errors, report = id_errors("  % ‹us›", r"  \Headword{<us>}{", r"    \Etymology{<us>}", "  }")
        self.assertEqual((errors, report.missing), ([], 1))
        # the starred macros have theirs after the star
        lines = [line.replace(r"\Variant<", r"\Variant*<").replace("{Kame.}{See.}{k}", "{Kame.}{See.}").replace(r"\Example<6", r"\Example*<6") for line in WITH_IDS]
        errors, report = id_errors(*lines, require=True)
        self.assertEqual((errors, report.items), ([], 10))

    def shared(self, lines: list[str]) -> list[tuple[int, str]]:
        """The errors of lines, the same whether IDs are required or not."""
        errors, report = id_errors(*lines)
        required, _ = id_errors(*lines, require=True)
        self.assertEqual(errors, required)
        self.assertEqual(report.shared, len(errors))
        return errors

    def test_two_items_never_share_an_id_but_a_sentences_copies_do(self) -> None:
        # an error on every branch: a copy drops its IDs
        errors = self.shared([line.replace("<7a7a7a>", "<4a4a4a>") for line in WITH_IDS])
        self.assertEqual(len(errors), 1, errors)
        self.assertEqual(errors[0][0], 14)
        self.assertIn(r"the ID 4a4a4a of the \Sense at 18_k.tex:8", errors[0][1])
        self.assertIn("a copied entry or row drops its IDs in < >", errors[0][1])
        # two sentences
        errors = self.shared([line.replace("<6a6a6a>", "<5a5a5a>") for line in WITH_IDS])
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("two sentences never share one", errors[0][1])
        # a sentence and a headword
        errors = self.shared([line.replace("<6a6a6a>", "<2a2a2a>") for line in WITH_IDS])
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("an ID names one", errors[0][1])
        # the copies of a sentence: none
        self.assertEqual(id_errors(*WITH_IDS, require=True)[0], [])

    def test_the_copies_of_a_sentence_share_one_id(self) -> None:
        # the copy under the form is the same sentence, its mark aside
        lines = list(WITH_IDS)
        lines[17] = lines[17].replace("<5a5a5a>", "<2c2c2c>")
        errors = self.shared(lines)
        self.assertEqual(len(errors), 1, errors)
        self.assertEqual(errors[0][0], 19)
        self.assertIn("the copies of a sentence share one", errors[0][1])

    def test_retired_ids(self) -> None:
        errors, _ = id_errors(*WITH_IDS, retired="9z9z9z\nq7k2xm -> 2a2a2a\n")
        self.assertEqual(errors, [])
        # an ID in use retired
        errors, _ = id_errors(*WITH_IDS, retired="9z9z9z\n4a4a4a\n")
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("retired (retired-ids.txt:2)", errors[0][1])
        errors, _ = id_errors(*WITH_IDS, retired="4a4a4a -> 2a2a2a\n")
        self.assertIn("retired (retired-ids.txt:1)", errors[0][1])
        # lines not an ID or old -> new, a pointer to no ID in use, one twice
        for retired, message in (
            ("9z9z9\n", "a line of retired-ids.txt is an ID"),
            ("9z9z9z ->2a2a2a\n", "a line of retired-ids.txt is an ID"),
            ("9z9z9z # gone\n", "a line of retired-ids.txt is an ID"),
            ("\n", "a line of retired-ids.txt is an ID"),
            ("9z9z9z -> 8z8z8z\n", "8z8z8z is no ID in use"),
            ("9z9z9z\n9z9z9z\n", "retired twice (line 1)"),
        ):
            with self.subTest(retired):
                errors, _ = id_errors(*WITH_IDS, retired=retired)
                self.assertEqual(len(errors), 1, errors)
                self.assertIn(message, errors[0][1])
                self.assertEqual(errors[0][0], retired.count("\n"))

    def test_main_counts_missing_ids_and_requires_them_when_asked(self) -> None:
        rows = len(MainTests.ROWS) + len(ALL_SIGNS)
        status, output = MainTests.run_main(self, MainTests.ENTRY)
        self.assertEqual(status, 0, output)
        self.assertIn(f"sources and {rows} IDs (4 without an ID) checked", output)
        status, output = MainTests.run_main(self, MainTests.ENTRY, "--require-ids")
        self.assertEqual(status, 1, output)
        self.assertIn(r"10_t.tex:4: error: \Headword without an ID", output)
        self.assertIn("4 error(s)", output)
        # an ID copied with its entry: an error whether required or not
        entry = MainTests.ENTRY.replace("\\Headword{", "\\Headword<2k2k2k>{")
        for arguments in ((), ("--require-ids",)):
            with self.subTest(arguments):
                status, output = MainTests.run_main(self, entry, *arguments)
                self.assertEqual(status, 1, output)
                self.assertIn(r"10_t.tex:12: error: \Headword has the ID 2k2k2k of the \Headword at 10_t.tex:4", output)
        status, output = MainTests.run_main(self, entry)
        self.assertIn(f"sources and {rows + 2} IDs (2 without an ID) checked", output)

    def test_main_passes_with_ids_required_after_the_assigner(self) -> None:
        import assign_ids

        with tempfile.TemporaryDirectory() as folder:
            repository = Path(folder)
            (repository / "10_t.tex").write_text(
                r"\begin{Chapter}{T}{T}" + "\n" + MainTests.ENTRY + "\n" + r"\end{Chapter}" + "\n", encoding="utf-8"
            )
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(assign_ids.main([], repository), 0)
            letter = (repository / "10_t.tex").read_text(encoding="utf-8")
        self.assertEqual(len(re.findall(r"<\w{6}>", letter)), 4)
        entry = letter.split("\n", 1)[1].rsplit(r"\end{Chapter}", 1)[0][:-1]
        status, output = MainTests.run_main(self, entry, "--require-ids")
        self.assertEqual(status, 0, output)
        self.assertIn(f"sources and {len(MainTests.ROWS) + len(ALL_SIGNS) + 4} IDs checked", output)
        status, output = MainTests.run_main(self, entry, "--require-ids", files={"retired-ids.txt": "zz\n"})
        self.assertEqual(status, 1, output)
        self.assertIn("retired-ids.txt:1: error: 'zz': a line of retired-ids.txt is an ID", output)


class RowIdTests(unittest.TestCase):
    """The rules for IDs hold for the rows of the Abbreviations chapter."""

    ENTRY = MainTests.ENTRY.replace("\\Headword{", "\\Headword<2k2k2k>{", 1).replace("\\Headword{", "\\Headword<3k3k3k>{", 1)
    # the table's first row, on line 3 of the chapter
    FIRST = sorted(MainTests.ROWS)[0]
    ROW = rf"\Abbreviation<{MainTests.row_id(0)}>{{{FIRST}}}{{x}}"

    def run_with(self, row: str, *arguments: str, **files: str) -> tuple[int, str]:
        """main with the table's first row written so."""
        def edit(table: str) -> str:
            self.assertEqual(table.count(self.ROW), 1)
            return table.replace(self.ROW, row)

        return MainTests.run_main(
            self, self.ENTRY, *arguments, edit=edit, files={"retired-ids.txt": files["retired"]} if files else None
        )

    def test_a_row_without_an_id_is_counted_or_an_error_when_required(self) -> None:
        row = rf"\Abbreviation{{{self.FIRST}}}{{x}}"
        status, output = self.run_with(row)
        self.assertEqual(status, 0, output)
        self.assertIn("(3 without an ID)", output)  # the letter's two senses the others
        status, output = self.run_with(row, "--require-ids")
        self.assertEqual(status, 1, output)
        self.assertIn(r"05_abbr.tex:3: error: \Abbreviation without an ID", output)

    def test_an_id_not_well_formed_is_an_error(self) -> None:
        status, output = self.run_with(rf"\Abbreviation<vtr>{{{self.FIRST}}}{{x}}")
        self.assertEqual(status, 1, output)
        self.assertIn(r"05_abbr.tex:3: error: \Abbreviation<vtr>: an ID is 6 characters", output)

    def test_an_id_in_the_wrong_place_is_an_error(self) -> None:
        for row, message in (
            (rf"\Abbreviation<q7k2xm>*{{{self.FIRST}}}{{x}}", r"stands straight after the macro's name, \Abbreviation*<q7k2xm>"),
            (rf"\Abbreviation <q7k2xm>{{{self.FIRST}}}{{x}}", r"stands straight after the macro's name, \Abbreviation<q7k2xm>"),
            (rf"\Abbreviation{{{self.FIRST}}}<q7k2xm>{{x}}", r"stands straight after the macro's name, \Abbreviation<q7k2xm>"),
            (rf"\Abbreviation{{{self.FIRST}}}{{x}}<q7k2xm>", r"stands straight after the macro's name, \Abbreviation<q7k2xm>"),
            (rf"\Abbreviation<q7k2xm>{{{self.FIRST}}}{{\Sense<h3w9rt>{{x}}}}", r"after \Sense: only a row, \Abbreviation, has an ID"),
        ):
            with self.subTest(row):
                status, output = self.run_with(row)
                self.assertEqual(status, 1, output)
                self.assertIn("05_abbr.tex:3: error: <", output)
                self.assertIn(message, output)
        # nor has a letter a row
        errors, _ = id_errors(r"\Abbreviation<q7k2xm>{x}{y}")
        self.assertEqual(len(errors), 1, errors)
        self.assertIn(r"after \Abbreviation: only a headword", errors[0][1])

    def test_a_row_never_shares_an_id(self) -> None:
        # with a headword, with another row, the same whether required or not
        for shared, at, message in (
            ("2k2k2k", "10_t.tex:4", r"\Headword has the ID 2k2k2k of the \Abbreviation at 05_abbr.tex:3"),
            (MainTests.row_id(1), "05_abbr.tex:4", rf"\Abbreviation has the ID {MainTests.row_id(1)} of the \Abbreviation at 05_abbr.tex:3"),
        ):
            for arguments in ((), ("--require-ids",)):
                with self.subTest(shared, arguments=arguments):
                    status, output = self.run_with(self.ROW.replace(MainTests.row_id(0), shared), *arguments)
                    self.assertEqual(status, 1, output)
                    self.assertIn(f"{at}: error: {message}", output)

    def test_a_retired_id_is_no_rows(self) -> None:
        status, output = self.run_with(self.ROW, retired=MainTests.row_id(0) + "\n")
        self.assertEqual(status, 1, output)
        self.assertIn(rf"05_abbr.tex:3: error: \Abbreviation has the ID {MainTests.row_id(0)}, retired", output)
        # a merged label's points to the row that took it
        status, output = self.run_with(self.ROW, retired=f"9z9z9z -> {MainTests.row_id(0)}\n")
        self.assertEqual(status, 0, output)

    def test_a_row_missing_an_argument_is_an_error(self) -> None:
        status, output = self.run_with(rf"\Abbreviation<q7k2xm>{{{self.FIRST}}}")
        self.assertEqual(status, 1, output)
        self.assertIn(r"05_abbr.tex:3: error: \Abbreviation is missing an argument", output)


if __name__ == "__main__":
    unittest.main()
