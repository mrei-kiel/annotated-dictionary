#!/usr/bin/env python3
"""Tests for the CI and release build wrapper."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

from write_build_metadata import wrapper

PACKAGE = Path(__file__).resolve().parents[1] / "dictionary.sty"
TESTED_MACRO = re.compile(r"\\ifcsname\s+([A-Za-z@]+)\\endcsname")


def defines(source: str, name: str) -> bool:
    return re.search(rf"\\(?:NewDocumentCommand|newcommand|providecommand|def)\s*\{{?\s*\\{name}(?![A-Za-z@])", source) is not None


class WrapperTests(unittest.TestCase):
    def test_the_legacy_block_is_skipped_for_the_current_package(self) -> None:
        # the block runs only where none of the macros it tests for is
        # defined: the current package must define one of them
        names = TESTED_MACRO.findall(wrapper("November 24, 2026", "dev", ""))
        self.assertTrue(names)
        package = PACKAGE.read_text(encoding="utf-8")
        self.assertTrue([name for name in names if defines(package, name)], names)

    def test_metadata_is_escaped_and_the_dictionary_input(self) -> None:
        text = wrapper("May 1, 2026", "a_b#c", "https://example.org/x")
        self.assertIn(r"\def\DictionaryBuildIdentifier{a\_b\#c}", text)
        self.assertIn(r"\def\DictionaryBuildUrl{https://example.org/x}", text)
        self.assertTrue(text.endswith("\\input{00_dict.tex}\n"))

    def test_an_unsafe_url_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            wrapper("May 1, 2026", "dev", "https://example.org/%")


if __name__ == "__main__":
    unittest.main()
