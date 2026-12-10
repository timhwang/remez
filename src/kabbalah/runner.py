"""Run a tool, or a sequence of tools, on a chosen piece of text.

A tool's text comes from exactly one place:

* ``ref``  — a Torah reference ("Exodus 14:19-21", "Genesis", "Torah")
* ``text`` — Hebrew typed or pasted in
* the output of an earlier step (in a pipeline, or ``from_step`` in a session)
"""
from __future__ import annotations

from typing import Any, Iterable

from . import registry
from .corpus import torah
from .registry import Result, ToolError
from .text import Passage


def resolve_input(name: str, ref: str | None = None, text: str | None = None,
                  passage: Passage | None = None) -> tuple[Passage | None, dict]:
    """Find the text a tool should run on, and describe where it came from."""
    spec = registry.get(name)
    if spec.takes == "none":
        if ref or text or passage:
            raise ToolError(f"{name} takes no text; pass its values as parameters")
        return None, {"source": "none"}
    given = [x for x in (ref, text, passage) if x is not None]
    if len(given) > 1:
        raise ToolError("give only one of: a reference, text, or an earlier step")
    if passage is not None:
        return passage, {"source": "passage"}
    if text is not None:
        return Passage.from_text(text, label="text"), {"source": "text", "text": text}
    ref = ref or spec.default_ref
    if ref is None:
        raise ToolError(f"{name} needs text to work on: a Torah reference, Hebrew text, or an earlier step")
    return torah().select(ref), {"source": "ref", "ref": " ".join(ref.split())}


def run(name: str, *, ref: str | None = None, text: str | None = None, passage: Passage | None = None,
        **params: Any) -> Result:
    """Run one tool.  Nothing is logged; use :class:`kabbalah.Session` for a traceable run."""
    source, _ = resolve_input(name, ref, text, passage)
    return registry.call(name, source, **params)


def pipeline(steps: Iterable, *, ref: str | None = None, text: str | None = None,
             passage: Passage | None = None) -> list[Result]:
    """Run tools in sequence, each on the text the one before it produced.

    ``steps`` is a list of tool names, ``(name, params)`` pairs, or dicts
    ``{"tool": name, "params": {...}}``.  Only the last step may be a tool
    that returns data instead of text.
    """
    results: list[Result] = []
    for step in check_steps(normalize_steps(steps)):
        name, params = step
        if results:
            previous = results[-1]
            if previous.kind != "text":
                raise ToolError(f"{previous.tool} returns data, not text, so {name} cannot follow it")
            results.append(run(name, passage=previous.passage, **params))
        else:
            results.append(run(name, ref=ref, text=text, passage=passage, **params))
    return results


def normalize_steps(steps: Iterable) -> list[tuple[str, dict]]:
    out = []
    for step in steps:
        if isinstance(step, str):
            out.append((step, {}))
        elif isinstance(step, dict):
            out.append((step["tool"], dict(step.get("params") or {})))
        else:
            out.append((step[0], dict(step[1] if len(step) > 1 else {})))
    if not out:
        raise ToolError("a pipeline needs at least one step")
    return out


def check_steps(steps: list[tuple[str, dict]]) -> list[tuple[str, dict]]:
    """Check a whole sequence before any of it runs, so a mistake in step 9 does not leave eight steps done."""
    for position, (name, params) in enumerate(steps, 1):
        spec = registry.get(name)
        registry.resolve_params(spec, params)
        if position < len(steps) and spec.returns != "text":
            raise ToolError(f"step {position} ({name}) returns data, not text, so nothing can follow it; "
                            "put it last or run it separately")
        if position > 1 and spec.takes != "text":
            raise ToolError(f"step {position} ({name}) takes no text, so it cannot follow another step")
    return steps
