# Remez

The Hebrew Torah, the letter operations of R. Moshe Cordovero (the Ramak) as
tools, a small kernel that checks formal claims about them, a prover that
searches for proofs, and the commands for sharing what is proved through
[masorah](https://github.com/timhwang/masorah), a signed library of checked
theorems.

```bash
pip install remez
```

Remez is on [PyPI](https://pypi.org/project/remez/). Its companion
[drash](https://github.com/timhwang/drash), which has an AI model propose
theorems for remez to prove, is there too: `pip install drash`. What has been
proved so far can be read at [masorah.dev](https://masorah.dev).

*Remez* (רמז, "hint") is the second of the four traditional levels of reading
the Torah: the level of allusion, where a word points beyond itself through its
letters and its number. It is the traditional home of gematria and notarikon,
which is what this library computes.

In *Pardes Rimmonim*, Gate 30 (שער הצירוף), the Ramak sorts the mechanical ways
of working on Hebrew letters into families:

| Family | What changes | Example |
|---|---|---|
| **Tzeruf** צירוף | The order of the letters, or their vowels | ענג (delight) → נגע (affliction) |
| **Temurah** תמורה | Each letter is exchanged for another by a table | יהוה → מצפץ under Atbash |
| **Gematria** גימטריא | A spelling becomes a number, by nine reckonings | חסד → 72 |
| **Notarikon and skips** נוטריקון ודילוג | Letters are picked out by position | אל מלך נאמן → אמן |

This repository lets you do five things with them:

| | What it is for | How |
|---|---|---|
| **Explore** | Run the moves, alone or in sequence, on the whole Torah or any part | 52 tools: `remez run`, `remez pipe` |
| **Prove** | State that something is true and have it checked | A claim language and a kernel: `remez prove`, `remez check` |
| **Search** | Find what makes a claim true, or what connects two texts | A prover: `remez solve`, `remez link` |
| **Share** | Cite what others have proved, and contribute what you prove | The masorah library: `remez library`, `remez submit` |
| **Keep notes** | Record an exploration so it can be traced and repeated | Sessions: `remez session` |

One line runs through all of it. The tools and the prover are for finding
things, and nothing they report is taken as established. A result counts as
proved only when it has been stated as a claim and the kernel has checked it.
Proved theorems can then be cited in later proofs, so results accumulate into a
library. The code computes letter operations; what an operation means is the
Ramak's exposition, and stays outside the code.

## Try it

Python 3.10 or later, and nothing else.

```bash
pip install remez
```

That gives you the `remez` command. To work on remez itself, clone this
repository and install it in place:

```bash
python3 -m venv .venv && .venv/bin/pip install -e .
```

That puts the `remez` command in `.venv/bin`. (To skip installing, use
`PYTHONPATH=src python3 -m remez` wherever `remez` appears below.)

Explore:

```bash
remez tools                                       # the 52 tools, by family
remez text "Genesis 1:1-3" --pointed              # read the Torah
remez run temurah_atbash --text יהוה              # מצפץ
remez run gematria_hechrachi --ref "Genesis 1:1"  # 2701
remez run temurah_shem_72                         # the 72 triplets from Exodus 14:19-21
remez run gematria_find --ref Torah like=אברהם    # every word in the Torah worth 248
```

Prove:

```bash
remez prove 'hechrachi(ענג) = hechrachi(נגע)'                 # proved: 123 = 123
remez prove 'permutation(ענג, נגע)' --by 'witness([2, 3, 1])'  # proved, by the ordering given
remez prove 'hechrachi(חסד) = 73'                             # refused: the left side is 72
remez prove 'vowels(word(pointed_torah("Genesis 1:1"), 1)) = [sheva, tsere, none, hiriq, none, none]'
remez check theorems/                                         # the Ramak's chart and more, as 63 checked theorems
```

Search:

```bash
remez solve 'hechrachi(?x) = 248 and occurs(?x, torah("Torah"))'   # which words? 20 of them
remez solve '?f(יהוה) = מצפץ'                                      # which move? atbash
remez link ענג נגע                                                 # how are these two connected?
remez link ענג גבורה --max-shared 50                               # …keeping only the rarer connections
```

Share:

```bash
remez library sync                                    # download the signed masorah library and verify it
remez library list --search ישראל                     # what has already been proved about a word
remez submit found.kab --title "What it shows"        # contribute a theorem file
```

## How it works

### Exploring

**1. Text is a passage.** A passage is lines of words, each line knowing its
reference (`Genesis 1:1`). It comes from one of three places: a Torah
reference, Hebrew you type, or the output of an earlier step. Vowels and
cantillation are stripped on the way in, so tools see consonants only.

**2. A tool does one move.** It takes a passage and some parameters and returns
either new *text* (another passage) or *data* (numbers, lists, tables). Tools
are pure functions: the same input always gives the same output.

**3. Tools chain.** Because a text tool returns a passage, another tool can
take it. Word and verse boundaries survive each step, so the first letters of
each word can still be taken after a substitution. A data tool ends a chain.

```mermaid
flowchart LR
    T[("Torah text")] -- "reference" --> P["passage"]
    H["typed Hebrew"] --> P
    P --> A{{"tool"}}
    A -- "text" --> P2["passage"]
    P2 --> B{{"next tool"}}
    B -- "data" --> D["numbers, lists, tables"]
    A -. "noted" .-> L[("session notebook")]
    B -. "noted" .-> L
```

Every tool is declared once, in a catalogue. The command line, the Python API,
the agent interface and the session log are all generated from that catalogue,
so a tool added in one place appears in all of them.

### Proving

**4. A theorem is a claim plus evidence.**

```
theorem delight_affliction :
    permutation(ענג, נגע) and hechrachi(ענג) = hechrachi(נגע)
by split(witness([2, 3, 1]), decide)
```

The claim says two things: נגע is a rearrangement of ענג, and the two words
have the same value. The proof takes the two parts in turn. For the first it
hands over a *witness*, the ordering 2, 3, 1. For the second it says `decide`:
just calculate.

A proved theorem can also be cited by name in a later proof, so results build on
one another and a folder of theorem files becomes a library.

**5. The kernel checks it.** It applies the ordering to ענג, gets נגע, and
compares; then it computes 123 and 123, and compares. The kernel is a small,
separate piece of code with its own definition of every operation. It never
calls the tools, so a bug in a tool cannot make a false claim pass. Finding a
proof can be hard and can be done by anything: a person, a tool, a search
program. Checking one is simple, and only the kernel does it.

**6. Every result says what it rests on.** A claim about letters and their
values rests on nothing else. A claim that spells out letter names rests on
how they are spelled, and the kernel reports it:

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

Add `--readable` and the same result is retold in plain English, for readers
who do not know the notation:

```
$ remez prove 'hechrachi(atbash(ענג)) = hechrachi(גבורה)' --readable
PROVED

The claim is that the ordinary value of ענג under Atbash equals the ordinary value of גבורה.

The left side:
  1. Start with ענג.
  2. Apply Atbash (the first letter of the alphabet exchanges with the last, the second with the next-to-last, and so on): זטר.
  3. Add up the ordinary values of the letters: 7 + 9 + 200 = 216.
The right side:
  1. Start with גבורה.
  2. Add up the ordinary values of the letters: 3 + 2 + 6 + 200 + 5 = 216.
Both sides come to 216, so the claim holds.

This result depends on:
  - the atbash table: את בש גר דק הצ ופ זע חס טנ ימ כל
```

Spell the letters another way and the claim is false. The report says exactly
which choices the result depends on, and whether the claim stated them or left
them to the default.

```mermaid
flowchart LR
    C["claim"] --> K{{"kernel"}}
    E["proof: decide, split, case, witness, or an earlier theorem"] --> K
    K -- "accepted" --> R["proved, and what it rests on"]
    K -- "refused" --> X["not proved, and why"]
    S["tools, people, search programs"] -. "suggest" .-> C
    S -. "suggest" .-> E
```

### Searching

**7. A goal is a claim with blanks.** Write `?x` where something is to be
found: a word, a number, a setting, even the function itself. The prover fills
the blanks and returns a complete theorem with its proof.

```
$ remez solve 'hechrachi(?x) = 248 and occurs(?x, torah("Torah"))'
20 found (showing 10). words were drawn from the 12,829 distinct words of Torah.

1. ?x = אברהם
   hechrachi(אברהם) = 248 and occurs(אברהם, torah("Torah"))
   by split(decide, witness(5177, decide))
   אברהם: 116 occurrences, first at Genesis 17:5 word 9
```

It works backwards where an operation can be undone (`atbash(?x) = מצפץ`),
looks answers up in a table where it cannot (`hechrachi(?x) = 248`), and tries
each possibility where there are few (`wheel(אב, offset=?k) = תש`).

**8. A link is a chain of moves, with a cost and a base rate.** `remez link`
applies every move to the first text, to a small depth, and reports each way
the result matches the second. With this many moves almost any two words are
connected somehow, so every link says how cheap it is and how many other words
stand in the same relation:

```
$ remez link ענג גבורה --max-shared 50
1. cost 5   hechrachi(atbash(ענג)) = hechrachi(גבורה)
   by decide
   atbash; then the same value under hechrachi
   shared by 34 of 12,829 words
```

**9. The prover is not trusted.** Everything it returns has already been
checked by the kernel, and a result the kernel refuses is never shown. If the
prover has a bug, it misses a proof or wastes time; it cannot pass a false one.

### Sharing

**10. Proved theorems go on a common shelf.**
[Masorah](https://github.com/timhwang/masorah) is a separate repository that
holds theorem files from everyone who contributes. `remez submit` sends a file
there; the library's automated check runs this kernel on it, and merges it only
if every theorem is proved. After each merge the library proves everything
again and signs a list of what it holds. `remez library sync` downloads that
signed copy and verifies it, and from then on any theorem file can cite an
entry by importing it. What you import is still proved again by the kernel on
your machine.

### Keeping notes

**11. A session is a notebook.** Run inside a session, every tool step is logged
with its input, parameters and a hash of its output, so an exploration can be
traced back to the source text and replayed. A session records what was run.
It proves nothing: its notes and conclusion are free text that nothing checks.

### Follow one command through the code

```bash
remez run temurah_atbash --ref "Genesis 1:1"
```

| Step | Where | What happens |
|---|---|---|
| 1 | [cli.py](src/remez/cli.py) `cmd_run` | Reads the arguments and finds the active session, if any |
| 2 | [runner.py](src/remez/runner.py) `resolve_input` | Decides where the text comes from: here, a reference |
| 3 | [corpus.py](src/remez/corpus.py) `Torah.select` | Parses `Genesis 1:1`, reads the verse, strips it to consonants, returns a passage |
| 4 | [registry.py](src/remez/registry.py) `call` | Finds `temurah_atbash` in the catalogue, checks the parameters, fills in defaults |
| 5 | [temurah.py](src/remez/temurah.py) | Builds the letter table from the Atbash rows in [alphabets.json](src/remez/data/alphabets.json) and maps every word |
| 6 | [registry.py](src/remez/registry.py) `Result` | Wraps the new passage with a summary and a hash |
| 7 | [session.py](src/remez/session.py) `Session.run` | If a session is active: stores the output and appends a log entry |
| 8 | [cli.py](src/remez/cli.py) `show` | Prints `שגתבמא שגת …` |

### Follow one claim through the code

```bash
remez prove 'permutation(ענג, נגע)' --by 'witness([2, 3, 1])'
```

| Step | Where | What happens |
|---|---|---|
| 1 | [language.py](src/remez/language.py) | Reads the claim and the proof into the kernel's data. This is outside the kernel |
| 2 | [kernel/checker.py](src/remez/kernel/checker.py) `check` | Unfolds `permutation` to its definition: *there is an ordering that turns one into the other* |
| 3 | [kernel/checker.py](src/remez/kernel/checker.py) `check` | The proof is a witness and the claim begins `exists`, so the rule fits. Confirms 2, 3, 1 is an ordering of three positions |
| 4 | [kernel/definitions.py](src/remez/kernel/definitions.py) `rearrange` | Applies the ordering to ענג by the kernel's own definition, giving נגע |
| 5 | [kernel/checker.py](src/remez/kernel/checker.py) `decide` | Compares the two sides: נגע = נגע |
| 6 | [kernel/checker.py](src/remez/kernel/checker.py) `Certificate` | Records the outcome, the explanation, and what the result rests on |
| 7 | [proving.py](src/remez/proving.py) `describe` | Prints the report |

## Where to go next

| If you want to… | Go to |
|---|---|
| Write claims and proofs, or understand what the kernel trusts | [docs/proofs.md](docs/proofs.md) |
| Read a proof in plain English | [docs/proofs.md](docs/proofs.md#reading-a-proof-in-plain-words) |
| Search for proofs: holes, links, costs and base rates | [docs/prover.md](docs/prover.md) |
| Make claims about vowels, and see how signs map to names | [docs/vowels.md](docs/vowels.md) |
| Read the Ramak's chart as checked theorems | [theorems/chart.kab](theorems/chart.kab) |
| See theorems that cite other theorems | [theorems/lemmas.kab](theorems/lemmas.kab) |
| Use the shared library, contribute to it, or run your own | [docs/library.md](docs/library.md) |
| See claims that range over the whole Torah | [theorems/torah.kab](theorems/torah.kab) |
| See which tool performs which of the Ramak's moves | [docs/tools.md](docs/tools.md) |
| Know what was decided where the source is silent | [docs/choices.md](docs/choices.md) |
| Understand sessions and what `verify` checks | [docs/sessions.md](docs/sessions.md) |
| Know which edition of the Torah this is, and its letter counts | [SOURCE.md](src/remez/data/torah/SOURCE.md) |
| See exploring and proving used together | [examples/pilot.py](examples/pilot.py), and the notebook it wrote in [examples/sessions/](examples/sessions/) |
| See a long sequence kept in a file | [examples/recipe.json](examples/recipe.json) |

### A map of the code

The foundation, which everything rests on:

| File | What it holds |
|---|---|
| [hebrew.py](src/remez/hebrew.py) | The alphabet, final forms, ordinary letter values |
| [text.py](src/remez/text.py) | `Passage`: lines of words with references |
| [corpus.py](src/remez/corpus.py) | Loading the Torah; the reference grammar |
| [data/](src/remez/data/) | The Torah, one verse per line; the alphabet tables; the spellings of letter names and number words; the vowel signs; the shared libraries known by default, with their keys |

The kernel, which decides what is proved. It uses only the foundation:

| File | What it holds |
|---|---|
| [kernel/terms.py](src/remez/kernel/terms.py) | The language of claims and proofs, as data |
| [kernel/definitions.py](src/remez/kernel/definitions.py) | What each operation *is*. The mathematical content |
| [kernel/checker.py](src/remez/kernel/checker.py) | Evaluating claims, the proof rules, citing lemmas, recording what a result rests on |

Everything else, none of which the kernel depends on:

| File | What it holds |
|---|---|
| [registry.py](src/remez/registry.py) | The tool catalogue: `@tool`, parameter checking, `call`, `Result` |
| [notarikon.py](src/remez/notarikon.py) | The shortest tool family; read it to see what a tool looks like |
| [temurah.py](src/remez/temurah.py), [tzeruf.py](src/remez/tzeruf.py), [gematria.py](src/remez/gematria.py) | The other families: substitution, permutation, the nine reckonings |
| [runner.py](src/remez/runner.py) | Running one tool or a sequence |
| [session.py](src/remez/session.py) | The notebook: append, hash chain, lineage, verify, report |
| [language.py](src/remez/language.py) | Reading claims, proofs and goals written as text |
| [prover/](src/remez/prover/) | Searching for proofs: witnesses, holes, chains of moves. Uses the kernel; the kernel does not use it |
| [proving.py](src/remez/proving.py) | Stating a claim, calling the kernel, formatting the report |
| [narration.py](src/remez/narration.py) | Retelling a checked theorem in plain English (`--readable`) |
| [library.py](src/remez/library.py) | Shared libraries: syncing and verifying a signed copy, submitting, and the rules and manifest a library's own check uses. The kernel does not use it |
| [cli.py](src/remez/cli.py), [agent.py](src/remez/agent.py) | The two outer faces: the command line, and tool definitions for a model |

A good reading order: `hebrew.py`, then `kernel/terms.py`, `kernel/definitions.py`
and `kernel/checker.py` for the formal side; or `hebrew.py`, `text.py`,
`registry.py` and `notarikon.py` for the tools.

Outside the package: [theorems/](theorems/) holds the checked theorem files,
[scripts/build_corpus.py](scripts/build_corpus.py) rebuilds the Torah files
from the source edition, and [tests/](tests/) covers the chart's examples, the
text, the sessions, the kernel, lemmas, the prover, the plain-English
narration and shared libraries.

## Exploring with the tools

A tool takes its text from `--ref`, `--text` or `--from STEP`, and its
parameters as `name=value`. `remez describe NAME` shows what a tool accepts.

```bash
remez run gematria_hechrachi --ref "Genesis 1:1" scope=word
remez run notarikon_verse_initials --ref Genesis
remez run dilug_letters --ref Genesis start=6 step=50 count=4
```

References can be a verse (`Genesis 1:1`), a range (`Exodus 14:19-21`,
`Genesis 1:31-2:3`), a chapter or chapters (`Leviticus 19`, `Numbers 1-2`), a
book or books (`Deuteronomy`, `Genesis-Exodus`), everything (`Torah`), or
several of these joined with `;`. Hebrew book names work too.

A sequence is a pipe. Short ones fit on the command line; long ones go in a
JSON file, where each step can carry a note for the log. The whole sequence is
checked before any of it runs.

```bash
remez pipe --ref "Genesis 1:1-5" temurah_albam notarikon_initials "gematria_hechrachi scope=verse"
remez pipe --file examples/recipe.json
remez pipe --file examples/recipe.json --ref "Deuteronomy 6:4-9"
```

Long results are shortened on screen: `--limit 0` prints everything, `--out FILE`
saves the complete output, `--json` prints it as JSON.

## Stating and checking claims

Claims go in a file, one theorem after another, or straight on the command line.

```bash
remez check theorems/chart.kab --explain    # every theorem, with how it was established
remez check theorems/chart.kab --readable   # the same, told in plain English
remez prove 'exists k in 0..21, wheel(אב, offset=k) = תש' --by 'witness(21)'
remez eval 'hechrachi(atbash(נגע))'         # 216, and what that value rests on
remez definitions                           # every function a claim may mention
```

The functions have the tools' names without the family prefix: `atbash`,
`hechrachi`, `shemi`, `initials`, `skip`. A claim compares terms (`=`, `<`),
joins claims (`and`, `or`, `not`), and ranges over lists (`exists x in …`,
`forall x in …`). There are four rules for proving a claim from scratch, and
three more for citing a theorem already proved:

| Proof | Fits a claim of the form | The kernel |
|---|---|---|
| `decide` | anything | evaluates the claim; it must come out true |
| `split(p, …)` | `P and Q and …` | checks each part against its own proof |
| `case(n, p)` | `P or Q or …` | checks the alternative named |
| `witness(t, p)` | `exists x in LIST, P` | checks that t is in the list and that P holds of it |
| `name` | the statement of an earlier theorem, word for word | accepts it as already proved |
| `part(name, i)` | one part of an earlier theorem's "and" | accepts that part as already proved |
| `instance(name, t)` | an earlier "for every x in LIST" theorem, said of one member | checks that t is in the list, then accepts it |

A claim can range over the whole text:

```
theorem affliction_is_written : occurs(נגע, torah("Leviticus 13:9"))
by witness(1)

theorem delight_is_not_written : not occurs(ענג, torah("Torah"))

theorem longest_word : forall w in words(torah("Torah")), length(w) <= 10
```

The first is proved by pointing at the word. The second has no witness, since
nothing can point at an absence, so the kernel looks at all 79,982 words.

**Theorems can build on theorems.** One that has been proved can be cited by
name in a later proof, in the same file or in a file that imports it. The claim
must match word for word, nothing is worked out again, and whatever the earlier
theorem rests on is inherited:

```
import "torah.kab" as torah

theorem delight_is_written_only_rearranged :
    permutation(ענג, נגע) and not occurs(ענג, torah("Torah"))
by split(witness([2, 3, 1]), torah.delight_is_not_written)
```

A folder of theorem files that import one another is a library: `remez check`
verifies all of it, and anyone who downloads it can import from it, with their
own kernel re-proving whatever they use. See
[docs/proofs.md](docs/proofs.md#lemmas-building-on-earlier-theorems). The
library everyone shares is [masorah](#masorah-the-shared-library).

Claims can be about vowels too. A vowel is a named written sign, read through
one documented mapping ([docs/vowels.md](docs/vowels.md)):

```
theorem a_vocalized_form_is_one_of_them :
    exists p in vowel_patterns(2, set=five), vocalize(אב, vowels=p) = pointed("אִבָ")
by witness([hiriq, qamats])

theorem the_vowels_sit_on_the_same_letters : consonants(pointed_torah("Torah")) = torah("Torah")
```

The full notation, the trust boundary and the certificate format are in
[docs/proofs.md](docs/proofs.md).

## Searching for proofs

```bash
remez solve 'permutation(אבגדהוזחטי, יטחזוהדגבא)'      # a complete claim: the witness is found for you
remez solve 'atbash(?x) = מצפץ'                        # a word, by running the move backwards
remez solve 'skip(torah("Genesis"), start=?s, step=?d, count=4) = תורה'   # where, and at what interval?
remez solve '?g(?f(ענג)) = 216'                        # which two moves give this number?
remez link אברהם במדבר --out found.kab                 # save what is found as a theorem file
remez check found.kab                                  # …which the kernel verifies on its own
```

A link's **cost** follows the Ramak's ranking: the same letters in another
order is cheapest, a substitution next, an equal number last, and every setting
that had to be chosen adds one. Its **base rate** is how many of the Torah's
12,829 distinct words stand in the same relation; anything shared by more than
1% of them is marked common. `--depth`, `--families` and `--max-shared` narrow
a search. Finding nothing is not a proof that nothing exists. The details, the
cost table and the limits are in [docs/prover.md](docs/prover.md).

## Masorah: the shared library

Remez and [masorah](https://github.com/timhwang/masorah) are two repositories
with two jobs. Remez is the instrument: it defines what a claim is and decides
what is proved. Masorah is the shelf: it holds what has been proved, by anyone,
in one numbered and signed collection. Masorah contains no checking code of its
own. It runs a pinned copy of remez.

```mermaid
flowchart LR
    Y["your theorem file"] -- "remez submit" --> C{{"masorah's check: the remez kernel"}}
    C -- "every theorem proved" --> M[("masorah: numbered entries, signed")]
    C -- "otherwise" --> X["refused, with the reason"]
    M -- "remez library sync" --> L["your copy, signature verified"]
    L -- "import &quot;masorah/…&quot;" --> N["your next theorem file"]
    D["drash: theorems proposed by a model"] -. "proved by remez, then submitted" .-> Y
```

| Step | Command | What happens |
|---|---|---|
| Fetch | `remez library sync` | Downloads the signed copy, checks its signature against the key built into remez, and checks every file against the signed manifest |
| Browse | `remez library list --search TEXT` | Lists entries with their theorems and the line that imports each |
| Cite | `import "masorah/0001-israel-rearranged" as israel` | Makes the entry's theorems citable as `israel.name`. The kernel proves them again in your run |
| Contribute | `remez submit FILE.kab --exegesis FILE.md` | Checks the file here, numbers and labels it, and opens a pull request that merges by itself if masorah's check is clean |

```
import "masorah/0001-israel-rearranged" as israel

theorem israel_holds_a_song : permutation(ישראל, "שיר אל")
by part(israel.israel_rearranged_a_head_to_me_and_song_of_god, 2)
```

Two things keep this honest. An entry gets into masorah only if the kernel
proves it, whoever submits it. And masorah's signature is never used in place
of a proof: it tells you the copy you downloaded is the one the library
published, and the kernel on your machine tells you the theorems are true.
The details, including the manifest and how to run a library of your own, are
in [docs/library.md](docs/library.md).

## Keeping a notebook: sessions

```bash
remez session new "Name of 72" --purpose "Derive the triplets from Exodus 14:19-21"
remez run temurah_shem_72 --note "three verses of 72 letters; the middle one read backward"
remez run gematria_hechrachi --from 1 scope=word
remez session finalize --step 1 --conclusion "The 72 triplets."
remez session show        # the log, step by step
remez session verify      # check the chain and re-run every step
remez session report      # the session as a Markdown document
```

A session is for drafts and explorations that do not attempt a formal claim.
It is a folder holding an append-only `log.jsonl` and the complete output of
every step. Entries are chained by hash, so a log edited afterwards fails
`verify`, and because tools are deterministic `verify` can re-run the whole
session and confirm each step reproduces its recorded output. That makes a
session a reliable record of *what was run*. It does not make it a proof: the
conclusion is whatever the author typed. When an exploration turns up something
worth asserting, state it as a theorem. Details are in
[docs/sessions.md](docs/sessions.md).

## From Python, and from an agent

```python
import remez

remez.run("temurah_atbash", text="יהוה").passage.text    # 'מצפץ'
remez.pipeline(["temurah_atbash", ("gematria_hechrachi", {"scope": "word"})], ref="Exodus 3:14")

certificate = remez.prove("permutation(ענג, נגע)", by="witness([2, 3, 1])")
certificate.proved, certificate.assumptions              # (True, [])
print(remez.readable(certificate))                       # the same result in plain English
remez.check_file("theorems/lemmas.kab")                  # a list of certificates; imports are followed

remez.library.sync(remez.library.get("masorah"))         # fetch the shared library and verify it

remez.solve("atbash(?x) = מצפץ").found[0].filled         # {'?x': 'יהוה'}
remez.link("ענג", "נגע").found[0].statement              # 'permutation(ענג, נגע)'
```

For a language-model agent, every tool has a typed definition, generated from
the catalogue, in the shape the Claude Messages API takes as `tools`.

```python
from remez import Session, agent

tools = agent.tool_definitions()          # name, description, input_schema for each tool
session = Session.create("…", actor="agent:claude")
result = agent.handle(tool_name, tool_input, session=session)   # once per tool call the model makes
```

The agent gets four groups of tools: the 52 exploring tools; three kernel
tools (`kernel_prove`, `kernel_evaluate`, `kernel_vocabulary`) for formal
claims; two prover tools (`prover_solve`, `prover_link`) for searching; and
four session tools for keeping its notebook. `handle` returns JSON,
and errors come back as `{"error": …}` so the model can correct itself. From a
shell, `remez tools --schema` prints the definitions and
`remez call TOOL '{"ref": "Genesis 1:1"}'` runs one call with JSON in and out.

Another program that searches for proofs needs only the kernel: it can write
the claim notation or build the kernel's data directly, and `remez
definitions --json` gives it the full vocabulary. See
[docs/proofs.md](docs/proofs.md#from-python-and-for-programs-that-write-proofs).

## Before you trust a number

Four things shape results more than any others. The kernel reports each one
whenever it affects a theorem, and the full list is in
[docs/choices.md](docs/choices.md).

- **The text is the Leningrad Codex**, which has 304,850 letters against the
  304,805 usually counted in a scroll. Skips and positions counted over long
  distances will differ from a scroll-based edition.
- **Final letters** count as their ordinary letters in gematria (ך = 20) unless
  you pass `sofit=true`. Results are written with final shapes at word ends.
- **Vowels are written signs, not sounds**, and the operations on consonants
  refuse vocalized text until the vowels are dropped explicitly.
- **Spelling is part of the calculation** in the reckonings that expand a
  letter into its name or a number into its word. The defaults follow the
  Ramak's own examples.

A proved theorem is a *valid* one, not necessarily a significant one. With this
many operations and settings, many pairs of words can be linked by some chain:
twenty different words in the Torah share Abraham's value of 248. The kernel
tells you that a claim holds and what it rests on. The prover adds how cheap a
link is and how many other words share it. Whether it matters is still a
separate question.

## Extending it

**Add a tool.** Write a function in the family's module and decorate it. This
is the whole of an existing tool:

```python
@tool("notarikon_initials", family="notarikon", hebrew="ראשי תיבות", source="30.8",
      summary="Take the first letter of every word.", params=(PER, FINAL_FORMS),
      example="אל מלך נאמן → אמן")
def initials_tool(passage: Passage, per: str, final_forms: bool) -> Passage:
    return _gather(passage, lambda word: word[0], per, final_forms)
```

It then appears in `remez tools`, in the agent definitions and in session
logs with no other change.

**Add an operation to the kernel.** Define it in
[kernel/definitions.py](src/remez/kernel/definitions.py) with `@define`,
directly from letters and positions, and call `ctx.rests_on(...)` for any
choice it embodies. Keep it independent of the tool, and add a test that the
two agree. This is the one place where a mistake can make a false claim pass,
so it deserves the most care.

**Add theorems.** To share a result, `remez submit` it to
[masorah](#masorah-the-shared-library). The files in [theorems/](theorems/)
here are this repository's own examples and tests: every one is checked by the
test suite, so a theorem that stops being provable is caught.

**Add a move to the prover.** Add it to the lists in
[prover/moves.py](src/remez/prover/moves.py) with a family and a cost. A
mistake there can make the prover miss a proof, never accept a false one.

**Add a substitution alphabet.** Add its rows to
[alphabets.json](src/remez/data/alphabets.json). It becomes a
`temurah_<name>` tool and a kernel function of the same name.

**Use another edition of the Torah.** Write its verses in the three-column
format described in [SOURCE.md](src/remez/data/torah/SOURCE.md). Sessions
and theorems both record the checksums of the text they used.

**Run the tests.**

```bash
python3 -m pytest
```

## Sources

The taxonomy and its worked examples follow a chart of the letter operations in
*Pardes Rimmonim*, Gate 30, chapters 1–8. The Hebrew text is the Unicode/XML
Leningrad Codex (UXLC 2.6), from [Tanach.us](https://www.tanach.us). The design
of the kernel and prover follows proof assistants such as
[Lean](https://lean-lang.org): a small trusted checker, with everything that
finds proofs kept outside it.

## License

The code is released under the [MIT License](LICENSE). The Hebrew text is the
Unicode/XML Leningrad Codex and comes under its own terms, given at
[Tanach.us](https://www.tanach.us).
