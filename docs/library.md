# Shared libraries: masorah

A proved theorem is useful to more people than the one who proved it. A
*shared library* is a repository of checked theorem files that many people add
to and everyone can cite. The one remez knows by default is
[masorah](https://github.com/timhwang/masorah).

This page covers the remez side: fetching a library, citing from it, submitting
to it, and what its signature does and does not mean. The library's own README
covers its rules for contributors.

## The short version

```bash
remez library sync                          # download the signed library and verify it
remez library list --search ישראל           # find entries, in Hebrew or English
remez submit found.kab --title "What it shows" --passage "Genesis 32"
```

```
import "masorah/0001-israel-rearranged" as israel

theorem israel_holds_a_song : permutation(ישראל, "שיר אל")
by part(israel.israel_rearranged_a_head_to_me_and_song_of_god, 2)
```

## How the pieces fit

```mermaid
flowchart TD
    F["your theorem file"] -- "remez submit: checked here first" --> PR["pull request adding one numbered entry"]
    PR --> V{{"the library's check: the remez kernel"}}
    V -- "not proved, or touches anything else" --> X["refused, with the reason"]
    V -- "clean" --> M["merges by itself"]
    M --> S{{"signing: everything proved again"}}
    S --> B[("signed copy: entries, manifest, signature")]
    B -- "remez library sync: signature and files verified" --> L["your machine"]
    L -- "import &quot;masorah/…&quot;: proved again by your kernel" --> F2["your next theorem file"]
```

| Who | Decides |
|---|---|
| The kernel, in the library's check | Whether an entry gets in |
| The kernel, in the signing step | Whether the library as a whole is fit to sign |
| The signature | Whether your copy is the one the library published |
| The kernel, on your machine | Whether what you import is true |

The kernel appears three times on purpose. Nothing in this chain asks you to
believe a theorem because someone signed it.

## Fetching and citing

`remez library sync` downloads the library's signed copy into
`~/.remez/libraries/masorah` (or under `$REMEZ_HOME`), then verifies it:

1. The signature on `MANIFEST.json` must be good for the library's key. The
   key remez trusts is the one in its own
   [libraries.json](../src/remez/data/libraries.json), not one that comes with
   the download.
2. Every file in `theorems/` must match its checksum in the manifest, with
   nothing missing and nothing extra.

If either fails, the copy is put back as it was and the command says why. The
folder belongs to the command: do not edit files there, since the next sync
discards changes.

An import that begins with a library's name is looked up in that copy:

```
import "masorah/0001-israel-rearranged"            -- cited as israel_rearranged.theorem_name
import "masorah/0001-israel-rearranged" as israel  -- cited as israel.theorem_name
```

A numbered file is cited by its label: the number is dropped and hyphens become
underscores. When your file is checked, the imported entry is proved again by
the kernel in the same run, exactly as with any other import. `remez library
list` prints the import line for every entry.

Signature checking uses `ssh-keygen`, which is already on macOS and Linux.
Downloading needs only `git` for a public library such as masorah. A private
library needs a sign-in, so the GitHub command line `gh` is used when it is
installed; if `gh` is there and nobody is signed in to it, plain `git` is tried
before giving up.

## Submitting

```bash
remez submit FILE.kab [--exegesis FILE.md] [--title TEXT] [--passage TEXT] [--dry-run] [--wait]
```

1. **Checked here first.** If the kernel does not prove every theorem in the
   file, nothing is sent.
2. **Numbered and labelled.** The file becomes
   `theorems/NNNN-label.kab`, opening with `-- Title:` and `-- Passage:` lines.
   The label is the title in lower-case words. The title is `--title`, or the
   file's own `-- Title:` line, or its first comment.
3. **Imports rewritten.** `import "masorah/0001-…"` becomes `import "0001-…"`,
   the form used inside the library. A file that imports something that is not
   in the library is refused: submit that first.
4. **Sent as a pull request**, set to merge by itself when the library's check
   is clean. The command prints the pull request's address.

**A theorem the library already holds is refused**, here and again by the
library's own check. A theorem counts as held when every part of it (the parts
are what `and` joins) is already proved in entries of the library, under any
name, title or proof. One that adds a single new part is not a repeat. One that
only restates an entry, or gathers what several entries already prove, is: cite
those entries instead. The comparison is of the statements as written, so the
same idea put another way, such as naming a word by its place in a verse where
an entry spells it out, is not caught. A file that makes definitions of its own
is not compared at all.

The number is the next one in the library: one more than the highest number
already there. So entries are numbered 1, 2, 3 and so on in the order they
were accepted, with none skipped. If someone else's entry is accepted while
yours is waiting, yours has lost its number: the library's check will say so,
and running `remez submit` again gives it the next one.

`--dry-run` does steps 1 to 3 and prints the file as it would be submitted.
`--wait` stays until the pull request has merged or the check has failed.
Submitting needs `git` and `gh`, signed in to an account with write access to
the library.

A result from [drash](https://github.com/timhwang/drash) is ready to submit as
it stands:

```bash
remez submit runs/20261210…/theorem.kab --exegesis runs/20261210…/report.md
```

## What the signature means

After every merge the library proves every theorem again and writes
`MANIFEST.json`:

- for each entry: its number, title, passage, file checksum, and its exegesis'
  checksum if it has one (marked `"checked": false`, since prose is not verified);
- for each theorem: its statement in canonical spelling, its proof, what it
  rests on, and what it cites;
- the remez and kernel versions that did the checking, and the checksums of
  the Torah text.

It then signs that file. The signature is an OpenSSH signature in the namespace
`remez-library`, so it can be verified without remez:

```bash
ssh-keygen -Y verify -f SIGNERS -I masorah -n remez-library -s MANIFEST.json.sig < MANIFEST.json
```

A good signature means the batch is the one the library published and that the
library's check passed. It does not mean a theorem is significant, and it does
not vouch for any exegesis. It is also not what makes an import sound: the
kernel proves imports again whatever the signature says.

**Not built yet:** using the signature to *skip* proving an import again. That
would save time on large libraries, and it would mean trusting the signer in
place of the kernel, so it should be a deliberate, visible choice when it is
added.

## Another library

Anyone can run a library of their own. Copy masorah's two workflows and its
`tools/` folder, generate a signing key, and tell remez about it:

```bash
remez library add shelf someone/shelf --key shelf.pub
remez library sync shelf
remez submit found.kab --to shelf
```

The commands the workflows use are `remez library check-submission` (judge one
pull request), `remez library manifest --sign` (prove everything, write and
sign the manifest), and `remez library tidy` (list anything that breaks the
naming rules).

## From Python

```python
from remez import library

masorah = library.get("masorah")
manifest = library.sync(masorah)                       # download or update, and verify
library.search(manifest, "ישראל")                      # entries that mention a word
library.submit(masorah, "found.kab", title="What it shows", dry_run=True)
```
