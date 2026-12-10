"""State a claim, check it with the kernel, and report the outcome.

    import kabbalah

    kabbalah.prove("hechrachi(ענג) = hechrachi(נגע)").proved                       # True
    kabbalah.prove("permutation(ענג, נגע)", by="witness([2, 3, 1])").explanation
    kabbalah.check_file("theorems/chart.kab")                                      # a list of certificates
    kabbalah.evaluate("hechrachi(atbash(נגע))")                                    # (216, [what it rests on])

This module reads text and formats reports.  The judgement itself is made by
:mod:`kabbalah.kernel`; see :mod:`kabbalah.language` for the notation.
"""
from __future__ import annotations

import hashlib
import pathlib
from typing import Any

from . import kernel, language
from .kernel import Assumption, Certificate, Step, Theorem
from .language import ParseError

EXTENSION = ".kab"


def prove(claim: str, by: str | None = None, name: str = "claim", budget: int = kernel.BUDGET) -> Certificate:
    """Check one claim.  With no ``by``, the claim is decided by evaluation."""
    proof = language.parse_proof(by) if by else kernel.Decide()
    return kernel.check_theorem(Theorem(name, language.parse_proposition(claim), proof), budget=budget)


def check_source(source: str, budget: int = kernel.BUDGET) -> list[Certificate]:
    """Check every theorem in a piece of text.  Raises :class:`ParseError` if it cannot be read."""
    definitions, theorems = language.parse_file(source)
    return [kernel.check_theorem(theorem, definitions, budget) for theorem in theorems]


def check_file(path: str | pathlib.Path, budget: int = kernel.BUDGET) -> list[Certificate]:
    return check_source(pathlib.Path(path).read_text(encoding="utf-8"), budget)


def evaluate(term: str, budget: int = kernel.BUDGET) -> tuple[Any, list[Assumption]]:
    """The value of a term, and what that value rests on."""
    return kernel.value_of(language.parse_term(term), budget=budget)


def theorem_files(paths: list[str]) -> list[pathlib.Path]:
    """The files named, and the ``.kab`` files inside any folders named."""
    files: list[pathlib.Path] = []
    for path in map(pathlib.Path, paths):
        files.extend(sorted(path.rglob(f"*{EXTENSION}")) if path.is_dir() else [path])
    return files


def file_report(path: pathlib.Path, budget: int = kernel.BUDGET) -> dict:
    """Check one file and return everything about the outcome as plain data."""
    report: dict = {"file": str(path), "kernel": kernel.VERSION, "error": None, "certificates": []}
    try:
        source = path.read_text(encoding="utf-8")
        report["sha256"] = hashlib.sha256(source.encode("utf-8")).hexdigest()
        report["certificates"] = check_source(source, budget)
    except OSError as error:
        report["error"] = f"cannot read {path}: {error.strerror}"
    except ParseError as error:
        report["error"] = str(error)
    return report

# -- reports for people -------------------------------------------------------

def describe(certificate: Certificate, explain: bool = False) -> str:
    """One checked theorem, in words."""
    lines = [f"{'✓' if certificate.proved else '✗'} {certificate.name}", f"    {certificate.statement}"]
    if not certificate.proved:
        lines.append(f"    NOT PROVED ({certificate.problem}): {certificate.reason}")
        return "\n".join(lines)
    if explain and certificate.explanation:
        lines += _explain(certificate.explanation, 4)
    lines += rests_on(certificate.assumptions, "    ")
    return "\n".join(lines)


def _explain(step: Step, indent: int, top: bool = True) -> list[str]:
    pad = " " * indent
    lines = [] if top else [f"{pad}{step.claim}"]
    lines.append(f"{pad}← {step.how}" + (f": {step.detail}" if step.detail else ""))
    lines += [f"{pad}    {term}  is  {value}" for term, value in step.values]
    for part in step.parts:
        lines += _explain(part, indent + 4, top=False)
    return lines


def rests_on(assumptions: list[Assumption], pad: str = "") -> list[str]:
    """What a result depends on, grouped for reading."""
    if not assumptions:
        return [f"{pad}rests on: nothing beyond the letters and their values"]
    lines = [f"{pad}rests on:"]
    grouped: dict[str, list[Assumption]] = {}
    for assumption in assumptions:
        grouped.setdefault(assumption.kind, []).append(assumption)
    for kind, group in grouped.items():
        if kind in ("letter name", "number word", "vowel set"):
            lines.append(f"{pad}  {kind + 's':13} " + ", ".join(f"{a.name} = {a.value}" for a in group))
            continue
        for a in group:
            mark = {True: "  (stated)", False: "  (default)", None: ""}[a.stated]
            value = a.value if kind != "text" else a.value[: a.value.index("sha256") + 19] + "…"
            lines.append(f"{pad}  {kind:13} {a.name}: {value}{mark}")
    return lines

# -- the vocabulary -----------------------------------------------------------

def vocabulary() -> dict:
    """Everything a claim may mention, as data: for documentation and for programs that write proofs."""
    functions = []
    for d in kernel.DEFINITIONS.values():
        functions.append({
            "name": d.name, "family": d.family, "takes": list(d.takes), "returns": d.returns, "doc": d.doc, "tool": d.tool,
            "settings": [{"name": name, "kind": o.kind, "required": o.default is kernel.definitions.REQUIRED,
                          "default": None if o.default is kernel.definitions.REQUIRED else o.default,
                          "choices": list(o.choices), "doc": o.doc} for name, o in d.options.items()]})
    return {
        "kernel": kernel.VERSION,
        "functions": functions,
        "claims": [{"name": name, "arguments": count, "doc": doc} for name, (count, _, doc) in kernel.PREDICATES.items()],
        "lists": [{"name": name, "members": [s.name for s in members]} for name, members in kernel.CONSTANTS.items()],
        "sources": [
            {"form": 'torah("REFERENCE")', "returns": "text", "doc": "A place in the Torah, consonants only."},
            {"form": 'pointed_torah("REFERENCE")', "returns": "vocalized", "doc": "A place in the Torah with its vowels."},
            {"form": 'pointed("HEBREW WITH VOWEL SIGNS")', "returns": "vocalized", "doc": "Hebrew typed with vowels."},
        ],
        "vowels": {"signs": list(_vowel_table()["signs"]), "sets": _vowel_table()["sets"]},
        "comparisons": ["=", "!=", "<", "<=", ">", ">="],
        "connectives": ["and", "or", "not", "exists x in LIST, P", "forall x in LIST, P"],
        "proofs": [
            {"rule": "decide", "fits": "any claim", "meaning": "evaluate the claim; it must come out true"},
            {"rule": "split(p1, …, pn)", "fits": "P1 and … and Pn", "meaning": "pi proves Pi"},
            {"rule": "case(i, p)", "fits": "P1 or … or Pn", "meaning": "p proves Pi"},
            {"rule": "witness(t, p)", "fits": "exists x in LIST, P", "meaning": "t is in LIST and p proves P for x = t"},
        ],
    }


def describe_vocabulary() -> str:
    words = vocabulary()
    lines = [f"Kernel {words['kernel']}: what a claim may mention.", ""]
    for family in ("structure", "tzeruf", "temurah", "gematria", "notarikon", "vowels"):
        lines.append(family.upper())
        for f in (f for f in words["functions"] if f["family"] == family):
            settings = [s["name"] + "=" + ("…" if s["required"] else _default(s["default"])) for s in f["settings"]]
            signature = f"{f['name']}({', '.join(f['takes'] + settings)}) → {f['returns']}"
            lines.append(f"  {signature}")
            lines.append(f"      {f['doc']}" + (f"  [tool: {f['tool']}]" if f["tool"] else ""))
        lines.append("")
    lines.append("TEXT")
    lines += ['  torah("Genesis 1:1") → text', "      A place in the Torah, by the same references the tools take.",
              '  pointed_torah("Genesis 1:1") → vocalized', "      The same place with its vowels.",
              '  pointed("אִבָ") → vocalized', "      Hebrew typed with its vowel signs.", ""]
    lines.append("NAMED CLAIMS")
    lines += [f"  {c['doc']}" for c in words["claims"]]
    lines += ["", "LISTS TO QUANTIFY OVER"]
    lines += [f"  {entry['name']} = {', '.join(entry['members'])}" for entry in words["lists"]]
    lines += ["  a..b (numbers), [x, y, …], words(x), verses(x), orders(n), vowel_patterns(n, set=…)", "", "PROOFS"]
    lines += [f"  {p['rule']:20} for {p['fits']:22} {p['meaning']}" for p in words["proofs"]]
    return "\n".join(lines)


def _vowel_table() -> dict:
    return kernel.definitions._data("vowels")


def _default(value: Any) -> str:
    return "none" if value is None else "true" if value is True else "false" if value is False else str(value)
