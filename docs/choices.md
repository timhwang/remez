# Choices made where the source leaves room

The chart and the chapters behind it do not settle every detail a program
needs. Each choice below is a default, and the parameter named changes it. They
are written down so they can be argued with.

The kernel reports these choices for you. A checked theorem lists every one that
affected its result, marked `(default)` or `(stated)`; see
[proofs.md](proofs.md#what-a-result-rests-on).

## The text

- **The text is the Leningrad Codex**, with 304,850 letters against the 304,805
  usually counted in a scroll, and 5,853 verses against 5,845. Operations that
  count letters over long distances land differently than in a scroll-based
  edition. See [SOURCE.md](../src/kabbalah/data/torah/SOURCE.md).
- **The written form (ketiv) is used** wherever the tradition reads a word
  differently from how it is written.
- **Words joined by a maqaf are separate words**, which matters to notarikon.

## Letters

- **Final letters.** Substitutions read final shapes as their ordinary letters
  and write the result with finals at word ends. `final_forms=false` keeps
  plain letters. `temurah_ayak_bachar` is the exception: there the five finals
  are separate letters worth 500–900, read and written as spelled.
- **Final letters in gematria** count as their ordinary letters (ך = 20) unless
  `sofit=true` (ך = 500).

## Temurah

- **Groups of three.** In אח״ס בט״ע and אי״ק בכ״ר each letter becomes the next of
  its group by default (`shift`). `from_column` and `to_column` exchange two
  named columns instead.
- **תשר״ק as a substitution** is taken to mean stepping back one letter, the
  inverse of אבג״ד. Read as a ring facing the straight alphabet it is Atbash,
  which has its own tool.
- **The Atbaḥ pairs** follow the chart: אט בח גז דו, then הנ יצ כפ לע מס קת רש.
  Other sources give a 27-letter version with the finals.
- **Self-facing letters on the wheel.** At even settings two letters face
  themselves. By default they exchange with each other (the chart's "extra
  pair"); `pair_fixed=false` leaves them unchanged.
- **The alphabet tables were built from the chart's text.** The chart mentions a
  companion file of tables that was not available.

## Gematria

- **Reckoning 1** defaults to the chapter's own example, counting thousands as
  units (1,080 → 81). `mode=letters` gives the common mispar katan (י = 1, ק = 1).
- **Reckoning 4** adds the number of letters by default; `add=word` adds one.
- **Letter names** (reckonings 7 and 9) default to the alef filling (יוד הא ואו הא,
  45). `milui` selects the others, `spellings` overrides any letter.
- **Number words** (reckonings 8 and 9) use the forms of the chapter's example
  (עשרה for ten) and join compounds with ו, which adds 6. `conjunction` and
  `number_spellings` change that; `gematria_spell_number` shows the spelling
  that will be used.

## Tzeruf

- **The count for repeated pairs.** `tzeruf_count` reports the true number of
  written forms and, beside it, the count by the chapter's stated rule (divide
  by 2, 2, 3, 4), which gives 60 for three pairs where enumeration gives 90.

## Vowels

The full mapping is in [vowels.md](vowels.md).

- **A vowel is a written sign, not a sound.** The two readings of sheva and of
  qamats are one sign each.
- **One mapping between marks and names**, kept as data. A vav with a dot and
  no vowel sign is shuruq. Dagesh, shin and sin dots, meteg and cantillation
  are ignored.
- **A letter with two signs keeps both.** There are four in the Torah.
- **The five vowels** are ḥiriq, shuruq, tsere, ḥolam, qamats, as the chapter's
  mnemonic gives them. **The twelve** are the conventional list; the chapter
  says twelve without naming them, and this should be checked against the source.
- **Shuruq on a letter other than vav** is written by the vowel tool as that
  letter followed by a vav with a dot, the way shuruq is written. The vav is
  part of the sign, not a letter of the word, so claims name the vowel instead.
- **Consonant operations refuse vocalized text.** No source consulted says where
  the vowels go under a substitution or a permutation.

## Notarikon

- **Word interiors** are returned in word order; the source's example (מלא) does
  not state its ordering rule.

## Left out on purpose

- **The 42-letter Name**, whose derivation the Ramak defers to another Gate.
- **The assignment of sefirot to leading letters.** `tzeruf_dominant` accepts it
  as input but does not supply it.

What a tool computes is the letter operation. What the operation means is the
Ramak's exposition, and stays outside the code.
