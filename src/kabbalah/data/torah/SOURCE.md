# The text

The five books here are the **Unicode/XML Leningrad Codex, UXLC 2.6 (build 27.7)**,
published by Tanach.us Inc., West Redding, CT, USA, October 2026 —
<https://www.tanach.us>. Tanach.us states that its biblical Hebrew text "may be
viewed or copied without restriction" and asks to be cited as the source. It is
a transcription of the Leningrad Codex (Firkovich B19A, dated 1008/9).

Downloaded 10 December 2026 and converted by `scripts/build_corpus.py`.
`manifest.json` records the checksum of each source file and each file here.

## Files

| File | Contents |
|---|---|
| `01-genesis.tsv` … `05-deuteronomy.tsv` | One verse per line: `chapter:verse`, the text, and `פ` or `ס` when an open or closed paragraph break follows the verse |
| `qere.tsv` | The 70 places where the tradition reads a word differently from how it is written |
| `manifest.json` | Edition, counts and checksums |

## What was kept and what was changed

- **Vowels and cantillation are kept** exactly as published. The tools strip
  them and work on consonants; `kabbalah text REF --pointed` shows them.
- **The written form (ketiv) is in the text.** Letter operations act on what a
  scroll contains, so where ketiv and qere differ the ketiv stands in the verse
  (unpointed, as in the source) and the qere is listed in `qere.tsv`.
- **Paragraph marks are not letters.** The source's פ and ס marks sit in their
  own column, and the two inverted nuns of Numbers 10:35–36 are dropped, so
  none of them can be counted or transformed.
- Words joined by a maqaf are separate words, as in the source.

## Counts, and how they differ from a Torah scroll

| Book | Chapters | Verses | Words | Letters |
|---|---|---|---|---|
| Genesis | 50 | 1,533 | 20,613 | 78,069 |
| Exodus | 40 | 1,213 | 16,713 | 63,531 |
| Leviticus | 27 | 859 | 11,950 | 44,795 |
| Numbers | 36 | 1,289 | 16,412 | 63,545 |
| Deuteronomy | 34 | 959 | 14,294 | 54,910 |
| **Torah** | 187 | 5,853 | 79,982 | **304,850** |

The figure usually given for a Torah scroll is 304,805 letters and 5,845
verses. This text has 45 more letters because the Leningrad Codex spells some
words more fully (or more briefly) than the later scroll tradition, and 8 more
verses because of how it numbers the Ten Commandments. For most work the
difference is invisible, but any operation that counts letters across long
distances — a skip through a whole book, a position counted from Genesis 1:1 —
will land differently than it would in a scroll-based edition. To use another
edition, write its verses in the same three-column format, regenerate
`manifest.json`, and every tool and session will use it (sessions record the
checksums of the text they ran on).
