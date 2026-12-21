#!/usr/bin/env python3
"""dictionary.xml and the TeX of the package's macros, both ways.

to_tex() writes the data file as TeX line for line, as dictionary.sty reads
it: each element the macro it stands for, the bibliography \\DefineOrigin,
\\DefineSite and \\DefineSource lines, the entries one \\begin{Chapter}{}{} ..
\\end{Chapter} (at <Entries> and </Entries>), each <Entry> line a bare %
over its \\Headword. A line of the TeX is the same line of the data file, so
what the validator finds in the TeX it reports at the data file's line.

entries_to_xml() turns a chapter's entries back into <Entry> elements, laid
out as the TeX is: the formatter lays out the TeX and writes it back so.
"""

from __future__ import annotations

import bisect
import re
from dataclasses import dataclass, field

DATA_FILE = "dictionary.xml"

# Elements that are a macro of one argument, the element's content.
SIMPLE = {
    name: name
    for name in (
        "Grammar Category InfixPositions InfixSlot Note Sense Literally Etymology Synonym SeeAlso "
        "Opposite Derivatives B emph cp on Numeral Ordinal Scientific Placeholder Control"
    ).split()
}
SIMPLE["sc"] = "textsc"
# Elements whose text is TeX as it stands: IPA in TIPA.
RAW = frozenset({"Pronunciation", "IPA", "I"})
# Elements holding elements only: blank text in them is no text.
RECORDS = frozenset({"Example", "Phrase", "Entry"})
# A variant's display ends at its first pronunciation.
BLOCK_IN_VARIANT = frozenset({"Pronunciation", "Reef"})
# Elements whose text names a word: there ‹› are an infix's marks, <> in TeX.
NAMES = frozenset(
    {"Headword", "Variant", "Reef", "Spoken", "Form", "Affixes", "Etymology", "Synonym", "SeeAlso",
     "Opposite", "Redirects", "Ref", "Display", "Scope"}
)
# The kinds of a <Scope>, the part of the body a scoped <Sources> is about:
# a part named by its spelling, or one described in free text.
SCOPE_KINDS = ("variant", "Reef", "phrase", "pronunciation", "sense", "use", "note")
# Elements of the sources and the macros they stand for.
SOURCE_MARKUP = {"href": "href", "tt": "texttt", "sup": "textsuperscript"}
CONTAINERS = frozenset({"Dictionary", "Bibliography", "Entries"})

TAG_PATTERN = re.compile(r'<(/?)([A-Za-z]+)((?:\s+[a-z]+="[^"]*")*)\s*(/?)>')
ATTRIBUTE_PATTERN = re.compile(r'([a-z]+)="([^"]*)"')
INSTRUCTION_PATTERN = re.compile(r"(<\?[^\n]*?\?>)")
NBSP = " "


class DataError(ValueError):
    """A data file the reader cannot read; the message names its line."""


def _named(text: str) -> str:
    return text.replace("‹", "<").replace("›", ">")


def _unescape(text: str) -> str:
    return text.replace("&lt;", "<").replace("&amp;", "&")


def _option(value: str | None) -> str:
    return "" if value is None else f"[{value}]"


@dataclass
class _Frame:
    name: str
    attributes: dict[str, str]
    in_name: bool = False
    state: str = ""  # Entry: head/body; Variant: display/body; Use, SubUse, Ref, Derivative, Sources: pending/open


@dataclass
class _Writer:
    out: list[str] = field(default_factory=list)
    stack: list[_Frame] = field(default_factory=list)
    line: int = 1

    def top(self) -> _Frame | None:
        return self.stack[-1] if self.stack else None

    def put(self, text: str) -> None:
        self.out.append(text)

    def error(self, message: str) -> DataError:
        return DataError(f"{DATA_FILE}:{self.line}: {message}")

    def attribute(self, frame: _Frame, key: str) -> str:
        value = frame.attributes.get(key)
        if value is None:
            raise self.error(f"<{frame.name}> without {key}=")
        return _named(_unescape(value))

    def optional(self, frame: _Frame, key: str) -> str:
        value = frame.attributes.get(key)
        return _option(None if value is None else _named(_unescape(value)))

    def before_content(self, child: str | None = None) -> None:
        """A brace the parent opens only once it has content: a use's body
        after its label, a block of sources after its scope, a reference's
        display, a variant's body."""
        frame = self.top()
        if frame is None:
            return
        if frame.name in ("Use", "SubUse", "Derivative", "Ref", "Sources") and frame.state == "pending":
            if (
                (frame.name in ("Use", "SubUse") and child == "Label")
                or (frame.name == "Derivative" and child == "Display")
                or (frame.name == "Sources" and child == "Scope")
            ):
                return
            self.put("{")
            frame.state = "open"
        if frame.name == "Variant" and frame.state == "display" and child in BLOCK_IN_VARIANT:
            self.put("}{")
            frame.state = "body"

    def text(self, text: str) -> None:
        frame = self.top()
        newlines = "\n" * text.count("\n")
        if frame is None or frame.name in CONTAINERS:
            if text.strip():
                raise self.error(f"text {text.strip()[:30]!r} outside an entry or source")
            self.put(newlines)
            return
        if frame.name == "Entry" and frame.state == "head":
            if text.strip():
                raise self.error("text before <Headword>")
            # the <Entry> line a comment, the \Headword indented as in a letter
            self.put("  %" + newlines + "  " if newlines else "")
            return
        if frame.name in RECORDS and not text.strip():
            self.put(text)
            return
        self.before_content()
        if frame.name in RAW:
            self.put(_unescape(text))
            return
        if frame.name in ("Origin", "Site", "Printed") or self.in_sources():
            self.put(_unescape(text).replace("&", "\\&").replace(NBSP, "~"))
            return
        text = _unescape(text)
        if frame.in_name:
            text = _named(text)
        for special in "$%#&_":
            text = text.replace(special, "\\" + special)
        self.put(text)

    def in_sources(self) -> bool:
        return any(frame.name == "Bibliography" for frame in self.stack)

    def open(self, name: str, attributes: dict[str, str]) -> None:
        if name in CONTAINERS:
            # the other containers' lines comments, no blank lines in the TeX
            self.put("\\begin{Chapter}{}{}" if name == "Entries" else "%")
            self.stack.append(_Frame(name, attributes))
            return
        self.before_content(name)
        parent = self.top()
        frame = _Frame(name, attributes, name in NAMES or (parent is not None and parent.in_name))
        sources = self.in_sources()
        put = self.put
        if name == "Entry":
            frame.state = "head"
        elif name == "Headword":
            if parent is None or parent.name != "Entry" or parent.state != "head":
                raise self.error("<Headword> not first in its <Entry>")
            put("\\Headword" + self.optional(parent, "anchor") + "{")
        elif name in ("Origin", "Site") and sources:
            put(f"\\Define{name}{{{self.attribute(frame, 'code')}}}")
        elif name == "Printed":
            put("{")
        elif name == "Source" and sources:
            origin = frame.attributes.get("origin")
            put(
                "\\DefineSource" + _option(origin) + "{" + self.attribute(frame, "key") + "}{"
                + _unescape(frame.attributes.get("site", "")) + "}{"
                + _unescape(frame.attributes.get("url", "")) + "}"
            )
        elif name in SOURCE_MARKUP:
            put("\\" + SOURCE_MARKUP[name] + ("{" + _unescape(self.attribute(frame, "url")) + "}" if name == "href" else "") + "{")
        elif name in SIMPLE:
            put("\\" + SIMPLE[name] + "{")
        elif name == "N":
            put("\\N*{" if attributes.get("mention") == "yes" else "\\N{")
        elif name == "I":
            put("\\I*{" if attributes.get("brackets") == "no" else "\\I{")
        elif name == "Pronunciation":
            put("\\Pronunciation" + self.optional(frame, "label") + "{")
        elif name == "Reef":
            put("\\Reef{")
        elif name == "Spoken":
            put("\\Spoken" + ("*" if attributes.get("departs") == "yes" else "") + _option(attributes.get("dialect")) + "{")
        elif name == "IPA":
            put("}{")
        elif name == "Variant":
            put("\\Variant" + ("*" if attributes.get("redirect") == "no" else "") + self.optional(frame, "label") + "{")
            frame.state = "display"
        elif name == "Form":
            put("\\Form" + self.optional(frame, "anchor") + "{")
        elif name == "Affixes":
            put("}{")
        elif name == "Redirects":
            put("\\Redirects" + self.optional(frame, "label") + "{")
        elif name in ("Use", "SubUse"):
            put("\\" + name)
            frame.state = "pending"
        elif name == "Label":
            put("[")
        elif name == "Source":
            put("\\Source" + _option(attributes.get("origin")) + "{" + self.attribute(frame, "key") + "}")
        elif name == "Sources":
            put("\\Sources")
            frame.state = "pending"
        elif name == "Scope":
            kind = attributes.get("kind")
            if kind not in SCOPE_KINDS:
                raise self.error(f"<Scope> kind={kind!r}, not one of {', '.join(SCOPE_KINDS)}")
            put(f"[{kind}: ")
        elif name == "SourceFor":
            put("\\SourceFor{" + self.attribute(frame, "key") + "}{")
        elif name == "Phrase":
            put("\\Phrase")
        elif name in ("Navi", "English"):
            put("{")
        elif name in ("Literal", "Display"):
            put("[")
        elif name == "Fraction":
            put("\\Fraction{" + self.attribute(frame, "numerator") + "}{" + self.attribute(frame, "denominator") + "}")
        elif name in ("Ref", "Derivative"):
            put("\\" + name + _option(attributes.get("form")) + "{" + self.attribute(frame, "to") + "}")
            frame.state = "pending"
        elif name == "Example":
            put("\\Example*" if attributes.get("unsourced") == "yes" else "\\Example")
        elif name == "VerseBreak":
            put("{|}")
        elif name == "shy":
            put("\\-")
        else:
            raise self.error(f"unknown element <{name}>")
        self.stack.append(frame)

    def close(self, name: str) -> None:
        if not self.stack:
            raise self.error(f"</{name}> closes nothing")
        frame = self.stack.pop()
        if frame.name != name:
            raise self.error(f"</{name}> closes <{frame.name}>")
        put = self.put
        if name in CONTAINERS:
            put("\\end{Chapter}" if name == "Entries" else "%")
        elif name == "Entry":
            put("}")
        elif name == "Headword":
            put("}{")
            self.stack[-1].state = "body"
        elif name in ("Origin", "Site", "Printed") and self.in_sources():
            put("}{" if name == "Printed" else "}")
        elif name == "Source" and self.in_sources():
            pass
        elif name in SIMPLE or name in SOURCE_MARKUP or name in (
            "N", "I", "Pronunciation", "Redirects", "IPA", "Navi", "Form", "SourceFor"
        ):
            put("}")
        elif name == "Variant":
            put("}{}" if frame.state == "display" else "}")
        elif name == "Affixes":
            put("}{")
        elif name in ("Use", "SubUse", "Derivative", "Sources"):
            put("{}" if frame.state == "pending" else "}")
        elif name == "Ref":
            if frame.state == "open":
                put("}")
        elif name in ("Label", "Scope"):
            put("]{")
            self.stack[-1].state = "open"
        elif name in ("Literal", "Display"):
            put("]")
        elif name == "English":
            put("}")
            example = self.top()
            if example is not None and example.name == "Example" and example.attributes.get("unsourced") != "yes":
                put(_option(example.attributes.get("origin")) + "{" + self.attribute(example, "source") + "}")


def to_tex(xml: str) -> str:
    """The data file as TeX, a line for each of its lines."""
    xml = xml.replace("\r\n", "\n")
    writer = _Writer()
    newlines = [index for index, character in enumerate(xml) if character == "\n"]

    def line_of(index: int) -> int:
        return bisect.bisect_left(newlines, index) + 1

    position = 0
    for match in TAG_PATTERN.finditer(xml):
        if match.start() > position:
            chunk = xml[position:match.start()]
            # a processing instruction (the declaration, the schema's
            # xml-model) a comment, outside the entries
            for index, piece in enumerate(INSTRUCTION_PATTERN.split(chunk)):
                if index % 2:
                    writer.put("%")
                    continue
                if "<" in piece:
                    writer.line = line_of(xml.index("<", position))
                    raise writer.error(
                        "a tag the reader cannot read: one tag on one line, attributes in double quotes, no comments"
                    )
                writer.text(piece)
            writer.line += chunk.count("\n")
        writer.line = line_of(match.start())
        if "\n" in match.group(0):
            raise writer.error("a tag spans lines")
        closing, name, attributes, empty = match.groups()
        if closing:
            writer.close(name)
        else:
            writer.open(name, dict(ATTRIBUTE_PATTERN.findall(attributes)))
            if empty:
                writer.close(name)
        position = match.end()
    writer.text(xml[position:])
    if writer.stack:
        raise writer.error(f"the file ends inside <{writer.stack[-1].name}>")
    return "".join(writer.out)


# --- TeX back to XML ---------------------------------------------------------

# Arguments: s a star, o [..], m {..}; t text (parsed), r raw (as written).
SIGNATURES = {
    "Headword": "or mt mt",
    "Pronunciation": "or mr",
    "Reef": "mt mr",
    "Spoken": "s or mt mr",
    "I": "s mr",
    "Variant": "s or mt mt",
    "Form": "or mt mt mt",
    "Redirects": "or mt",
    "Use": "ot mt",
    "SubUse": "ot mt",
    "Source": "or mr",
    "Sources": "or mt",
    "SourceFor": "mr mt",
    "Phrase": "mt mt",
    "Fraction": "mr mr",
    "N": "s mt",
    **{macro: "mt" for macro in list(SIMPLE.values())},
}
ELEMENT_OF = {macro: name for name, macro in SIMPLE.items()}


class _Parser:
    def __init__(self, source: str, first_line: int) -> None:
        self.source, self.first_line = source, first_line

    def error(self, index: int, message: str) -> DataError:
        line = self.first_line + self.source.count("\n", 0, index)
        return DataError(f"{DATA_FILE}:{line}: {message}: {self.source[index:index + 40]!r}")

    def group(self, index: int) -> tuple[int, int, int]:
        if not self.source.startswith("{", index):
            raise self.error(index, "expected {")
        depth, cursor = 0, index
        while cursor < len(self.source):
            character = self.source[cursor]
            if character == "\\":
                cursor += 2
                continue
            if character == "{":
                depth += 1
            elif character == "}":
                depth -= 1
                if depth == 0:
                    return index + 1, cursor, cursor + 1
            cursor += 1
        raise self.error(index, "unclosed {")

    def option(self, index: int) -> tuple[int, int, int]:
        depth, cursor = 0, index + 1
        while cursor < len(self.source):
            character = self.source[cursor]
            if character == "\\":
                cursor += 2
                continue
            if character == "{":
                depth += 1
            elif character == "}":
                depth -= 1
            elif character == "]" and depth == 0:
                return index + 1, cursor, cursor + 1
            cursor += 1
        raise self.error(index, "unclosed [")

    def content(self, start: int, end: int) -> list:
        """Nodes of source[start:end]: text, ('VerseBreak',), ('shy',) or
        (name, star, arguments)."""
        out: list = []
        text: list[str] = []
        source = self.source

        def flush() -> None:
            if text:
                out.append("".join(text))
                text.clear()

        index = start
        while index < end:
            character = source[index]
            if character == "\\":
                match = re.match(r"\\([A-Za-z]+)", source[index:end])
                if not match:
                    symbol = source[index:index + 2]
                    if symbol == "\\-":
                        flush()
                        out.append(("shy",))
                    elif symbol in ("\\$", "\\%", "\\#", "\\&", "\\_"):
                        text.append(symbol[1])
                    else:
                        raise self.error(index, "control symbol")
                    index += 2
                    continue
                flush()
                node, index = self.macro(match.group(1), index + len(match.group(0)))
                out.append(node)
            elif character == "{":
                if source.startswith("{|}", index):
                    flush()
                    out.append(("VerseBreak",))
                    index += 3
                else:
                    raise self.error(index, "a brace that opens no argument")
            elif character in "}%#&~^_":
                raise self.error(index, "special " + character)
            else:
                text.append(character)
                index += 1
        flush()
        return out

    def macro(self, name: str, index: int) -> tuple[tuple, int]:
        source = self.source
        star = False
        if name in ("Ref", "Derivative"):
            form = None
            if source.startswith("[", index):
                start, end, index = self.option(index)
                form = source[start:end]
            start, end, index = self.group(index)
            anchor = source[start:end]
            if name == "Ref":
                display = None
                if source.startswith("{", index):
                    start, end, index = self.group(index)
                    display = self.content(start, end)
                return ("Ref", False, [form, anchor, display]), index
            display = None
            if source.startswith("[", index):
                start, end, index = self.option(index)
                display = self.content(start, end)
            start, end, index = self.group(index)
            return ("Derivative", False, [form, anchor, display, self.content(start, end)]), index
        if name == "Example":
            if source.startswith("*", index):
                star, index = True, index + 1
            start, end, index = self.group(index)
            navi = self.content(start, end)
            start, end, index = self.group(index)
            english = self.content(start, end)
            origin = key = literal = None
            if not star:
                if source.startswith("[", index):
                    start, end, index = self.option(index)
                    origin = source[start:end]
                start, end, index = self.group(index)
                key = source[start:end]
            if source.startswith("[", index):
                start, end, index = self.option(index)
                literal = self.content(start, end)
            return ("Example", star, [navi, english, origin, key, literal]), index
        if name not in SIGNATURES:
            raise self.error(index, f"\\{name}, a macro the data file has no element for")
        arguments: list = []
        for spec in SIGNATURES[name].split():
            if spec == "s":
                if source.startswith("*", index):
                    star, index = True, index + 1
                continue
            if spec[0] == "o" and not source.startswith("[", index):
                arguments.append(None)
                continue
            start, end, index = (self.group if spec[0] == "m" else self.option)(index)
            arguments.append(source[start:end] if spec[1] == "r" else self.content(start, end))
        return (name, star, arguments), index


def _text(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "‹").replace(">", "›")


def _attribute(text: str) -> str:
    if '"' in text:
        raise DataError(f'an attribute with a ": {text}')
    return text.replace("&", "&amp;").replace("<", "‹").replace(">", "›")


def _raw(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;")


def _element(name: str, inner: str, **attributes: str | None) -> str:
    written = "".join(f' {key}="{_attribute(value)}"' for key, value in attributes.items() if value is not None)
    return f"<{name}{written}/>" if inner == "" else f"<{name}{written}>{inner}</{name}>"


def _nodes(nodes: list) -> str:
    return "".join(_node(node) for node in nodes)


def _node(node) -> str:
    if isinstance(node, str):
        return _text(node)
    name = node[0]
    if name in ("VerseBreak", "shy"):
        return f"<{name}/>"
    star, arguments = node[1], node[2]
    if name == "Pronunciation":
        return _element(name, _raw(arguments[1]), label=arguments[0])
    if name == "I":
        return _element(name, _raw(arguments[0]), brackets="no" if star else None)
    if name == "Reef":
        return _element(name, _nodes(arguments[0]) + _element("IPA", _raw(arguments[1])))
    if name == "Spoken":
        return _element(
            name, _nodes(arguments[1]) + _element("IPA", _raw(arguments[2])),
            dialect=arguments[0], departs="yes" if star else None,
        )
    if name == "Variant":
        return _element(name, _nodes(arguments[1]) + _nodes(arguments[2]), label=_flat(arguments[0]), redirect="no" if star else None)
    if name == "Form":
        return _element(name, _nodes(arguments[1]) + _element("Affixes", _nodes(arguments[2])) + _nodes(arguments[3]), anchor=arguments[0])
    if name == "Redirects":
        return _element(name, _nodes(arguments[1]), label=_flat(arguments[0]))
    if name in ("Use", "SubUse"):
        label = _element("Label", _nodes(arguments[0])) if arguments[0] is not None else ""
        return _element(name, label + _nodes(arguments[1]))
    if name == "Source":
        return _element(name, "", origin=arguments[0], key=arguments[1])
    if name == "Sources":
        scope = ""
        if arguments[0] is not None:
            kind, colon, about = arguments[0].partition(": ")
            if not colon or kind not in SCOPE_KINDS:
                raise DataError(f"\\Sources[{arguments[0]}]: a scope is a kind ({', '.join(SCOPE_KINDS)}), a colon and text")
            scope = _element("Scope", _text(about), kind=kind)
        return _element(name, scope + _nodes(arguments[1]))
    if name == "SourceFor":
        return _element(name, _nodes(arguments[1]), key=arguments[0])
    if name == "Phrase":
        return _element(name, _element("Navi", _nodes(arguments[0])) + _element("English", _nodes(arguments[1])))
    if name == "Fraction":
        return _element(name, "", numerator=arguments[0], denominator=arguments[1])
    if name == "N":
        return _element(name, _nodes(arguments[0]), mention="yes" if star else None)
    if name == "Ref":
        form, anchor, display = arguments
        return _element(name, _nodes(display) if display is not None else "", to=anchor, form=form)
    if name == "Derivative":
        form, anchor, display, gloss = arguments
        shown = _element("Display", _nodes(display)) if display is not None else ""
        return _element(name, shown + _nodes(gloss), to=anchor, form=form)
    if name == "Example":
        navi, english, origin, key, literal = arguments
        inner = _element("Navi", _nodes(navi)) + _element("English", _nodes(english))
        if literal is not None:
            inner += _element("Literal", _nodes(literal))
        return _element(name, inner, origin=origin, source=key, unsourced="yes" if star else None)
    if SIGNATURES.get(name) == "mt":
        return _element(ELEMENT_OF.get(name, name), _nodes(arguments[0]))
    raise DataError(f"no element for \\{name}")


def _flat(label) -> str | None:
    """A label option, parsed, as an attribute: text only."""
    if label is None:
        return None
    if isinstance(label, str):
        return label
    if any(not isinstance(node, str) for node in label):
        raise DataError(f"markup in a label: {label!r}")
    return "".join(label)


def entries_to_xml(chapter: str, first_line: int) -> list[str]:
    """The entries of a chapter's TeX (its % lines dropped), each as its
    <Entry> element: the <Entry> line, the \\Headword's line as
    <Headword>..</Headword> and the rest, </Entry> where its brace closed."""
    parser = _Parser(chapter, first_line)
    entries: list[str] = []
    index = 0
    while True:
        start = chapter.find("\\Headword", index)
        between = chapter[index:start if start >= 0 else len(chapter)]
        if re.sub(r"(?m)^[ \t]*%.*$", "", between).strip():
            raise parser.error(index, "text between entries")
        if start < 0:
            return entries
        node, index = parser.macro("Headword", start + len("\\Headword"))
        anchor, display, body = node[2]
        entries.append(
            f"  <Entry{'' if anchor is None else f' anchor={chr(34)}{_attribute(anchor)}{chr(34)}'}>\n"
            f"    <Headword>{_nodes(display)}</Headword>{_nodes(body)}</Entry>"
        )
