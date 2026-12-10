"""The library as tools for a language-model agent.

Three groups of tools are offered: the exploring tools (one per move), the
kernel tools (``kernel_prove``, ``kernel_evaluate``, ``kernel_vocabulary``) for
formal claims, and the session tools for keeping a notebook of the exploration.

:func:`tool_definitions` returns one definition per tool in the shape the
Claude Messages API expects (``name``, ``description``, ``input_schema``);
:func:`handle` executes a tool call and returns a JSON-ready result.  Give
``handle`` a :class:`~remez.session.Session` and every call is logged.

    tools = remez.agent.tool_definitions()
    session = remez.Session.create("Exodus 3:14 under Atbash", actor="agent:claude")
    ...
    for block in response.content:
        if block.type == "tool_use":
            result = remez.agent.handle(block.name, block.input, session=session)
"""
from __future__ import annotations

from typing import Any

from . import kernel, prover, proving, registry
from .language import ParseError
from .narration import readable
from .registry import FAMILIES, ToolError
from .runner import run
from .session import Session

RESERVED = ("ref", "text", "from_step", "note")

_INPUT_PROPERTIES = {
    "ref": {"type": "string", "description": "The Torah text to work on, e.g. 'Genesis 1:1', 'Exodus 14:19-21', "
                                             "'Leviticus 19', 'Deuteronomy', 'Torah'. Give one of ref, text or from_step."},
    "text": {"type": "string", "description": "Hebrew text to work on instead of a reference."},
    "from_step": {"type": "integer", "description": "Work on the text produced by this earlier step of the session."},
}
_NOTE = {"type": "string", "description": "Why you are running this step; stored in the session log."}

SESSION_TOOLS = [
    {"name": "session_note",
     "description": "Record an observation, interpretation or reason in the session log, optionally about one step.",
     "input_schema": {"type": "object", "required": ["text"], "properties": {
         "text": {"type": "string", "description": "The note."},
         "step": {"type": "integer", "description": "The step the note is about."}}}},
    {"name": "session_log",
     "description": "List the steps taken so far in this session: tool, input, parameters and a summary of each output.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "session_output",
     "description": "Fetch the stored output of an earlier step, in full or up to a size limit.",
     "input_schema": {"type": "object", "required": ["step"], "properties": {
         "step": {"type": "integer", "description": "The step number."},
         "max_rows": {"type": "integer", "description": "Longest list to return (default 200)."},
         "max_chars": {"type": "integer", "description": "Most characters of text to return (default 20000)."}}}},
    {"name": "session_finalize",
     "description": "Name the final output of the session, record a free-text summary, and close the session. "
                    "The session is a notebook and the summary is not checked; to establish that something is true, "
                    "use kernel_prove.",
     "input_schema": {"type": "object", "required": ["conclusion"], "properties": {
         "conclusion": {"type": "string", "description": "What was found, and how the steps support it."},
         "step": {"type": "integer", "description": "The step whose output is the final result (default: the last)."}}}},
]


KERNEL_TOOLS = [
    {"name": "kernel_prove",
     "description": "State a formal claim and have the kernel check it. This is the only way to establish that "
                    "something is true: the other tools explore, the kernel judges. Give the claim in the claim "
                    "language, e.g. 'hechrachi(ענג) = hechrachi(נגע)' or 'permutation(ענג, נגע)', and optionally a "
                    "proof: decide (the default: evaluate it), split(p, …) for 'and', case(n, p) for 'or', "
                    "witness(term, p) for 'exists'. Returns whether it is proved, why not if not, the explanation, "
                    "and everything the result rests on. Call kernel_vocabulary for the functions available.",
     "input_schema": {"type": "object", "required": ["claim"], "properties": {
         "claim": {"type": "string", "description": "The proposition to check."},
         "proof": {"type": "string", "description": "The proof; omit to decide by evaluation. It may cite a "
                                                     "theorem from an imported file by name: file_name.theorem_name, "
                                                     "part(file_name.theorem_name, 2), or "
                                                     "instance(file_name.theorem_name, term)."},
         "imports": {"type": "array", "items": {"type": "string"},
                     "description": "Paths of theorem files (.kab) whose proved theorems the proof may cite."},
         "readable": {"type": "boolean", "description": "Also return the result explained in plain English, for "
                                                        "showing to someone who does not read the notation."}}}},
    {"name": "kernel_evaluate",
     "description": "Evaluate a term with the kernel's own definitions, e.g. 'hechrachi(atbash(נגע))' or "
                    "'initials(torah(\"Genesis 1:1\"))'. Returns the value and what it rests on.",
     "input_schema": {"type": "object", "required": ["term"], "properties": {
         "term": {"type": "string", "description": "The term to evaluate."}}}},
    {"name": "kernel_vocabulary",
     "description": "List everything a claim may mention: the kernel's functions with their settings, the named "
                    "claims, the lists to quantify over, and the proof rules.",
     "input_schema": {"type": "object", "properties": {}}},
]


PROVER_TOOLS = [
    {"name": "prover_solve",
     "description": "Search for a proof. Give a goal: a claim that may contain holes, written ?x, where a value, a "
                    "setting or a function belongs, e.g. 'hechrachi(?x) = 248 and occurs(?x, torah(\"Torah\"))', "
                    "'wheel(אב, offset=?k) = תש', '?f(יהוה) = מצפץ'. The prover fills the holes and returns "
                    "complete theorems with proofs, each already checked by the kernel. A goal with no holes is "
                    "proved with its witnesses found for you. Word holes draw on the words of 'pool'.",
     "input_schema": {"type": "object", "required": ["goal"], "properties": {
         "goal": {"type": "string", "description": "The goal, with ?holes."},
         "pool": {"type": "string", "description": "Torah reference whose words are candidates (default Torah)."},
         "limit": {"type": "integer", "description": "Most results to return (default 10)."},
         "readable": {"type": "boolean", "description": "Also explain each result in plain English."}}}},
    {"name": "prover_link",
     "description": "Find chains of moves that connect one text to another text or to a number. Returns theorems "
                    "checked by the kernel, cheapest first, each with its cost and its base rate: how many words "
                    "of the pool stand in the same relation. A link shared by many words is weak evidence; report "
                    "the base rate with any link you cite.",
     "input_schema": {"type": "object", "required": ["source", "target"], "properties": {
         "source": {"type": "string", "description": "A Hebrew word, quoted words, or torah(\"…\")."},
         "target": {"type": "string", "description": "A text, or a number."},
         "depth": {"type": "integer", "description": "Most moves in a chain, 0–3 (default 2)."},
         "families": {"type": "array", "items": {"type": "string", "enum": list(prover.FAMILIES)},
                      "description": "Use only these families."},
         "max_shared": {"type": "integer", "description": "Drop links whose relation more than this many words share."},
         "pool": {"type": "string", "description": "Torah reference used for base rates (default Torah)."},
         "limit": {"type": "integer", "description": "Most results to return (default 10)."},
         "readable": {"type": "boolean", "description": "Also explain each result in plain English."}}}},
]


def tool_definitions(family: str | None = None, session_tools: bool = True, kernel_tools: bool = True) -> list[dict]:
    """Definitions for every tool (or one family), ready to pass as ``tools=`` to the Messages API."""
    definitions = []
    for spec in registry.catalogue(family):
        properties = {p.name: p.schema() for p in spec.params}
        if spec.takes == "text":
            properties.update(_INPUT_PROPERTIES)
        properties["note"] = _NOTE
        description = f"{spec.summary} ({FAMILIES[spec.family].split(' — ')[0]}: {spec.hebrew}"
        description += f"; Pardes Rimmonim {spec.source})" if spec.source != "—" else ")"
        if spec.default_ref:
            description += f" Default text: {spec.default_ref}."
        if spec.example:
            description += f" Example: {spec.example}."
        description += (" Returns text that another tool can take with from_step." if spec.returns == "text"
                        else " Returns data.")
        definitions.append({"name": spec.name, "description": description,
                            "input_schema": {"type": "object", "properties": properties,
                                             "required": [p.name for p in spec.params if p.required]}})
    return (definitions + (KERNEL_TOOLS + PROVER_TOOLS if kernel_tools else [])
            + (SESSION_TOOLS if session_tools else []))


def handle(name: str, arguments: dict | None = None, session: Session | None = None,
           max_rows: int = 50, max_chars: int = 4000) -> dict:
    """Execute a tool call.  Errors come back as ``{"error": ...}`` so the model can correct itself."""
    arguments = dict(arguments or {})
    try:
        if name.startswith("session_"):
            return _session_call(name, arguments, session)
        if name.startswith("kernel_"):
            return _kernel_call(name, arguments)
        if name.startswith("prover_"):
            return _prover_call(name, arguments)
        ref, text, from_step, note = (arguments.pop(key, None) for key in RESERVED)
        if session is None:
            if from_step is not None:
                raise ToolError("from_step needs a session")
            return run(name, ref=ref, text=text, **arguments).to_json(max_rows, max_chars)
        step = session.run(name, ref=ref, text=text, from_step=from_step, note=note or "", **arguments)
        return {"step": step.seq, **step.result.to_json(max_rows, max_chars),
                "stored": step.entry["output"]["file"], "sha256": step.entry["output"]["sha256"]}
    except (ToolError, ParseError, kernel.KernelError, prover.Unsolvable) as error:
        return {"error": str(error)}


def _kernel_call(name: str, arguments: dict) -> dict:
    """Formal claims go straight to the kernel.  They are not logged to a session: a session is a notebook."""
    if name == "kernel_prove":
        certificate = proving.prove(arguments["claim"], arguments.get("proof"), imports=arguments.get("imports"))
        return {**certificate.to_json(), **({"readable": readable(certificate)} if arguments.get("readable") else {})}
    if name == "kernel_evaluate":
        value, assumptions = proving.evaluate(arguments["term"])
        return {"term": arguments["term"], "value": kernel.show_value(value, 4000),
                "rests_on": [a.to_json() for a in assumptions]}
    if name == "kernel_vocabulary":
        return proving.vocabulary()
    raise ToolError(f"no tool named {name!r}")


def _prover_call(name: str, arguments: dict) -> dict:
    """Searches return theorems the kernel has already checked; the explanation of each is left out for brevity."""
    if name == "prover_solve":
        search = prover.solve(arguments["goal"], pool=arguments.get("pool", "Torah"), limit=arguments.get("limit", 10))
    elif name == "prover_link":
        families = tuple(arguments["families"]) if arguments.get("families") else None
        search = prover.link(arguments["source"], arguments["target"], depth=arguments.get("depth", 2),
                             families=families, pool=arguments.get("pool", "Torah"),
                             limit=arguments.get("limit", 10), max_shared=arguments.get("max_shared"))
    else:
        raise ToolError(f"no tool named {name!r}")
    out = search.to_json()
    for found, original in zip(out["found"], search.found):
        certificate = found.pop("certificate")
        found.update(proved=certificate["proved"], rests_on=certificate["rests_on"])
        if arguments.get("readable"):
            found["readable"] = readable(original.certificate)
    return out


def _session_call(name: str, arguments: dict, session: Session | None) -> dict:
    if session is None:
        raise ToolError(f"{name} needs a session")
    if name == "session_note":
        entry = session.note(arguments["text"], arguments.get("step"))
        return {"logged": entry["seq"]}
    if name == "session_log":
        return {"session": session.info, "entries": [_brief(e) for e in session.entries()[1:]]}
    if name == "session_output":
        return session.output(int(arguments["step"])).to_json(arguments.get("max_rows", 200),
                                                              arguments.get("max_chars", 20000))
    if name == "session_finalize":
        entry = session.finalize(arguments.get("conclusion", ""), arguments.get("step"))
        return {"closed": True, "final_step": entry["step"], "lineage": entry["lineage"]}
    raise ToolError(f"no tool named {name!r}")


def _brief(entry: dict) -> dict:
    if entry["type"] != "step":
        return {k: entry[k] for k in ("seq", "type", "actor", "text", "step", "conclusion") if k in entry}
    origin = entry["input"]
    source: Any = origin.get("ref") or (f"step {origin['step']}" if origin["source"] == "step" else origin["source"])
    return {"seq": entry["seq"], "type": "step", "tool": entry["tool"], "input": source,
            "params": {k: v for k, v in entry["params"].items() if v is not None},
            "output": entry["output"]["summary"], "note": entry["note"]}
