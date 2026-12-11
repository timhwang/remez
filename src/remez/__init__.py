"""Remez: the Ramak's letter operations as tools, a kernel that checks claims about them, and a prover.

    import remez

    remez.run("temurah_atbash", text="יהוה").passage.text      # 'מצפץ'
    remez.run("gematria_hechrachi", ref="Genesis 1:1").data
    remez.pipeline([("temurah_atbash", {}), ("gematria_hechrachi", {"scope": "word"})], ref="Exodus 3:14")

    session = remez.Session.create("Name of 72")              # a notebook for exploring
    step = session.run("temurah_shem_72")                         # logged, hashed, replayable

    remez.prove("hechrachi(ענג) = hechrachi(נגע)").proved       # a formal claim, checked by the kernel
    remez.solve("hechrachi(?x) = 248 and occurs(?x, torah(\"Torah\"))")   # fill the holes, prove the result
    remez.link("ענג", "נגע")                                    # find chains of moves connecting two texts
"""
import importlib

__version__ = "0.6.1"

# Names are loaded on first use, so that importing the kernel alone (``import
# remez.kernel``) brings in none of the tools, sessions or command line.
_HOME = {
    "torah": "corpus",
    "Result": "registry", "ToolError": "registry", "catalogue": "registry", "get": "registry",
    "pipeline": "runner", "resolve_input": "runner", "run": "runner",
    "Session": "session",
    "Passage": "text",
    "check_file": "proving", "check_source": "proving", "evaluate": "proving", "prove": "proving",
    "solve": "prover", "link": "prover", "find_proof": "prover",
    "readable": "narration",
}
__all__ = sorted(_HOME)


def __getattr__(name: str):
    if name in _HOME:
        return getattr(importlib.import_module(f".{_HOME[name]}", __name__), name)
    if name in ("agent", "kernel", "language", "proving", "prover", "registry", "session", "corpus", "hebrew", "text",
                "runner", "cli", "tzeruf", "temurah", "gematria", "notarikon", "library", "narration"):
        return importlib.import_module(f".{name}", __name__)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
