#!/usr/bin/env python3
"""Tests for the checks on the built log (scripts/check_build.py)."""

from __future__ import annotations

import unittest
from types import SimpleNamespace

try:
    import check_build
except ImportError:  # pragma: no cover - CI's unit tests run without pypdf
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

    def test_a_log_without_letters_is_front_matter_throughout(self) -> None:
        log = "Underfull \\hbox (badness 10000) in paragraph at lines 5--6\n"
        self.assertEqual(check_build.check_front_matter_lines(SimpleNamespace(log=log)), ["lines 5--6"])


if __name__ == "__main__":
    unittest.main()
