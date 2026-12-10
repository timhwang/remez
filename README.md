# Computational Kabbalah

The Hebrew Torah, and the letter operations of R. Moshe Cordovero (the Ramak),
as a library of small tools that a person or an AI agent can run and combine,
with a log that records every step.

In *Pardes Rimmonim*, Gate 30 (שער הצירוף), the Ramak sorts the mechanical ways
of working on Hebrew letters into families. This repository implements each
move as one tool:

| Family | What changes | Example |
|---|---|---|
| **Tzeruf** צירוף | The order of the letters, or their vowels | ענג (delight) → נגע (affliction) |
| **Temurah** תמורה | Each letter is exchanged for another by a table | יהוה → מצפץ under Atbash |
| **Gematria** גימטריא | A spelling becomes a number, by nine reckonings | חסד → 72 |
| **Notarikon and skips** נוטריקון ודילוג | Letters are picked out by position | אל מלך נאמן → אמן |

The tools compute the operation. What an operation means is the Ramak's
exposition, and stays outside the code.

## Try it

Python 3.10 or later, and nothing else.

```bash
python3 -m venv .venv && .venv/bin/pip install -e .
```

That puts the `kabbalah` command in `.venv/bin`. (To skip installing, use
`PYTHONPATH=src python3 -m kabbalah` wherever `kabbalah` appears below.)

```bash
kabbalah tools                                       # the 52 tools, by family
kabbalah text "Genesis 1:1-3" --pointed              # read the Torah
kabbalah run temurah_atbash --text יהוה              # מצפץ
kabbalah run gematria_hechrachi --ref "Genesis 1:1"  # 2701
kabbalah run tzeruf_is_permutation a=ענג b=נגע       # true; both total 123
kabbalah run temurah_shem_72                         # the 72 triplets from Exodus 14:19-21
kabbalah run gematria_find --ref Torah like=אברהם    # every word in the Torah worth 248
```

## How it works

Four ideas carry the whole codebase.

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

**4. A session records.** Run inside a session, every step is logged with its
input, parameters and a hash of its output, so the final result can be traced
back to the source text and re-run to confirm it.

```mermaid
flowchart LR
    T[("Torah text")] -- "reference" --> P["passage"]
    H["typed Hebrew"] --> P
    P --> A{{"tool"}}
    A -- "text" --> P2["passage"]
    P2 --> B{{"next tool"}}
    B -- "data" --> D["numbers, lists, tables"]
    A -. "logged" .-> L[("session log")]
    B -. "logged" .-> L
```

Every tool is declared once, in a catalogue. The command line, the Python API,
the agent interface and the session log are all generated from that catalogue,
so a tool added in one place appears in all of them.

### Follow one command through the code

```bash
kabbalah run temurah_atbash --ref "Genesis 1:1"
```

| Step | Where | What happens |
|---|---|---|
| 1 | [cli.py](src/kabbalah/cli.py) `cmd_run` | Reads the arguments and finds the active session, if any |
| 2 | [runner.py](src/kabbalah/runner.py) `resolve_input` | Decides where the text comes from: here, a reference |
| 3 | [corpus.py](src/kabbalah/corpus.py) `Torah.select` | Parses `Genesis 1:1`, reads the verse, strips it to consonants, returns a passage |
| 4 | [registry.py](src/kabbalah/registry.py) `call` | Finds `temurah_atbash` in the catalogue, checks the parameters, fills in defaults |
| 5 | [temurah.py](src/kabbalah/temurah.py) | Builds the letter table from the Atbash rows in [alphabets.json](src/kabbalah/data/alphabets.json) and maps every word |
| 6 | [registry.py](src/kabbalah/registry.py) `Result` | Wraps the new passage with a summary and a hash |
| 7 | [session.py](src/kabbalah/session.py) `Session.run` | If a session is active: stores the output and appends a log entry |
| 8 | [cli.py](src/kabbalah/cli.py) `show` | Prints `שגתבמא שגת …` |

## Where to go next

| If you want to… | Go to |
|---|---|
| See which tool performs which of the Ramak's moves | [docs/tools.md](docs/tools.md) |
| Know what was decided where the source is silent | [docs/choices.md](docs/choices.md) |
| Understand the log format and what `verify` checks | [docs/sessions.md](docs/sessions.md) |
| Know which edition of the Torah this is, and its letter counts | [SOURCE.md](src/kabbalah/data/torah/SOURCE.md) |
| See a finished, verified session | [examples/sessions/](examples/sessions/), written by [examples/pilot.py](examples/pilot.py) |
| See a long sequence kept in a file | [examples/recipe.json](examples/recipe.json) |
| Check a move against its worked example | [tests/test_ramak_examples.py](tests/test_ramak_examples.py) |

### A map of the code

Listed in a good reading order. The first three files are short and everything
else rests on them.

| File | What it holds |
|---|---|
| [hebrew.py](src/kabbalah/hebrew.py) | The alphabet, final forms, ordinary letter values |
| [text.py](src/kabbalah/text.py) | `Passage`: lines of words with references; cutting into words, verses or one unit |
| [registry.py](src/kabbalah/registry.py) | The catalogue: `@tool`, parameter checking, `call`, `Result` |
| [notarikon.py](src/kabbalah/notarikon.py) | The shortest family; read it to see what a tool looks like |
| [temurah.py](src/kabbalah/temurah.py) | Substitution: one engine for every alphabet, plus the wheels |
| [tzeruf.py](src/kabbalah/tzeruf.py) | Permutation: generating, counting, numbering arrangements; vowels |
| [gematria.py](src/kabbalah/gematria.py) | The nine reckonings, letter names, Hebrew number words |
| [corpus.py](src/kabbalah/corpus.py) | Loading the Torah; the reference grammar |
| [runner.py](src/kabbalah/runner.py) | Running one tool or a sequence, with no logging |
| [session.py](src/kabbalah/session.py) | The log: append, hash chain, lineage, verify, report |
| [cli.py](src/kabbalah/cli.py), [agent.py](src/kabbalah/agent.py) | The two outer faces: the command line, and tool definitions for a model |
| [data/](src/kabbalah/data/) | The Torah, one verse per line, and the alphabet tables |

Outside the package: [scripts/build_corpus.py](scripts/build_corpus.py) rebuilds
the Torah files from the source edition, and [tests/](tests/) holds one test
for each row of the Ramak's chart plus tests of the text and the log.

## Three ways to use it

### The command line

A tool takes its text from `--ref`, `--text` or `--from STEP`, and its
parameters as `name=value`. `kabbalah describe NAME` shows what a tool accepts.

```bash
kabbalah run gematria_hechrachi --ref "Genesis 1:1" scope=word
kabbalah run notarikon_verse_initials --ref Genesis
kabbalah run dilug_letters --ref Genesis start=6 step=50 count=4
```

References can be a verse (`Genesis 1:1`), a range (`Exodus 14:19-21`,
`Genesis 1:31-2:3`), a chapter or chapters (`Leviticus 19`, `Numbers 1-2`), a
book or books (`Deuteronomy`, `Genesis-Exodus`), everything (`Torah`), or
several of these joined with `;`. Hebrew book names work too.

A sequence is a pipe. Short ones fit on the command line; long ones go in a
JSON file, where each step can carry a note for the log. The whole sequence is
checked before any of it runs.

```bash
kabbalah pipe --ref "Genesis 1:1-5" temurah_albam notarikon_initials "gematria_hechrachi scope=verse"
kabbalah pipe --file examples/recipe.json
kabbalah pipe --file examples/recipe.json --ref "Deuteronomy 6:4-9"
```

Long results are shortened on screen: `--limit 0` prints everything, `--out FILE`
saves the complete output, `--json` prints it as JSON.

### Python

```python
import kabbalah

kabbalah.run("temurah_atbash", text="יהוה").passage.text      # 'מצפץ'
kabbalah.run("gematria_hechrachi", ref="Genesis 1:1").data
kabbalah.pipeline(["temurah_atbash", ("gematria_hechrachi", {"scope": "word"})], ref="Exodus 3:14")
kabbalah.torah().select("Exodus 14:19-21")                    # a Passage
```

### An agent

Every tool has a typed definition, generated from the catalogue, in the shape
the Claude Messages API takes as `tools`.

```python
from kabbalah import Session, agent

tools = agent.tool_definitions()          # name, description, input_schema for each tool
session = Session.create("…", actor="agent:claude")
result = agent.handle(tool_name, tool_input, session=session)   # once per tool call the model makes
```

`handle` runs the call, logs it, and returns JSON. Errors come back as
`{"error": …}` so the model can correct itself. Large outputs are shortened in
the reply but stored whole; the model chains steps with `from_step` and keeps
the record with `session_note`, `session_log`, `session_output` and
`session_finalize`. From a shell, `kabbalah tools --schema` prints the
definitions and `kabbalah call TOOL '{"ref": "Genesis 1:1"}'` runs one call
with JSON in and out.

## Sessions

```bash
kabbalah session new "Name of 72" --purpose "Derive the triplets from Exodus 14:19-21"
kabbalah run temurah_shem_72 --note "three verses of 72 letters; the middle one read backward"
kabbalah run gematria_hechrachi --from 1 scope=word
kabbalah session finalize --step 1 --conclusion "The 72 triplets."
kabbalah session show        # the log, step by step
kabbalah session verify      # check the chain and re-run every step
kabbalah session report      # the session as a Markdown document
```

A session is a folder holding an append-only `log.jsonl` and the complete
output of every step. Each entry records who ran which tool, on what input,
with which parameters, and a SHA-256 of what came out. Two properties make the
record worth having. Entries are chained by hash, so a log edited afterwards
fails `verify`. And because tools are deterministic, `verify` re-runs the whole
session from the Torah text and confirms that each step reproduces its recorded
output. Details and the entry format are in [docs/sessions.md](docs/sessions.md).

## Before you trust a number

Three things shape results more than any others. The full list is in
[docs/choices.md](docs/choices.md).

- **The text is the Leningrad Codex**, which has 304,850 letters against the
  304,805 usually counted in a scroll. Skips and positions counted over long
  distances will differ from a scroll-based edition.
- **Final letters** count as their ordinary letters in gematria (ך = 20) unless
  you pass `sofit=true`, and substitutions write finals at word ends unless you
  pass `final_forms=false`.
- **Spelling is part of the calculation** in the reckonings that expand a
  letter into its name or a number into its word. The defaults follow the
  Ramak's own examples, and every spelling can be overridden.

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

It then appears in `kabbalah tools`, in the agent definitions and in session
logs with no other change. Return a `Passage` for a text tool, a `dict` for a
data tool.

**Add a substitution alphabet.** Add its rows to
[alphabets.json](src/kabbalah/data/alphabets.json) and it becomes a
`temurah_<name>` tool. For a one-off, pass the rows to `temurah_custom`.

**Use another edition of the Torah.** Write its verses in the three-column
format described in [SOURCE.md](src/kabbalah/data/torah/SOURCE.md). Sessions
record the checksums of the text they ran on, so results from different
editions cannot be confused.

**Run the tests.**

```bash
python3 -m pytest
```

## Sources

The taxonomy and its worked examples follow a chart of the letter operations in
*Pardes Rimmonim*, Gate 30, chapters 1–8. The Hebrew text is the Unicode/XML
Leningrad Codex (UXLC 2.6), from [Tanach.us](https://www.tanach.us).
