"""Computational Kabbalah: the Ramak's letter operations as callable tools.

    import kabbalah

    kabbalah.run("temurah_atbash", text="יהוה").passage.text      # 'מצפץ'
    kabbalah.run("gematria_hechrachi", ref="Genesis 1:1").data
    kabbalah.pipeline([("temurah_atbash", {}), ("gematria_hechrachi", {"scope": "word"})], ref="Exodus 3:14")

    session = kabbalah.Session.create("Name of 72")
    step = session.run("temurah_shem_72")                         # logged, hashed, replayable
"""
from .corpus import torah
from .registry import Result, ToolError, catalogue, get
from .runner import pipeline, resolve_input, run
from .session import Session
from .text import Passage

__version__ = "0.1.0"
__all__ = ["Passage", "Result", "Session", "ToolError", "catalogue", "get", "pipeline", "resolve_input",
           "run", "torah"]
