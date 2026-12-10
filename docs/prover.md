# The prover: searching for proofs

The kernel checks a proof you give it. The prover finds one. You state a goal,
possibly with blanks in it, and the prover searches for a way to make it true,
then hands the result to the kernel.

Code: [prover/](../src/remez/prover/). Commands: `remez solve`, `remez link`.

**Nothing the prover says is trusted.** It can be clever, incomplete, or wrong.
Every result it returns is a complete theorem with a proof, and has already
been checked by the kernel; a result the kernel refuses is never shown. The
kernel does not import the prover.

It does three things.

## 1. Finds witnesses

Give it a complete claim and it builds the proof, computing each witness
directly where the kernel's `decide` would try every possibility.

```
$ remez solve 'permutation(אבגדהוזחטי, יטחזוהדגבא)'
1. permutation(אבגדהוזחטי, יטחזוהדגבא)
   by witness([10, 9, 8, 7, 6, 5, 4, 3, 2, 1], decide)
```

Ten letters have 3,628,800 orderings, which is more than `remez prove` will
try. The prover finds the ordering by matching letters, and the kernel then has
one ordering to check.

## 2. Fills holes

A goal may contain holes, written `?name`, where something is to be found.

```
$ remez solve 'hechrachi(?x) = 248 and occurs(?x, torah("Torah"))'
20 found (showing 10). words were drawn from the 12,829 distinct words of Torah.

1. ?x = אברהם
   hechrachi(אברהם) = 248 and occurs(אברהם, torah("Torah"))
   by split(decide, witness(5177, decide))
   אברהם: 116 occurrences, first at Genesis 17:5 word 9
```

A hole can stand for three kinds of thing:

| A hole for | Example goal | Result |
|---|---|---|
| a value: a word or a number | `atbash(?x) = מצפץ` | `?x = יהוה` |
| | `hechrachi(אברהם) = ?n` | `?n = 248` |
| a setting of a function | `wheel(אב, offset=?k) = תש` | `?k = 21` |
| | `shemi(יהוה, milui=?m) = 72` | `?m = yod` |
| | `rearrange(ענג, order=?o) = נגע` | `?o = [2, 3, 1]` |
| a function | `?f(יהוה) = מצפץ` | `?f = atbash` |
| | `?g(?f(ענג)) = 216` | `?f = atbash`, `?g = hechrachi`, and others |

The same hole may appear more than once and means the same thing each time:
`?f(ענג) = ?f(נגע)` asks for one reckoning under which the two agree.

### How a hole gets filled

The prover tries four methods, in this order:

| Method | When | Example |
|---|---|---|
| **Directly** | The hole stands alone on one side of `=` | `hechrachi(אברהם) = ?n`: evaluate the other side |
| **Backwards** | The hole is wrapped only in operations that can be undone | `avgad(atbash(?x)) = שגת`: undo the shift, then the Atbash |
| **By lookup** | The hole is inside an operation that cannot be undone | `hechrachi(?x) = 248`: a table of every word's value, built once |
| **By trying** | A setting with few possible values, or a function | `wheel(אב, offset=?k) = תש`: 22 offsets |

Substitutions, reversal and rearrangement can be undone. Gematria, notarikon
and skips cannot: many texts give the same number or the same initials.

Three settings are computed and not tried one by one: the `order` of a
rearrangement (by matching letters), the `vowels` of a vocalization (read off
the target), and the `start` and `step` of a skip (by scanning for the word at
equal intervals, up to a step of 200).

### The pool

A hole that stands for a word needs somewhere to draw candidates from. That is
the *pool*: the distinct words of the text named in `occurs(?x, …)` if the goal
has one, and otherwise the whole Torah (12,829 distinct words). `--pool REF`
changes the default. Results are listed with the most frequent word first.

A hole filled backwards is not limited to the pool. `atbash(?x) = מצפץ` has
exactly one answer whether or not it is a word of the Torah.

## 3. Finds links

`remez link A B` asks how one text is connected to another, or to a number.

```
$ remez link ענג גבורה --max-shared 50
1. cost 5   hechrachi(atbash(ענג)) = hechrachi(גבורה)
   by decide
   atbash; then the same value under hechrachi
   shared by 34 of 12,829 words
```

From the first text the search applies every move it knows, then every move to
each result, up to `--depth` moves (default 2, at most 3). Each text reached is
compared with the target in three ways:

| Relation | Stated as |
|---|---|
| the same text | `chain(A) = B` |
| the same letters in another order | `permutation(chain(A), B)` |
| the same value under a reckoning | `reckoning(chain(A)) = reckoning(B)`, or `mishkal(…)` when the lengths also agree |

There are 67 moves from text to text and 19 ways of taking a value, so two
moves reach about a thousand texts and make some fifteen thousand comparisons.
The search reports both numbers.

### Cost

Every link has a cost, and cheaper links are listed first. The costs follow the
Ramak's ranking of the families: permutation keeps the original letters and
ranks highest, so it is cheapest; substitution next; numerical equivalence last.
A move that needs a setting chosen for it costs one more.

| Step | Cost |
|---|---|
| The same text | 0 |
| The same letters in another order | 1 |
| A named alphabet (Atbash, Albam, …), a one-letter shift, a reversal | 2 |
| A wheel setting, a longer shift, a column exchange | 3 |
| The same value under a reckoning with its default settings | 3 |
| A reckoning with a setting changed (`sofit`, another filling, …) | 4 |
| Letter names, initials, endings, interiors | 3 |

These are defaults, set in [moves.py](../src/remez/prover/moves.py). They
are a judgement about what counts as a strong connection, and you should
change them if yours differs.

### Base rate

With this many moves, almost any two words are connected somehow. So every link
carries its base rate: **how many words of the pool stand in exactly the same
relation.**

```
$ remez link שלום משה
1. cost 6   katan(albam(שלום), mode=letters) = katan(משה, mode=letters)
   shared by 537 of 12,829 words — common (4% of them), so weak evidence
```

A relation shared by more than 1% of the pool is marked common. At equal cost
the rarer relation is listed first, and `--max-shared N` drops links that more
than N words share.

The base rate answers one question: how special is this relation? It is not a
test of significance. The search also made thousands of comparisons to find the
link, and the more it tries the more it will find by chance. That count is
reported at the top of every search for the same reason.

### Narrowing a search

| Option | Effect |
|---|---|
| `--depth N` | At most N moves in a chain (0 to 3) |
| `--families LIST` | Only these families: `tzeruf`, `temurah`, `gematria`, `notarikon`. `--families temurah` allows substitutions only, so only links ending in the same text |
| `--max-shared N` | Drop links whose relation more than N words share |
| `--pool REF` | Count base rates among the words of this text |

Links that only repeat a cheaper one are left out: a reversal before a
reckoning (the letters are the same), a reckoning that follows from the
ordinary totals being equal, a final-letter reckoning where there are no final
letters.

## Keeping what is found

`--out FILE` writes the results as a theorem file, with the cost and base rate
of each as comments. The file stands on its own: `remez check FILE` verifies
it with the kernel alone, with no part of the prover involved.

```bash
remez link אברהם במדבר --out found.kab
remez check found.kab
```

`--readable` retells each result in plain English, step by step, for readers
who do not know the notation (see [proofs.md](proofs.md#reading-a-proof-in-plain-words)).
`--explain` prints the kernel's formal report, and `--json` gives everything as
data.

## From Python, and for an agent

```python
import remez

search = remez.solve('hechrachi(?x) = 248 and occurs(?x, torah("Torah"))')
search.total                      # 20
first = search.found[0]
first.statement, first.proof      # the completed claim and its proof, as text
first.filled                      # {'?x': 'אברהם'}
first.certificate.proved          # True: the kernel's verdict

links = remez.link("ענג", "גבורה", depth=2, max_shared=50)
links.found[0].cost, links.found[0].shared_by, links.found[0].pool_size     # (5, 34, 12829)

remez.find_proof(remez.language.parse_proposition("permutation(ענג, נגע)"))   # a proof, or None
```

An agent gets `prover_solve` and `prover_link` beside the kernel tools. A good
division of labour is for the agent to propose which goals are worth trying,
the prover to find the witnesses, and the kernel to judge.

## What the prover cannot do

- **Holes in arithmetic, lists of rows, or directions.** `substitute(אב, rows=?r) = בא`
  is refused with a message, and so is a hole used both as a function and as a value.
- **Phrases.** A word hole is filled with single words. "Some run of three
  words worth 248" cannot be asked yet.
- **Moves on the target.** A link applies moves to the first text only. To
  search from the other end, swap the two.
- **Chains longer than three moves**, and chains through vocalized text.
- **Lemmas.** The prover builds every proof from scratch and never cites an
  earlier theorem. To build on what it finds, save the results with `--out` and
  import that file in your own theorems
  (see [proofs.md](proofs.md#lemmas-building-on-earlier-theorems)).
- **Completeness.** If the prover finds nothing, that is not a proof that
  nothing exists. Only a claim such as `not occurs(…)`, decided by the kernel,
  establishes an absence.

## Adding to it

- **A new move for chain search**: add a `Move` to `text_moves()` or
  `reckonings()` in [moves.py](../src/remez/prover/moves.py), with its family
  and cost. If it can be undone, add it to `inverse()` so holes inside it can be
  filled backwards. A test checks that every move said to be undoable really is.
- **A new directly computed setting**: add a case to `_solve_setting` in
  [solve.py](../src/remez/prover/solve.py).
- **A new relation between the two ends of a link**: add it where the reached
  texts are compared in [link.py](../src/remez/prover/link.py), with a cost
  and a way of counting its base rate.

A mistake in any of these can make the prover slower or make it miss a proof.
It cannot make it report a false one.
