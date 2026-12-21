# Authoring entries

The entries live in one file, `dictionary.xml`, hand-edited. Each element stands for one macro of `dictionary.sty` (`<Example>` is `\Example`), and the build turns the elements back into those macros, so the validator's messages still name the macros (see the table below). The schema, `dictionary.rnc`, says which element goes where and carries the rules for each element; in VS Code they show on hover. This guide holds what belongs to no single element.

## VS Code

1. Install Red Hat's XML extension, `redhat.vscode-xml`.
2. The data file names its schema itself (its `<?xml-model?>` line), in VS Code and in any editor that reads RELAX NG. In the user or workspace settings, wrap long lines on screen (the formatter never wraps text) and keep VS Code's XML formatter off the file: whitespace in text is significant, and the layout is the formatter script's.

   ```json
   {
     "[xml]": { "editor.wordWrap": "on", "editor.formatOnSave": false, "editor.formatOnType": false }
   }
   ```

3. Hover over an element or attribute for its macro and rules; completion offers the elements allowed in place and the values of attributes like `label`, `origin`, `redirect`. Errors are underlined as you type. Should the schema not take effect, set `"xml.server.preferBinary": false` (needs Java).

## Adding an entry

Add an `<Entry>` anywhere inside `<Entries>`: the build sorts the entries, and `scripts/format_dictionary.py` puts them in dictionary order and lays them out. A complete entry:

```xml
  <Entry>
    <Headword>fì<cp>txan</cp></Headword>
    <Pronunciation>fI."t'an</Pronunciation> <Reef>fì<cp>dan</cp><IPA>fI."dan</IPA></Reef> <Grammar>adv.</Grammar>
    <Sense>so, to such an extent.
      <Example source="b-additions-lexicon"><Navi>Po ätxäle soli nìhona fìtxan, ke tsun oe stivo.</Navi><English>She asked so sweetly that I couldn't refuse.</English></Example>
      <Use><Label>in result clauses</Label>
        <Example source="b-spring-vocabulary-part-3"><Navi>Tsatsenge lehrrap lu fìtxan kuma tsane ke kä awnga kawkrr.</Navi><English>That place is so dangerous we never go there.</English></Example>
      </Use>
    </Sense>
    <Etymology>fì-, txan</Etymology>
    <Derivatives>
      <Derivative to="nìftxan">so, to such an extent</Derivative>
    </Derivatives>
    <Sources>
      <SourceFor key="ln-language-update-closer-look-at">first appearance</SourceFor>
    </Sources>
  </Entry>
```

In order: the `<Headword>`; the head (pronunciations, Reef form, variants, word type, categories), one space between its elements; one or more `<Sense>`s with gloss, examples and uses; `<Form>`s; the lists `<Etymology>`, `<Synonym>`, `<SeeAlso>`, `<Opposite>`; `<Derivatives>`; the entry's `<Sources>` last, not printed, each `<SourceFor>` a source and why it was chosen, then a `<Sources>` with a `<Scope>` for each part sourced on its own (`<Scope kind="variant">akrrta</Scope>`); a `<Form>` ends with its own `<Sources>` where a page gives the form itself. Every word named in a list, `<Ref to>` or `<Derivative to>` is an anchor: the headword as spelled, without `<cp>`. A source cited in `source="..."` or `<Source key="..."/>` is defined in `<Bibliography>` at the top of the file, one `<Source>` per URL. Redirects and homograph numbers are made by the build, never written.

## The file

- A tag never spans lines; attributes in double quotes; no comments. Of entities only `&amp;` (for `&`) and `&lt;` (for `<`) are read.
- Text is kept as TeX reads it: a line break is a space. A gloss starts right after its tag (`<Sense>see.`, not `<Sense> see.`); indentation, line breaks between parts and single spaces are the formatter's.
- No TeX in text: no backslash, braces or `~` outside IPA (`<Pronunciation>`, `<IPA>`, `<I>`). `$ % # _` are typed plain. Letters as they are (Noël); a no-break space in a source description is U+00A0.
- `‹›` mark an infix, everywhere (`‹eyk›`); the build writes them `<>` in names.
- IPA is tipa notation (`\textcorner`, `\ae`, `\t{ts}`, `\uU`, `\aeE`, `\optP`), and only there.

## Writing

- **Quotes**: straight and double, TeX-style: ` ``..'' `, ` `..' ` only inside them; no curly quotes. A period inside the closing quote (` ``no.'' `), none after one ending in ! or ?; no quotes round a whole translation.
- **Punctuation**: one end mark (no `?.`); an italic phrase's period after `</emph>`, an abbreviation's inside it; no space before `. , ;`; an ellipsis the one character `…`; i.e. and e.g. with their periods, no comma after; no mark after an example or a list. Round brackets pair, ` `` ` is closed by `''`, within a gloss, note, label or translation. A gloss, a use's body before its first example, and a translation end in `. ? !` (read past closing quotes and notes; a bracket's s.o. or s.t. ends nothing).
- **Numbers**: every digit in English text in `<on>` (I'm `<on>24</on>`), the number whole, a comma only from five digits (`<on>1000</on>`, `<on>10,000</on>`). `<Numeral>`, `<Ordinal>`, `<Fraction>` for what their macros print; no math.
- **Hyphens and slashes**: a plain `-` between English words (well-being); `<shy/>` where an English word needs a break; never in Na'vi, which the build hyphenates. A plain `/` anywhere.
- **Na'vi in English text** (gloss, note, label, translation): `<N>Neytiri</N>`, a word named `<N mention="yes">mì</N>` (never `<emph>`), bold `<B>`; an English 's outside (`<N>Rini</N>'s`), a Na'vi ending inside. A word with its IPA is `<Spoken>`. A headword's spelling bare in English text is an error, but for words spelled like English ones.
- **Examples**: a clause with a verb in sentence form, capital and end mark; a phrase lower case without one; the translation's first letter following the Na'vi's. Renderings separated by ` | `; `/` only between words of one. ` -- ` at a change of speaker, `--` unspaced inside a sentence, never `---`. A space after an abbreviation too (s.t. else). Square brackets only round words supplied.
- **Labels**: word types and categories from the closed lists (`GRAMMAR`, `CATEGORIES`, `VARIANT_LABELS` in `scripts/validate_dictionary.py`), in their order; in a gloss or translation `<Grammar>conj.</Grammar>`, `<Category>coll.</Category>`, never `<emph>`. A category is never said in words.
- **Glosses**: a verb a bare infinitive, a noun bare; s.o., s.t. for placeholders; a note a `<Note>` before the final period; an affix's function in `<emph>`, what it goes on, then what it forms (`<emph>on v.s to form agent n.s</emph>`).
- **Spelling**: American (gray, pretense, specialize, traveler, ax); pseudovowel, Skypeople, Skyperson, `<N>Omatikaya</N>`, the People, Dreamhunt, songcord, viperwolf, soundplay, wordplay, meet-up, okay, all right; a species lower case unless a proper name.

## Elements and macros

| Element | Macro |
|---|---|
| `<Entry anchor="..">` with `<Headword>` | `\Headword[anchor]{display}{body}` |
| `<Pronunciation label="..">` | `\Pronunciation[label]{..}` |
| `<Reef>display<IPA>..</IPA></Reef>` | `\Reef{display}{IPA}` |
| `<Variant label=".." redirect="no">` | `\Variant*[label]{display}{body}` |
| `<Redirects label="..">` | `\Redirects[label]{..}` |
| `<Grammar>`, `<Category>` | `\Grammar`, `\Category` |
| `<InfixPositions>`, `<InfixSlot>`, `<Control>` | `\InfixPositions`, `\InfixSlot`, `\Control` |
| `<Sense>` | `\Sense` |
| `<Use><Label>..</Label>..</Use>`, `<SubUse>` | `\Use[label]{..}`, `\SubUse[label]{..}` |
| `<Example source=".." origin="..">` | `\Example{na'vi}{english}[origin]{key}[literal]` |
| `<Example unsourced="yes">` | `\Example*{na'vi}{english}[literal]` |
| `<Navi>`, `<English>`, `<Literal>` | the example's or phrase's arguments |
| `<Phrase><Navi>..</Navi><English>..</English></Phrase>` | `\Phrase{..}{..}` |
| `<Form anchor="..">display<Affixes>..</Affixes>..</Form>` | `\Form[anchor]{display}{affixes}{body}` |
| `<Etymology>`, `<Synonym>`, `<SeeAlso>`, `<Opposite>` | the same |
| `<Derivatives>`, `<Derivative to=".." form="form">` | `\Derivatives`, `\Derivative[form]{anchor}[display]{gloss}` |
| `<Display>` | a derivative's `[display]` |
| `<Ref to=".." form="form">display</Ref>` | `\Ref[form]{anchor}{display}` |
| `<Source key=".." origin=".."/>` in an entry | `\Source[origin]{key}` |
| `<Sources>`, `<Sources><Scope kind="..">..</Scope>` | `\Sources{..}`, `\Sources[kind: ..]{..}` |
| `<SourceFor key="..">reasons</SourceFor>`, `<SourceFor key=".."/>` | `\SourceFor{key}{reasons}`, `\SourceFor{key}{}` |
| `<Note>`, `<Literally>`, `<Scientific>`, `<Placeholder>` | the same |
| `<N mention="yes">`, `<B>`, `<cp>` | `\N*`, `\B`, `\cp` |
| `<I brackets="no">` | `\I*` |
| `<Spoken departs="yes" dialect="Reef">word<IPA>..</IPA></Spoken>` | `\Spoken*[Reef]{word}{IPA}` |
| `<on>`, `<Numeral>`, `<Ordinal>`, `<Fraction numerator="1" denominator="7"/>` | `\on`, `\Numeral`, `\Ordinal`, `\Fraction{1}{7}` |
| `<emph>`, `<sc>`, `<shy/>`, `<VerseBreak/>` | `\emph`, `\textsc`, `\-`, `{\|}` |
| `<Origin code="..">`, `<Site code="..">` with `<Printed>` | `\DefineOrigin{code}{printed}{description}`, `\DefineSite` |
| `<Source key=".." site=".." url=".."/>` in `<Bibliography>` | `\DefineSource[origin]{key}{site}{url}` |
| `<href url="..">`, `<tt>`, `<sup>` | `\href`, `\texttt`, `\textsuperscript` |

## Commands

```sh
python scripts/format_dictionary.py      # lay out dictionary.xml, entries in dictionary order
python scripts/check_schema.py           # check dictionary.xml against dictionary.rnc
python scripts/validate_dictionary.py    # check the rules: links, labels, IPA, wording
pdflatex 00_dict.tex                     # build, three passes (or: ./compile.ps1)
```

Run the formatter and both checks before committing; `format_dictionary.py --check` changes nothing and fails if the file would change. The schema check needs `lxml` and `rnc2rng` (`pip install lxml rnc2rng`).
