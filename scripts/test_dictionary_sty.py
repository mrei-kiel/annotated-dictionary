#!/usr/bin/env python3
"""Regression documents for dictionary.sty, in sty_regression/: each built with
pdflatex and its output asserted from the log or the PDF.

pdflatex is taken from PDFLATEX, the repository's .latex/TinyTeX, or PATH; the
PDF is read with pypdf, the copied text with pdftotext. Without them the tests
are skipped, unless REQUIRE_STY_TESTS is set (CI), where that is an error.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import unicodedata
import unittest
from pathlib import Path

try:
    import pypdf
except ImportError:  # pragma: no cover - skipped without it, but in CI
    pypdf = None

SCRIPTS = Path(__file__).resolve().parent
REPO = SCRIPTS.parent
DOCUMENTS = SCRIPTS / "sty_regression"


def find_pdflatex() -> str | None:
    candidates = [
        os.environ.get("PDFLATEX"),
        # the repository's TinyTeX is Windows' only
        str(REPO / ".latex" / "TinyTeX" / "bin" / "windows" / "pdflatex.exe") if os.name == "nt" else None,
        shutil.which("pdflatex"),
    ]
    return next((c for c in candidates if c and Path(c).is_file()), None)


PDFLATEX = find_pdflatex()


def find_pdftotext() -> str | None:
    """pdftotext (Poppler's or Xpdf's; both read /ActualText) from PDFTOTEXT,
    VR_POPPLER_BIN, the Poppler the visual regression unpacks under
    %USERPROFILE%\\.cache\\poppler-dl, or PATH."""
    candidates = [os.environ.get("PDFTOTEXT")]
    if os.environ.get("VR_POPPLER_BIN"):
        candidates.append(str(Path(os.environ["VR_POPPLER_BIN"]) / "pdftotext.exe"))
    candidates += map(str, Path.home().glob(".cache/poppler-dl/*/Library/bin/pdftotext.exe"))
    candidates.append(shutil.which("pdftotext"))
    return next((c for c in candidates if c and Path(c).is_file()), None)


PDFTOTEXT = find_pdftotext()

# CI runs these tests where the document is compiled and sets
# REQUIRE_STY_TESTS: there a missing tool fails them instead of skipping.
if os.environ.get("REQUIRE_STY_TESTS"):
    missing = [name for name, found in (("pdflatex", PDFLATEX), ("pypdf", pypdf), ("pdftotext", PDFTOTEXT)) if not found]
    if missing:
        raise RuntimeError(f"REQUIRE_STY_TESTS is set but {', '.join(missing)} not found")


class Built:
    """A regression document built into a temporary directory."""

    def __init__(self, directory: Path, job: str, returncode: int) -> None:
        self.base = directory / job
        self.returncode = returncode
        self.log = self.base.with_suffix(".log").read_bytes().decode("utf-8", "replace")
        # messages wrap at 79 characters
        self.log_joined = self.log.replace("\n", "")

    def text(self) -> str:
        reader = pypdf.PdfReader(self.base.with_suffix(".pdf"))
        return "\n".join(page.extract_text() for page in reader.pages)

    def copied_text(self) -> str:
        """The text as a viewer copies it: pdftotext, which reads /ActualText
        (pypdf does not)."""
        result = subprocess.run(
            [PDFTOTEXT, "-enc", "UTF-8", str(self.base.with_suffix(".pdf")), "-"], capture_output=True, check=True
        )
        return result.stdout.decode("utf-8")


def build(
    directory: Path,
    document: str,
    passes: int = 1,
    job: str | None = None,
    before: str = "",
    inputs: tuple[Path, ...] = (),
) -> Built:
    """pdflatex on sty_regression/<document>.tex, the repository's dictionary.sty
    found first; `before` is TeX set ahead of the document; files in the
    folders `inputs` are found before sty_regression's."""
    job = job or document
    environment = dict(os.environ)
    environment["TEXINPUTS"] = os.pathsep.join([*map(str, inputs), str(DOCUMENTS), str(REPO), ""])
    # log lines whole, as the repository's TinyTeX writes them; TeX Live wraps at 79
    environment["max_print_line"] = "10000"
    command = [
        PDFLATEX,
        "-interaction=nonstopmode",
        "-no-shell-escape",
        f"-output-directory={directory}",
        f"-jobname={job}",
        f"{before}\\input{{{document}}}",
    ]
    returncode = 0
    for _ in range(passes):
        returncode = subprocess.run(
            command, cwd=DOCUMENTS, env=environment, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        ).returncode
    return Built(directory, job, returncode)


@unittest.skipUnless(PDFLATEX and pypdf, "pdflatex or pypdf not found")
class DictionaryStyTest(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = Path(tempfile.mkdtemp(prefix="sty-regression-"))
        self.addCleanup(shutil.rmtree, self.directory, ignore_errors=True)

    def test_link_targets_lie_above_their_own_lines(self) -> None:
        import check_build

        built = build(self.directory, "link_targets")
        self.assertEqual(built.returncode, 0)
        result = check_build.Build(built.base)
        self.assertEqual(len(check_build.TARGET_DISPLAY.findall(result.aux)), 300)
        self.assertEqual(check_build.check_link_targets(result), [])

    def test_guide_words(self) -> None:
        import check_build

        built = build(self.directory, "guide_words", passes=2)
        self.assertEqual(built.returncode, 0)
        # the columns break between entries: no page runs over
        self.assertNotIn("Overfull \\vbox", built.log)
        result = check_build.Build(built.base)
        self.assertEqual(check_build.check_guide_words(result), [])
        heads = [check_build.head_links(result, page) for page in range(len(result.reader.pages))]
        # none before or after the letters; a homograph and redirects among them
        self.assertEqual(heads[0], [])
        self.assertEqual(heads[-1], [])
        self.assertGreater(len(heads), 4)
        self.assertEqual(heads[1][0], "tute")
        self.assertTrue(any(name.startswith("=") for head in heads for name in head))
        # the guide words are shipped out after the text, so a link broken
        # over the page boundary has ended before them (pdfTeX gives its rest
        # to the page's first boxes of its depth)
        for page in range(1, len(result.reader.pages) - 1):
            top = float(result.reader.pages[page].mediabox.top) - check_build.TEXT_TOP_MARGIN
            chunks = check_build.page_chunks(result.reader, page)
            # the page number, in the foot, follows them
            in_head = [chunk.y > top for chunk in chunks if not chunk.text.isdigit()]
            with self.subTest(page=page + 1):
                self.assertTrue(any(in_head))
                self.assertEqual(in_head, sorted(in_head))

    def test_abbreviation_tables(self) -> None:
        built = build(self.directory, "abbreviations")
        self.assertEqual(built.returncode, 0)
        # rows break over columns and pages; none runs past the foot
        self.assertNotIn("Overfull \\vbox", built.log)
        self.assertGreater(len(pypdf.PdfReader(built.base.with_suffix(".pdf")).pages), 1)
        self.assertIn("row 160", built.text())
        # a row's ID is not printed
        solid = re.sub(r"\s+", "", built.text())
        self.assertTrue("lenition\N{WHITE FLORETTE}=plant,floraperf=perfective(form)s.o.=someone,somebody" in solid, solid[:200])
        self.assertFalse("q7k2xm" in solid or "h3w9rt" in solid)
        self.assertIn("Abbreviation `far wider than its column' is wider", built.log_joined)
        self.assertEqual(built.log_joined.count("is wider than its table's column"), 1)

    def test_letter_heading_never_ends_a_page(self) -> None:
        import check_build

        built = build(self.directory, "chapter_heading")
        self.assertEqual(built.returncode, 0)
        self.assertEqual(check_build.check_headings(check_build.Build(built.base)), [])

    def test_registers_do_not_grow_with_the_words(self) -> None:
        import check_build

        counts = []
        for words in (5, 200):
            built = build(self.directory, "registers", job=f"registers{words}", before=f"\\def\\Words{{{words}}}")
            self.assertEqual(built.returncode, 0)
            counts.append(len(check_build.REGISTER.findall(built.log_joined)))
        self.assertEqual(counts[0], counts[1])
        self.assertLessEqual(counts[1], check_build.REGISTER_CEILING)

    def test_names_link_to_their_entries(self) -> None:
        built = build(self.directory, "names", passes=2)
        self.assertEqual(built.returncode, 0)
        page = pypdf.PdfReader(built.base.with_suffix(".pdf")).pages[0]
        links = [str(link.get_object()["/A"]["/D"]) for link in page["/Annots"]]
        # six of toruk (a literal's and a label's among them) and one of nì-; in
        # toruk's own entry and form, by \N or \N!, none; the last two are
        # the guide words
        self.assertEqual(links[:-2].count("toruk"), 6, links)
        self.assertEqual(links[:-2].count("n@c3@ac-"), 1, links)
        # coloured: the heads and the form, each toruk and teylu, Toruk and torukä by
        # their own \cp, each \N!{toruk}, the guide word, and the word without an entry
        plum = re.findall(rb"\b0\.50? 1 0 0 k\b", page.get_contents().get_data())
        self.assertEqual(len(plum), 16, plum)
        self.assertNotIn("unknown anchor", built.log_joined)

    def test_navi_walker(self) -> None:
        built = build(self.directory, "navi_walker")
        self.assertEqual(built.returncode, 0)
        lines = dict(re.findall(r"^W (\w+): \[.*?\] -> \[(.*)\]$", built.log, re.MULTILINE))
        # the optional argument and the braced ones after \N! left as they stand
        self.assertIn(r"\N ![tsenge]{tsengeru}", lines["optional"])
        # a hyphen before ä ì é ù breaks like one before i, not boxed
        self.assertNotIn(r"\mbox", lines["vowel"])
        self.assertEqual(lines["vowel"].count("-"), 6)
        # a hyphen at a word's edge stays boxed
        self.assertEqual(lines["edge"].count(r"\mbox {-}"), 3)
        # Reef's sh and ch are not broken apart
        self.assertEqual(lines["reef"], r"nì\-shep ma\-wup\-chìp chey\-chìp tak\-shokx")

    def test_entries(self) -> None:
        built = build(self.directory, "entries", passes=2)
        self.assertEqual(built.returncode, 0)
        text = built.text()
        # pypdf drops some spaces between fonts and keeps line ends: compared without either
        solid = re.sub(r"\s+", "", text)
        with self.subTest("a lone unlabelled use"):
            self.assertNotIn("()", text)
        with self.subTest("a derivative gloss ending in a period"):
            self.assertIn("thing,etc.2.", solid)
            self.assertIn("dos.t.3.", solid)
            self.assertIn("what?4.", solid)
            self.assertIn("plaingloss.", solid)
        with self.subTest("an example's literal reading"):
            self.assertIn("Stepback[lit.moveawayyouall]!", solid)
            self.assertIn("Fishoutofwater[lit.likeatapirusintheclouds].", solid)
            self.assertIn("Thankyou[lit.notworthy](inresponsetopraise).", solid)
            self.assertIn("fiveo’clock[lit.fifthhour]", solid)
            self.assertIn("Gohome[lit.gotothetree].a3/b", solid)
            self.assertIn("Plainone.b", solid)
            self.assertIn("Thanks[lit.toyou](first)(second).", solid)
        with self.subTest("a sense opening with an example on its own line"):
            self.assertIn("malename.Mma.", solid)
            self.assertIn("malename.Mmb.", solid)
        with self.subTest("redirects without a blank line"):
            for start in ("ddd", "eee", "kkk"):
                self.assertTrue(any(line.startswith(start) for line in text.splitlines()), start)
        with self.subTest("an unknown anchor"):
            self.assertIn("Package dictionary Warning: Reference to unknown anchor `nosuchword'", built.log_joined)
            self.assertIn("There were undefined references", built.log_joined)
            self.assertIn("tìnä", text)
            self.assertNotIn("Ã", text)
        with self.subTest("a figure in small capitals"):
            self.assertNotIn("Font Warning", built.log_joined)
        with self.subTest("the origin named at the citation"):
            self.assertIn(".a3/b", solid)
        with self.subTest("no source printed but an example's"):
            # zz is the site of every source no example cites
            self.assertNotIn("zz", solid)
            self.assertIn("n.firstsourcedgloss.ppb", solid)
            self.assertIn("n.secondgloss.Ppb.Ourownline.ppc", solid)
            self.assertIn("n.thirdgloss.Ppc.Citedline.bppd", solid)
            self.assertIn("ppd[p]n.ppe", solid)
            self.assertIn("n.fifthgloss.ppf", solid)
            self.assertIn("n.sixthgloss.ppg", solid)
            self.assertIn("n.i.seventhgloss.(ofit)usedso.ii.eighthgloss.pph", solid)
            self.assertNotIn("Unknown source", built.log_joined)
            self.assertNotIn("outside", built.log_joined)
        with self.subTest("a form's own sources: none printed"):
            self.assertIn("adj.ninthgloss.", solid)
            self.assertRegex(solid, r"formgloss\.ppi")
        with self.subTest("a scoped block: none printed"):
            self.assertIn("adj.tenthgloss.ppj", solid)
            self.assertRegex(solid, r"adj\.eleventhgloss\.ppk")
            self.assertNotIn("variant:", text)
            self.assertNotIn("said so", text)
        with self.subTest("a converted entry: none printed"):
            self.assertIn("n.twelfthgloss.(soused)assaid.ppl", solid)
            self.assertNotIn("use:", text)
        with self.subTest("parts of unknown source: none printed"):
            self.assertIn("n.thirteenthgloss.ppmankxan", solid)
            self.assertNotIn("probably", text)
            self.assertNotIn("adv.", text)
        with self.subTest("a raised dot in a Reef spelling"):
            self.assertIn("ppman·gan", built.copied_text())
            self.assertIn("n.fourteenthgloss.ppn", solid)
        with self.subTest("scalable fonts and links without a border"):
            import check_build

            self.assertEqual(check_build.check_fonts(check_build.Build(built.base)), [])
            reader = pypdf.PdfReader(built.base.with_suffix(".pdf"))
            links = [a.get_object() for page in reader.pages for a in page.get("/Annots", [])]
            self.assertTrue(links)
            for link in links:
                self.assertEqual([float(n) for n in link["/Border"]], [0, 0, 0])

    def test_ids_print_nothing(self) -> None:
        from assign_ids import strip_ids
        from validate_dictionary import ID_PATTERN

        letter = (DOCUMENTS / "ids_letter.tex").read_text(encoding="utf-8")
        self.assertEqual(len(ID_PATTERN.findall(letter)), 33)
        plain = self.directory / "plain"
        plain.mkdir()
        (plain / "ids_letter.tex").write_text(strip_ids(letter), encoding="utf-8")
        self.assertIsNone(ID_PATTERN.search((plain / "ids_letter.tex").read_text(encoding="utf-8")))
        with_ids = build(self.directory, "ids", passes=2)
        without = build(self.directory, "ids", passes=2, job="ids-plain", inputs=(plain,))
        self.assertEqual(with_ids.returncode, 0, with_ids.log[-2000:])
        self.assertEqual(without.returncode, 0, without.log[-2000:])
        # each built from its own letter
        def path_in(path: Path, built: Built) -> bool:
            return str(path).replace("\\", "/").lower() in built.log.replace("\\", "/").lower()

        self.assertTrue(path_in(plain / "ids_letter.tex", without))
        self.assertFalse(path_in(plain, with_ids))

        def pages(built: Built) -> list[tuple[bytes, list[str]]]:
            reader = pypdf.PdfReader(built.base.with_suffix(".pdf"))
            return [
                (
                    page.get_contents().get_data(),
                    [repr(sorted((key, str(value)) for key, value in a.get_object().items())) for a in page.get("/Annots", [])],
                )
                for page in reader.pages
            ]

        # every page's text and links in the same places, the redirects
        # (the variants' labels carried on) and the sources too
        self.assertEqual(pages(with_ids), pages(without))
        solid = re.sub(r"\s+", "", with_ids.text())
        for printed in (
            "(shorttame[ˈta.mɛ]ortzapxe,pl.tay)n.i.thing,item.",
            "tzapxeshort:taaa.",
            "male name.i.Tela.Tight.".replace(" ", ""),
            "(a.agentive)shorttelal[tbl]",
            "adj.i.firstgloss.ii.Tiri.Second.",
        ):
            with self.subTest(printed):
                self.assertIn(printed, solid)
        self.assertNotIn("q7k2xm", with_ids.text())

    def test_hyphens_in_english(self) -> None:
        built = build(self.directory, "hyphens")
        self.assertEqual(built.returncode, 0, built.log[-2000:])
        text = built.text()
        # the word after each hyphen broke as well
        self.assertNotIn("incomprehensibilities", text)
        # Na'vi and the key as written: the example cites its source
        self.assertIn("Fay-hil", re.sub(r"\s+", "", text))
        self.assertNotIn("Unknown source", built.log_joined)

    def test_spacing(self) -> None:
        built = build(self.directory, "spacing")
        self.assertEqual(built.returncode, 0)
        widths = dict(re.findall(r"^W ([\w ]+): ([\d.]+pt)$", built.log, re.MULTILINE))
        # a form whose body opens on a new line
        self.assertEqual(widths["form newline"], widths["form tight"])
        # infix positions with a space after the comma
        self.assertEqual(widths["infix spaced"], widths["infix tight"])
        # a sense's space after the head, whatever the source has; none before a comma
        self.assertEqual(widths["sense tight"], widths["sense spaced"])
        self.assertEqual(widths["sense tied"], widths["sense spaced"])
        self.assertEqual(widths["comma tight"], widths["comma text"])
        self.assertEqual(widths["comma spaced"], widths["comma text"])
        # the lookahead after a pronunciation, a list and a variant
        self.assertEqual(widths["after ipa spaced"], widths["after ipa text"])
        self.assertLess(float(widths["after ipa tight"][:-2]), float(widths["after ipa spaced"][:-2]))
        self.assertEqual(widths["after list spaced"], widths["after list text"])
        self.assertLess(float(widths["after variant tight"][:-2]), float(widths["after variant spaced"][:-2]))

    def test_ipa_breaks_after_a_syllable_dot(self) -> None:
        built = build(self.directory, "ipa")
        self.assertEqual(built.returncode, 0)
        pages = built.log.split("Completed box being shipped out [")[1:8]
        # a break after each inner dot: none after a leading one or a trailing
        # one, in brackets or not
        self.assertEqual([page.count(r"\penalty 9999") for page in pages], [1, 1, 2, 2, 2, 1, 2])
        # \I in a note upright: tipa's T3 font in shape n beside the note's italics
        self.assertEqual(set(re.findall(r"\\T3/\w+/\w+/(\w+)/", pages[6])), {"n"})
        self.assertIn("it", re.findall(r"\\T1/\w+/\w+/(\w+)/", pages[6]))
        self.assertNotIn("Overfull \\hbox", built.log)

    @unittest.skipUnless(PDFTOTEXT, "pdftotext not found")
    def test_ipa_copies_as_unicode(self) -> None:
        built = build(self.directory, "ipa_text")
        self.assertEqual(built.returncode, 0)
        # õ is copied as o and U+0303; compared composed
        copied = unicodedata.normalize("NFC", built.copied_text())
        for case, ipa in (
            ("stress, glottal stop, ae", "[ʔa.ˈli.ʔæ]"),
            ("secondary stress, ejective, length, unreleased stop, a space", "[ˌkʼa.maːk̚ ˈpʼɛj]"),
            ("an unreleased stop with no {}", "[ˈtok̚]"),
            ("an ejective before a consonant", "[ɛ(kʼ∼k̚).ˈtʼu]"),
            ("an ejective before a space and a consonant", "[ɛ.ˈhɛ(tʼ∼t̚) s·i]"),
            ("an ejective before a tie", "[ˈwo(pʼ∼p̚).t͡sjɪp̚]"),
            ("an ejective kept alone by {}", "atxge [atʼ.ˈɡɛ]"),
            ("an ejective before its nasal", "[fpom.ˈtok̚.ŋaʔ]"),
            ("an ejective before a stress mark and its nasal", "[ɾap̚.ˈma]"),
            ("an ejective before a space and its nasal", "[ɛ.ˈhɛt̚ na]"),
            ("an ejective kept alone before its nasal by {}", "[ˈmokʼ.ŋa]"),
            ("two ejectives running before a consonant", "[a(kʼ∼k̚)(tʼ∼t̚).wa]"),
            ("ejectives before a syllabic consonant, a vowel and the end", "[ˈtʼr̩.pʼæ.likʼ]"),
            ("an ejective before a dot and a vowel", "[ˈvikʼ.æ]"),
            ("tie, (u~U), ng, syllabic r and l, flap", "[ˈt͡s(u∼ʊ)ŋ.r̩.l̩.ɾɪ.wɛm]"),
            ("an infix's place and a leading dot", "[.t·a.]"),
            ("a trailing dot", "[fɪ.mɛ.]"),
            ("the nasal o, o and its combining tilde", "[võ.ˈvæʔ]"),
            ("Reef's b d g S tS, (ae~E), (P)", "[ˈbo.d(æ∼ɛ).ɡ(ʔ)ʊ.t͡ʃa.ʃa]"),
            ("\\Spoken", "lu [ˈhi.za.jo]"),
            ("\\Spoken*", "mehawntsyokx [mawn.ˈt͡sjokʼ]"),
            ("\\Spoken* in a note", "sìn peyì [sɪm.pɛ.ˈjɪ]"),
            ("\\Spoken[Reef]", "tsun [t͡sun]"),
            ("\\Spoken*[Reef] in a note", "chal [t͡ʃal]"),
            ("\\I and \\I* in free text", "[u/ʊ] [ˈwɛ-] tɪ. + u.s (n) [ˈt·a.ɾ·on] (u∼ʊ)"),
            ("by rule: ts, rr, ll, closed u, closing stops", "[ˈt͡s(u∼ʊ)n.t͡s·(u∼ʊ)k̚.tu tr̩.kl̩.fkɛjk̚ aːp̚.tæŋ.ka]"),
            ("an affix's stop with no vowel", "[æ.pɛj.k]"),
            ("a stop written unreleased", "[t̚]"),
            ("Reef by rule: ù, sy, tsy, an unstressed ä", "tunshùchäk [ˈtun.ʃʊ.t͡ʃ(æ∼ɛ)k̚]"),
            ("Reef by rule: ejectives, a word of one syllable", "adgegitx pä [ad.ˈɡɛ.ɡi(tʼ∼t̚) pæ]"),
            ("Reef by rule: stops between vowels", "frau me’em ’ia [ˈfɾa.u mɛ.ˈ(ʔ)ɛm ˈʔi.a]"),
            ("Reef written out: an ae kept", "sänä’ä [sæ.n(æ∼ɛ).ˈ(ʔ)æ]"),
            ("\\Spoken[Reef] by Reef's rules", "säpùk [ˈpæ.s(æ∼ɛ).pʊk̚]"),
            ("a use label's IPA, \\uU inside \\I", "[f(u∼ʊ)]"),
        ):
            with self.subTest(case):
                self.assertIn(ipa, copied)
        # no tipa input left over in any IPA's brackets
        for ipa in re.findall(r"\[[^\[\]]*\]", copied):
            with self.subTest(ipa):
                self.assertNotRegex(ipa, r"[\"'PERNUSI>^:]")

    def test_homograph_numbers_and_infix_brackets_bold(self) -> None:
        built = build(self.directory, "weight", passes=2)
        self.assertEqual(built.returncode, 0)
        shipped = built.log.split("Completed box being shipped out [")[1]
        # old-style figures (TS1) at superscript size; ‹ › are ^^N and ^^O in T1
        numbers = re.findall(r"\\TS1/\w+/(\w+)/\w+/([\d.]+) \d", shipped)
        brackets = re.findall(r"\\T1/\w+/(\w+)/\w+/[\d.]+ \^\^[NO]", shipped)
        superscripts = [series for series, size in numbers if float(size) < 10]
        # ddd¹ and ddd² as heads, ddd³ the redirect, \N!{ddd2} and the redirect's
        # \N!{ddd}, and ddd¹ as the page's first guide word
        self.assertEqual(len(superscripts), 6)
        self.assertEqual(set(superscripts), {"bx"})
        # ‹eyk› as head, as \N!{<eyk>} and as the page's last guide word
        self.assertEqual(len(brackets), 6)
        self.assertEqual(set(brackets), {"bx"})

    def test_structure_errors(self) -> None:
        built = build(self.directory, "structure_errors")
        # each entry's lines: from its \Headword to the blank line after it
        entries = {}
        lines = (DOCUMENTS / "structure_errors.tex").read_text(encoding="utf-8").splitlines()
        for number, line in enumerate(lines, 1):
            match = re.match(r"\\Headword\{(\w+)\}", line)
            if match:
                end = next(n for n in range(number, len(lines) + 1) if not lines[n - 1].strip())
                entries[match.group(1)] = range(number, end)
        # every error, with the line TeX reports it at
        reported = re.findall(r"^! (.*?)\.?\n(?:.*\n)*?l\.(\d+) ", built.log, re.MULTILINE)
        expected = [
            (r"Package dictionary Error: \InfixPositions takes two positions, not `23'", "aaa"),
            (r"Package dictionary Error: \Use outside a \Sense", "bbb"),
            (r"Package dictionary Error: \SubUse outside a \Use", "ccc"),
            (r"Package dictionary Error: \Sense after a \Form", "ddd"),
            (r"Package dictionary Error: \Example without a source key", "eee"),
            (r"Package dictionary Error: \Sense inside a \Use", "fff"),
            ("Undefined control sequence", "ggg"),
            # a scoped block checks its keys as the plain one does
            ("Package dictionary Error: Unknown source nokey", "hhh"),
            # no source is printed in an entry: \Source is gone
            ("Undefined control sequence", "iii"),
            # a part of unknown source is named in a block, as a source is
            (r"Package dictionary Error: \SourceUnknown outside \Sources", "jjj"),
        ]
        self.assertEqual(sorted(message for message, _ in reported), sorted(message for message, _ in expected))
        # each at its entry, not at the end of the letter
        at = sorted(
            (message, next((name for name, span in entries.items() if int(line) in span), line))
            for message, line in reported
        )
        self.assertEqual(at, sorted(expected))

    def test_signatures(self) -> None:
        built = build(self.directory, "signatures", passes=2)
        self.assertEqual(built.returncode, 0)
        self.assertNotIn("Warning", built.log)
        text = built.text()
        solid = re.sub(r"\s+", "", text)
        for case, printed in (
            ("affix marks from the anchor's spelling", "ay+[aj.]pref."),
            ("an infix's brackets", "‹eyk›[ɛj.k]inf."),
            ("a circumfix's display and its one pronunciation", "tì-+‹us›[tɪ.+u.s]circumfix"),
            ("a Reef form", "(rn:dr[dr"),
            ("a plain / in an entry, its spaces dropped", "s.o./s.t.,one/other."),
            ("or between two variants of one label", "(dative)trrurortrru"),
            ("a case label in the head", "(gen.oengä)"),
            ("a variant's case label left out in the use of that case", "(a.agentive)oengal(b.genitive)"),
            ("its other labels kept", "(b.genitive)oengeyäshortngeyäorcoll.ngey"),
            ("another case's label kept", "(c.topical)dat.oengar"),
            ("a case label kept in a use after a case's", "(d.idiom)top.oengari"),
            ("a form's affixes as a comma list", "(fì-,ay+)adv.today."),
            ("a relation list of anchors and a \\N!", "(<‹eyk›,ay)"),
            ("a derivative's display in brackets", "Derivatives:1.ay+,many.2.eyk,make."),
            ("an entry's end closes its head", "malename.Neytiri["),
            ("an example closes the head before it", "femalename.Neytiriherahaw."),
            ("the infix dot", "t·a.ˈɾ·on"),
            ("a redirect spelled as its form, the headword alone", "fìtrr:trr."),
            ("a redirect to a form spelled otherwise", "fìtrshort:trr▷fìtrr."),
            ("a form among other targets", "ayfìtrrpl.:trr▷fìtrr,‹eyk›."),
            ("a redirect's written targets", "ayeykpl.:‹eyk›,tì-+‹us›."),
        ):
            with self.subTest(case):
                self.assertIn(printed.replace(" ", ""), solid)
        with self.subTest("a URL read as it stands, the date after it"):
            reader = pypdf.PdfReader(built.base.with_suffix(".pdf"))
            uris = {
                a.get_object()["/A"]["/URI"]
                for page in reader.pages
                for a in page.get("/Annots", [])
                if "/URI" in a.get_object().get("/A", {})
            }
            self.assertEqual(uris, {"https://example.org/~a_b%20c#d"})
            self.assertNotIn("2010", text)
        with self.subTest("a headword shown for its form linked to the form"):
            # fìtrr from its three redirects, trr from the two that name both
            targets = [
                a.get_object()["/A"]["/D"]
                for page in reader.pages
                for a in page.get("/Annots", [])
                if "/D" in a.get_object().get("/A", {})
            ]
            self.assertEqual(sum(t.startswith("f") and t.endswith("trr") for t in targets), 3)
            self.assertEqual(targets.count("trr"), 2)
        with self.subTest("a letter's bookmark as printed"):
            self.assertEqual([item.title for item in reader.outline], ["Ä"])

    def test_hand_markup_macros(self) -> None:
        built = build(self.directory, "hand_markup", passes=2)
        self.assertEqual(built.returncode, 0)
        self.assertNotIn("Warning", built.log)
        # a word broken at a line's end read whole
        solid = re.sub(r"\s+", "", re.sub(r"-\n", "", built.text()))
        for case, printed in (
            ("a control mark", "vtr.(+control)touch"),
            ("a note, its reference upright", "(usedwithtìng)."),
            ("a scientific name, its genus capitalised", "Equidirushoplites."),
            ("a label in a translation", "Isawit(coll.)."),
            ("a use label's sign", "(a.❀)"),
            ("a phrase, a comma after it", "lufkoru,tobeconfused."),
            ("a phrase ending a sentence, no comma", "Yeio’.Perfect."),
            ("a phrase's renderings", "fya’oaorafya’o,how"),
            ("a labelled rendering", "trrpxìamrrveorcoll.mrrve,five."),
            ("labels in a derivative gloss", "after(conj.),kind(nfp.,❀)."),
            ("ordinals", "1st,2nd,3rd,4th,11th,12th,23rd"),
            ("a numeral in both bases", "56(decimal),70(octal)"),
            ("an octal of four digits unseparated", "512(decimal),1000(octal)"),
            ("thousands of five digits", "4096(decimal),10,000(octal)"),
            ("a word with its IPA", "kivol[ˈki.vol]"),
            ("a note in a head after a variant", "(pl.ayoe)(coll.pronouncedas:["),
            ("a phrase with a placeholder, in its gloss too", "lufkorutìkinaverb,needtoverb."),
            ("an infix's slot", "inf.in‹1›tofo"),
            ("a slot before the first position", "inf.in‹pre-1›causative."),
        ):
            with self.subTest(case):
                self.assertIn(printed.replace(" ", ""), solid)

    def test_title_page(self) -> None:
        built = build(self.directory, "title_page", before=r"\def\DictionaryReleaseDate{1 May 2026}")
        self.assertEqual(built.returncode, 0)
        title, after = (page.extract_text() for page in pypdf.PdfReader(built.base.with_suffix(".pdf")).pages)
        # the date and the licence note, marked by a symbol, from the package
        self.assertIn("1 May 2026", title)
        self.assertIn("ATitle∗", title.replace(" ", ""))
        self.assertIn("∗This work is licensed under the Creative Commons", title)
        # the symbols are the title's alone: the next note is numbered
        self.assertIn("Text.1", after)
        self.assertNotIn("∗", after)
        self.assertNotIn("destination with the same identifier", built.log_joined)
        reader = pypdf.PdfReader(built.base.with_suffix(".pdf"))
        self.assertEqual(reader.metadata.title, "An Annotated Na'vi Dictionary")
        self.assertEqual(reader.metadata.author, "Stefan G. Müller")
        self.assertEqual(reader.trailer["/Root"]["/Lang"], "en")


if __name__ == "__main__":
    unittest.main()
