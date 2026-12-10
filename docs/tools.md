# The tools, against the Ramak's chart

Every row of the chart of *Pardes Rimmonim*, Gate 30, and the tool that performs
it. The tools are for exploring: they list, search and enumerate. To assert a
result, state it as a claim for the kernel, which has its own definition of
each operation under the tool's name without the family prefix (`atbash`,
`hechrachi`, `initials`); see [proofs.md](proofs.md).

Tools marked **text** return text, so another tool can follow them; the
rest return data (numbers, lists, tables). `kabbalah describe NAME` shows a
tool's parameters, and each row has a test in
[tests/test_ramak_examples.py](../tests/test_ramak_examples.py).

## Tzeruf (צירוף), chapters 1–4: reorder or vocalize

Code: [tzeruf.py](../src/kabbalah/tzeruf.py)

| Move | Tool |
|---|---|
| Reorder distinct letters; repeated letters (צירוף האותיות) | `tzeruf_permutations` |
| Generate by first letter (דרך הצירוף) | `tzeruf_blocks` |
| Count the arrangements, with the chapter's own count where it differs | `tzeruf_count` |
| Distinguish identical letters by role (צירוף רוחני) | `tzeruf_spiritual` |
| Read a permutation by its leading letter (האות הגוברת) | `tzeruf_dominant` |
| Vary the vowel at every position (צירוף הניקוד); see [vowels.md](vowels.md) | `tzeruf_vowels` |
| Apply one chosen arrangement — **text** | `tzeruf_rearrange` |
| Check a rearrangement; find rearrangements in the Torah | `tzeruf_is_permutation`, `tzeruf_find_anagrams` |

Arrangements are always produced by first letter, so each has a stable number
(its *index*, from 0). `tzeruf_rearrange index=N` applies arrangement N to every
word, which is how a permutation takes part in a sequence.

## Temurah (תמורה), chapters 5–7: substitute by an alphabet

Code: [temurah.py](../src/kabbalah/temurah.py). Tables: [alphabets.json](../src/kabbalah/data/alphabets.json)

| Move | Tool |
|---|---|
| Advance one letter (אבג״ד); two forward rings at any offset | `temurah_avgad` |
| Reflect the alphabet (אתב״ש) | `temurah_atbash` |
| Straight alphabet in pairs (אלפא ביתא הישר) | `temurah_yashar` |
| Grouped columns (אח״ס בט״ע) | `temurah_achas_beta` |
| Units, tens, hundreds (אי״ק בכ״ר) | `temurah_ayak_bachar` |
| Exchange halves (אלב״ם) | `temurah_albam` |
| Atbaḥ pairs (אטב״ח) | `temurah_atbach` |
| Reverse alphabet (תשר״ק); reverse a name | `temurah_tashrak`, `temurah_reverse` |
| Forward ring against reversed ring, 22 settings | `temurah_wheel`, `temurah_wheel_table` |
| An alphabet you supply | `temurah_custom` |
| The 231 gates, forward and backward | `temurah_gates_231` |
| Three forward rings | `temurah_three_rings` |
| Ascent and descent (עולה ויורד) | `temurah_direction` |
| The 72 triplets (שם ע״ב) | `temurah_shem_72` |
| Show any alphabet's full table | `temurah_table` |

All substitutions return **text**; the table tools return data. One rule covers
every alphabet: each row of a table is a cycle, and a letter becomes the letter
`shift` places along its row. A pair is a cycle of two, so it swaps.

## Gematria (גימטריא), chapter 8: the nine reckonings

Code: [gematria.py](../src/kabbalah/gematria.py)

| No. | Reckoning | Tool | Example |
|---|---|---|---|
| 1 | מספר המעוגל הכללי | `gematria_katan`, `gematria_reduce_number` | 1,080 → 81 |
| 2 | מספר הקדמי | `gematria_kidmi` | ד → 10 |
| 3 | מספר הכרחי | `gematria_hechrachi` | חסד → 72 |
| 4 | מספר מוספי | `gematria_musafi` | חסד → 75 or 73 |
| 5 | מספר המרובע הכללי | `gematria_meruba_klali` | דוד → 196 |
| 6 | מספר המרובע הפרטי | `gematria_meruba_prati` | דוד → 68 |
| 7 | מספר שמיי | `gematria_shemi`, `gematria_milui` (**text**) | יהוה → 45 |
| 8 | מספר המספריי | `gematria_mispari`, `gematria_spell_number` | י → 575 |
| 9 | מספר הגדול | `gematria_gadol` | י → 620 |

Each reckoning takes `scope=word`, `verse` or `passage`, and shows its working
for short inputs.

| Numerical relationship | Tool |
|---|---|
| Match value and length (חלק המשקל) | `gematria_compare` |
| Join or split letters by value (חיבור ופירוד) | `gematria_join`, `gematria_split` |
| Combine values of names (חיבור שני שמות) | `gematria_combine` |
| Search the text for a value | `gematria_find` |

## Notarikon and skips (נוטריקון ודילוג), chapters 1 and 8

Code: [notarikon.py](../src/kabbalah/notarikon.py)

| Move | Tool |
|---|---|
| Word initials, endings, interiors | `notarikon_initials`, `notarikon_finals`, `notarikon_interiors` |
| Verse openings and endings | `notarikon_verse_initials`, `notarikon_verse_finals` |
| Test a proposed expansion | `notarikon_check` |
| Letters at intervals (דילוג אותיות) | `dilug_letters` |

All of these return **text**, except the check.

## The text itself

`torah_read` returns a selection unchanged (useful as the first logged step of a
session), and `torah_stats` counts its verses, words and letters.
