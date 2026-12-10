# Vowels

A claim can be about vowels as well as letters: which vowel a letter carries,
how many ways a word can be vocalized, what the Torah's own pointing is. This
page documents the one mapping that makes that possible, between the signs
written on the page and the names the library uses.

The mapping is data, in [vowels.json](../src/kabbalah/data/vowels.json). The
kernel reads vowels only through it
([definitions.py](../src/kabbalah/kernel/definitions.py), `read_pointing`), and
the exploring tool `tzeruf_vowels` writes them through the same table.

## What a vowel is here

**A vowel is a written sign, with a name.** It is what stands on the page, not
how the word is pronounced. The two readings of sheva (sounded and silent) are
one sign, and so are the two readings of qamats. Anything that depends on
pronunciation is outside the model.

**A vocalized text is a consonantal text plus one vowel entry for each letter.**
The letters are untouched: adding vowels never adds, removes or moves a letter.
An entry is one of:

- the name of a sign, such as `qamats`;
- `none`, for a letter that carries no vowel sign;
- a list of two names, for the rare letter that carries two signs.

Two vocalized texts are equal when their letters and their vowels agree at
every position. A vocalized text is never equal to a plain one; they are
different kinds of thing.

## The mapping

| Name | Hebrew | Written as | In the Torah |
|---|---|---|---|
| `sheva` | שבא | `אְ` U+05B0 | 36,675 |
| `hataf_segol` | חטף סגול | `אֱ` U+05B1 | 1,116 |
| `hataf_patah` | חטף פתח | `אֲ` U+05B2 | 6,940 |
| `hataf_qamats` | חטף קמץ | `אֳ` U+05B3 | 118 |
| `hiriq` | חירק | `אִ` U+05B4 | 25,474 |
| `tsere` | צירי | `אֵ` U+05B5 | 15,796 |
| `segol` | סגול | `אֶ` U+05B6 | 22,478 |
| `patah` | פתח | `אַ` U+05B7 | 30,617 |
| `qamats` | קמץ | `אָ` U+05B8, `אׇ` U+05C7 | 39,118 |
| `holam` | חולם | `אֹ` U+05B9, `אֺ` U+05BA | 20,091 |
| `qubuts` | קבוץ | `אֻ` U+05BB | 1,068 |
| `shuruq` | שורק | `וּ` a vav with a dot (U+05BC) and no vowel sign | 7,770 |
| `none` | | a letter with no vowel sign | 97,585 |

That is 304,846 letters. The remaining 4 carry two signs each (see below),
making 304,850, the number of letters in the text.

Three rules complete it:

1. **Shuruq.** A vav that carries a dot and no vowel sign has the vowel
   `shuruq`. A vav that carries a dot *and* a vowel sign keeps that vowel; its
   dot is a dagesh and is ignored. (The Torah has 7,770 of the first and 290 of
   the second.)
2. **Two marks, one name.** Ḥolam is read from either of its two code points
   (the ordinary one, and the one Unicode provides for a ḥolam on a consonantal
   vav). Qamats is read from the ordinary mark and from the separate "qamats
   qatan" mark some editions use. The distinction these marks draw is one of
   pronunciation, which the model does not hold.
3. **Everything else is ignored or refused.** The marks below are skipped. A
   maqaf or a space ends a word. Any other character makes the text unreadable,
   and the claim is refused as not well formed.

| Ignored | Code points |
|---|---|
| cantillation | U+0591–05AF |
| dagesh or mapiq (except in the shuruq rule) | U+05BC |
| meteg | U+05BD |
| rafe | U+05BF |
| shin dot | U+05C1 |
| sin dot | U+05C2 |
| upper and lower dots | U+05C4, U+05C5 |
| paseq | U+05C0 |
| sof pasuq | U+05C3 |
| geresh and gershayim | U+05F3, U+05F4 |
| joiners and direction marks | U+034F–200F |

Ignoring the dagesh means the model does not distinguish a doubled letter from
a single one, or bet from vet. Ignoring the shin and sin dots means it does not
distinguish shin from sin. Both are properties of the consonant, not vowels,
and the consonantal text does not record them either.

### Letters with two signs

Four letters in the Torah carry two vowel signs in the Leningrad Codex. Both
are kept, in the order written, so nothing is lost and nothing is chosen:

| Place | Word | Letter | Signs |
|---|---|---|---|
| Exodus 20:3, word 7 | פני | נ | `[qamats, patah]` |
| Exodus 20:4, word 14 | מתחת | ת | `[qamats, patah]` |
| Deuteronomy 5:7, word 7 | פני | נ | `[qamats, patah]` |
| Deuteronomy 3:22, word 2 | תיראום | ת | `[hiriq, sheva]` |

The first three are in the Ten Commandments, which are pointed for two ways of
chanting at once.

### Words with no vowels

In about 70 places the tradition reads a word differently from how it is
written. The text here keeps the written form (see
[SOURCE.md](../src/kabbalah/data/torah/SOURCE.md)), and the source gives that
form without vowels, so every letter of such a word is `none`. The vowels of
the read form are in `qere.tsv`, outside the model.

## The sets

The Ramak's move chooses one vowel for each letter from a fixed set.

| Set | Signs, in order | Source |
|---|---|---|
| `five` | hiriq, shuruq, tsere, holam, qamats | Pardes Rimmonim 30.4: ḥiriq, shuruq, tsere, ḥolam, qamats, in the order of the mnemonic פתוחי חותם. |
| `six` | hiriq, shuruq, tsere, holam, qamats, sheva | The five with sheva, which some include as a sixth. |
| `twelve` | qamats, patah, tsere, segol, sheva, holam, hiriq, qubuts, shuruq, hataf_patah, hataf_segol, hataf_qamats | All twelve signs. The chapter says twelve without listing them; this is the conventional list and should be checked against the source. |

The five are confirmed from inside the system: the chapter's own mnemonic,
פתוחי חותם, read through the mapping, carries exactly those five signs in that
order, and `theorems/chart.kab` states this as a theorem. **The twelve are not
confirmed.** Every theorem that uses a set reports which one and what it
contains, and the list is one line of the data file.

## Writing claims about vowels

| Write | Meaning |
|---|---|
| `vocalize(אב, vowels=[hiriq, qamats])` | Vowels given by name, one per letter. This is the canonical form: it is how the kernel prints a vocalized text back |
| `pointed("אִבָ")` | Hebrew typed with its vowel signs, read through the mapping. `/` starts a new verse |
| `pointed_torah("Genesis 1:1")` | A place in the Torah with its vowels |
| `consonants(v)` | The text without its vowels |
| `vowels(v)` | The vowel of each letter, as a list of names |
| `signs(v)` | The signs in the order written, leaving out letters that carry none |
| `vowel(v, n)` | The vowel of the n-th letter |
| `vowel_set(set=five)` | The signs of a set, as a list |
| `vowel_patterns(n, set=five)` | Every way of giving one vowel of the set to each of n letters, as a list to quantify over |
| `vocalizations(x, set=five)` | How many vocalized forms x has: k to the power n |

`word`, `verse`, `words`, `verses`, `join`, `length`, `word_count` and
`verse_count` work on vocalized text and keep each letter's vowel with it.

```
theorem vowel_permutations_counted :
    vocalizations(אב, set=five) = 25 and vocalizations(אבג, set=five) = 125

theorem a_vocalized_form_is_one_of_them :
    exists p in vowel_patterns(2, set=five), vocalize(אב, vowels=p) = pointed("אִבָ")
by witness([hiriq, qamats])

theorem vowels_of_the_first_word :
    vowels(word(pointed_torah("Genesis 1:1"), 1)) = [sheva, tsere, none, hiriq, none, none]

theorem the_vowels_sit_on_the_same_letters : consonants(pointed_torah("Torah")) = torah("Torah")
```

## What is strict

- **Vowels are never dropped silently.** A plain Hebrew literal is consonants
  only. If you type one with vowel signs the claim is rejected, with a message
  to use `pointed("…")` or remove them.
- **Consonant operations refuse vocalized text.** Atbash, a permutation, a
  gematria: none of them has a rule for what happens to the vowels, so the
  kernel will not guess. Write `atbash(consonants(v))`.
- **A vocalized text and a plain text cannot be compared.** Compare
  `consonants(v)` with the text, or two vocalized texts with each other.
- **`vocalize` needs exactly one vowel per letter**, and only names from the
  table.
- **Unreadable marks are refused**, not skipped.

One thing cannot be written out and read back: **shuruq on a letter other than
vav**. The Ramak's move gives shuruq to any letter, but on the page shuruq is a
vav with a dot, which is a letter of its own. `tzeruf_vowels` writes such a form
with the extra vav so that it can be read, and also gives each form as a list
of names. Use the names in a claim: `vocalize(אב, vowels=[shuruq, hiriq])` says
exactly what is meant, where `pointed("אוּבִ")` would be a three-letter word.

## What it rests on

A theorem that reads vowels from the page reports the reading convention; one
that uses a set reports the set:

```
$ kabbalah prove 'exists p in vowel_patterns(2), vocalize(אב, vowels=p) = pointed("אִבָ")' --by 'witness([hiriq, qamats])'
    rests on:
      vowel sets    five = hiriq, shuruq, tsere, holam, qamats
      convention    vowels read from the page: by written sign; dagesh, shin and sin dots, meteg and cantillation are ignored; a vav with a dot and no vowel sign is shuruq
```

A claim built only with `vocalize` and names rests on nothing.

## Adding vowel tools and operations

- **A new set** (say, the nine signs matched to the sefirot): add it to
  `sets` in the data file. It is then available to `vowel_set`,
  `vowel_patterns`, `vocalizations` and the tool.
- **A new kernel operation on vowels**: define it in the vowels section of
  `definitions.py`. It receives a vocalized text, whose `vowels` is a plain
  list with one entry per letter.
- **A value for each sign**, or any other table keyed by sign: add it to the
  data file beside `signs` and have the definition call `ctx.rests_on(...)`, so
  theorems report it.
- **A rule for vowels under a consonant operation**: at present these are
  refused. If a source gives a rule (the vowels stay in place, or travel with
  their letters), it can be added as an explicit operation with its own name,
  leaving the strict behavior as the default.

The exploring tools still pass consonants only between steps. A vowel tool
returns its vocalized forms as data, as `tzeruf_vowels` does, and the kernel is
where they are stated and checked.
