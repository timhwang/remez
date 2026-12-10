"""State a claim, check it with the kernel, and report the outcome.

    import remez

    remez.prove("hechrachi(ענג) = hechrachi(נגע)").proved                       # True
    remez.prove("permutation(ענג, נגע)", by="witness([2, 3, 1])").explanation
    remez.check_file("theorems/chart.kab")                                      # a list of certificates
    remez.evaluate("hechrachi(atbash(נגע))")                                    # (216, [what it rests on])

This module reads text and formats reports.  The judgement itself is made by
:mod:`remez.kernel`; see :mod:`remez.language` for the notation.
"""
from __future__ import annotations

import hashlib
import os
import pathlib
from dataclasses import dataclass, field
from typing import Any

from . import kernel, language
from .kernel import Assumption, Certificate, Step, Theorem
from .language import ParseError

EXTENSION = ".kab"


@dataclass
class Checked:
    """One theorem file after checking."""

    certificates: list  # one for each of its theorems, in order
    proved: dict  # its theorems by name, as the kernel recorded them; None for one that failed
    imports: list = field(default_factory=list)  # what it imported, and how that fared
    sha256: str = ""


class Loader:
    """Checks theorem files and follows their imports.

    One loader is one run of checking.  A file is checked once however many
    others import it, and a theorem can be cited only if the kernel proved it
    during this run: nothing is taken on trust from an earlier run or from disk.

    An import is looked for beside the file that asks for it, then in each
    library folder: those given here, then those named in ``$REMEZ_LIBRARY``.
    An import written ``"masorah/0007-israel-rearranged"`` names an entry of a
    shared library that ``remez library sync`` has downloaded.
    """

    def __init__(self, budget: int = kernel.BUDGET, library: list | None = None) -> None:
        self.budget = budget
        named = [d for d in os.environ.get("REMEZ_LIBRARY", "").split(os.pathsep) if d]
        self.library = [pathlib.Path(d) for d in list(library or []) + named]
        self.done: dict[pathlib.Path, Checked] = {}
        self.loading: list[pathlib.Path] = []

    def file(self, path: str | pathlib.Path) -> Checked:
        path = pathlib.Path(path).resolve()
        if path in self.done:
            return self.done[path]
        if path in self.loading:
            chain = " imports ".join(p.name for p in self.loading[self.loading.index(path):] + [path])
            raise ParseError(f"imports go round in a circle: {chain}", 0)
        source = path.read_text(encoding="utf-8")
        self.loading.append(path)
        try:
            checked = self.source(source, path.parent)
        finally:
            self.loading.pop()
        self.done[path] = checked
        return checked

    def source(self, source: str, folder: str | pathlib.Path = ".") -> Checked:
        module = language.parse_module(source)
        known, imports = self.scope([(item.path, item.name, item.line) for item in module.imports], folder)
        certificates = [kernel.check_theorem(theorem, module.definitions, self.budget, known=known)
                        for theorem in module.theorems]
        return Checked(certificates, {t.name: known.get(t.name) for t in module.theorems}, imports,
                       hashlib.sha256(source.encode("utf-8")).hexdigest())

    def scope(self, imports: list, folder: str | pathlib.Path = ".") -> tuple[dict, list]:
        """The theorems that may be cited after these imports, as ``prefix.name``."""
        known: dict = {}
        summary = []
        for path, name, line in imports:
            target = self.find(path, pathlib.Path(folder), line)
            try:
                imported = self.file(target)
            except OSError as error:
                raise ParseError(f'cannot read "{path}": {error.strerror}', line) from None
            for theorem, proved in imported.proved.items():
                known[f"{name}.{theorem}"] = proved
            summary.append({"name": name, "file": str(target), "theorems": len(imported.certificates),
                            "proved": sum(c.proved for c in imported.certificates)})
        return known, summary

    def find(self, path: str, folder: pathlib.Path, line: int = 0) -> pathlib.Path:
        tried = [folder] + self.library
        for base in tried:
            for candidate in (base / path, base / f"{path}{EXTENSION}"):
                if candidate.is_file():
                    return candidate
        from . import library  # a shared library downloaded to this machine: import "masorah/0007-…"
        try:
            shared = library.locate(path)
        except library.LibraryError as error:
            raise ParseError(f'cannot import "{path}": {error}', line) from None
        if shared:
            return shared
        raise ParseError(f'cannot find "{path}" to import; looked in ' + ", ".join(str(t) for t in tried), line)


def prove(claim: str, by: str | None = None, name: str = "claim", budget: int = kernel.BUDGET,
          imports: list | None = None, library: list | None = None) -> Certificate:
    """Check one claim.  With no ``by``, the claim is decided by evaluation.

    ``imports`` names theorem files whose theorems the proof may cite, as
    ``file_name.theorem_name``.
    """
    proof = language.parse_proof(by) if by else kernel.Decide()
    known = None
    if imports:
        wanted = [(str(path), pathlib.Path(path).name.removesuffix(EXTENSION), 0) for path in imports]
        known, _ = Loader(budget, library).scope(wanted)
    return kernel.check_theorem(Theorem(name, language.parse_proposition(claim), proof), budget=budget, known=known)


def check_source(source: str, budget: int = kernel.BUDGET, folder: str | pathlib.Path = ".",
                 library: list | None = None) -> list[Certificate]:
    """Check every theorem in a piece of text.  Raises :class:`ParseError` if it cannot be read.

    Imports are looked for in ``folder`` and then in the library folders.
    """
    return Loader(budget, library).source(source, folder).certificates


def check_file(path: str | pathlib.Path, budget: int = kernel.BUDGET, library: list | None = None) -> list[Certificate]:
    """Check a theorem file, and whatever it imports.  Returns the certificates of its own theorems."""
    return Loader(budget, library).file(path).certificates


def evaluate(term: str, budget: int = kernel.BUDGET) -> tuple[Any, list[Assumption]]:
    """The value of a term, and what that value rests on."""
    return kernel.value_of(language.parse_term(term), budget=budget)


def theorem_files(paths: list[str]) -> list[pathlib.Path]:
    """The files named, and the ``.kab`` files inside any folders named."""
    files: list[pathlib.Path] = []
    for path in map(pathlib.Path, paths):
        files.extend(sorted(path.rglob(f"*{EXTENSION}")) if path.is_dir() else [path])
    return files


def file_report(path: pathlib.Path, budget: int = kernel.BUDGET, loader: Loader | None = None) -> dict:
    """Check one file and return everything about the outcome as plain data.

    Pass the same ``loader`` for every file of a run, so that a file imported
    by several others is checked once.
    """
    loader = loader or Loader(budget)
    report: dict = {"file": str(path), "kernel": kernel.VERSION, "error": None, "certificates": [], "imports": []}
    try:
        checked = loader.file(path)
        report.update(sha256=checked.sha256, certificates=checked.certificates, imports=checked.imports)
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
    if certificate.uses:
        lines.append("    cites: " + ", ".join(certificate.uses))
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
            {"rule": "name", "fits": "any claim", "meaning": "the claim is word for word an earlier theorem's statement"},
            {"rule": "part(name, i)", "fits": "any claim", "meaning": "the earlier theorem is P1 and … and Pn; the claim is Pi"},
            {"rule": "instance(name, t)", "fits": "any claim",
             "meaning": "the earlier theorem is forall x in LIST, P; t is in LIST; the claim is P with t for x"},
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
