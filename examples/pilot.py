"""The pilot the chart suggests: permutation, Atbash and ordinary gematria.

    python examples/pilot.py

ענג (delight) rearranges to נגע (affliction), and both total 123.  The script
shows the two halves of the library working together:

1. **Explore** with the tools, inside a session.  The session is a notebook: it
   records what was tried, and the log it writes to examples/sessions shows
   what such a record looks like.  It proves nothing.
2. **State and check** what the exploration suggested, as a formal claim the
   kernel accepts or refuses.
"""
import pathlib

import kabbalah

session = kabbalah.Session.create(
    "Delight and affliction",
    purpose="ענג permutes to נגע (Sefer Yetzirah 2:4); confirm by computation and look for both in the Torah.",
    actor="example",
    root=pathlib.Path(__file__).parent / "sessions",
)

check = session.run("tzeruf_is_permutation", a="ענג", b="נגע", note="is one a rearrangement of the other?")
order = check.result.data["order"]

moved = session.run("tzeruf_rearrange", text="ענג", order=order, note="apply that rearrangement")
session.run("gematria_compare", a="ענג", b="נגע", note="same letters, so the same value and length")
session.run("tzeruf_find_anagrams", ref="Torah", of="ענג", note="which arrangements does the Torah use?")
mirrored = session.run("temurah_atbash", from_step=moved.seq, note="the same word under Atbash")
total = session.run("gematria_hechrachi", from_step=mirrored.seq)

session.note(f"Atbash of נגע is {mirrored.result.passage.text}", step=mirrored.seq)
session.finalize("ענג and נגע are arrangements of the same three letters and both total 123.", step=total.seq)

print(session.report())
print(session.verify())

# The exploration found an ordering.  Now the claim itself, with that ordering as its witness.
certificate = kabbalah.prove("permutation(ענג, נגע) and hechrachi(ענג) = hechrachi(נגע)",
                             by=f"split(witness({order}), decide)")
print()
print(kabbalah.proving.describe(certificate, explain=True))
