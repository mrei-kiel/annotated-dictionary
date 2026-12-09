"""Check the data file against its schema, dictionary.rnc.

Usage: python scripts/check_schema.py [dictionary.xml]

Converts the compact schema to RELAX NG XML (rnc2rng) and validates the data
file with lxml. On errors it looks for the innermost element at fault (one
whose children each match a pattern of their own, while it matches none)
and prints file:line: <element>: message for each; exits 1 on any.
Requires lxml and rnc2rng.
"""
import copy
import sys
from pathlib import Path

import rnc2rng
from lxml import etree

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = ROOT / "dictionary.rnc"
RNG = "{http://relaxng.org/ns/structure/1.0}"


class Schema:
    """The compact schema, compiled whole and, for locating errors, once per
    element pattern (the same grammar started at that pattern's define)."""

    def __init__(self, path: Path = SCHEMA):
        rng = rnc2rng.dumps(rnc2rng.loads(path.read_text(encoding="utf-8")))
        self.grammar = etree.fromstring(rng.encode("utf-8"))
        self.whole = etree.RelaxNG(self.grammar)
        self._parts: dict[str, list[etree.RelaxNG]] | None = None

    def parts(self, tag: str) -> list[etree.RelaxNG]:
        """The patterns an element named tag may match, one schema each."""
        if self._parts is None:
            self._parts = {}
            for define in self.grammar.iter(f"{RNG}define"):
                element = define.find(f"{RNG}element")
                name = element.find(f"{RNG}name") if element is not None else None
                if name is None:
                    continue
                grammar = copy.deepcopy(self.grammar)
                start = grammar.find(f"{RNG}start")
                for child in list(start):
                    start.remove(child)
                etree.SubElement(start, f"{RNG}ref", name=define.get("name"))
                self._parts.setdefault(name.text, []).append(etree.RelaxNG(grammar))
        return self._parts.get(tag, [])


def isolated(element: etree._Element) -> etree._ElementTree:
    """A document of element alone (its source lines kept)."""
    element = copy.deepcopy(element)
    element.tail = None
    return etree.ElementTree(element)


def errors_of(element: etree._Element, schema: Schema) -> list[str] | None:
    """None if element matches one of its patterns, else the first one's errors."""
    parts = schema.parts(element.tag)
    if not parts:
        return [f"unknown element <{element.tag}>"]
    doc = isolated(element)
    messages = None
    for part in parts:
        if part.validate(doc):
            return None
        if messages is None:
            messages = [e.message for e in part.error_log]
    return messages


def explain(element: etree._Element, schema: Schema) -> str:
    """What is wrong with element, whose child elements are each right: an
    attribute or text it may not hold, where taking that away mends it, else
    the validator's first message."""
    messages = errors_of(element, schema)
    if not schema.parts(element.tag):
        return messages[0]
    for name, value in element.attrib.items():
        trial = copy.deepcopy(element)
        del trial.attrib[name]
        if errors_of(trial, schema) is None:
            return f'attribute {name}="{value}" not allowed here'
    stray = [s.strip() for s in [element.text] + [c.tail for c in element] if s and s.strip()]
    if stray and len(element):
        trial = copy.deepcopy(element)
        if trial.text and trial.text.strip():
            trial.text = " "
        for child in trial:
            if child.tail and child.tail.strip():
                child.tail = " "
        if errors_of(trial, schema) is None:
            return f"text {stray[0][:40]!r} not allowed here"
    if not len(element) and element.text:
        return f"{element.text[:40]!r} not allowed here ({messages[0]})"
    return messages[0] if messages else "does not match"


def locate(element: etree._Element, schema: Schema, data: Path) -> list[str]:
    """Errors at the innermost failing elements in and under element, which
    fails itself."""
    found = []
    for child in element:
        if isinstance(child.tag, str) and errors_of(child, schema) is not None:
            found += locate(child, schema, data)
    if found:
        return found
    return [f"{data}:{element.sourceline}: <{element.tag}>: {explain(element, schema)}"]


def check(data: Path, schema: Schema) -> list[str]:
    """The errors of the data file at data, as file:line: message."""
    try:
        doc = etree.parse(str(data))
    except etree.XMLSyntaxError as exc:
        return [f"{data}:{e.line}: {e.message}" for e in exc.error_log] or [f"{data}: {exc}"]
    if schema.whole.validate(doc):
        return []
    found = locate(doc.getroot(), schema, data)
    return found or [f"{data}:{e.line}: {e.message}" for e in schema.whole.error_log]


def main(argv: list[str]) -> int:
    data = Path(argv[1]) if len(argv) > 1 else ROOT / "dictionary.xml"
    errors = check(data, Schema())
    for line in errors:
        print(line)
    if errors:
        return 1
    print(f"{data}: valid against {SCHEMA.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
