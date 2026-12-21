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
| Example sentence | yes | recordings and translations attach to it; every copy of a sentence carries the same ID |
| Source | its key | `b-value-worth` already is an ID; keys are never renamed |
| Pronunciation | no | keyed by its content, see [Audio](#audio) |
| Labels, lists, source lines | no | properties of their owner; an export replaces them whole |

Headwords, forms and variants share one ID space, since a spelling can move between these roles.

## Rules

- **The ID names the word, not its spelling.** When a headword's spelling is corrected, it keeps its ID. If the old spelling stays as a variant, that variant gets a new one.
- **Opaque.** Not built from the spelling, the order or the homograph number. Six random characters from a reduced alphabet (no 0/o, 1/l), for example `q7k2xm`. Random rather than counted, because work happens on several branches at once and two branches would hand out the same next number.
- **Never changed, never reused.**
- **Split:** the part that keeps the main meaning keeps the ID; the other part gets a new one.
- **Merge:** of two words, one ID survives, the other is retired with a pointer to it.
- **A removed sense is only retired**, without a pointer, even where another sense took its meaning.
- **Example sentences.** A sentence quoted in several entries is one sentence: all its copies carry the same ID, as they already carry the same Na'vi, translation and source. A corrected sentence keeps its ID.
- **Retired IDs** are listed in one file (`retired-ids.txt`): an ID alone for something deleted, `old -> new` for a merged word. An export carries this list, so a consumer can drop or move what it attached to a retired ID.

## Where an ID sits

A macro that prints nothing, `\Id{...}`, on its own line as the first thing in the body of what it names:

```tex
  \Headword{\cp{ka}me}{
    \Id{q7k2xm}
    \Pronunciation{"k*a.m*E} \Grammar{vtr.}
    \Sense{
      \Id{h3w9rt}
      see \Note{spiritual sense}, acknowledge, see into, understand, connect.
```

On its own line, so that adding it changes no line anyone writes. The exact place in `\Form`, `\Variant` and `\Example` is settled when the macros are extended. If the dictionary moves to an XML data file, the ID becomes an `id` attribute instead.

## Who writes the IDs

Nobody types an ID. Entries are written exactly as now, without one.

Options considered:

- **LaTeX during the compile:** no. A compile must not rewrite its own sources, and an ID only works if it is stored in git, where every later version sees it.
- **A local script or pre-commit hook:** fine for whoever runs Python, but it cannot be required of everyone.
- **GitHub CI:** works for everyone, and is the main route.

So IDs are assigned by CI after the push:

1. **On a push to `master`**, a CI job gives every new headword, form, variant, sense and example sentence an ID (a new copy of a sentence already in the dictionary gets that sentence's ID), commits the change ("IDs for new entries") and then runs the validator with IDs required.
2. **Before the next edit, pull.** That brings the IDs in. Since an ID sits on its own line in an entry that was just written, it conflicts only if that same entry was edited again before pulling.
3. **Copies.** An entry copied as a template brings its IDs with it. The job keeps the ID on the entry that held it before and gives the copy a new one.
4. **Deletions.** An ID that disappears from `master` is added to `retired-ids.txt` by the job. A merged word needs its `old -> new` pointer written by hand, since only a person knows which entry absorbed which.
5. **Locally**, anyone with Python can run the same script (`scripts/assign_ids.py`) before committing. The CI job then finds nothing to do.

The job needs write access to `master` (`contents: write`, and an exception if `master` is protected). Commits made with the workflow's own token do not start new workflow runs, so the job cannot loop.

## What the validator checks

- Every ID is well formed, unique, and not in `retired-ids.txt`; the copies of an example sentence share one ID, and two different sentences never do.
- On branches and pull requests, a missing ID is reported but passes, since CI assigns it after the merge.
- On `master`, after the job has run, a missing ID is an error.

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
