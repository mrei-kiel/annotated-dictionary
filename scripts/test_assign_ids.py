#!/usr/bin/env python3
"""Tests for assign_ids.py: IDs for the parts and rows without one, sentences sharing
theirs, copies given new ones, deleted IDs retired, the letters written back
as they were, line ends and all, a second run changing nothing, --check."""

from __future__ import annotations

import contextlib
import io
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import assign_ids
from assign_ids import main, read_letter, strip_ids, with_ids_joined
from validate_dictionary import ABBREVIATIONS_FILE, ID_ALPHABET, ID_PATTERN, WELL_FORMED_ID

LETTER = "\n".join((
    r"\begin{Chapter}{T}{T}",
    "",
    "  % taw",
    r"  \Headword{taw}{",
    r'    \Pronunciation{taw} \Variant[pl.]{\cp{ay}taw}{\Pronunciation{aj."taw}} \Grammar{n.}',
    r"    \Sense{sky.",
    r"      \Example{Taw lu.}{It is the sky.}{k}",
    r"    }",
    r"    \Sense{heaven.}",
    r"    \Form{taw\cp{tsyìp}}{-tsyìp}{\Pronunciation{taw.tsjIp} \Grammar{n.} \Sense{little sky.}}",
    r"  }",
    "",
    "  % tel",
    r"  \Headword{tel}{",
    r"    \Pronunciation{tEl} \Grammar{n.}",
    r"    \Sense{receiving.",
    r"      \Example{Taw lu!}{It is the sky.}{k}",
    r"    }",
    r"  }",
    "",
    r"\end{Chapter}",
    "",
))
NAME = "10_t.tex"


class Repository:
    """A repository of one letter, in a temporary folder, under git, and of
    the Abbreviations chapter where one is given."""

    def __init__(
        self, test: unittest.TestCase, letter: str = LETTER, crlf: bool = False, chapter: str | None = None
    ) -> None:
        folder = tempfile.TemporaryDirectory()
        test.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        self.crlf = crlf
        self.write(letter)
        if chapter is not None:
            self.write(chapter, ABBREVIATIONS_FILE)
        # a file that is no letter is left alone
        (self.path / "00_dict.tex").write_bytes(b"\\input{10_t}\n")

    def write(self, text: str, name: str = NAME) -> None:
        if self.crlf:
            text = text.replace("\n", "\r\n")
        (self.path / name).write_bytes(text.encode("utf-8"))

    def raw(self, name: str = NAME) -> str:
        return (self.path / name).read_bytes().decode("utf-8")

    def text(self, name: str = NAME) -> str:
        return self.raw(name).replace("\r\n", "\n")

    def retired(self) -> str:
        path = self.path / "retired-ids.txt"
        return path.read_text(encoding="utf-8") if path.exists() else ""

    def git(self, *arguments: str) -> None:
        subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.autocrlf=false", *arguments],
            cwd=self.path, check=True, capture_output=True,
        )

    def commit(self) -> None:
        if not (self.path / ".git").exists():
            self.git("init", "-q")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x")

    def run(self, *arguments: str) -> tuple[int, str]:
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            status = main(list(arguments), self.path)
        return status, output.getvalue()


def ids(text: str) -> list[tuple[str, int, str | None]]:
    """Each part of a letter: its macro, line and ID."""
    return [(item.macro.name, item.macro.line, item.value) for item in read_letter(NAME, text).items]


def id_of(text: str, name: str, nth: int = 0) -> str | None:
    return [value for macro, _, value in ids(text) if macro == name][nth]


class AssignTests(unittest.TestCase):
    def test_every_part_gets_a_well_formed_id_of_its_own(self) -> None:
        repository = Repository(self)
        status, output = repository.run()
        self.assertEqual(status, 0, output)
        parts = ids(repository.text())
        self.assertEqual(
            [macro for macro, _, _ in parts],
            ["Headword", "Variant", "Sense", "Example", "Sense", "Form", "Sense", "Headword", "Sense", "Example"],
        )
        values = [value for _, _, value in parts]
        self.assertTrue(all(value and WELL_FORMED_ID.fullmatch(value) for value in values), values)
        self.assertEqual(len(ID_ALPHABET), 32)
        for character in "01lo":
            self.assertNotIn(character, ID_ALPHABET)
        # the two sentences differ in their mark only: one sentence, one ID
        self.assertEqual(id_of(repository.text(), "Example", 0), id_of(repository.text(), "Example", 1))
        self.assertEqual(len(set(values)), len(values) - 1)
        self.assertIn("2 headword", output)

    def test_ids_stand_where_the_doc_puts_them(self) -> None:
        repository = Repository(self, LETTER.replace(r"\Example{Taw lu!}{It is the sky.}{k}", r"\Example*{Taw lu!}{It is the sky.}"))
        repository.run()
        text = repository.text()
        for part in (
            r"  % taw\n  \\Headword<ID>\{taw\}\{\n",
            r"    \\Pronunciation\{taw\} \\Variant<ID>\[pl\.\]\{",
            r"\n    \\Sense<ID>\{sky\.\n      \\Example<ID>\{Taw lu\.\}",
            r"\n    \\Form<ID>\{taw.*\\Grammar\{n\.\} \\Sense<ID>\{little sky\.\}\}\n",
            r"\n      \\Example\*<ID>\{Taw lu!\}",
        ):
            with self.subTest(part):
                self.assertRegex(text, part.replace("ID", "[2-9a-km-np-z]{6}"))

    def test_the_letter_is_written_back_as_it_was_but_for_the_ids(self) -> None:
        for crlf in (False, True):
            with self.subTest(crlf=crlf):
                repository = Repository(self, crlf=crlf)
                before = repository.raw()
                repository.run()
                after = repository.raw()
                self.assertEqual(strip_ids(after), before)
                if crlf:
                    self.assertEqual(after.count("\n"), after.count("\r\n"))
                else:
                    self.assertNotIn("\r", after)
                self.assertEqual(len(ID_PATTERN.findall(after)), 10)
                self.assertEqual((repository.path / "00_dict.tex").read_bytes(), b"\\input{10_t}\n")

    def test_a_comment_after_a_part_keeps_its_place(self) -> None:
        letter = LETTER.replace(r"    \Sense{heaven.}", r"    \Sense{heaven.} % a comment {with braces}")
        repository = Repository(self, letter, crlf=True)
        repository.run()
        self.assertRegex(repository.raw(), r"    \\Sense<\w{6}>\{heaven\.\} % a comment \{with braces\}\r\n")
        self.assertEqual(strip_ids(repository.raw()), letter.replace("\n", "\r\n"))

    def test_an_older_revisions_separate_ids_are_read(self) -> None:
        # \Id{..} before the macro, as IDs were written first
        separate = LETTER.replace("  \\Headword{taw}", "  \\Id{2a2a2a}\n  \\Headword{taw}").replace("\\Variant[", "\\Id{3a3a3a} \\Variant[")
        repository = Repository(self, separate.replace("    \\Sense{heaven.}", "    \\Id{4a4a4a}\n    \\Sense{heaven.}"))
        repository.commit()
        joined = LETTER.replace("\\Headword{taw}", "\\Headword<2a2a2a>{taw}").replace("\\Variant[", "\\Variant<3a3a3a>[")
        self.assertEqual(with_ids_joined(separate), joined)
        repository.write(joined.replace("    \\Sense{heaven.}\n", ""))
        status, output = repository.run("--previous", "HEAD")
        self.assertEqual(status, 0, output)
        self.assertEqual(repository.retired(), "4a4a4a\n")
        self.assertEqual(id_of(repository.text(), "Headword"), "2a2a2a")

    def test_a_second_run_changes_nothing(self) -> None:
        repository = Repository(self, crlf=True)
        repository.run()
        first = repository.raw()
        status, output = repository.run()
        self.assertEqual(status, 0)
        self.assertEqual(repository.raw(), first)
        self.assertIn("IDs given: none; 0 retired", output)
        repository.commit()
        status, output = repository.run("--previous", "HEAD")
        self.assertEqual(repository.raw(), first)
        self.assertEqual(repository.retired(), "")

    def test_check_reports_and_writes_nothing(self) -> None:
        repository = Repository(self)
        status, output = repository.run("--check")
        self.assertEqual(status, 1)
        self.assertEqual(repository.text(), LETTER)
        self.assertIn(r"10_t.tex:4: \Headword would get an ID", output)
        self.assertIn(r"10_t.tex:5: \Variant would get an ID", output)
        repository.run()
        status, output = repository.run("--check")
        self.assertEqual(status, 0, output)

    def test_a_new_id_is_none_in_use_or_retired(self) -> None:
        repository = Repository(self)
        repository.run()
        text = repository.text()
        taken = id_of(text, "Headword")
        retired = "2222ab"
        (repository.path / "retired-ids.txt").write_text(f"{retired}\nzzzzzz -> {taken}\n", encoding="utf-8")
        repository.write(text.replace("  % tel\n", "  % tela\n  \\Headword{tela}{\n    \\Sense{x.}\n  }\n\n  % tel\n", 1))
        # drawn: one in use, one retired, a pointer's old one, then free ones
        drawn = iter(taken + retired + "zzzzzz" + "333333" + "444444")
        with mock.patch.object(assign_ids.secrets, "choice", lambda alphabet: next(drawn)):
            status, output = repository.run()
        self.assertEqual(status, 0, output)
        self.assertEqual(id_of(repository.text(), "Headword", 1), "333333")
        self.assertEqual(id_of(repository.text(), "Sense", 3), "444444")
        self.assertEqual(id_of(repository.text(), "Headword", 0), taken)

    def test_copies_of_a_sentence_share_its_id(self) -> None:
        repository = Repository(self)
        repository.run()
        sentence = id_of(repository.text(), "Example")
        # a new copy of a sentence in the dictionary, and two of a new one
        repository.write(repository.text().replace(
            "{receiving.\n",
            "{receiving.\n      \\Example{TAW, lu.}{It is the sky.}{k}\n"
            "      \\Example*{Oe new.}{I want.}\n      \\Example*{Oe new.}{I want.}\n",
            1,
        ))
        repository.run()
        examples = [value for macro, _, value in ids(repository.text()) if macro in ("Example", "Example*")]
        self.assertEqual(examples.count(sentence), 3, examples)
        others = [value for value in examples if value != sentence]
        self.assertEqual(len(others), 2)
        self.assertEqual(others[0], others[1])


class UseTests(unittest.TestCase):
    """Uses and sub-uses have IDs, each told by its place in its sense or use."""

    BODY = "\n".join((
        r"    \Sense{heaven.",
        r"      \Use[idiom]{luck.}",
        r"      \Use[with \Ref{tel}]{",
        r"        \SubUse[negated]{none.}",
        r"        \SubUse[pl.]{many.}",
        r"      }",
        r"    }",
    ))

    def setUp(self) -> None:
        self.repository = Repository(self, LETTER.replace(r"    \Sense{heaven.}", self.BODY))
        status, output = self.repository.run()
        self.assertEqual(status, 0, output)
        self.assertIn("2 use", output)
        self.assertIn("2 sub-use", output)
        self.repository.commit()
        self.before = self.repository.text()

    def test_the_id_stands_before_the_label(self) -> None:
        self.assertRegex(self.before, r"\\Use<\w{6}>\[idiom\]\{luck")
        self.assertRegex(self.before, r"\\SubUse<\w{6}>\[negated\]\{none")

    def test_a_use_copied_below_itself_gets_a_new_id(self) -> None:
        for name, line in (("Use", "luck."), ("SubUse", "many.")):
            with self.subTest(name):
                written = next(each for each in self.before.split("\n") if line in each)
                text = self.before.replace(written, written + "\n" + written.replace(line, "new."), 1)
                self.repository.write(text)
                status, output = self.repository.run("--previous", "HEAD")
                self.assertEqual(status, 0, output)
                self.assertNotIn("left for a person", output)
                old = [value for macro, _, value in ids(self.before) if macro == name]
                now = [value for macro, _, value in ids(self.repository.text()) if macro == name]
                place = 1 if name == "Use" else 2
                self.assertEqual(now[:place] + now[place + 1:], old)
                self.assertNotIn(now[place], (*old, None))

    def test_a_use_moved_to_another_sense_keeps_its_id(self) -> None:
        written = next(each for each in self.before.split("\n") if "luck." in each)
        text = self.before.replace(written + "\n", "", 1).replace("{sky.\n", "{sky.\n" + written + "\n", 1)
        self.repository.write(text)
        self.repository.run("--previous", "HEAD")
        self.assertEqual(self.repository.text(), text)
        self.assertEqual(self.repository.retired(), "")

    def test_a_deleted_use_is_retired_with_its_sub_uses(self) -> None:
        start = self.before.index("      \\Use<", self.before.index("luck."))
        end = self.before.index("      }\n", start) + len("      }\n")
        gone = [value for macro, _, value in ids(self.before) if macro in ("Use", "SubUse")][1:]
        self.repository.write(self.before[:start] + self.before[end:])
        self.repository.run("--previous", "HEAD")
        self.assertEqual(self.repository.retired().split(), gone)


class PreviousTests(unittest.TestCase):
    """--previous: copies given new IDs, deleted IDs retired."""

    def setUp(self) -> None:
        self.repository = Repository(self)
        self.repository.run()
        self.repository.commit()
        self.before = self.repository.text()

    def test_a_copied_entry_gets_new_ids_and_the_original_keeps_its_own(self) -> None:
        text = self.before
        start = text.index("  % taw")
        end = text.index("  % tel")
        entry = text[start:end]
        copy = entry.replace("% taw", "% tawa").replace("{taw}{\n", "{tawa}{\n").replace("taw\\cp{tsyìp}", "tawa\\cp{tsyìp}")
        copy = copy.replace("{sky.", "{blue.").replace("{Taw lu.}{It is the sky.}{k}", "{Tawa lu.}{It is blue.}{k}")
        self.repository.write(text[:end] + copy + text[end:])
        status, output = self.repository.run("--previous", "HEAD")
        self.assertEqual(status, 0, output)
        after = self.repository.text()
        original = ids(self.before)
        now = ids(after)
        # the original's IDs where they were; every part of the copy a new one
        self.assertEqual(now[: len(original) - 3], original[: len(original) - 3])
        self.assertEqual(now[-3:], [(name, line + copy.count("\n"), value) for name, line, value in original[-3:]])
        copied = [value for _, _, value in now[len(original) - 3 : -3]]
        old = {value for _, _, value in original}
        self.assertEqual(len(copied), 7)
        self.assertTrue(old.isdisjoint(copied), copied)
        self.assertIn("7 copies", output)
        self.assertEqual(self.repository.retired(), "")

    def test_a_sentence_copied_with_its_entry_keeps_sharing_its_id(self) -> None:
        text = self.before
        start, end = text.index("  % taw"), text.index("  % tel")
        copy = text[start:end].replace("% taw", "% tawa").replace("{taw}{\n", "{tawa}{\n")
        copy = copy.replace("taw\\cp{tsyìp}", "tawa\\cp{tsyìp}")
        self.repository.write(text[:end] + copy + text[end:])
        self.repository.run("--previous", "HEAD")
        examples = [value for macro, _, value in ids(self.repository.text()) if macro == "Example"]
        self.assertEqual(len(examples), 3)
        self.assertEqual(len(set(examples)), 1)
        self.assertNotEqual(id_of(self.repository.text(), "Headword", 1), id_of(self.before, "Headword", 0))

    def test_a_copied_sense_gets_a_new_id_the_one_in_its_place_keeps_it(self) -> None:
        heaven = id_of(self.before, "Sense", 1)
        sky = id_of(self.before, "Sense", 0)
        # heaven copied below itself: the second sense is still heaven
        text = self.before.replace(
            "{heaven.}\n", f"{{heaven.}}\n    \\Sense<{heaven}>{{paradise.}}\n", 1
        )
        self.repository.write(text)
        status, output = self.repository.run("--previous", "HEAD")
        self.assertEqual(status, 0, output)
        senses = [value for macro, _, value in ids(self.repository.text()) if macro == "Sense"]
        self.assertEqual(senses[:2], [sky, heaven])
        self.assertNotIn(senses[2], (heaven, sky))
        self.assertEqual(strip_ids(self.repository.text()), strip_ids(text))

    def test_a_sense_copied_above_its_place_is_told_by_its_text(self) -> None:
        heaven = id_of(self.before, "Sense", 1)
        sky = id_of(self.before, "Sense", 0)
        # heaven copied above sky and changed: no sense is in heaven's place,
        # the one written as before keeps its ID
        block = f"    \\Sense<{heaven}>{{paradise.}}\n"
        text = self.before.replace(f"    \\Sense<{sky}>", block + f"    \\Sense<{sky}>", 1)
        self.repository.write(text)
        self.repository.run("--previous", "HEAD")
        senses = [value for macro, _, value in ids(self.repository.text()) if macro == "Sense"]
        self.assertNotIn(senses[0], (heaven, sky))
        self.assertEqual(senses[1:3], [sky, heaven])

    def test_a_sense_copied_above_itself_and_changed_leaves_the_original_its_id(self) -> None:
        heaven = id_of(self.before, "Sense", 1)
        # the copy, changed, now in heaven's place; heaven, as written before,
        # keeps its ID
        block = f"    \\Sense<{heaven}>{{paradise.}}\n"
        text = self.before.replace(f"    \\Sense<{heaven}>", block + f"    \\Sense<{heaven}>", 1)
        self.repository.write(text)
        status, output = self.repository.run("--previous", "HEAD")
        self.assertEqual(status, 0, output)
        senses = [value for macro, _, value in ids(self.repository.text()) if macro == "Sense"]
        self.assertNotIn(senses[1], (heaven, None))
        self.assertEqual(senses[2], heaven)

    def test_the_parts_of_an_entry_copied_with_its_forms_are_told_by_their_headword(self) -> None:
        # taw copied as tawa, its form and that form's sense left as they were
        text = self.before
        start, end = text.index("  % taw"), text.index("  % tel")
        copy = text[start:end].replace("% taw", "% tawa").replace("{taw}{\n", "{tawa}{\n")
        self.repository.write(text[:end] + copy + text[end:])
        status, output = self.repository.run("--previous", "HEAD")
        self.assertEqual(status, 0, output)
        self.assertNotIn("left for a person", output)
        self.assertIn("6 copies", output)
        original = ids(self.before)
        now = ids(self.repository.text())
        first = [part for part in original if part[1] < self.before.count("\n", 0, end)]
        self.assertEqual(now[: len(first)], first)
        copied = [value for macro, _, value in now[len(first) : 2 * len(first)] if macro != "Example"]
        self.assertEqual(len(copied), 6)
        self.assertTrue({value for _, _, value in original}.isdisjoint(copied), copied)

    def test_a_copied_sentence_changed_to_another_takes_that_ones_id(self) -> None:
        text = self.before.replace("{receiving.\n", "{receiving.\n      \\Example*{Oe new.}{I want.}\n", 1)
        self.repository.write(text)
        self.repository.run()
        self.repository.commit()
        before = self.repository.text()
        new = id_of(before, "Example*")
        start, end = before.index("  % taw"), before.index("  % tel")
        copy = before[start:end].replace("% taw", "% tawa").replace("{taw}{\n", "{tawa}{\n")
        copy = copy.replace("\\Example<", "\\Example*<").replace("{Taw lu.}{It is the sky.}{k}", "{Oe new!}{I want.}")
        self.repository.write(before[:end] + copy + before[end:])
        status, output = self.repository.run("--previous", "HEAD")
        self.assertEqual(status, 0, output)
        examples = [(macro, value) for macro, _, value in ids(self.repository.text()) if macro.startswith("Example")]
        # taw's sentence, the copy changed to tel's new one, tel's two
        self.assertEqual(examples[1:3], [("Example*", new), ("Example*", new)])
        self.assertEqual(examples[0][1], examples[3][1])
        self.assertNotEqual(examples[0][1], new)

    def test_an_id_not_well_formed_is_left_and_not_retired(self) -> None:
        tel = id_of(self.before, "Headword", 1)
        text = self.before.replace(f"<{tel}>", "<tel>", 1)
        self.repository.write(text)
        status, output = self.repository.run("--previous", "HEAD")
        self.assertEqual(status, 0, output)
        self.assertEqual(self.repository.text(), text)
        self.assertIn("'tel', not well formed: left for a person to settle", output)
        self.assertIn(f"ID {tel} not retired", output)
        self.assertEqual(self.repository.retired(), "")

    def test_a_copy_neither_place_nor_text_tells_apart_is_left_and_reported(self) -> None:
        heaven = id_of(self.before, "Sense", 1)
        sky = id_of(self.before, "Sense", 0)
        block = f"    \\Sense<{heaven}>{{heaven.}}\n"
        text = self.before.replace(f"    \\Sense<{sky}>", block + f"    \\Sense<{sky}>", 1)
        self.repository.write(text)
        status, output = self.repository.run("--previous", "HEAD")
        self.assertEqual(status, 0)
        self.assertEqual(self.repository.text(), text)
        self.assertIn(f"ID {heaven} stands on 2 items", output)
        self.assertIn("left for a person to settle", output)

    def test_without_previous_a_copy_is_left_and_reported(self) -> None:
        heaven = id_of(self.before, "Sense", 1)
        text = self.before.replace("{heaven.}\n", f"{{heaven.}}\n    \\Sense<{heaven}>{{heaven too.}}\n", 1)
        self.repository.write(text)
        status, output = self.repository.run()
        self.assertEqual(status, 0)
        self.assertEqual(self.repository.text(), text)
        self.assertIn(f"ID {heaven} stands on 2 items", output)
        self.assertIn("--previous", output)

    def test_ids_deleted_are_retired_and_pointers_kept(self) -> None:
        start = self.before.index("  % tel")
        deleted = [value for _, line, value in ids(self.before) if line > self.before.count("\n", 0, start)]
        sentence = id_of(self.before, "Example")
        (self.repository.path / "retired-ids.txt").write_text("2222ab -> " + id_of(self.before, "Headword") + "\n", encoding="utf-8")
        self.repository.write(self.before[:start].rstrip("\n") + "\n\n\\end{Chapter}\n")
        status, output = self.repository.run("--previous", "HEAD")
        self.assertEqual(status, 0, output)
        lines = self.repository.retired().splitlines()
        self.assertEqual(lines[0], "2222ab -> " + id_of(self.before, "Headword"))
        # the sentence still stands under taw: not retired
        self.assertEqual(lines[1:], [value for value in deleted if value != sentence])
        self.assertEqual(len(lines), 3)
        # retired once only
        self.repository.commit()
        self.repository.run("--previous", "HEAD~1")
        self.assertEqual(self.repository.retired().splitlines(), lines)

    def test_check_names_what_would_be_retired(self) -> None:
        start = self.before.index("  % tel")
        self.repository.write(self.before[:start].rstrip("\n") + "\n\n\\end{Chapter}\n")
        status, output = self.repository.run("--check", "--previous", "HEAD")
        self.assertEqual(status, 1)
        self.assertIn("would be retired", output)
        self.assertFalse((self.repository.path / "retired-ids.txt").exists())

    def test_an_unknown_revision_is_an_error(self) -> None:
        status, output = self.repository.run("--previous", "nosuchrevision")
        self.assertEqual(status, 2)
        self.assertIn("cannot read revision", output)


class RowTests(unittest.TestCase):
    """The rows of the Abbreviations chapter have IDs, from one space with
    the letters'; a row told by how it is written, then by its label."""

    CHAPTER = "\n".join((
        r"\FrontChapter{Abbreviations}",
        r"\begin{AbbreviationTable}{Labels}{2.9cm}",
        r"  \Abbreviation{evid}{evidential (form), with \Ref{<ats>}}",
        r"  \Abbreviation{vin.}{intransitive verb} % a comment",
        r"  \Abbreviation{vtr.}{transitive verb}",
        r"  \Abbreviation*{s.o.}{someone, somebody}",
        r"\end{AbbreviationTable}",
        "",
    ))

    def setUp(self) -> None:
        self.repository = Repository(self, crlf=True, chapter=self.CHAPTER)
        status, output = self.repository.run()
        self.assertEqual(status, 0, output)
        self.assertIn("4 abbreviation", output)
        self.repository.commit()
        self.letter = self.repository.raw()
        self.before = self.repository.text(ABBREVIATIONS_FILE)

    def rows(self) -> dict[str, str | None]:
        """Each row's label and ID, as the chapter stands now."""
        items = read_letter(ABBREVIATIONS_FILE, self.repository.text(ABBREVIATIONS_FILE)).items
        return {item.macro.arguments[0].text: item.value for item in items}

    def change(self, *changes: tuple[str, str]) -> str:
        """The chapter with the changes made, IDs assigned against HEAD; the
        letter stays as it was. What the script printed."""
        text = self.before
        for old, new in changes:
            self.assertEqual(text.count(old), 1, old)
            text = text.replace(old, new)
        self.repository.write(text, ABBREVIATIONS_FILE)
        status, output = self.repository.run("--previous", "HEAD")
        self.assertEqual(status, 0, output)
        self.assertEqual(self.repository.raw(), self.letter)
        return output

    def test_a_row_without_an_id_gets_one_and_nothing_else_changes(self) -> None:
        raw = self.repository.raw(ABBREVIATIONS_FILE)
        self.assertEqual(strip_ids(raw), self.CHAPTER.replace("\n", "\r\n"))
        self.assertRegex(raw, r"  \\Abbreviation<\w{6}>\{vtr\.\}\{transitive verb\}\r\n")
        self.assertRegex(raw, r"  \\Abbreviation\*<\w{6}>\{s\.o\.\}\{someone")
        values = [*self.rows().values(), *(value for _, _, value in ids(self.repository.text()))]
        self.assertTrue(all(value and WELL_FORMED_ID.fullmatch(value) for value in values), values)
        self.assertEqual(len(set(values)), 4 + 9)  # the letter's ten, two of them one sentence
        # a second run changes nothing
        for arguments in ((), ("--previous", "HEAD")):
            status, output = self.repository.run(*arguments)
            self.assertEqual(status, 0, output)
            self.assertIn("IDs given: none; 0 retired", output)
            self.assertEqual(self.repository.raw(ABBREVIATIONS_FILE), raw)

    def test_a_row_renamed_or_explained_anew_keeps_its_id(self) -> None:
        old = self.rows()
        self.change(("{vin.}", "{v.itr.}"), ("{transitive verb}", "{verb with an object}"))
        now = self.rows()
        self.assertEqual((now["v.itr."], now["vtr."]), (old["vin."], old["vtr."]))
        self.assertEqual(self.repository.retired(), "")

    def test_a_removed_rows_id_is_retired(self) -> None:
        old = self.rows()
        line = next(line for line in self.before.split("\n") if "{vin.}" in line)
        self.change((line + "\n", ""))
        self.assertEqual(self.repository.retired(), f"{old['vin.']}\n")
        self.assertEqual(self.rows(), {label: value for label, value in old.items() if label != "vin."})

    def test_of_a_copied_row_the_one_written_as_before_keeps_the_id(self) -> None:
        old = self.rows()
        line = next(line for line in self.before.split("\n") if "{vtr.}" in line)
        # the copy above the row and below it
        for copied in (line.replace("vtr.", "vm.") + "\n" + line, line + "\n" + line.replace("vtr.", "vm.")):
            with self.subTest(copied):
                output = self.change((line, copied))
                self.assertIn("1 copies", output)
                now = self.rows()
                self.assertEqual(now["vtr."], old["vtr."])
                self.assertNotIn(now["vm."], (None, *old.values()))
                self.assertEqual(self.repository.retired(), "")

    def test_a_copied_row_is_told_by_its_label_where_none_is_written_as_before(self) -> None:
        old = self.rows()
        line = next(line for line in self.before.split("\n") if "{vtr.}" in line)
        row = line.replace("transitive verb", "verb with an object")
        self.change((line, line.replace("vtr.", "vm.").replace("transitive", "modal") + "\n" + row))
        now = self.rows()
        self.assertEqual(now["vtr."], old["vtr."])
        self.assertNotIn(now["vm."], (None, *old.values()))

    def test_a_row_given_a_senses_id_gets_a_new_one(self) -> None:
        old = self.rows()
        sense = id_of(self.repository.text(), "Sense")
        self.change(("\\end{AbbreviationTable}", f"  \\Abbreviation<{sense}>{{vm.}}{{modal verb}}\n\\end{{AbbreviationTable}}"))
        now = self.rows()
        self.assertNotIn(now.pop("vm."), (None, sense, *old.values()))
        self.assertEqual(now, old)

    def test_a_chapter_the_previous_revision_lacked_is_read(self) -> None:
        repository = Repository(self)
        repository.commit()
        repository.write(self.CHAPTER, ABBREVIATIONS_FILE)
        status, output = repository.run("--previous", "HEAD")
        self.assertEqual(status, 0, output)
        self.assertIn("4 abbreviation", output)
        self.assertIn("; 0 retired", output)


if __name__ == "__main__":
    unittest.main()
