# Sessions: a notebook for exploring

A session is the record of one piece of exploratory work: every tool run, in
order, with enough detail to trace an output back to the text it came from and
to run it all again. It is the place for drafts, dead ends and half-formed
ideas. Code: [session.py](../src/kabbalah/session.py).

**A session makes no formal claims.** Its notes and its conclusion are free
text that nothing checks, and `verify` confirms only that the recorded steps
still produce the recorded outputs. When exploring turns up something you want
to assert, state it as a theorem and have the kernel check it; see
[proofs.md](proofs.md).

| | Session | Theorem |
|---|---|---|
| For | Exploring, drafting, keeping track | Asserting that something is true |
| Says | "These steps were run and gave this output" | "This claim holds, and here is why" |
| Checked by | Replaying the tools | The kernel, which does not use the tools |
| Conclusion | Free text, unchecked | A formal statement, accepted or refused |

## The life of a session

```bash
kabbalah session new "Name of 72" --purpose "Derive the triplets from Exodus 14:19-21"
kabbalah run temurah_shem_72 --note "three verses of 72 letters; the middle one read backward"
kabbalah run gematria_hechrachi --from 1 scope=word
kabbalah session note "the first triplet, והו, is 17" --step 2
kabbalah session finalize --step 1 --conclusion "The 72 triplets."
```

`session new` makes the session active. While one is active, every `run`,
`pipe` and `call` is logged to it; `--no-log` skips one run and `--session ID`
logs to a different session. `finalize` names the final output, records the
conclusion and closes the session, after which nothing more can be added.

| Command | What it does |
|---|---|
| `kabbalah session list` | All sessions; `*` marks the active one |
| `kabbalah session use ID` | Make an open session active again |
| `kabbalah session show [ID]` | The log, step by step. `--step N` prints one step's complete output |
| `kabbalah session verify [ID]` | Check the hash chain and re-run every step |
| `kabbalah session report [ID]` | Write the session as Markdown (`report.md`) |

Sessions live in `./sessions`, or in `$KABBALAH_SESSIONS`, or wherever
`--sessions DIR` points.

## What is on disk

```
sessions/20261210-095258-name-of-72/
    log.jsonl                           one JSON entry per line, append-only
    steps/0001-temurah_shem_72.tsv      the complete output of each step
    steps/0002-gematria_hechrachi.json
```

Text outputs are stored as `reference<TAB>words`, one verse per line; data
outputs as JSON. The log holds four kinds of entry:

| Type | Written by | Holds |
|---|---|---|
| `init` | `session new` | Title, purpose, library version, and the edition and checksums of the Torah text in use |
| `step` | every tool run | See below |
| `note` | `session note` | Free text, optionally about one step |
| `final` | `session finalize` | The final step, its output hash, the conclusion, and the lineage |

A step entry, from the example session:

```json
{
  "seq": 2,
  "ts": "2026-12-10T14:53:39+00:00",
  "type": "step",
  "actor": "example",
  "tool": "tzeruf_rearrange",
  "family": "tzeruf",
  "hebrew": "צירוף",
  "source": "30.1",
  "params": {"scope": "word", "index": null, "order": [2, 3, 1], "wrap": true, "final_forms": true},
  "input": {"source": "text", "text": "ענג", "sha256": "707a7638…", "verses": 1, "words": 1, "letters": 3},
  "output": {"kind": "text", "sha256": "c5077cce…", "file": "steps/0002-tzeruf_rearrange.tsv",
             "summary": "3 letters, 1 words, 1 lines: נגע", "verses": 1, "words": 1, "letters": 3},
  "note": "apply that rearrangement",
  "ms": 0,
  "prev": "cb775da8…",
  "hash": "2f095bbb…"
}
```

- `params` holds every parameter, defaults included, so the entry still says
  what was done if a default changes later.
- `input.source` is `ref` (a Torah reference), `text` (literal Hebrew), `step`
  (the output of an earlier step) or `none` (a tool that only builds a table).
- `source` is the chapter of *Pardes Rimmonim* the move comes from.

## Why the record can be trusted

**Lineage.** Because an input is always a reference, literal text or an earlier
step, any output can be walked back to where it started. `finalize` writes that
chain into the log, and the report prints it:

```
Final output: step 6, reached by: typed text → 2 `tzeruf_rearrange` → 5 `temurah_atbash` → 6 `gematria_hechrachi`
```

**The chain.** Each entry holds the hash of the entry before it (`prev`) and a
hash of its own contents (`hash`). Changing, removing or reordering an entry
breaks the chain, and `verify` reports which entry.

**Replay.** Every tool is deterministic. `verify` re-runs each step from the
Torah text with the logged parameters and checks that the output has the logged
hash. It also checks the stored output files, and that the Torah text is the
one the session was run on.

```
$ kabbalah session verify
verified: 9 entries, hash chain intact, 6 steps replayed with identical output
```

The chain shows that a log has not been altered since it was written. It does
not prove who wrote it; `actor` is whatever name the caller gave.

## From Python

```python
import kabbalah

session = kabbalah.Session.create("Exodus 3:14 under Atbash", actor="researcher")
first = session.run("temurah_atbash", ref="Exodus 3:14", note="reflect the verse")
session.run("gematria_hechrachi", from_step=first.seq, scope="word")
session.note("…", step=first.seq)
session.finalize("…")

session.lineage(2)      # the entries that led to step 2, earliest first
session.output(1)       # the stored result of step 1
session.verify()        # {'ok': True, 'problems': [], …}
print(session.report())
```

A complete example is [examples/pilot.py](../examples/pilot.py), and the session
it wrote is in [examples/sessions/](../examples/sessions/).
