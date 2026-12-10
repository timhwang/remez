"""The catalogue of tools.

Every operation in the library is registered here once, with its family, its
Hebrew name, where the Ramak discusses it, and a typed list of parameters.
The command line, the session log and the agent interface are all generated
from this catalogue, so a tool added with :func:`tool` appears everywhere.

A tool either *transforms* text (it returns a :class:`Passage`, so another
tool can follow it) or *reads* text (it returns plain data: numbers, lists,
tables).  A few tools take no text at all and only build a table.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Callable

from .text import SCOPES, Passage

FAMILIES = {
    "tzeruf": "צירוף — reorder or vocalize letters (Pardes Rimmonim 30.1–4)",
    "temurah": "תמורה — exchange one letter for another (30.5–7)",
    "gematria": "גימטריא — turn a spelling into a number (30.8)",
    "notarikon": "נוטריקון ודילוג — select letters by position (30.1, 30.8)",
    "torah": "The text itself: read and count",
}


class ToolError(ValueError):
    """A tool was called with something it cannot work on."""


@dataclass(frozen=True)
class Param:
    name: str
    type: str  # JSON-schema type: string, integer, boolean, array, object
    default: Any = None
    help: str = ""
    choices: tuple | None = None
    required: bool = False

    def schema(self) -> dict:
        schema: dict = {"type": self.type, "description": self.help}
        if self.choices:
            schema["enum"] = list(self.choices)
        if self.type == "array":
            schema["items"] = {}
        if self.default is not None:
            schema["default"] = self.default
        return schema


@dataclass(frozen=True)
class Tool:
    name: str
    family: str
    hebrew: str
    source: str
    summary: str
    takes: str  # "text" or "none"
    returns: str  # "text" or "data"
    params: tuple[Param, ...]
    run: Callable
    default_ref: str | None = None
    example: str = ""

    def describe(self) -> dict:
        return {
            "name": self.name,
            "family": self.family,
            "hebrew": self.hebrew,
            "source": self.source,
            "summary": self.summary,
            "takes": self.takes,
            "returns": self.returns,
            "default_ref": self.default_ref,
            "params": [
                {"name": p.name, "type": p.type, "default": p.default, "help": p.help,
                 "choices": list(p.choices) if p.choices else None, "required": p.required}
                for p in self.params
            ],
            "example": self.example,
        }


@dataclass
class Result:
    """What a tool returned, in a form that can be printed, stored and hashed."""

    tool: str
    params: dict
    kind: str  # "text" or "data"
    passage: Passage | None = None
    data: Any = None
    summary: str = ""

    def content(self) -> str:
        """The exact bytes that are stored as the step's output and hashed."""
        if self.kind == "text":
            return self.passage.to_tsv()
        return json.dumps(self.data, ensure_ascii=False, sort_keys=True, indent=1) + "\n"

    def fingerprint(self) -> str:
        return hashlib.sha256(self.content().encode("utf-8")).hexdigest()

    def to_json(self, max_rows: int | None = None, max_chars: int | None = None) -> dict:
        out: dict = {"tool": self.tool, "params": self.params, "kind": self.kind, "summary": self.summary}
        if self.kind == "text":
            text = self.passage.text
            out["counts"] = self.passage.counts()
            if max_chars is not None and len(text) > max_chars:
                out["text"], out["truncated"] = text[:max_chars], True
            else:
                out["text"] = text
        else:
            out["data"] = compact(self.data, max_rows) if max_rows is not None else self.data
        return out


TOOLS: dict[str, Tool] = {}

# Parameters shared by many tools.
def scope_param(default: str, extra: str = "") -> Param:
    return Param("scope", "string", default,
                 "What counts as one unit: each word, each verse, or the whole passage. " + extra,
                 choices=SCOPES)


FINAL_FORMS = Param("final_forms", "boolean", True,
                    "Write the result the usual way, with final shapes (ך ם ן ף ץ) at word ends only. "
                    "Turn off to keep plain medial letters.")


def tool(name: str, *, family: str, hebrew: str, source: str, summary: str, takes: str = "text",
         returns: str = "text", params: tuple[Param, ...] = (), default_ref: str | None = None,
         example: str = "") -> Callable:
    """Register a function as a tool."""
    assert family in FAMILIES and takes in ("text", "none") and returns in ("text", "data")
    # these names select the input and annotate the step; a tool may not reuse them
    assert not {p.name for p in params} & {"ref", "text", "from_step", "note", "passage"}, name

    def register(function: Callable) -> Callable:
        assert name not in TOOLS, name
        TOOLS[name] = Tool(name, family, hebrew, source, summary, takes, returns, tuple(params),
                           function, default_ref, example)
        return function

    return register


def get(name: str) -> Tool:
    load()
    try:
        return TOOLS[name]
    except KeyError:
        near = [n for n in TOOLS if name.lower() in n] or sorted(TOOLS)
        raise ToolError(f"no tool named {name!r}; did you mean: {', '.join(near[:8])}") from None


def catalogue(family: str | None = None) -> list[Tool]:
    load()
    return [t for t in TOOLS.values() if family in (None, t.family)]


def load() -> None:
    """Import the family modules so that their tools are registered."""
    from . import gematria, notarikon, temurah, torah_tools, tzeruf  # noqa: F401


def resolve_params(spec: Tool, given: dict) -> dict:
    """Check the arguments of a call and fill in the defaults."""
    known = {p.name: p for p in spec.params}
    unknown = set(given) - set(known)
    if unknown:
        raise ToolError(f"{spec.name} has no parameter {', '.join(sorted(unknown))}; "
                        f"it takes: {', '.join(known) or 'nothing'}")
    resolved = {}
    for p in spec.params:
        if given.get(p.name) is None:
            if p.required:
                raise ToolError(f"{spec.name} needs the parameter {p.name!r}: {p.help}")
            resolved[p.name] = p.default
            continue
        resolved[p.name] = _coerce(spec, p, given[p.name])
    return resolved


def _coerce(spec: Tool, p: Param, value: Any) -> Any:
    try:
        if p.type == "integer" and not isinstance(value, bool):
            value = int(value)
        elif p.type == "boolean" and isinstance(value, str):
            value = {"true": True, "yes": True, "1": True, "false": False, "no": False, "0": False}[value.lower()]
        elif p.type == "string":
            value = str(value)
        elif p.type == "array" and isinstance(value, str):
            value = [part for part in value.replace(",", " ").split() if part]
        elif p.type == "object" and not isinstance(value, dict):
            raise ValueError
    except (ValueError, KeyError):
        raise ToolError(f"{spec.name}: {p.name} should be {p.type}, got {value!r}") from None
    if p.choices and value not in p.choices:
        raise ToolError(f"{spec.name}: {p.name} must be one of {', '.join(map(str, p.choices))}, not {value!r}")
    return value


def call(name: str, passage: Passage | None = None, **params: Any) -> Result:
    """Run one tool on a passage.  This is the single entry point for every caller."""
    spec = get(name)
    resolved = resolve_params(spec, params)
    if spec.takes == "text":
        if passage is None:
            raise ToolError(f"{name} needs text to work on: give a Torah reference, some Hebrew text, "
                            "or the output of an earlier step")
        if not passage.letters:
            raise ToolError(f"{name}: the input has no Hebrew letters")
        output = spec.run(passage, **resolved)
    else:
        output = spec.run(**resolved)
    if spec.returns == "text":
        counts = output.counts()
        summary = f"{counts['letters']} letters, {counts['words']} words, {counts['verses']} lines: {output.preview(80)}"
        return Result(name, resolved, "text", passage=output, summary=summary)
    summary = output.pop("summary", "") if isinstance(output, dict) else ""
    return Result(name, resolved, "data", data=output, summary=summary)


def compact(data: Any, max_rows: int) -> Any:
    """Shorten long lists inside a result so that it can be shown or sent to a model."""
    if isinstance(data, dict):
        return {key: compact(item, max_rows) for key, item in data.items()}
    if isinstance(data, list):
        shown = [compact(item, max_rows) for item in data[:max_rows]]
        if len(data) > max_rows:
            shown.append(f"… {len(data) - max_rows} more (of {len(data)})")
        return shown
    return data


#: The most arrangements, forms or rows one call may write out.
BUDGET = 200_000


def check_budget(rows: int, name: str) -> None:
    if rows > BUDGET:
        raise ToolError(f"{name} would write {rows:,} items (the limit is {BUDGET:,}). "
                        "Lower 'limit', choose a smaller selection, or use a counting tool instead.")


def big(number: int) -> int | str:
    """Integers stay integers while every JSON reader can hold them exactly."""
    return number if abs(number) < 2 ** 53 else str(number)
