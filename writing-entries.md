# How to write a dictionary entry

You need no programming knowledge for this. An entry is a form to fill in: you say *what* each piece is (the word, its pronunciation, its meaning), and the dictionary decides how it looks.

## The idea

Every piece of an entry has a **label** starting with a backslash, followed by the text in curly braces:

```latex
\Grammar{n.}
```

This says "the word type is noun". You never type bold, italics, brackets around the IPA, numbering (i., a.), or symbols such as ☞. They appear by themselves.

Three rules cover most of it:

1. **Every `{` needs a `}`.** A missing brace is the most common mistake.
2. **Capital letters matter.** `\Sense` works, `\sense` does not.
3. **When unsure, copy.** Find a similar word that is already in the dictionary and imitate it.

## Where entries go

Each letter has its own file: `14_f.tex` for F, `25_p.tex` for P, and so on. Put the new entry anywhere between two others in the right file. The dictionary sorts the words itself, though the right place in the alphabet makes it easier to find again.

Leave one empty line before and after an entry, and none inside it.

Start each piece on a line of its own, as in the examples below. Every line inside an open brace begins two spaces further to the right. Use the space bar, not the Tab key.

## A complete entry

This is the entry for *ìlva*:

```latex
  % ìlva
  \Headword{\cp{ìl}va}{
    \Pronunciation{"Il.va}
    \Grammar{n.}
    \Sense{flake, drop, chip.
      \Example{Oeri lu ìlva palukantsyìpä fnetxum.}{I'm allergic to cat dander.}{ln-allergies-551395}[a flake of a cat is a kind of poison for me]
    }
    \Derivatives{
      \Derivative{herwìva}{snowflake}
      \Derivative{payìva}{drop of water}
      \Derivative{tompìva}{raindrop}
      \Derivative{txepìva}{ash, cinder}
    }
    \Sources{
      \SourceFor{b-yafkeykiri-plltxe-frapo-everyone-talks}{spelling, meaning, word type, stress, usage}
    }
  }
```

| Line | What it says |
|---|---|
| `% ìlva` | A note for us, not printed. The word goes on the line right above every entry. |
| `\Headword{\cp{ìl}va}{` | The word. `\cp{…}` colours the stressed syllable. The last `{` opens the entry. |
| `\Pronunciation{…}` | The IPA, typed in a special way (see below). |
| `\Grammar{n.}` | The word type. |
| `\Sense{…}` | A meaning, with its examples inside. The meaning ends in a period. |
| `\Example{…}{…}{…}` | Na'vi, English, source. The literal translation in `[…]` is optional. |
| `\Derivatives{…}` | Words built from this one. |
| `\Sources{…}` | Where we know the word from. Not printed. |
| `}` | Closes the entry. |

**About the codes in the files.** In existing entries you will see things like `\Headword<fshcmt>{fa}`. The code in `< >` is a serial number the computer assigns. Leave existing ones alone and write none in new entries. If you copy an old entry as a starting point, delete its codes.

## Template to copy

Replace the words in CAPITALS and delete the lines you don't need. Keep the order.

```latex
  % WORD
  \Headword{WORD}{
    \Pronunciation{IPA}
    \Grammar{WORD TYPE}
    \Sense{MEANING.
      \Example{NA'VI SENTENCE.}{ENGLISH SENTENCE.}{SOURCE-NAME}
    }
    \Etymology{PART ONE, PART TWO}
    \SeeAlso{OTHER WORD}
    \Derivatives{
      \Derivative{WORD BUILT FROM IT}{ITS MEANING}
    }
    \Sources{
      \SourceFor{SOURCE-NAME}{spelling, meaning, word type}
    }
  }
```

## The top of the entry

### Stress

Put `\cp{…}` around the whole stressed syllable: `sìl\cp{tsan}`. Words of one syllable get none: `pam`.

### Pronunciation

Type the IPA with ordinary keys:

| Type | For | | Type | For |
|---|---|---|---|---|
| `a i o u` | a i o u | | `N` | ng |
| `E` | e | | `R` | r |
| `I` | ì | | `j` | y |
| `ä` | ä | | `P` | ' (glottal stop) |
| `rr` `ll` | rr, ll | | `ts` | ts |
| `p t k` | p, t, k | | `p' t' k'` | px tx kx |

- A period goes between syllables, and `"` before the stressed one: `fa."hEw`. One-syllable words have no `"`.
- **Verbs:** put `*` before each vowel where an infix goes. *taron* is `"t*a.R*on`.
- The rest appears by itself: the two sounds of u in a syllable that ends in a consonant (`pum`), and the mark on a p, t or k that ends one (`tok`).
- **px, tx, kx before another consonant:** type them as usual (`Ek'."t'u`). That they are often said as plain p, t, k is added for you. The same goes for pxm, txn and kxng, always said with the plain letter: `fpom."tok'.NaP`.
- Two pronunciations without a label: write two `\Pronunciation` lines, the usual one first. "or" appears by itself. Where the source calls one the usual one ("usually pronounced tìn nari"), it stands first even if the spelling follows the other; a `\Reef` after them is said as the first.
- A colloquial one: `\Pronunciation[coll.]{…}` on the next line.
- Stress unknown: `\Pronunciation[stress unknown]{…}`, with no `"` and no `\cp`.

**If you know the older way of typing IPA:** `\t{ts}`, `\ae`, `\uU`, `\textcorner`, `\s{r}` and `\s{l}` are no longer needed. Type `ts`, `ä`, `u`, `p t k`, `rr` and `ll` instead.

### Reef Na'vi

Add this line, directly below the pronunciation, only if Reef spells or says the word differently:

```latex
    \Reef{\cp{pam}chìp}
```

Give only the Reef spelling. The Reef IPA appears by itself, made from the pronunciation above it. So the spelling has to be right:

| In Reef | Forest | Write |
|---|---|---|
| u in a syllable that ends in a consonant is always either u or ù | tsun | `\Reef{tsùn}` (or the same spelling, if it stays u) |
| tsy, sy become ch, sh | pamtsyìp | `\Reef{\cp{pam}chìp}` |
| px, tx, kx at the start of a syllable become b, d, g | pxoeng | `\Reef{bo\cp{eng}}` |
| ' between two different vowels is dropped | fra'u | `\Reef{\cp{fra}u}` |
| ' between two equal vowels may be dropped | me'em | `\Reef{me\cp{'em}}` (spelling stays) |
| ä without stress sounds different | fäkä | `\Reef{fä\cp{kä}}` (spelling stays) |

A rare word the rules don't fit gets its IPA in brackets: `\Reef[pE.E."gi.nUm]{pee\cp{gi}nùm}`. There, Reef's extra sounds are `b d g`, `S` (sh), `tS` (ch) and `U` (ù).

### Word type and other labels

`\Grammar{…}` takes the word type, `\Category{…}` any other label. Only fixed abbreviations work:

- **`\Grammar`:** `n.` `time n.` `pn.` `adj.` `adv.` `vtr.` `vin.` `modal` `adp.` `adp.+` `conj.` `part.` `intj.` `conv.` `inter.` `num.` `ph.` `pref.` `suf.` `inf.`
- **`\Category`:** `flora` `fauna` `military` `name` `male name` `female name` `clan name` `language name` `loan` `coll.` `slang` `vulg.` `derog.` `hon.` `nfp.` (not for people) `ofp.` (only for people) `rn` (Reef only)

The Abbreviations chapter explains them all. Several labels are separated by commas: `\Grammar{n., adv.}`

**Time nouns:** a noun that names a moment, a time of day, a day of the week, a special day, a week, month, season or year (*hìkrr* "moment", *txon* "night", *kintrr* "week", *Vospxìpuk* "June") is `time n.` instead of `n.` Its forms with *fì-*, *-am* and *-ay* are `\Grammar{time n., adv.}`: *fìtrr*, *trram*, *trray*. Those with *-o* are only `adv.`: *trro*, *fìtrro*.

**Verbs:** infixes normally go into the last two syllables. Only if this verb differs, add for example `\InfixPositions{2,2}` below the word type.

## Meanings and examples

### One meaning or several

Each separate meaning gets its own `\Sense`. If there is more than one, they are numbered for you. If the word type differs, write it inside each meaning instead of at the top:

```latex
    \Sense{\Grammar{vin.} ask.
      …
    }
    \Sense{\Grammar{vtr.} ask (s.t.).
      …
    }
```

For a name, the meaning is the name itself, with `\N`:

```latex
    \Grammar{n.}
    \Category{female name}
    \Sense{\N{Neytiri}.}
```

An explanation in brackets is a `\Note`, placed before the period: `\Sense{sound \Note{sensation}.}`

### Special uses

A particular way of using a meaning goes inside that `\Sense`, with a label in square brackets:

```latex
      \Use[proverb]{
        \Example{Tìtok slu tìktok fa pamtsyìp a'aw.}{Small things can make a big difference.}{b-ayhapxi-tokxa-si-ayliu-alahe}[presence becomes absence by means of one little sound]
      }
```

The usual labels are `idiom`, `proverb` and `conv.` (greetings, thanks, exclamations). You can also describe the use: `\Use[with direct speech]`. Each idiom or proverb gets its own `\Use`.

A pronoun's case forms each get a `\Use` named after the case, opening with the English word for that form. The subjective needs none, being the word itself:

```latex
      \Use[genitive]{my.
        \Example{…}{…}{…}
      }
```

The others are typed `I.` (agentive), `(to) me.` (dative), `me.` (patientive) and `as for me.` (topical).

### Examples

| Situation | Write |
|---|---|
| Normal | `\Example{Na'vi.}{English.}{source}` |
| Line from a film or game | `\Example{Na'vi.}{English.}[a]{source}` (`a`, `a2`, `a3` for the films) |
| With literal translation | `\Example{Na'vi.}{English.}{source}[word for word]` |
| On purpose without a source | `\Example*{Na'vi.}{English.}` |
| Two ways to say it in Na'vi | `\Example{One way. \| Other way.}{English.}{source}` |
| Two speakers | `\Example{Srake? -- Kehe.}{…}{…}` |

Full sentences start with a capital and end in a period, question mark or exclamation mark. Phrases have neither in the Na'vi; their English starts in lower case but still ends in a period.

If the same sentence already stands in another entry, copy it exactly, translation and source included.

### Na'vi words inside English text

| Write | When | Example |
|---|---|---|
| `\N{…}` | A name or Na'vi word in an English sentence | `\N{Neytiri} is sleeping.` |
| `\N!{…}` | You send the reader to another entry | `\Note{used with \N!{tsnì}}` |

Both link to the entry by themselves. Any Na'vi word or name in English text needs one of them.

If the word appears in another shape than its entry has, put the entry's word in square brackets first: `\N![tsenge]{tseng}`.

## Connecting words

These lines come after the meanings and any forms (see below), in this order. List the other words by their plain spelling, separated by commas, with no `\cp`:

| Write | Meaning | Prints |
|---|---|---|
| `\Etymology{pam, si}` | built from | < |
| `\Synonym{…}` | means the same | = |
| `\SeeAlso{…}` | compare | ☞ |
| `\Opposite{…}` | means the opposite | ⇔ |

**Connections go both ways.** After adding a word, open the other entries too:

- For each word in your `\Etymology`, add a `\Derivative` line to that word's entry, in alphabetical order. Affixes and *si* don't need one.
- For a `\Synonym`, `\Opposite` or `\SeeAlso`, add your word to the same list in the other entry.

In `\Derivative{word}{meaning}`, copy the meaning from that word's own entry, shortened if you like, without a final period.

**Two different words spelled alike** are numbered: `\Headword[kelutral2]{kelutral}{`. Refer to the second as `kelutral2`. The small raised number is printed for you.

## Forms and variants

**A variant** is the same word in another shape (short form, irregular plural). It goes near the top, after the pronunciation:

```latex
    \Variant[short]{aw\cp{nga}}{\Pronunciation{aw."Na}}
```

Leave the last braces empty, `{}`, if it is pronounced like the main word.

**A form** is a word built from the main one with a regular affix and a predictable meaning, such as *ngopyu* "creator" from *ngop* "create". It gets a small entry of its own inside the main one, after the meanings:

```latex
    \Form{\cp{ngop}yu}{-yu}{
      \Pronunciation{"Nop.ju}
      \Grammar{n.}
      \Sense{creator.
        \Example{Ulte set … mokri ngopyuä!}{And now … the voice of the creator.}{b-ulte-sawasultsyipa-yoratu-leiu-winner}
      }
    }
```

The second pair of braces holds the affix. If the meaning can't be guessed from the parts, write a separate `\Headword` instead.

Lines that only send the reader elsewhere ("see …") are made for you. Never write them.

## Sources

Each web page we cite has a short name, listed in `05_sources.tex`. To find one, open that file and search for part of the web address.

If the page isn't there, add a line next to its neighbours in the alphabet:

```latex
\DefineSource{b-2653}{b}{https://naviteri.org/2023/01/2653/}{2023-01-13}
```

In order: a short name you make up, the website, the address, the date of the page. Common websites are `b` (Na'viteri blog), `ln` (LearnNa'vi), `wiki`, `yt` and `web` (anything else). The short name starts with the website's code and a hyphen.

At the end of the entry, say what each page told us about the word:

```latex
    \Sources{
      \SourceFor{b-yafkeykiri-plltxe-frapo-everyone-talks}{spelling, meaning, word type, stress, usage}
    }
```

Choose from this list and keep its order:

> spelling, explained, etymology, meaning, word type, pronunciation, stress, colloquial pronunciation, Reef, variant, form, usage, register

- The oldest page comes first.
- List a later page only if it adds something new. If it corrects something, write `meaning changed`; if Dr. Frommer confirms something we only had from elsewhere, `meaning confirmed`.

## Small typing rules

| Instead of | Type |
|---|---|
| "quotes" | ` ``quotes'' ` (two backticks, then two straight apostrophes) |
| the curly ’ | the straight `'` |
| ... | `…` |
| a number in English text, 24 | `\on{24}` |
| somebody, something | `s.o.`, `s.t.` |

## Checking your work

When the change reaches GitHub, the dictionary is checked automatically. A green tick means all is well. A red cross means something needs fixing: click it to read the message, which names the file and the line. A mistake does no harm; it only has to be fixed.

| Message contains | Usually means |
|---|---|
| `is missing an argument`, or many errors at once in one entry | A brace `{` or `}` is missing. Look at the first line named, fix it, and the rest usually disappear. |
| `not a command an entry may hold` | A label is misspelled (`\sense` for `\Sense`) |
| `is not on its list` | An abbreviation we don't use (`noun` for `n.`) |
| `ends without . ? or !` | The period after the meaning is missing |
| `colour that syllable, whole` | `\cp{…}` and the `"` in the IPA disagree about the stress |
| `written out: the build sets it here` | You typed a mark that appears by itself; delete it as the message says |
| `has no IPA` | `\Reef` must come right after `\Pronunciation`, and have a u or ù for each u in it |
| `has no \Reef` | Reef says this word differently; add a `\Reef` line |
| `is not spelled as its head`, `is spelled as Reef says it` | The Reef spelling doesn't follow the Reef table above |
| `marks no infix place` | A verb has no `*` in its IPA |
| `is not defined` | The source name is misspelled or missing from `05_sources.tex` |
| `has no headword or form of that anchor` | You refer to a word that isn't in the dictionary, or misspelled it |
| `does not list` | The other word's entry doesn't mention yours yet |
| `bare in English text` | A Na'vi word or name in English needs `\N{…}` |
| `no comment line stands above it` | The `% word` line is missing |
| `indented … spaces` | The line starts too far left or right |

## Before you finish

- [ ] The word stands on a `%` line right above the entry
- [ ] Every `{` has its `}`
- [ ] The stressed syllable is the same in the word (`\cp`) and the IPA (`"`)
- [ ] Verbs have `*` in the IPA
- [ ] Meanings end in a period, derivatives don't
- [ ] The connected words mention the new word too
- [ ] `\Sources` is the last thing in the entry
