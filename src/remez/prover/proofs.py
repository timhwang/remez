"""Building a proof for a complete claim: find the witnesses, then let the kernel check.

``find_proof`` walks the claim and assembles a proof from the four rules.  The
only real work is at an ``exists``: where the kernel's ``decide`` would try
every candidate in turn, the prover computes the witness directly when it can.
"""
from __future__ import annotations

from typing import Any

from .. import hebrew
from ..kernel.checker import Context, evaluate, holds, unfold
from ..kernel.definitions import KernelError
from ..kernel.terms import (All, Call, Case, Compare, Decide, Either, Lazy, ListOf, Literal, Name, Predicate,
                            Quantified, Split, Symbol, Text, Vocalized, Witness)

#: The most candidates the prover will try one by one before giving up on a witness.
TRY_AT_MOST = 200_000


def searching() -> Context:
    """A context for the prover's own exploring: the kernel's evaluator, without the work limit."""
    return Context(budget=10 ** 15)


def term_of(value: Any) -> Any:
    """A term that evaluates to the given value."""
    if isinstance(value, Text) or type(value) is int:
        return Literal(value)
    if isinstance(value, Symbol):
        return Name(value.name)
    if isinstance(value, Vocalized):
        return Call("vocalize", (Literal(value.text),), (("vowels", term_of(value.vowels)),))
    if isinstance(value, (tuple, range)):
        return ListOf(tuple(term_of(item) for item in value))
    raise TypeError(f"cannot write {value!r} as a term")


def find_proof(claim: Any, env: dict | None = None, ctx: Context | None = None) -> Any:
    """A proof of the claim, or ``None`` if the prover cannot establish it."""
    env, ctx = env or {}, ctx or searching()
    try:
        return _prove(claim, env, ctx)
    except KernelError:
        return None


def _prove(claim: Any, env: dict, ctx: Context) -> Any:
    if isinstance(claim, Predicate):
        return _prove(unfold(claim), env, ctx)  # the kernel checks the proof against the unfolding
    if isinstance(claim, All):
        parts = []
        for part in claim.parts:
            proof = _prove(part, env, ctx)
            if proof is None:
                return None
            parts.append(proof)
        return Decide() if all(isinstance(p, Decide) for p in parts) else Split(tuple(parts))
    if isinstance(claim, Either):
        for number, part in enumerate(claim.parts, 1):
            proof = _prove(part, env, ctx)
            if proof is not None:
                return Case(number, proof)
        return None
    if isinstance(claim, Quantified) and claim.kind == "exists":
        for value in _witnesses(claim, env, ctx):
            inner = {**env, claim.variable: value}
            try:
                if holds(claim.body, inner, ctx):
                    proof = _prove(claim.body, inner, ctx)
                    if proof is not None:
                        return Witness(term_of(value), proof)
            except KernelError:
                continue
        return None
    return Decide() if holds(claim, env, ctx) else None


def _witnesses(claim: Quantified, env: dict, ctx: Context):
    """Candidates for an ``exists``, most promising first: computed directly if possible, else tried in turn."""
    variable, body = claim.variable, claim.body
    if isinstance(body, Compare) and body.op == "=":
        for with_it, other in ((body.left, body.right), (body.right, body.left)):
            direct = _solve_directly(with_it, other, variable, env, ctx)
            if direct is not None:
                yield from direct
                return
    domain = evaluate(claim.domain, env, ctx)
    if isinstance(domain, Lazy) or len(domain) > TRY_AT_MOST:
        for tried, value in enumerate(domain):
            if tried >= TRY_AT_MOST:
                return
            yield value
    else:
        yield from domain


def _solve_directly(with_it: Any, other: Any, variable: str, env: dict, ctx: Context) -> list | None:
    """Solve ``f(…, setting=variable) = other`` for the forms whose answer can be computed."""
    if not isinstance(with_it, Call) or _mentions(other, variable):
        return None
    options = dict(with_it.options)
    if with_it.function == "rearrange" and options.get("order") == Name(variable) and not _mentions(with_it.args[0], variable):
        source, target = evaluate(with_it.args[0], env, ctx), evaluate(other, env, ctx)
        if isinstance(source, Text) and isinstance(target, Text) and len(source.words) == len(target.words) == 1:
            order = ordering(source.words[0], target.words[0])
            return [order] if order else []
    if with_it.function == "word" and with_it.args[1] == Name(variable) and not _mentions(with_it.args[0], variable):
        text, target = evaluate(with_it.args[0], env, ctx), evaluate(other, env, ctx)
        if isinstance(text, Text) and isinstance(target, Text) and len(target.words) == 1:
            return [n for n, word in enumerate(text.words, 1) if word == target.words[0]][:1]
    if with_it.function == "vocalize" and options.get("vowels") == Name(variable):
        target = evaluate(other, env, ctx)
        if isinstance(target, Vocalized):
            return [target.vowels]
    return None


def ordering(source: str, target: str) -> tuple | None:
    """The order of positions that turns one word into the other, found by matching letters."""
    source, target = hebrew.fold(source), hebrew.fold(target)
    if sorted(source) != sorted(target):
        return None
    free = list(enumerate(source, 1))
    order = []
    for letter in target:
        index = next(i for i, (_, candidate) in enumerate(free) if candidate == letter)
        order.append(free.pop(index)[0])
    return tuple(order)


def _mentions(node: Any, variable: str) -> bool:
    if isinstance(node, Name):
        return node.name == variable
    if isinstance(node, Call):
        return any(_mentions(a, variable) for a in node.args) or any(_mentions(t, variable) for _, t in node.options)
    if isinstance(node, ListOf):
        return any(_mentions(item, variable) for item in node.items)
    return any(_mentions(getattr(node, side), variable) for side in ("left", "right") if hasattr(node, side))
