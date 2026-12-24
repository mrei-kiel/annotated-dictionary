"""Tests for format_dictionary.py, the fixer of the letters' source layout."""

from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from format_dictionary import format_source, main
from test_validate_dictionary import LAID_OUT, WITH_IDS
from validate_dictionary import check_source_layout


def letter(*lines: str) -> str:
    return "\n".join((r"\begin{Chapter}{K}{K}", *lines, r"\end{Chapter}")) + "\n"


# LAID_OUT as it might be typed: parts after other text, a part closed on its
# last example's line, spaces, tabs and blank lines astray.
MESSY = (
    "  % kame",
    r"  \Headword{\cp{ka}me}{",
    r'    \Pronunciation{"ka.mE}  \Grammar{vtr.}   ',
    "",
    r"    \Sense{see. \Note{spiritually}. \Example{Oel ngati kameie.}{I see you.}{k}",
    r"\Use[idiom]{",
    "\t\t\\Example{Kame.}{See.}{k}[see]}",
    r"    } \Sense{ understand. }",
    r"    \Form{\cp{ka}mie}{-ie-}{\Pronunciation{x} \Grammar{vtr.} \Sense{see, as a wish.",
    r"        \Example{Kameie.}{I see.}{k}}}",
    r"    \Form{\cp{ka}mo}{-o}{\Pronunciation{x} \Grammar{vtr.} \Sense{see sometime.}}",
    r"    \Etymology{ka, me}",
    r"    \Derivatives{",
    r"      \Derivative{tìkameie}{understanding}",
    r"    } \SeeAlso{nume} \Sources{\SourceFor{k}{spelling, meaning}  \SourceFor{k2}{colloquial pronunciation, variant}}",
    r"  }",
    "  % kan",
    r"  \Headword{kan}{\Pronunciation{x} \Grammar{vtr.}}",
    "",
    "",
)


class FormatTests(unittest.TestCase):
    def test_a_laid_out_letter_stays_as_it_is(self) -> None:
        source = letter(*LAID_OUT)
        self.assertEqual(format_source(source), source)

    def test_a_messy_letter_is_laid_out(self) -> None:
        self.assertEqual(format_source(letter(*MESSY) + "\n"), letter(*LAID_OUT))

    def test_the_result_passes_the_check(self) -> None:
        formatted = format_source(letter(*MESSY))
        self.assertEqual(list(check_source_layout(Path("18_k.tex"), formatted)), [])

    def test_the_line_breaks_between_macros_are_put_right(self) -> None:
        good = letter(
            "", "  % ka", r"  \Headword<2a2a2a>{ka}{",
            r"    \Sense<4a4a4a>{x.}",
            r"    \Sense<4b4b4b>{y.",
            r"      \Use<5a5a5a>[dat.]{\Variant<6a6a6a>[short]{kar}{} to him.",
            r"        \Example*<7a7a7a>{Ka.}{X.}",
            r"      }",
            r"    }",
            r"    \Form<3a3a3a>{kaa}{}{",
            r"      \Grammar{n.}",
            r"      \Sense<8a8a8a>{z.}",
            r"    }",
            r"    \Form<3b3b3b>{kao}{}{",
            r"      \Pronunciation{x}",
            r"      \Sense<8b8b8b>{\Grammar{n.} z.}",
            r"      \Sense<8c8c8c>{\Grammar{adj.} z.}",
            r"    }",
            "  }", "",
        )
        self.assertEqual(format_source(good), good)
        bad = good
        for old, new in (
            ("{x.}", "{x.\n    }"),
            ("{kar}{} to", "{kar}{}\n        to"),
            ("{\n      \\Grammar{n.}\n      \\Sense<8a8a8a>{z.}\n    }", "{\\Grammar{n.} \\Sense<8a8a8a>{z.}}"),
            ("{x}\n      \\Sense<8b8b8b>", "{x} \\Sense<8b8b8b>"),
        ):
            self.assertEqual(bad.count(old), 1, old)
            bad = bad.replace(old, new)
        self.assertEqual(format_source(bad), good)

    def test_a_break_after_a_comment_stays(self) -> None:
        head = ("", "  % ka", r"  \Headword{ka}{", r"    \Sense{x. % rare")
        body = ("    }", "  }", "")
        source = letter(*head, *body)
        self.assertEqual(format_source(source), source)
        source = letter(*head[:3], r"    \Sense{ % rare", r"      x.", *body)
        self.assertEqual(format_source(source), source)

    def test_a_comment_stays_on_its_line(self) -> None:
        source = letter("", "  % ta", r"  \Headword{ta}{ % from", r"    \Sense{from.} \SeeAlso{tse} % rare", "  }", "")
        self.assertEqual(
            format_source(source),
            letter(
                "", "  % ta", r"  \Headword{ta}{ % from", r"    \Sense{from.}", r"    \SeeAlso{tse} % rare", "  }", ""
            ),
        )

    def test_a_forms_sources_are_laid_out_as_the_headwords(self) -> None:
        laid_out = letter(
            "",
            "  % kakan",
            r"  \Headword{\cp{ka}kan}{",
            r'    \Pronunciation{"ka.kan}',
            r"    \Grammar{adj.}",
            r"    \Sense{rough.}",
            r"    \Form{nì\cp{ka}kan}{nì-}{",
            r'      \Pronunciation{nI."ka.kan}',
            r"      \Grammar{adv.}",
            r"      \Sense{roughly.}",
            r"      \Sources{",
            r"        \SourceFor{k}{form, meaning}",
            r"      }",
            r"    }",
            r"    \Sources{",
            r"      \SourceFor{k}{spelling, meaning}",
            r"    }",
            r"  }",
            "",
        )
        messy = letter(
            "",
            "  % kakan",
            r"  \Headword{\cp{ka}kan}{",
            r'    \Pronunciation{"ka.kan} \Grammar{adj.}',
            r"    \Sense{rough.}",
            r'    \Form{nì\cp{ka}kan}{nì-}{\Pronunciation{nI."ka.kan} \Grammar{adv.} \Sense{roughly.} \Sources{\SourceFor{k}{form, meaning}}}',
            r"    \Sources{\SourceFor{k}{spelling, meaning}}",
            r"  }",
            "",
        )
        self.assertEqual(format_source(messy), laid_out)
        self.assertEqual(format_source(laid_out), laid_out)
        self.assertEqual(list(check_source_layout(Path("18_k.tex"), laid_out)), [])

    def test_scoped_sources_are_laid_out_as_the_plain_block(self) -> None:
        laid_out = letter(
            "",
            "  % takrra",
            r"  \Headword{ta\cp{krr}a}{",
            r'    \Pronunciation{ta."k\s{r}.a}',
            r'    \Variant{a\cp{krr}ta}{\Pronunciation{a."k\s{r}.ta}}',
            r"    \Grammar{conj.}",
            r"    \Sense{since.}",
            r"    \Sources{",
            r"      \SourceFor{k}{spelling, meaning}",
            r"    }",
            r"    \Sources[variant: akrrta]{",
            r"      \SourceFor{k}{stress}",
            r"    }",
            r"    \Sources[use: since, of time]{",
            r"      \SourceFor{k}{usage}",
            r"    }",
            r"  }",
            "",
        )
        messy = letter(
            "",
            "  % takrra",
            r"  \Headword{ta\cp{krr}a}{",
            r'    \Pronunciation{ta."k\s{r}.a} \Variant{a\cp{krr}ta}{\Pronunciation{a."k\s{r}.ta}} \Grammar{conj.}',
            r"    \Sense{since.} \Sources{\SourceFor{k}{spelling, meaning}} \Sources[variant: akrrta]{\SourceFor{k}{stress}}"
            r" \Sources[use: since, of time]{\SourceFor{k}{usage}}",
            r"  }",
            "",
        )
        self.assertEqual(format_source(messy), laid_out)
        self.assertEqual(format_source(laid_out), laid_out)
        self.assertEqual(list(check_source_layout(Path("29_t.tex"), laid_out)), [])

    def test_unknown_sources_keep_their_place_and_take_a_line_each(self) -> None:
        laid_out = letter(
            "",
            "  % takrra",
            r"  \Headword{ta\cp{krr}a}{",
            r'    \Pronunciation{ta."k\s{r}.a}',
            r'    \Variant{a\cp{krr}ta}{\Pronunciation{a."k\s{r}.ta}}',
            r"    \Grammar{conj.}",
            r"    \Sense{since.}",
            r"    \Sources{",
            r"      \SourceFor{k}{spelling, word type as adv.}",
            r"      \SourceUnknown{etymology, stress}",
            r"      \SourceUnknown[so long as]{meaning}",
            r"    }",
            r"    \Sources[variant: akrrta]{",
            r"      \SourceUnknown{label}",
            r"    }",
            r"  }",
            "",
        )
        messy = letter(
            "",
            "  % takrra",
            r"  \Headword{ta\cp{krr}a}{",
            r'    \Pronunciation{ta."k\s{r}.a} \Variant{a\cp{krr}ta}{\Pronunciation{a."k\s{r}.ta}} \Grammar{conj.}',
            r"    \Sense{since.} \Sources{\SourceFor{k}{spelling, word type as adv.} \SourceUnknown{etymology, stress}"
            r"  \SourceUnknown[so long as]{meaning}} \Sources[variant: akrrta]{\SourceUnknown{label}",
            r"    }",
            r"  }",
            "",
        )
        self.assertEqual(format_source(messy), laid_out)
        self.assertEqual(format_source(laid_out), laid_out)
        self.assertEqual(list(check_source_layout(Path("29_t.tex"), laid_out)), [])

    def test_empty_reasons_stay_as_they_are(self) -> None:
        laid_out = letter(
            "",
            "  % takrra",
            r"  \Headword{ta\cp{krr}a}{",
            r'    \Pronunciation{ta."k\s{r}.a}',
            r'    \Variant{a\cp{krr}ta}{\Pronunciation{a."k\s{r}.ta}}',
            r"    \Grammar{conj.}",
            r"    \Sense{since.}",
            r"    \Form{nì\cp{ta}krra}{nì-}{",
            r'      \Pronunciation{nI."ta.k\s{r}.a}',
            r"      \Grammar{adv.}",
            r"      \Sense{since then.}",
            r"      \Sources{",
            r"        \SourceFor{k}{}",
            r"      }",
            r"    }",
            r"    \Sources{",
            r"      \SourceFor{k}{spelling, meaning}",
            r"    }",
            r"    \Sources[variant: akrrta]{",
            r"      \SourceFor{k}{}",
            r"      \SourceFor{k2}{stress}",
            r"    }",
            r"  }",
            "",
        )
        messy = laid_out.replace("{\n        \\SourceFor{k}{}\n      }", r"{\SourceFor{k}{}}").replace(
            "{\n      \\SourceFor{k}{}\n      \\SourceFor{k2}{stress}\n    }", r"{\SourceFor{k}{}  \SourceFor{k2}{stress}}"
        )
        self.assertNotEqual(messy, laid_out)
        self.assertEqual(format_source(messy), laid_out)
        self.assertEqual(format_source(laid_out), laid_out)
        self.assertEqual(list(check_source_layout(Path("29_t.tex"), laid_out)), [])

    def test_an_argument_spanning_lines_stays_whole(self) -> None:
        lines = list(LAID_OUT)
        lines[6:7] = [r"      \Example{Oel ngati", r"        kameie.}{I see you.}{k}"]
        source = letter(*lines)
        self.assertEqual(format_source(source), source)

    def test_ids_stay_in_their_macros(self) -> None:
        source = letter(*WITH_IDS)
        self.assertEqual(format_source(source), source)
        source = letter("", "  % ta", r"  \Headword<2a2a2a>{ta}{", r"    \Grammar{adp.} \Sense<3a3a3a>{from. \Example*<4a4a4a>{Ta.}{From.}}", "  }", "")
        self.assertEqual(
            format_source(source),
            letter(
                "",
                "  % ta",
                r"  \Headword<2a2a2a>{ta}{",
                r"    \Grammar{adp.}",
                r"    \Sense<3a3a3a>{from.",
                r"      \Example*<4a4a4a>{Ta.}{From.}",
                r"    }",
                "  }",
                "",
            ),
        )

    def test_a_file_without_a_letter_is_left_alone(self) -> None:
        self.assertEqual(format_source("x  y \n\n\n"), "x  y \n\n\n")
        # the Abbreviations chapter, its rows with their IDs
        rows = "\\FrontChapter{Abbreviations}\n  \\Abbreviation<q7k2xm>{vtr.}{transitive verb}\n  \\Abbreviation*<h3w9rt>{s.o.}{someone}\n"
        self.assertEqual(format_source(rows), rows)

    def test_main_keeps_each_files_line_endings(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "18_k.tex"
            path.write_bytes(letter(*MESSY).replace("\n", "\r\n").encode("utf-8"))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main([str(path)]), 0)
            self.assertEqual(path.read_bytes(), letter(*LAID_OUT).replace("\n", "\r\n").encode("utf-8"))


if __name__ == "__main__":
    unittest.main()
