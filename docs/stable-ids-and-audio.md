# Stable IDs, exports and audio

A proposal for giving the dictionary's entries permanent IDs, so that exports of it (XML, JSON, a database) can be updated from one version to the next, and for keying audio recordings to pronunciations.

## The problem

Every export is a snapshot. If someone loads the dictionary into a database, or a learning app, and attaches their own data to it (translations into other languages, progress, notes, recordings), the next export has to tell them which old record each new record continues. Matching on the spelling fails exactly when it matters: a corrected spelling, a capital, an ì for an i, or a second homograph turns one entry into "one deleted, one added", and everything attached to the old one is cut loose.

The link anchors (`kelutral`, `kelutral2`, `za-2`) do not solve this: they are built from the spelling and change with it.

The answer is an ID that names the thing itself, never changes and is never reused.

## What gets an ID

Rule: anything another system could attach data to, and that can change while staying itself.

| Thing | ID | Why |
|---|---|---|
| Headword | yes | the word itself; its ID is the entry's ID |
| Form | yes | has its own anchor, senses and incoming links |
| Variant | yes | can be promoted to headword; carries redirects and scoped sources |
| Sense | yes | translations and learning material attach to a sense; senses are reordered and split |
| Use, sub-use | yes | as a sense: translations attach to it, and uses are added, moved and relabelled; its label cannot tell it, since a sense may have two alike or none |
| Example sentence | yes | recordings and translations attach to it; every copy of a sentence carries the same ID |
| Label | yes, its row in the Abbreviations chapter | translations attach to it, and codes get renamed: `vin.` to `v.itr.` |
| Source | its key | `b-value-worth` already is an ID; keys are never renamed |
| Site, origin | its code | as a source's key: `ln` and `a3` are cited everywhere, and are never renamed |
| Pronunciation | no | keyed by its content, see [Audio](#audio) |
| Labels where they are used, lists, source lines | no | properties of their owner; an export replaces them whole |

All IDs share one space, whatever they name. Headwords, forms and variants need that, since a spelling can move between these roles.

### Labels

A label is a word type, a category, a variant's label or a use's: `vtr.`, `flora`, `pl.`, `idiom`. Its row in the Abbreviations chapter (`05_abbr.tex`) ties its code to its ID and gives its explanation; the rows printed as written (`s.o.`, the signs) have IDs too. Without an ID, on purpose:

- **A label where it is used** (`\Grammar{vtr.}`, `\Variant[coll.]`): the code points to its row.
- **The lists in `validate_dictionary.py`** (`GRAMMAR`, `CATEGORIES`, `VARIANT_LABELS`, `USE_LABELS`): they hold the codes and their order.
- **The codes of sites and origins** (`\DefineSite`, `\DefineOrigin`): each is its own ID, so it is never renamed.
- **The parts a source can give** (`SOURCE_PARTS`: spelling, stress ..): words of the validator, with no row.
- **Free labels of uses** (`\Use[with adp.s]`): text, not codes.

To rename a label, change it in its list, its row and every entry in one commit. The row keeps its ID, and what is attached to the label stays attached.

## Rules

- **The ID names the word, not its spelling.** When a headword's spelling is corrected, it keeps its ID. If the old spelling stays as a variant, that variant gets a new one.
- **Opaque.** Not built from the spelling, the order or the homograph number. Six random characters from a reduced alphabet (no 0/o, 1/l), for example `q7k2xm`. That makes about 1.07 billion (32⁶); the dictionary uses about 10,000, and a new one is drawn again if it is in use or retired, so length is no limit. Random rather than counted, because work happens on several branches at once and two branches would hand out the same next number.
- **Never changed, never reused.**
- **Split:** the part that keeps the main meaning keeps the ID; the other part gets a new one.
- **Merge:** of two words, one ID survives, the other is retired with a pointer to it.
- **A removed sense is only retired**, without a pointer, even where another sense took its meaning.
- **Example sentences.** A sentence quoted in several entries is one sentence: all its copies carry the same ID, as they already carry the same Na'vi, translation and source. A corrected sentence keeps its ID.
- **Retired IDs** are listed in one file (`retired-ids.txt`): an ID alone for something deleted, `old -> new` for a merged word. An export carries this list, so a consumer can drop or move what it attached to a retired ID.

## Where an ID sits

In angle brackets straight after the name of the macro of what it names, one rule for all kinds:

```tex
\Headword<q7k2xm>[anchor]{...}   \Form<q7k2xm>[anchor]{...}   \Sense<q7k2xm>{...}
\Variant<q7k2xm>[labels]{...}    \Use<q7k2xm>[labels]{...}     \SubUse<q7k2xm>[labels]{...}
\Example<q7k2xm>{...}            \Abbreviation<q7k2xm>{vtr.}{transitive verb}
```

After the star, where the macro has one: `\Example*<q7k2xm>{...}`, `\Abbreviation*<h3w9rt>{s.o.}{someone, somebody}`. Before the square brackets, which hold a label or an anchor: that is why the ID has brackets of its own.

From `kame` and `'evengan`, with IDs (made up here) for each kind:

```tex
  % kame
  \Headword<q7k2xm>{\cp{ka}me}{
    \Pronunciation{"k*a.m*E}
    \Grammar{vtr.}
    \Sense<h3w9rt>{see \Note{spiritual sense}, acknowledge, see into, understand, connect.
      \Example<c5pz8n>{Säru'u a kame.}{A seeing glance.}{b-tskxekeng-mikyunfpi-pamrel-listening-exercise}
      ...
    }
    \Form<t4fy6d>{kìye\cp{va}me}{<ìyev>}{
      \Pronunciation{kI.jE."va.mE}
      \Grammar{intj.}
      \Sense<w2jr9e>{\textsc{See} you again soon! Goodbye!
        \Example<m8ks3a>{Kìyevame ulte Eywa ngahu.}{Goodbye for now, and may \N{Eywa} be with you.}{ln-response-paul-frommer}
      }
      ...
```

```tex
  % 'evengan
  \Headword<d6vh4u>{\cp{'e}vengan}{
    \Pronunciation{"PE.vEN.an}
    \Variant<r7bn2x>[coll., short]{\cp{'e}van}{\Pronunciation{"PE.van}}
    \Grammar{n.}
```

Why inside the macro and not in one of its own before it, `\Id{...}`, as the IDs were written at first:

- **It is plain what an ID names.** The ID moves, is copied and is deleted with its part, and cannot be left behind.
- **No lines of IDs** between the lines of an entry.
- **LaTeX and the scripts have no special case for it.** The ID is an argument the macros do not print.

The price, paid once: giving a part its ID changes that part's line, so `git blame` shows the commit that gave the IDs.

An ID after another macro, or out of its place, is an error in the validator.

If the dictionary moves to an XML data file, the ID becomes an `id` attribute instead.

## Who writes the IDs

Nobody types an ID. Entries are written exactly as now, without one.

Options considered:

- **LaTeX during the compile:** no. A compile must not rewrite its own sources, and an ID only works if it is stored in git, where every later version sees it.
- **A local script or pre-commit hook:** fine for whoever runs Python, but it cannot be required of everyone.
- **GitHub CI:** works for everyone, and is the main route.

So IDs are assigned by CI after the push:

1. **On a push to `master`**, a CI job gives every new headword, form, variant, sense, use, sub-use and example sentence, and every new row of the Abbreviations chapter, an ID (a new copy of a sentence already in the dictionary gets that sentence's ID), commits the change ("IDs for new entries") and then runs the validator with IDs required.
2. **Before the next edit, pull.** That brings the IDs in. The job writes only on the lines of new parts, so it conflicts only if one of those was edited again before pulling.
3. **Copies.** An entry or a row copied as a template brings its IDs with it: delete the `<...>` in the copy, and the job gives it new ones after the push. A copy that keeps them fails the validator on every branch, the message saying which ID to delete. Pushed to `master` regardless, the job keeps the ID on the entry or row that held it before and gives the copy a new one.
4. **Deletions.** An ID that disappears from `master` is added to `retired-ids.txt` by the job. A merged word needs its `old -> new` pointer written by hand, since only a person knows which entry absorbed which.
5. **Locally**, anyone with Python can run the same script (`scripts/assign_ids.py`) before committing. The CI job then finds nothing to do.

The job needs write access to `master` (`contents: write`, and an exception if `master` is protected). Commits made with the workflow's own token do not start new workflow runs, so the job cannot loop.

## What the validator checks

- Every ID is well formed, stands where it belongs, names one thing, is unique, and is not in `retired-ids.txt`; the copies of an example sentence share one ID, and two different sentences never do.
- Each line of `retired-ids.txt` is an ID or `old -> new`, `new` an ID in use.
- An ID shared where it should not be, as by an entry copied with its IDs, is an error on every branch.
- On branches and pull requests, a missing ID is counted in the summary line but passes: IDs are generated only on `master`, after the push, so that no two branches hand out IDs that later conflict.
- On `master`, after the job has run, a missing ID is an error too (`--require-ids`).

## The exporter

The exporter belongs in the repository (`scripts/export_dictionary.py`), and CI runs it beside the PDF build, so every build and every release offers the export to download next to the PDF.

Each exported record carries its ID and its parent's ID. A consumer then updates by ID:
- an ID it already has: update;
- a new ID: insert;
- an ID missing from the export but listed as retired: delete, or move to the record it points to;
- an ID missing and not listed: an error in the export.

The export also writes pronunciations in Unicode IPA rather than TIPA (`"k*a.m*E` becomes `ˈka.mɛ`), with the infix positions given separately, since that is what audio is matched against.

## Audio

Pronunciations get no ID. **Audio is keyed by the pronunciation itself.**

A recording is labelled with the exact Unicode IPA of what was said, including syllable dots and stress marks. For example, `ˈŋɛ.jɛ` is a recording of Reef ngeyä with the ä said as e.

The dictionary's IPA is a pattern that may allow several realizations. Reef ngeyä is written `ˈŋɛ.j(æ∼ɛ)`, which allows both `ˈŋɛ.jæ` and `ˈŋɛ.jɛ`. The optional glottal stop `(ʔ)` works the same way. A recording attaches to every pronunciation, of any word, whose pattern allows its IPA.

This means:
- **Homophones share a recording**, as they should.
- **A correction detaches a recording.** If a word's stress moves, the old recording no longer matches, and it was wrong anyway.
- **Narrowing a pattern detaches only what it excludes.** If Reef ngeyä is later confirmed with e only, the `ˈŋɛ.jɛ` recording stays and the `ˈŋɛ.jæ` one falls away. Widening a pattern attaches more.
- **Two ways of saying a word** are two pronunciations with two patterns, so it is always clear which recording says which.

The infix markers of a verb (`ˈt·a.ɾ·on`) and the affix dots (`.ti`) are notation, not sound: they are dropped before matching.

### Sentences

Keying a sentence's recording by its pronunciation would first need an IPA for every sentence, written to the same standard as the words', which is more than the dictionary does. No sentence audio is planned. If it comes, a recording attaches to the sentence's ID.
