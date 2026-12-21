"""Tests for dictionary_xml.py (the data file as TeX and back), the data
file's layout by format_dictionary.py, and the validator reading it."""

from __future__ import annotations

import contextlib
import io
import re
import tempfile
import unittest
from pathlib import Path

from dictionary_xml import DataError, entries_to_xml, to_tex
from format_dictionary import format_data
from test_validate_dictionary import ALL_LABELS, ALL_SIGNS
from validate_dictionary import CATEGORIES, GRAMMAR, SOURCE_REASONS, VARIANT_LABELS, main

SCHEMA = Path(__file__).resolve().parents[1] / "dictionary.rnc"


def data(*entries: str, sources: str = "") -> str:
    return "\n".join((
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<?xml-model href="dictionary.rnc" type="application/relax-ng-compact-syntax"?>',
        "<Dictionary>",
        "<Bibliography>",
        *([sources] if sources else []),
        "</Bibliography>",
        "<Entries>",
        "",
        "\n\n".join(entries),
        "",
        "</Entries>",
        "</Dictionary>",
        "",
    ))


SOURCE = '  <Source key="k" site="b" url="https://naviteri.org/2010/01/x/"/>'
KXU = "\n".join((
    "  <Entry>",
    "    <Headword>kxu</Headword>",
    "    <Pronunciation>k'u</Pronunciation> <Reef>gu<IPA>gu</IPA></Reef> <Grammar>n.</Grammar>",
    "    <Sense>harm.</Sense>",
    "  </Entry>",
))
TA = "\n".join((
    '  <Entry anchor="ta">',
    "    <Headword>t<cp>a</cp></Headword>",
    "    <Pronunciation>ta</Pronunciation> <Grammar>adp.</Grammar>",
    "    <Sense>from, unlike <B>kxu</B>.",
    '      <Example source="k"><Navi>Ta oe.</Navi><English>From me.</English></Example>',
    "      <Use><Label>with <Ref to=\"kxu\"/></Label>by way of.</Use>",
    "    </Sense>",
    "    <Derivatives>",
    '      <Derivative to="kxu"><Display>‹us›</Display>harm &amp; such</Derivative>',
    "    </Derivatives>",
    "    <Sources>",
    '      <SourceFor key="k">first appearance, meaning</SourceFor>',
    "    </Sources>",
    '    <Sources><Scope kind="sense">from</Scope>',
    '      <SourceFor key="k"/>',
    "    </Sources>",
    "  </Entry>",
))


class ToTexTest(unittest.TestCase):
    def test_each_line_is_the_data_files_line(self) -> None:
        xml = data(KXU, TA, sources=SOURCE)
        tex = to_tex(xml).split("\n")
        self.assertEqual(len(tex), xml.count("\n") + 1)
        self.assertEqual(tex[:4], ["%", "%", "%", "%"])
        self.assertEqual(tex[4], r"\DefineSource{k}{b}{https://naviteri.org/2010/01/x/}")
        self.assertEqual(tex[6], r"\begin{Chapter}{}{}")
        self.assertEqual(tex[8:13], [
            "  %",
            r"  \Headword{kxu}{",
            r"    \Pronunciation{k'u} \Reef{gu}{gu} \Grammar{n.}",
            r"    \Sense{harm.}",
            "  }",
        ])
        self.assertEqual(tex[15], r"  \Headword[ta]{t\cp{a}}{")
        self.assertEqual(tex[18], r"      \Example{Ta oe.}{From me.}{k}")
        self.assertEqual(tex[19], r"      \Use[with \Ref{kxu}]{by way of.}")
        self.assertEqual(tex[22], r"      \Derivative{kxu}[<us>]{harm \& such}")
        self.assertEqual(tex[24:30], [
            r"    \Sources{",
            r"      \SourceFor{k}{first appearance, meaning}",
            "    }",
            r"    \Sources[sense: from]{",
            r"      \SourceFor{k}{}",
            "    }",
        ])
        self.assertEqual(tex[-3:], [r"\end{Chapter}", "%", ""])

    def test_errors_name_the_line(self) -> None:
        cases = {
            "<Bogus>x</Bogus>": "unknown element <Bogus>",
            "<Sense>x</Note>": "</Note> closes <Sense>",
            '<Sense>a <Ref\n to="x"/></Sense>': "a tag spans lines",
            "<Sense>x <!-- y --></Sense>": "no comments",
            '<Sources><Scope kind="part">y</Scope></Sources>': "<Scope> kind='part'",
        }
        for body, message in cases.items():
            with self.subTest(body):
                entry = "  <Entry>\n    <Headword>x</Headword>\n    " + body + "\n  </Entry>"
                with self.assertRaises(DataError) as raised:
                    to_tex(data(entry))
                self.assertIn(message, str(raised.exception))
                self.assertTrue(str(raised.exception).startswith("dictionary.xml:10:"), raised.exception)

    def test_back_to_xml_as_written(self) -> None:
        xml = data(KXU, TA, sources=SOURCE)
        tex = to_tex(xml)
        chapter = tex[tex.index("\\begin{Chapter}{}{}") + len("\\begin{Chapter}{}{}") + 1:tex.index("\\end{Chapter}")]
        self.assertEqual(entries_to_xml(chapter, 8), [KXU, TA])


class FormatDataTest(unittest.TestCase):
    def test_entries_in_dictionary_order_and_laid_out(self) -> None:
        messy = "\n".join((
            "  <Entry>",
            "    <Headword>kxu</Headword>",
            "  <Pronunciation>k'u</Pronunciation>  <Reef>gu<IPA>gu</IPA></Reef> <Grammar>n.</Grammar> <Sense>harm.</Sense>",
            "  </Entry>",
        ))
        self.assertEqual(format_data(data(TA, messy, sources=SOURCE)), data(KXU, TA, sources=SOURCE))

    def test_laid_out_data_stays(self) -> None:
        xml = data(KXU, TA, sources=SOURCE)
        self.assertEqual(format_data(xml), xml)


# test_validate_dictionary's ENTRY as data
PLAIN_TA = "\n".join((
    "  <Entry>",
    "    <Headword>ta</Headword>",
    "    <Pronunciation>ta</Pronunciation> <Grammar>adp.</Grammar>",
    "    <Sense>from, unlike <B>kxu</B>.</Sense>",
    "  </Entry>",
))


class ValidateDataTest(unittest.TestCase):
    def run_main(self, xml: str) -> tuple[int, str]:
        with tempfile.TemporaryDirectory() as folder:
            repository = Path(folder)
            table = "".join(rf"\Abbreviation{{{row}}}{{x}}" + "\n" for row in sorted(ALL_LABELS))
            table += "".join(rf"\Abbreviation*{{{sign}}}{{x}}" + "\n" for sign in sorted(ALL_SIGNS))
            (repository / "05_abbr.tex").write_text(
                "x\n" + r"\begin{AbbreviationTable}{Labels}{2cm}" + "\n" + table + r"\end{AbbreviationTable}" + "\n",
                encoding="utf-8",
            )
            (repository / "dictionary.xml").write_text(xml, encoding="utf-8")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                status = main([], repository)
        return status, output.getvalue()

    def test_sound_data_passes(self) -> None:
        status, output = self.run_main(data(KXU, PLAIN_TA))
        self.assertEqual(status, 0, output)

    def test_an_error_names_the_data_files_line(self) -> None:
        status, output = self.run_main(data(KXU.replace("<Sense>harm.</Sense>", "<Sense>harm.</Sense>\n    <SeeAlso>ta</SeeAlso>"), PLAIN_TA))
        self.assertEqual(status, 1, output)
        self.assertIn("dictionary.xml:12: error: \\SeeAlso 'ta' does not list 'kxu'", output)

    def test_unreadable_data_fails(self) -> None:
        status, output = self.run_main(data(KXU.replace("</Sense>", "</Note>")))
        self.assertEqual(status, 1, output)
        self.assertIn("dictionary.xml:11: </Note> closes <Sense>", output)


class SchemaListsTest(unittest.TestCase):
    def test_closed_lists_are_the_validators(self) -> None:
        schema = SCHEMA.read_text(encoding="utf-8")
        for name, labels in (
            ("grammar.labels", GRAMMAR),
            ("category.labels", CATEGORIES),
            ("variant.labels", VARIANT_LABELS),
            ("reasons.value", SOURCE_REASONS),
        ):
            with self.subTest(name):
                match = re.search(re.escape(name) + r' =\s*xsd:string \{\s*pattern = "\(([^)]*)\)', schema)
                self.assertIsNotNone(match)
                self.assertEqual(tuple(re.sub(r"\\(.)", r"\1", match.group(1)).split("|")), labels)


if __name__ == "__main__":
    unittest.main()
