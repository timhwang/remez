"""Filling the holes of a goal.

A goal is a claim with blanks: ``?x`` where a value, a setting or a function
belongs.  Solving it means finding things to put in the blanks so that the
claim becomes true, and then proving the completed claim.

A hole is filled in one of four ways, tried in this order:

* **directly** — ``?n`` alone on one side of ``=``: evaluate the other side;
* **backwards** — the hole sits inside operations that can be undone
  (``atbash(?x) = …``): undo them;
* **by lookup** — the hole sits inside an operation that cannot be undone
  (``hechrachi(?x) = 248``): look the value up in a table of the pool's words;
* **by trying** — a setting with few possible values, or a function: try each.

Holes that stand for words draw on a *pool*: the words of the text named in
``occurs(?x, …)`` if the goal has one, otherwise the words of the whole Torah.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterator

from .. import hebrew
from ..kernel.checker import Certificate, check_theorem, evaluate, holds
from ..kernel.definitions import DEFINITIONS, KernelError, _data
from ..kernel.terms import (All, Arith, Call, Compare, Either, ListOf, Literal, Name, Not, Predicate, Quantified,
                            Reference, Symbol, Text, Theorem, show)
from ..language import is_hole, parse_goal
from . import moves
from .pool import Pool, pool
from .proofs import find_proof, ordering, searching, term_of

#: The most solutions counted before the prover stops looking.
LOOK_AT_MOST = 5000
#: The largest step tried when looking for a word at equal intervals.
MAX_STEP = 200


class Unsolvable(Exception):
    """The goal has a form the prover does not know how to attack."""


@dataclass
class Found:
    """One result: a complete claim, its proof, and the kernel's verdict on it."""

    statement: str
    proof: str
    certificate: Certificate
    filled: dict = field(default_factory=dict)  # hole → what was put there
    cost: int | None = None
    notes: list = field(default_factory=list)
    shared_by: int | None = None  # how many words of the pool stand in the same relation
    pool_size: int | None = None

    def to_json(self) -> dict:
        return {"statement": self.statement, "proof": self.proof, "filled": self.filled, "cost": self.cost,
                "notes": self.notes, "shared_by": self.shared_by, "pool_size": self.pool_size,
                "certificate": self.certificate.to_json()}


@dataclass
class Search:
    """Everything a search turned up."""

    goal: str
    found: list = field(default_factory=list)
    total: int = 0  # solutions counted, of which ``found`` holds the first few
    complete: bool = True  # False if the prover stopped before looking everywhere
    notes: list = field(default_factory=list)

    def to_json(self) -> dict:
        return {"goal": self.goal, "total": self.total, "complete": self.complete, "notes": self.notes,
                "found": [f.to_json() for f in self.found]}

# -- holes --------------------------------------------------------------------

def fill(node: Any, bindings: dict) -> Any:
    """The goal with some holes replaced.  A function hole is bound to a Move, any other hole to a term."""
    if is_hole(node):
        return bindings.get(node.name, node)
    if isinstance(node, Call):
        args = tuple(fill(a, bindings) for a in node.args)
        options = tuple((name, fill(term, bindings)) for name, term in node.options)
        move = bindings.get(node.function) if node.function.startswith("?") else None
        if move is not None:
            return Call(move.function, args, options + move.term(None).options)
        return Call(node.function, args, options)
    if isinstance(node, ListOf):
        return ListOf(tuple(fill(item, bindings) for item in node.items))
    if isinstance(node, Arith):
        return Arith(node.op, fill(node.left, bindings), fill(node.right, bindings))
    if isinstance(node, Compare):
        return Compare(node.op, fill(node.left, bindings), fill(node.right, bindings))
    if isinstance(node, (All, Either)):
        return type(node)(tuple(fill(part, bindings) for part in node.parts))
    if isinstance(node, Not):
        return Not(fill(node.body, bindings))
    if isinstance(node, Quantified):
        return Quantified(node.kind, node.variable, fill(node.domain, bindings), fill(node.body, bindings))
    if isinstance(node, Predicate):
        return Predicate(node.name, tuple(fill(arg, bindings) for arg in node.args))
    return node


def roles(goal: Any) -> dict:
    """Each hole of the goal and the part it plays: a function, a setting of some function, or a value."""
    found: dict = {}

    def note(name: str, role: tuple) -> None:
        if found.setdefault(name, role)[0] != role[0]:
            raise Unsolvable(f"{name} is used in two different ways; use a separate hole for each")

    def scan(node: Any) -> None:
        if is_hole(node):
            note(node.name, ("value",))
        elif isinstance(node, Call):
            if node.function.startswith("?"):
                note(node.function, ("function",))
            for arg in node.args:
                scan(arg)
            for name, term in node.options:
                if is_hole(term):
                    if node.function.startswith("?"):
                        raise Unsolvable(f"{term.name} is a setting of the unknown function {node.function}; "
                                         "the prover fills the function and its settings together")
                    note(term.name, ("setting", node.function, name))
                else:
                    scan(term)
        elif isinstance(node, ListOf):
            for item in node.items:
                scan(item)
        elif isinstance(node, (Arith, Compare)):
            scan(node.left), scan(node.right)
        elif isinstance(node, (All, Either)):
            for part in node.parts:
                scan(part)
        elif isinstance(node, Not):
            scan(node.body)
        elif isinstance(node, Quantified):
            scan(node.domain), scan(node.body)
        elif isinstance(node, Predicate):
            for arg in node.args:
                scan(arg)

    scan(goal)
    return found


def open_holes(node: Any) -> set:
    return set(roles_quietly(node))


def roles_quietly(node: Any) -> dict:
    try:
        return roles(node)
    except Unsolvable:
        return {"?": ("value",)}

# -- the solver ---------------------------------------------------------------

class Solver:
    def __init__(self, goal: Any, pool_reference: str = "Torah") -> None:
        self.goal = goal
        self.parts = list(goal.parts) if isinstance(goal, All) else [goal]
        self.roles = roles(goal)
        self.ctx = searching()
        self.default_pool = pool_reference
        self.used_pool: Pool | None = None
        rank = {"function": 0, "setting": 1, "value": 2}
        self.order = sorted(self.roles, key=lambda name: rank[self.roles[name][0]])

    def solutions(self) -> Iterator[dict]:
        yield from self._assign(self.order, {})

    def _assign(self, order: list, bindings: dict) -> Iterator[dict]:
        order = [name for name in order if name not in bindings]
        if not order:
            yield bindings
            return
        for candidate in self._candidates(order[0], bindings):
            extended = {**bindings, **(candidate if isinstance(candidate, dict) else {order[0]: candidate})}
            if self._consistent(extended):
                yield from self._assign(order[1:], extended)

    def _consistent(self, bindings: dict) -> bool:
        """No part of the goal that is now complete is false."""
        for part in self.parts:
            filled = fill(part, bindings)
            if not open_holes(filled):
                try:
                    if not holds(filled, {}, self.ctx):
                        return False
                except KernelError:
                    return False
        return True

    def _value(self, term: Any) -> Any:
        return evaluate(term, {}, self.ctx)

    # -- candidates for one hole ------------------------------------------
    def _candidates(self, name: str, bindings: dict) -> Iterator[Any]:
        role = self.roles[name]
        filled = [fill(part, bindings) for part in self.parts]
        if role[0] == "function":
            yield from moves.text_moves() + moves.reckonings()
        elif role[0] == "setting":
            yield from self._setting_candidates(name, role[1], role[2], filled)
        else:
            yield from self._value_candidates(name, filled)

    def _setting_candidates(self, name: str, function: str, option: str, filled: list) -> Iterator[Any]:
        hole = Name(name)
        for part in filled:  # forms whose answer can be computed
            if isinstance(part, Compare) and part.op == "=":
                for mine, other in ((part.left, part.right), (part.right, part.left)):
                    direct = self._solve_setting(mine, other, hole, option)
                    if direct is not None:
                        yield from direct
                        return
        definition = DEFINITIONS.get(function)
        spec = definition.options.get(option) if definition else None
        if spec is None:
            raise Unsolvable(f"{function} has no setting {option!r}")
        if spec.kind == "bool":
            yield from (Name("true"), Name("false"))
        elif spec.kind == "symbol":
            yield from (Name(choice) for choice in (spec.choices or _data("alphabets")))
        elif spec.kind == "int" and (function, option) in moves.SETTING_RANGES:
            yield from (Literal(n) for n in moves.SETTING_RANGES[(function, option)])
        else:
            raise Unsolvable(f"the prover cannot search for {option}= in {function}(…) here; give it a value, "
                             f"or put a complete text on the other side of '='")

    def _solve_setting(self, mine: Any, other: Any, hole: Name, option: str) -> list | None:
        if not isinstance(mine, Call) or open_holes(other) or dict(mine.options).get(option) != hole:
            return None
        if any(open_holes(arg) for arg in mine.args):
            return None
        try:
            source, target = self._value(mine.args[0]), self._value(other)
        except KernelError:
            return []
        if mine.function == "rearrange" and option == "order":
            if isinstance(source, Text) and isinstance(target, Text) and len(source.words) == len(target.words) == 1:
                order = ordering(source.words[0], target.words[0])
                return [term_of(order)] if order else []
        if mine.function == "vocalize" and option == "vowels" and hasattr(target, "vowels"):
            return [term_of(target.vowels)]
        if mine.function == "skip" and option in ("start", "step") and isinstance(source, Text) and isinstance(target, Text):
            return self._intervals(mine, source, target)
        return None

    def _intervals(self, call: Call, source: Text, target: Text) -> list:
        """Starts and steps at which the letters of ``target`` stand in ``source`` at equal intervals."""
        options = dict(call.options)
        letters, wanted = hebrew.fold(source.letters), hebrew.fold(target.letters)
        if not wanted:
            return []
        fixed = {}
        for key in ("start", "step"):
            if not is_hole(options.get(key)):
                fixed[key] = self._value(options[key])
        starts = [fixed["start"]] if "start" in fixed else [i + 1 for i, c in enumerate(letters) if c == wanted[0]]
        steps = [fixed["step"]] if "step" in fixed else range(1, MAX_STEP + 1)
        found = []
        for start in starts:
            for step in steps:
                last = start + step * (len(wanted) - 1)
                if 1 <= last <= len(letters) and all(letters[start - 1 + step * i] == c for i, c in enumerate(wanted)):
                    binding = {options[key].name: Literal(value) for key, value in (("start", start), ("step", step))
                               if is_hole(options.get(key))}
                    found.append(binding)
                    if len(found) >= 1000:
                        return found
        return found

    def _value_candidates(self, name: str, filled: list) -> Iterator[Any]:
        hole = Name(name)
        comparisons = [(mine, other) for part in filled if isinstance(part, Compare) and part.op == "="
                       for mine, other in ((part.left, part.right), (part.right, part.left)) if not open_holes(other)]
        for mine, other in comparisons:  # directly
            if mine == hole:
                try:
                    yield term_of(self._value(other))
                except KernelError:
                    pass
                return
        for mine, other in comparisons:  # backwards
            try:
                undone = self._undo(mine, hole, self._value(other))
            except KernelError:
                continue
            if undone is not None:
                yield term_of(undone)
                return
        candidates = self._pool_for(hole, filled)  # by lookup, or else every word of the pool
        best = None
        for part in filled:
            keyed = self._key(part, hole)
            if keyed is not None:
                table_name, key, wanted = keyed
                matching = candidates.table(table_name, key).get(wanted, [])
                if best is None or len(matching) < len(best):
                    best = matching
        chosen = candidates.words if best is None else best  # the most frequent words first
        yield from (Literal(word) for word in sorted(chosen, key=lambda w: -candidates.count[w.words[0]]))

    def _undo(self, mine: Any, hole: Name, value: Any) -> Any:
        """If ``mine`` is the hole wrapped in operations that can be undone, undo them on ``value``."""
        if mine == hole:
            return value
        if not isinstance(mine, Call) or len(mine.args) != 1 or not isinstance(value, Text):
            return None
        if any(open_holes(term) for _, term in mine.options):
            return None
        back = moves.inverse(mine.function, {name: self._value(term) for name, term in mine.options})
        if back is None:
            return None
        function, options = back
        undone = self._value(Call(function, (Literal(value),), tuple((n, term_of(v)) for n, v in options.items())))
        return self._undo(mine.args[0], hole, undone)

    def _pool_for(self, hole: Name, filled: list) -> Pool:
        for part in filled:
            if isinstance(part, Predicate) and part.name == "occurs" and part.args[0] == hole:
                text = part.args[1]
                if isinstance(text, Reference) and not text.pointed:
                    self.used_pool = pool(text.ref)
                    return self.used_pool
        self.used_pool = pool(self.default_pool)
        return self.used_pool

    def _key(self, part: Any, hole: Name) -> tuple | None:
        """A way to look candidates up for this part of the goal: (table name, key of a word, key wanted)."""
        variable = Name("__candidate")
        try:
            if isinstance(part, Compare) and part.op == "=":
                for mine, other in ((part.left, part.right), (part.right, part.left)):
                    if open_holes(mine) == {hole.name} and not open_holes(other):
                        template = fill(mine, {hole.name: variable})
                        return (show(template), lambda w: evaluate(template, {"__candidate": w}, self.ctx),
                                self._value(other))
            if isinstance(part, Predicate) and part.name in ("permutation", "mishkal") and hole in part.args:
                other = part.args[1] if part.args[0] == hole else part.args[0]
                if not open_holes(other):
                    key = _letters_key if part.name == "permutation" else _mishkal_key
                    return part.name, key, key(self._value(other))
        except KernelError:
            return None
        return None


def _letters_key(text: Text) -> tuple:
    return tuple(sorted(hebrew.fold(text.letters)))


def _mishkal_key(text: Text) -> tuple:
    return sum(hebrew.value(c) for c in text.letters), len(text.letters)


def solve(goal: Any, pool: str = "Torah", limit: int = 10) -> Search:
    """Fill the holes of a goal and prove each completed claim.  Every result has been checked by the kernel."""
    goal = parse_goal(goal) if isinstance(goal, str) else goal
    search = Search(show(goal))
    solver = Solver(goal, pool)
    seen: set = set()
    for bindings in solver.solutions():
        statement = fill(goal, bindings)
        text = show(statement)
        if text in seen:
            continue
        seen.add(text)
        proof = find_proof(statement, ctx=solver.ctx)
        if proof is None:
            continue
        search.total += 1
        if len(search.found) < limit:
            certificate = check_theorem(Theorem(f"found_{len(search.found) + 1}", statement, proof))
            if not certificate.proved:  # the prover was wrong; the kernel has the last word
                search.total -= 1
                continue
            search.found.append(Found(text, show(proof), certificate, _filled(bindings), notes=_notes(bindings, solver)))
        if search.total >= LOOK_AT_MOST:
            search.complete = False
            break
    if solver.used_pool is not None:
        search.notes.append(f"words were drawn from the {len(solver.used_pool):,} distinct words of "
                            f"{solver.used_pool.reference}")
    if not search.found and not solver.roles:  # a complete claim that failed: say why
        refusal = check_theorem(Theorem("claim", goal))
        search.notes.append(f"{refusal.problem}: {refusal.reason}")
    return search


def _filled(bindings: dict) -> dict:
    return {name: (value.label if isinstance(value, moves.Move) else show(value)) for name, value in bindings.items()}


def _notes(bindings: dict, solver: Solver) -> list:
    notes = []
    for value in bindings.values():
        if (solver.used_pool is not None and isinstance(value, Literal) and isinstance(value.value, Text)
                and len(value.value.words) == 1 and value.value.words[0] in solver.used_pool.count):
            notes.append(solver.used_pool.describe(value.value))
    return notes
