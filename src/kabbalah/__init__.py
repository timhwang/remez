"""Computational Kabbalah: the Ramak's letter operations as callable tools.

    import kabbalah

    kabbalah.run("temurah_atbash", text="יהוה").passage.text      # 'מצפץ'
    kabbalah.run("gematria_hechrachi", ref="Genesis 1:1").data
    kabbalah.pipeline([("temurah_atbash", {}), ("gematria_hechrachi", {"scope": "word"})], ref="Exodus 3:14")

    session = kabbalah.Session.create("Name of 72")              # a notebook for exploring
    step = session.run("temurah_shem_72")                         # logged, hashed, replayable

    kabbalah.prove("hechrachi(ענג) = hechrachi(נגע)").proved       # a formal claim, checked by the kernel
"""
import importlib

__version__ = "0.2.0"

# Names are loaded on first use, so that importing the kernel alone (``import
# kabbalah.kernel``) brings in none of the tools, sessions or command line.
_HOME = {
    "torah": "corpus",
    "Result": "registry", "ToolError": "registry", "catalogue": "registry", "get": "registry",
    "pipeline": "runner", "resolve_input": "runner", "run": "runner",
    "Session": "session",
    "Passage": "text",
    "check_file": "proving", "check_source": "proving", "evaluate": "proving", "prove": "proving",
}
__all__ = sorted(_HOME)


def __getattr__(name: str):
    if name in _HOME:
        return getattr(importlib.import_module(f".{_HOME[name]}", __name__), name)
    if name in ("agent", "kernel", "language", "proving", "registry", "session", "corpus", "hebrew", "text",
                "runner", "cli", "tzeruf", "temurah", "gematria", "notarikon"):
        return importlib.import_module(f".{name}", __name__)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
