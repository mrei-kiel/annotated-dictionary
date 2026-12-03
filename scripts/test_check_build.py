#!/usr/bin/env python3
"""Tests for the checks on the built log (scripts/check_build.py)."""

from __future__ import annotations

import unittest
from types import SimpleNamespace

try:
    import check_build
except ImportError:  # pragma: no cover - skipped without pypdf, which CI installs
    check_build = None

LOG = "\n".join((
    "(./03_ipa.tex",
    "Underfull \\hbox (badness 10000) in paragraph at lines 23--34",
    "Underfull \\hbox (badness 6300) in paragraph at lines 40--40",
    ") (./05_abbr.tex",
    "Overfull \\vbox (163.59314pt too high) has occurred while \\output is active []",
    ") (./06_apostroph.tex",
    "Package dictionary Info: Letter Apostrophe on input line 1.",
    "Underfull \\hbox (badness 10000) in paragraph at lines 98--98",
    ")",
))


@unittest.skipIf(check_build is None, "pypdf not found")
class LogTests(unittest.TestCase):
    def test_a_page_running_past_its_foot_fails(self) -> None:
        self.assertEqual(check_build.check_overfull_pages(SimpleNamespace(log=LOG)), ["163.6pt too high"])

    def test_a_stretched_line_fails_before_the_letters_only(self) -> None:
        # badness 10000 only, and none from the narrow columns of the letters
        self.assertEqual(check_build.check_front_matter_lines(SimpleNamespace(log=LOG)), ["lines 23--34"])

    def test_a_target_with_its_line_below_passes(self) -> None:
        chunks = [check_build.Chunk(302.6, 758.9, 10.9, "’ur")]
        self.assertTrue(check_build.line_below(chunks, 302.6, 772.5, "'ur"))

    def test_a_line_misplaced_by_the_extraction_is_found_by_its_display(self) -> None:
        # pypdf reports the right column's ’ur at the x of the left column's b
        # written just before it in the content stream
        chunks = [check_build.Chunk(80.5, 758.9, 10.9, "b"), check_build.Chunk(80.5, 758.9, 10.9, "’ur")]
        self.assertTrue(check_build.line_below(chunks, 302.6, 772.5, "'ur"))

    def test_an_infix_misplaced_by_the_extraction_is_found_by_its_display(self) -> None:
        # the aux writes <iyev>, the PDF prints ‹iyev›
        chunks = [check_build.Chunk(80.5, 758.9, 10.9, "4"), check_build.Chunk(80.5, 758.9, 10.9, "‹iyev›")]
        self.assertTrue(check_build.line_below(chunks, 302.6, 772.5, "<iyev>"))

    def test_a_display_with_its_stress_coloured_reads_as_printed(self) -> None:
        aux = "\\Dictionary@targetdisplay{=8}{'ur}\n\\Dictionary@targetdisplay{=14}{aw\\cp {nge}yä}\n"
        self.assertEqual(check_build.target_displays(aux), {"=8": "'ur", "=14": "awngeyä"})

    def test_a_target_with_nothing_below_fails(self) -> None:
        chunks = [check_build.Chunk(80.5, 758.9, 10.9, "b"), check_build.Chunk(302.6, 700.0, 10.9, "’ur")]
        self.assertFalse(check_build.line_below(chunks, 302.6, 772.5, "'ur"))

    def test_a_tipa_font_copies_as_ipa_when_its_p_is_the_glottal_stop(self) -> None:
        self.assertTrue(check_build.tipa_copies_as_ipa("<4F> <004F>\n<50> <0294>\n<51> <0051>\n"))
        # a font missing from the list: its P copies as P
        self.assertFalse(check_build.tipa_copies_as_ipa("<4F> <004F>\n<50> <0050>\n<51> <0051>\n"))

    def test_a_page_the_last_entry_only_runs_over_onto_names_it(self) -> None:
        # page 1 front matter, page 2 starts zup and zusawkrr, page 3 holds
        # the rest of zusawkrr, where the letters end, page 4 comes after them
        targets = {"zup": (1, 80.5), "zusawkrr": (1, 302.6)}
        heads = {0: [], 1: ["zup", "zusawkrr"], 2: ["zusawkrr"], 3: []}
        reader = SimpleNamespace(
            pages=[SimpleNamespace(mediabox=SimpleNamespace(width=595))] * 4,
            named_destinations={name: SimpleNamespace(left=x, page=page) for name, (page, x) in targets.items()},
            get_destination_page_number=lambda destination: destination.page,
        )
        aux = "".join(f"\\Dictionary@targetdisplay{{{name}}}{{{name}}}\n" for name in targets)
        build = SimpleNamespace(reader=reader, aux=aux + "\\Dictionary@lettersend{3}\n")
        original = check_build.head_links
        check_build.head_links = lambda build, page: heads[page]
        try:
            self.assertEqual(check_build.check_guide_words(build), [])
            # without the letters' end in the .aux they end on the last word's page
            self.assertEqual(
                check_build.check_guide_words(SimpleNamespace(reader=reader, aux=aux)),
                ["p. 3: zusawkrr, not none"],
            )
            heads[2] = []
            self.assertEqual(check_build.check_guide_words(build), ["p. 3: no guide word, not zusawkrr"])
        finally:
            check_build.head_links = original

    def test_a_log_without_letters_is_front_matter_throughout(self) -> None:
        log = "Underfull \\hbox (badness 10000) in paragraph at lines 5--6\n"
        self.assertEqual(check_build.check_front_matter_lines(SimpleNamespace(log=log)), ["lines 5--6"])


if __name__ == "__main__":
    unittest.main()
