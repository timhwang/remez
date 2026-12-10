# Claims, proofs and the kernel

The tools explore. This part of the library judges: you state that something is
true, offer evidence, and a small checker accepts or refuses it. Nothing a tool
or a session says counts as established until the kernel has checked it.

Code: [kernel/](../src/remez/kernel/) (the checker), [language.py](../src/remez/language.py)
(reading the notation), [proving.py](../src/remez/proving.py) (reports).
Examples: [theorems/chart.kab](../theorems/chart.kab), [theorems/torah.kab](../theorems/torah.kab).

## The three parts of a theorem

```
theorem delight_affliction :
    permutation(ענג, נגע) and hechrachi(ענג) = hechrachi(נגע)
by split(witness([2, 3, 1]), decide)
```

- The **claim** comes after the colon. Here it has two parts joined by `and`:
  נגע is a rearrangement of ענג, and the two words have the same ordinary value.
- The **proof** comes after `by`. `split` says "take the two parts in turn". For
  the first part it hands over a *witness*, the ordering 2, 3, 1. For the second
  it says `decide`: just calculate.
- The **checker** applies the ordering to ענג, gets נגע, and compares. Then it
  computes 123 and 123, and compares. Both hold, so the theorem is proved.

```
$ remez check theorems/chart.kab
$ remez prove 'permutation(ענג, נגע)' --by 'witness([2, 3, 1])'
$ remez eval 'hechrachi(atbash(נגע))'
```

`check` reads files (or every `.kab` file in a folder) and exits with status 1
if anything is not proved. `prove` checks one claim typed on the command line.
`eval` shows the value of a term. `--explain` on `check` prints how each theorem
was established.

## Reading a proof in plain words

Not everyone who should be able to follow a proof will learn the notation.
Add `--readable` to `prove`, `check`, `solve` or `link` and the result is
retold in plain English: what is claimed, how each side is worked out step by
step, what the proof points to, and what the result depends on.

```
$ remez prove 'hechrachi(finals(atbash("בינה מלאכותית"))) = hechrachi(מלאך)' --readable
PROVED

The claim is that the ordinary value of the last letters of the words of “בינה מלאכותית” under Atbash equals the ordinary value of מלאך.

The left side:
  1. Start with “בינה מלאכותית”.
  2. Apply Atbash (the first letter of the alphabet exchanges with the last, the second with the next-to-last, and so on): “שמטץ יכתלפאמא”.
  3. Take the last letter of each word: צא.
  4. Add up the ordinary values of the letters: 90 + 1 = 91.
The right side:
  1. Start with מלאך.
  2. Add up the ordinary values of the letters: 40 + 30 + 1 + 20 = 91.
Both sides come to 91, so the claim holds.

This result depends on:
  - the atbash table: את בש גר דק הצ ופ זע חס טנ ימ כל
  - final letters ך ם ן ף ץ: counted as 20, 40, 50, 80, 90 (the usual default, not stated in the claim)
```

A witness is told as what the proof points to ("take the letters in the order
2nd, 3rd, 1st: that gives נ, ג, ע, which spells נגע"; "it is word 9 of Genesis
17:5"). A claim about everything, or about an absence, is told as the checker
having looked at every case. A claim that is refused is told with the two sides
worked out, so it is plain where they part ways.

Three levels of detail are therefore available for any theorem:

| Option | Shows |
|---|---|
| (none) | The claim in notation, the verdict, and what it rests on |
| `--explain` | The formal steps: each rule applied and each value compared |
| `--readable` | The same, in plain English |

The plain-English account is a convenience for readers and is not part of the
kernel ([narration.py](../src/remez/narration.py)). It only describes a
certificate the kernel has already issued, and it recomputes every value it
shows with the kernel's own evaluator, so it cannot say something different
from what was checked. From Python it is `remez.readable(certificate)`.

## Writing claims

A **term** stands for a value.

| Write | Meaning |
|---|---|
| `חסד` | A Hebrew word, consonants only |
| `"אל מלך נאמן"` | Several words. Inside the quotes, `/` starts a new verse |
| `torah("Exodus 14:19-21")` | A place in the Torah, by the same references the tools take |
| `72` | A number |
| `[2, 3, 1]` | A list |
| `atbash(x)`, `shemi(x, milui=yod)` | A function; settings are written `name=value` |
| `a + b`, `a - b`, `a * b` | Arithmetic on numbers |
| `1..22` | The numbers 1 to 22, as a list |
| `pointed("אִבָ")`, `pointed_torah("Genesis 1:1")`, `vocalize(אב, vowels=[hiriq, qamats])` | Text with its vowels; see [vowels.md](vowels.md) |

A plain Hebrew literal is consonants only. Typed with vowel signs it is
rejected, so that vowels are never dropped without your knowing.

A **proposition** is a claim about values, true or false.

| Write | Meaning |
|---|---|
| `s = t`, `s != t` | Two texts spelled alike, or two equal numbers |
| `m < n`, `<=`, `>`, `>=` | Comparison of numbers |
| `P and Q`, `P or Q`, `not P` | The usual connectives. `∧ ∨ ¬` also work |
| `exists x in LIST, P` | P holds for at least one member of the list |
| `forall x in LIST, P` | P holds for every member |
| `permutation(a, b)` | The letters of b are the letters of a in another order |
| `occurs(w, x)` | The word w is one of the words of x |
| `mishkal(a, b)` | Equal ordinary value and equal length (חלק המשקל) |

Lists to quantify over: a range `a..b`, a written list `[אמן, סוכה]`,
`words(x)`, `verses(x)`, `orders(n)` (every ordering of n positions),
`vowel_patterns(n, set=five)` (every way of vocalizing n letters),
`reckonings` (the nine by name), `tables` (the named alphabets) and
`vowel_signs` (the twelve by name).

A file may also name a term for reuse: `def sea := torah("Exodus 14:19-21")`.
Comments start with `--`.

`remez definitions` lists every function with its settings. The functions
have the names of the tools without the family prefix: the tool
`temurah_atbash` is the function `atbash`, `gematria_hechrachi` is `hechrachi`,
`notarikon_initials` is `initials`. A few differ: `dilug_letters` is `skip`,
`temurah_custom` is `substitute`, `temurah_shem_72` is `shem_72`.

## Proofs

There are four rules for proving a claim from scratch. Each fits one shape of
claim. (Three more cite a theorem already proved; see
[Lemmas](#lemmas-building-on-earlier-theorems) below.)

| Proof | Fits | The checker |
|---|---|---|
| `decide` | any claim | evaluates the claim; it must come out true |
| `split(p₁, …, pₙ)` | `P₁ and … and Pₙ` | checks that each pᵢ proves Pᵢ |
| `case(i, p)` | `P₁ or … or Pₙ` | checks that p proves Pᵢ |
| `witness(t, p)` | `exists x in LIST, P` | checks that t is in the list and that p proves P for x = t |

A theorem with no `by` is proved by `decide`, and `witness(t)` means
`witness(t, decide)`. A named claim such as `permutation(a, b)` is unfolded to
its definition first, and the proof is checked against that:

| Named claim | Unfolds to | Its witness |
|---|---|---|
| `permutation(a, b)` | `exists order in orders(length(a)), rearrange(join(a), order=order) = join(b)` | the ordering |
| `occurs(w, x)` | `exists place in 1..word_count(x), word(x, place) = w` | the word's position |
| `mishkal(a, b)` | `hechrachi(a) = hechrachi(b) and length(a) = length(b)` | none; `split` or `decide` |

### Why give a witness when `decide` would do?

Every claim here is about finitely many things, so in principle `decide` could
settle all of them by trying every possibility. A witness is still worth giving
for two reasons. It turns a search into a single check: nine letters have
362,880 orderings, and `decide` refuses to try them all, but checking one
ordering is instant. And it states *how* the claim is true. A proof that says
"the word is at position 9 of Genesis 17:5" tells a reader more than "yes".

Some claims have no witness. `not occurs(ענג, torah("Torah"))` says a word is
absent, and the only way to show that is to look at every word, which `decide`
does.

## Lemmas: building on earlier theorems

A theorem may cite one that was checked before it. The earlier theorem is then
a *lemma*: it is used, not worked out again.

```
theorem absent : not occurs(ענג, torah("Torah"))           -- looks at all 79,982 words

theorem only_rearranged :
    permutation(ענג, נגע) and not occurs(ענג, torah("Torah"))
by split(witness([2, 3, 1]), absent)                        -- cites it: no second look
```

| Proof | When it applies |
|---|---|
| `name` | The claim is, word for word, the statement of the earlier theorem `name` |
| `part(name, i)` | `name` states `P₁ and … and Pₙ`, and the claim is Pᵢ |
| `instance(name, t)` | `name` states `forall x in LIST, P`; t is in the list; the claim is P with t written for x |

A citation can stand anywhere a proof can: on its own, inside `split`, after a
`witness`.

### What keeps a citation sound

- **Only a theorem the kernel proved in this run can be cited.** One that
  failed cannot, and nothing is taken on trust from an earlier run or from a
  file on disk.
- **Only an earlier theorem.** A theorem cannot cite itself or one that comes
  after it, so nothing can be used to prove itself.
- **The match is by exact spelling.** The claim must be the lemma's statement
  in the kernel's canonical spelling. Every `def` is written out first, on both
  sides, so a name that means different things in two files cannot cause a false
  match. There is never a judgement to make about whether two claims "mean the
  same".
- **What a lemma rests on is inherited.** A theorem that cites a lemma rests on
  everything the lemma rests on, and its certificate lists the lemmas it cited.

Because matching is by spelling, state a lemma in the form you will want to
cite. `hechrachi(חסד) = 72` and `72 = hechrachi(חסד)` are different statements.

### Importing other files

`import` brings in another file's theorems. They are cited with the file's name
as a prefix:

```
import "chart.kab"
import "old/names.kab" as names

theorem delight_rearranges : permutation(ענג, נגע)
by part(chart.delight_affliction, 1)
```

- An imported file is checked in full, along with whatever it imports. Each
  file is checked once per run however many others import it.
- Only what a file imports directly can be cited. If B imports A, importing B
  does not bring in A's theorems.
- Imports cannot go round in a circle.
- An import is looked for beside the file that asks for it, then in each
  library folder: those given with `--library DIR`, then those named in
  `$REMEZ_LIBRARY`, then (for an import written `"masorah/…"`) in the shared
  library of that name. The `.kab` ending may be left off.
- A numbered file is cited by its label: `import "0007-israel-rearranged"`
  gives `israel_rearranged.theorem_name`.

On the command line, `remez prove` takes `--import FILE` so that a one-off
proof can cite a file's theorems:

```bash
remez prove 'permutation(ענג, נגע)' --by 'part(chart.delight_affliction, 1)' --import theorems/chart.kab
```

[theorems/lemmas.kab](../theorems/lemmas.kab) shows each rule in use.

### Libraries

A folder of theorem files that import one another is a library. Checking the
folder checks all of it, and `--out` writes one record of everything proved:

```bash
remez check theorems/ --out certificates.json
```

The library that everyone shares is
[masorah](https://github.com/timhwang/masorah). `remez library sync` downloads
its signed copy and verifies it, and an import that begins with its name is
looked up there: `import "masorah/0001-israel-rearranged"`. Contributing to it
is `remez submit`. See [library.md](library.md).

To use any other folder of theorem files, download it and either put your
files beside it or point `$REMEZ_LIBRARY` at it. Your own check re-proves everything
you import, so a downloaded library is trusted exactly as far as this kernel
verifies it on your machine, with your copy of the text.

### What lemmas do and do not add

Every claim in this language can be decided by computing it, so a lemma never
proves anything that could not be proved without it. What lemmas add is
economy (an expensive fact is established once), structure (a proof can say "by
this earlier result"), and a way for results to accumulate and be shared.

A lemma here is always about particular things, or about every member of a
finite list. A statement about *all possible words*, such as "Atbash applied
twice returns any word", cannot be stated, because there is no finite list to
check it over.

## What a result rests on

Every checked theorem reports what it depends on that could have been
otherwise. A claim about letters and their values alone rests on nothing:

```
✓ delight_affliction
    rests on: nothing beyond the letters and their values
```

A claim that spells out letter names rests on how they are spelled:

```
$ remez prove 'shemi(יהוה) = hechrachi(אדם)'
✓ claim
    shemi(יהוה) = hechrachi(אדם)
    ← evaluated: 45 = 45
    rests on:
      letter names  ה = הא, ו = ואו, י = יוד
      convention    final letters ך ם ן ף ץ: counted as 20, 40, 50, 80, 90  (default)
      convention    milui, the filling of he and vav: alef  (default)
```

With another filling the left side is 72, 63 or 52 and the claim is false.
With final mem counted as 600 the right side is 605. The report says so.

| Kind | Reported when | Example |
|---|---|---|
| text | a Torah reference is read | `Exodus: UXLC 2.6, build 27.7, sha256 e52706c3…` |
| alphabet | a substitution table is used | `atbash: את בש גר דק …` |
| letter name | a letter is spelled out | `ה = הא` |
| number word | a number is written in words | `10 = עשרה` |
| vowel set | a set of vowel signs is used | `five = hiriq, shuruq, tsere, holam, qamats` |
| convention | a choice affects the result | `milui: alef (default)` |

A convention is marked `(stated)` when the claim spells it out
(`shemi(x, milui=alef)`) and `(default)` when the claim was silent and the
kernel's default applied. Dependencies are recorded at the moment they matter,
so they are exact: the final-letter convention appears only if a final letter
was actually valued, and the filling of he and vav only if a he or vav was
actually spelled out.

## The kernel, and what is trusted

A proof checker is only as good as the code that checks. The kernel is kept
small and separate so that it can be read.

| Trusted | What it holds |
|---|---|
| [kernel/terms.py](../src/remez/kernel/terms.py) | The language of claims and proofs, as data |
| [kernel/definitions.py](../src/remez/kernel/definitions.py) | What each operation *is*, from letters, values and positions |
| [kernel/checker.py](../src/remez/kernel/checker.py) | Evaluating claims, the proof rules, citing lemmas, recording dependencies |
| [hebrew.py](../src/remez/hebrew.py), [corpus.py](../src/remez/corpus.py), [text.py](../src/remez/text.py) | The alphabet and letter values; loading the Torah and reading references |
| [data/](../src/remez/data/) | The Torah, the alphabet tables, the spellings, the vowel signs |

That is about 2,050 lines including comments. Everything else is **not**
trusted: the 52 tools, the prover, the sessions, the command line, the agent
interface, and the parser. If a tool has a bug, the worst that happens is that it suggests a
claim the kernel then refuses.

Three things keep this honest:

- **The kernel has its own definitions.** It does not call the tools. Atbash is
  defined once in `definitions.py` for the kernel and once in `temurah.py` for
  the tool. The tests run both over the Torah and require them to agree, so each
  implementation checks the other.
- **The kernel cannot reach the tools.** A test reads the kernel's imports and
  fails if it depends on anything outside the table above. Another runs a proof
  in a fresh process and confirms that no tool code was loaded.
- **The parser is outside the kernel.** The kernel checks data, not text. Every
  certificate carries the claim written back out in the kernel's own canonical
  spelling, so you can confirm that what was checked is what you meant.

Two rules govern the definitions. **Results are written one way**: a text
produced by a 22-letter operation has final shapes at word ends and nowhere
else, and equality of texts is equality of spelling. So `atbash(יהוה) = מצפץ`
is true and `atbash(יהוה) = מצפצ` is false, and the checker says the two differ
only in the shape of a final letter. (אי״ק בכ״ר is the exception: its final
shapes are letters of their own, read and written as spelled.) **Choices are
declared**: wherever a definition depends on something that could have been
otherwise, it records it.

## When a theorem is not proved

| Outcome | Meaning | Example |
|---|---|---|
| `false` | The claim, or the part the proof pointed at, does not hold | `hechrachi(חסד) = 73`: "the left side is 72, the right side is 73" |
| `proof does not fit` | The proof is the wrong shape for the claim | `split(…)` offered for a claim with no `and` |
| `not well formed` | The claim cannot be evaluated | an unknown function, a text compared with a number, a verse that does not exist |

A theorem may also be refused as *too much work to decide*. Each theorem has a
budget of 500,000 steps (function calls plus candidates tried). That is enough
to look at every word of the Torah, and not enough to try every ordering of
nine letters. Give a witness, narrow the claim, or raise `--budget`.

## Certificates

`remez check --out FILE` and `remez prove --json` write the outcome as
JSON. A certificate holds the theorem's name, the statement in canonical
spelling with its SHA-256, the proof, whether it was proved, the reason if not,
everything it rests on, the lemmas it cited, the step-by-step explanation, the
work done, and the kernel version.

## From Python, and for programs that write proofs

```python
import remez

certificate = remez.prove("permutation(ענג, נגע)", by="witness([2, 3, 1])")
certificate.proved          # True
certificate.assumptions     # []
certificate.to_json()

remez.check_file("theorems/chart.kab")        # a list of certificates
remez.evaluate("hechrachi(atbash(נגע))")      # (216, [what it rests on])
remez.proving.vocabulary()                    # every function, setting, named claim and proof rule
```

This repository has its own search program, the prover ([prover.md](prover.md)),
which finds witnesses, fills holes in a goal, and looks for chains of moves. It
uses nothing but what is described here. Any other program that searches for
proofs has the same two ways in. It can write the text
notation above. Or it can build the kernel's data directly and skip the parser:

```python
from remez.kernel import Call, Compare, Decide, ListOf, Literal, Predicate, Text, Theorem, Witness, check_theorem

word = lambda letters: Literal(Text(((letters,),)))
theorem = Theorem("found", Predicate("permutation", (word("ענג"), word("נגע"))),
                  Witness(ListOf((Literal(2), Literal(3), Literal(1))), Decide()))
check_theorem(theorem).proved
```

`remez definitions --json` gives the same vocabulary to a program in another
language, and `remez.kernel.show` writes any claim or proof back as text.
The search can be as elaborate and as unreliable as it likes, since the kernel
checks whatever it produces.

## What the language does not cover yet

- **Vowels as sounds.** A vowel is a written sign ([vowels.md](vowels.md)), so
  the two readings of sheva or of qamats cannot be told apart.
- **Vowels under consonant operations.** Substitutions, permutations and
  reckonings refuse vocalized text, since no rule says where the vowels go.
- **Interpretive premises.** "The leading letter names the sefirah" is not a
  computation. The kernel has no way yet to declare such a premise and track
  which theorems use it.
- **Lemmas about all possible words.** A theorem can be cited, but only for
  particular things or the members of a finite list.
- **Custom number-word spellings.** Letter names can be overridden with
  `names=`, number words cannot.
- **Static types.** A claim that compares a text with a number is caught when
  it is evaluated, not before.
