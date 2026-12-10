"""The pilot the chart suggests: permutation, Atbash and ordinary gematria, in one logged session.

    python examples/pilot.py

ענג (delight) rearranges to נגע (affliction).  Both total 123: the computation
verifies the rearrangement.  The session it writes to examples/sessions shows
what a complete, verifiable log looks like.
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
