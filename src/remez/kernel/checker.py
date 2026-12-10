"""The checker: decide whether a proof establishes a claim.

This is the part that must be right.  It does three things and nothing else:

* **evaluate** a term to a value, using only :mod:`definitions`;
* **check** a proof against a proposition, by a handful of fixed rules;
* **record** what the result rests on.

The rules:

==========================  ====================================================
``decide``                  evaluate the claim; it must come out true
``split(p₁, …, pₙ)``        the claim is ``P₁ and … and Pₙ``; each pᵢ proves Pᵢ
``case(i, p)``              the claim is ``P₁ or … or Pₙ``; p proves Pᵢ
``witness(t, p)``           the claim is ``exists x in D, P``; t is in D, and p
                            proves P with x = t
``name``                    the claim is, word for word, the statement of the
                            earlier theorem ``name``
``part(name, i)``           ``name`` states ``P₁ and … and Pₙ``; the claim is Pᵢ
``instance(name, t)``       ``name`` states ``forall x in D, P``; t is in D, and
                            the claim is P with t written for x
==========================  ====================================================

The last three cite a lemma: a theorem this kernel has already checked.  A
citation is matched by exact spelling, after every ``def`` has been written
out, so there is never a judgement to make about whether two claims "mean the
same".  A theorem that cites a lemma rests on everything the lemma rests on.

A named claim such as ``permutation(a, b)`` is unfolded to its definition
first, and the proof is checked against that.

Every claim in this language is about finitely many things, so ``decide``
could in principle settle all of them.  A witness is still worth giving: it
turns a search (try every ordering) into a single check (try this one), and it
states *how* the claim is true, not only that it is.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any

from ..corpus import ReferenceError_, torah
from .definitions import CONSTANTS, DEFINITIONS, REQUIRED, SYMBOLS, KernelError, vocalized_from
from .terms import (All, Arith, Call, Case, Cite, Compare, Decide, Either, Instance, Lazy, ListOf, Literal, Name,
                    Not, Part, Pointed, Predicate, Quantified, Reference, Split, Symbol, Text, Theorem, Vocalized,
                    Witness, show, show_value)

VERSION = "3"

#: How much work one theorem may take: function calls plus candidates tried.
BUDGET = 500_000


class Refuted(Exception):
    """The claim is false, or the proof offered does not establish it."""


class Misfit(Refuted):
    """The proof is the wrong shape for the claim."""


@dataclass(frozen=True)
class Assumption:
    """Something a result rests on that could have been otherwise."""

    kind: str  # "text", "alphabet", "letter name", "number word", "vowel set", "convention"
    name: str
    value: str
    stated: bool | None = None  # for conventions: written in the claim (True) or left to the default (False)

    def to_json(self) -> dict:
        return {"kind": self.kind, "name": self.name, "value": self.value, "stated": self.stated}


@dataclass
class Step:
    """One node of the explanation: a claim, how it was established, and the parts it was built from."""

    claim: str
    how: str = ""
    detail: str = ""
    values: list = field(default_factory=list)  # (term, value) pairs met while evaluating
    parts: list = field(default_factory=list)

    def to_json(self) -> dict:
        out: dict = {"claim": self.claim, "how": self.how}
        if self.detail:
            out["detail"] = self.detail
        if self.values:
            out["values"] = [{"term": t, "value": v} for t, v in self.values]
        if self.parts:
            out["parts"] = [part.to_json() for part in self.parts]
        return out


@dataclass(frozen=True)
class Proved:
    """A theorem this kernel has checked, kept in the form later theorems cite it by."""

    name: str
    statement: Any  # the claim, with every ``def`` written out
    assumptions: tuple  # what it rests on, which anything citing it rests on too

    @property
    def text(self) -> str:
        return show(self.statement)


class Context:
    """The state of one check: definitions in scope, work done, and assumptions met."""

    def __init__(self, definitions: dict | None = None, budget: int = BUDGET, known: dict | None = None) -> None:
        self.definitions = definitions or {}
        self.known = known if known is not None else {}  # name → Proved, or None for a theorem that failed
        self.uses: list[str] = []  # the lemmas cited
        self.budget = budget
        self.work = 0
        self.stated: frozenset = frozenset()
        self.assumptions: dict[tuple, bool | None] = {}
        self.values: list | None = None  # when a list, evaluation notes the value of each call
        self._texts: dict[str, Text] = {}
        self._pointed: dict[str, Vocalized] = {}

    def spend(self, amount: int = 1) -> None:
        self.work += amount
        if self.work > self.budget:
            raise KernelError(f"too much work to decide (more than {self.budget:,} steps); "
                              "give a witness, narrow the claim, or raise the budget")

    def rests_on(self, kind: str, name: str, value: str, option: str | None = None) -> None:
        """Record a dependency.  ``option`` names the setting that controls it, if one does."""
        stated = None if option is None else option in self.stated
        key = (kind, name, value)
        # a convention counts as stated only if it was stated every time it mattered
        self.assumptions[key] = stated if key not in self.assumptions else (
            None if stated is None else bool(stated and self.assumptions[key]))

    def _verses(self, reference: str) -> list:
        try:
            verses = torah().span(reference)
        except ReferenceError_ as error:
            raise KernelError(str(error)) from None
        edition = torah().fingerprint()
        for book in dict.fromkeys(verse.book for verse in verses):
            self.rests_on("text", book, f"{edition['edition']}, sha256 {edition['sha256'][book]}")
        return verses

    def torah(self, reference: str) -> Text:
        if reference not in self._texts:
            self._texts[reference] = Text(tuple(verse.words for verse in self._verses(reference)))
        return self._texts[reference]

    def torah_pointed(self, reference: str) -> Vocalized:
        """The same verses with their vowels, read through the one mapping of signs to names."""
        if reference not in self._pointed:
            self._pointed[reference] = vocalized_from(self, [verse.pointed for verse in self._verses(reference)])
        return self._pointed[reference]

    def inherit(self, lemma: Proved, cited_as: str) -> None:
        """Citing a lemma means resting on whatever it rests on."""
        if cited_as not in self.uses:
            self.uses.append(cited_as)
        for a in lemma.assumptions:
            key = (a.kind, a.name, a.value)
            self.assumptions[key] = a.stated if key not in self.assumptions else (
                None if a.stated is None else bool(a.stated and self.assumptions[key]))

    def summary(self) -> list[Assumption]:
        order = ["text", "alphabet", "letter name", "number word", "vowel set", "convention"]
        found = [Assumption(kind, name, value, stated) for (kind, name, value), stated in self.assumptions.items()]
        return sorted(found, key=lambda a: (order.index(a.kind), a.name, a.value))

# -- evaluating terms ---------------------------------------------------------

_KINDS = {"text": Text, "vocalized": Vocalized, "written": (Text, Vocalized), "int": int,
          "list": (tuple, range, Lazy), "symbol": Symbol}
_WORDS = {"text": "a text", "vocalized": "a vocalized text", "written": "a text", "int": "a number",
          "list": "a list", "symbol": "a name", "bool": "true or false"}


def _kind_of(value: Any) -> str:
    return ("a text" if isinstance(value, Text) else "a vocalized text" if isinstance(value, Vocalized) else
            "a number" if type(value) is int else "a name" if isinstance(value, Symbol) else "a list")


def evaluate(term: Any, env: dict, ctx: Context) -> Any:
    """The value a term denotes."""
    if isinstance(term, Literal):
        return term.value
    if isinstance(term, Reference):
        return ctx.torah_pointed(term.ref) if term.pointed else ctx.torah(term.ref)
    if isinstance(term, Pointed):
        return vocalized_from(ctx, term.source.split("/"))
    if isinstance(term, Name):
        if term.name in env:
            return env[term.name]
        if term.name in ctx.definitions:
            return evaluate(ctx.definitions[term.name], {}, ctx)
        if term.name in CONSTANTS:
            return CONSTANTS[term.name]
        if term.name in SYMBOLS:
            return Symbol(term.name)
        raise KernelError(f"unknown name {term.name!r}: not a variable, a definition, or a setting")
    if isinstance(term, ListOf):
        return tuple(evaluate(item, env, ctx) for item in term.items)
    if isinstance(term, Arith):
        left, right = evaluate(term.left, env, ctx), evaluate(term.right, env, ctx)
        if type(left) is not int or type(right) is not int:
            raise KernelError(f"{term.op} works on numbers, but {show(term)} has {_kind_of(left)} and {_kind_of(right)}")
        if term.op == "..":
            return range(left, right + 1)
        return left + right if term.op == "+" else left - right if term.op == "-" else left * right
    if isinstance(term, Call):
        return _call(term, env, ctx)
    raise KernelError(f"{show(term)} is not a term")


def _call(term: Call, env: dict, ctx: Context) -> Any:
    definition = DEFINITIONS.get(term.function)
    if definition is None:
        near = [name for name in DEFINITIONS if term.function in name or name in term.function]
        raise KernelError(f"unknown function {term.function!r}" + (f"; did you mean {', '.join(near[:5])}?" if near else ""))
    if len(term.args) != len(definition.takes):
        raise KernelError(f"{definition.name} takes {len(definition.takes)} argument(s) before its settings, "
                          f"not {len(term.args)}")
    args = [evaluate(arg, env, ctx) for arg in term.args]
    for value, kind in zip(args, definition.takes):
        if not isinstance(value, _KINDS[kind]) or isinstance(value, bool):
            hint = ("; it acts on consonants, so drop the vowels first with consonants(…)"
                    if kind == "text" and isinstance(value, Vocalized) else
                    "; give it vowels with vocalize(…) or pointed(\"…\")"
                    if kind == "vocalized" and isinstance(value, Text) else "")
            raise KernelError(f"{definition.name} works on {_WORDS[kind]}, but was given {_kind_of(value)}: "
                              f"{show(term)}{hint}")
    options = {}
    for name, sub in term.options:
        if name not in definition.options or name in options:
            raise KernelError(f"{definition.name} has no setting {name!r}" if name not in definition.options
                              else f"{name} is given twice in {show(term)}")
        options[name] = _setting(definition.name, name, definition.options[name], evaluate(sub, env, ctx))
    missing = [name for name, option in definition.options.items() if option.default is REQUIRED and name not in options]
    if missing:
        raise KernelError(f"{definition.name} needs {', '.join(n + '=' for n in missing)}: {show(term)}")
    ctx.spend()
    ctx.stated = frozenset(options)
    value = definition.run(ctx, *args, **options)
    if ctx.values is not None and len(ctx.values) < 12:
        ctx.values.append((show(term), show_value(value, 60)))
    return value


def _setting(function: str, name: str, option: Any, value: Any) -> Any:
    """Check the value of one setting and hand it over in plain form."""
    if option.kind == "bool":
        if value not in (Symbol("true"), Symbol("false")):
            raise KernelError(f"{function}: {name} must be true or false")
        return value == Symbol("true")
    if option.kind == "symbol":
        if not isinstance(value, Symbol) or (option.choices and value.name not in option.choices):
            allowed = f"one of {', '.join(option.choices)}" if option.choices else "a name"
            raise KernelError(f"{function}: {name} must be {allowed}")
        return value.name
    if option.kind == "int":
        if type(value) is not int:
            raise KernelError(f"{function}: {name} must be a number")
        return value
    if not isinstance(value, tuple):
        raise KernelError(f"{function}: {name} must be a list, e.g. [1, 2]")
    return value

# -- named claims -------------------------------------------------------------

def _fresh(base: str, *terms: Any) -> str:
    """A variable name that none of the terms already uses."""
    used: set[str] = set()

    def collect(node: Any) -> None:
        if isinstance(node, Name):
            used.add(node.name)
        elif isinstance(node, (Call, ListOf)):
            for sub in (node.args + tuple(t for _, t in node.options)) if isinstance(node, Call) else node.items:
                collect(sub)
        elif isinstance(node, Arith):
            collect(node.left), collect(node.right)

    for term in terms:
        collect(term)
    name = base
    while name in used:
        name += "_"
    return name


def _permutation(a: Any, b: Any) -> Any:
    order = _fresh("order", a, b)
    return Quantified("exists", order, Call("orders", (Call("length", (a,)),)),
                      Compare("=", Call("rearrange", (Call("join", (a,)),), (("order", Name(order)),)), Call("join", (b,))))


def _occurs(word: Any, text: Any) -> Any:
    place = _fresh("place", word, text)
    return Quantified("exists", place, Arith("..", Literal(1), Call("word_count", (text,))),
                      Compare("=", Call("word", (text, Name(place))), word))


def _mishkal(a: Any, b: Any) -> Any:
    return All((Compare("=", Call("hechrachi", (a,)), Call("hechrachi", (b,))),
                Compare("=", Call("length", (a,)), Call("length", (b,)))))


#: name → (number of arguments, what it unfolds to, description)
PREDICATES = {
    "permutation": (2, _permutation, "permutation(a, b): the letters of b are the letters of a in another order. "
                                     "Unfolds to: exists order in orders(length(a)), "
                                     "rearrange(join(a), order=order) = join(b)"),
    "occurs": (2, _occurs, "occurs(w, x): the word w is one of the words of x. "
                           "Unfolds to: exists place in 1..word_count(x), word(x, place) = w"),
    "mishkal": (2, _mishkal, "mishkal(a, b): equal ordinary value and equal length (חלק המשקל). "
                             "Unfolds to: hechrachi(a) = hechrachi(b) and length(a) = length(b)"),
}


def unfold(claim: Predicate) -> Any:
    if claim.name not in PREDICATES:
        raise KernelError(f"unknown claim {claim.name!r}; the named claims are {', '.join(PREDICATES)}")
    count, build, _ = PREDICATES[claim.name]
    if len(claim.args) != count:
        raise KernelError(f"{claim.name} takes {count} arguments, not {len(claim.args)}")
    return build(*claim.args)

# -- truth by evaluation ------------------------------------------------------

_COMPARE = {"=": lambda a, b: a == b, "!=": lambda a, b: a != b, "<": lambda a, b: a < b,
            "<=": lambda a, b: a <= b, ">": lambda a, b: a > b, ">=": lambda a, b: a >= b}


def _sides(claim: Compare, env: dict, ctx: Context) -> tuple[Any, Any]:
    left, right = evaluate(claim.left, env, ctx), evaluate(claim.right, env, ctx)
    if isinstance(left, (range, Lazy)) or isinstance(right, (range, Lazy)):
        raise KernelError(f"{show(claim)} compares lists that are not written out")
    if _kind_of(left) != _kind_of(right):
        raise KernelError(f"{show(claim)} compares {_kind_of(left)} with {_kind_of(right)}")
    if claim.op not in ("=", "!=") and type(left) is not int:
        raise KernelError(f"{claim.op} compares numbers, but {show(claim)} compares {_kind_of(left)}s")
    return left, right


def _domain(claim: Quantified, env: dict, ctx: Context) -> Any:
    domain = evaluate(claim.domain, env, ctx)
    if not isinstance(domain, (tuple, range, Lazy)):
        raise KernelError(f"{show(claim.domain)} is {_kind_of(domain)}, not a list to choose from")
    return domain


def holds(claim: Any, env: dict, ctx: Context) -> bool:
    """Is the claim true?  Settled by evaluation alone."""
    if isinstance(claim, Compare):
        left, right = _sides(claim, env, ctx)
        return _COMPARE[claim.op](left, right)
    if isinstance(claim, All):
        return all(holds(part, env, ctx) for part in claim.parts)
    if isinstance(claim, Either):
        return any(holds(part, env, ctx) for part in claim.parts)
    if isinstance(claim, Not):
        return not holds(claim.body, env, ctx)
    if isinstance(claim, Predicate):
        return holds(unfold(claim), env, ctx)
    if isinstance(claim, Quantified):
        results = (_try(claim, value, env, ctx) for value in _domain(claim, env, ctx))
        return any(results) if claim.kind == "exists" else all(results)
    raise KernelError(f"{show(claim)} is not a claim")


def _try(claim: Quantified, value: Any, env: dict, ctx: Context) -> bool:
    ctx.spend()
    return holds(claim.body, {**env, claim.variable: value}, ctx)

# -- checking proofs ----------------------------------------------------------

def resolve(node: Any, definitions: dict, bound: frozenset = frozenset()) -> Any:
    """The same term or claim with every ``def`` written out, so that it can be compared by spelling."""
    if isinstance(node, Name):
        if node.name in bound or node.name not in definitions:
            return node
        return resolve(definitions[node.name], definitions)
    return _rebuild(node, lambda sub, extra=frozenset(): resolve(sub, definitions, bound | extra))


def substitute(node: Any, values: dict) -> Any:
    """The same term or claim with terms written in place of variables."""
    if isinstance(node, Name):
        return values.get(node.name, node)
    return _rebuild(node, lambda sub, extra=frozenset(): substitute(
        sub, {name: term for name, term in values.items() if name not in extra}))


def _rebuild(node: Any, inside: Any) -> Any:
    """Apply ``inside`` to each part of a node.  A quantifier's body is told which variable it binds."""
    if isinstance(node, Call):
        return Call(node.function, tuple(inside(a) for a in node.args),
                    tuple((name, inside(term)) for name, term in node.options))
    if isinstance(node, ListOf):
        return ListOf(tuple(inside(item) for item in node.items))
    if isinstance(node, Arith):
        return Arith(node.op, inside(node.left), inside(node.right))
    if isinstance(node, Compare):
        return Compare(node.op, inside(node.left), inside(node.right))
    if isinstance(node, (All, Either)):
        return type(node)(tuple(inside(part) for part in node.parts))
    if isinstance(node, Not):
        return Not(inside(node.body))
    if isinstance(node, Predicate):
        return Predicate(node.name, tuple(inside(arg) for arg in node.args))
    if isinstance(node, Quantified):
        return Quantified(node.kind, node.variable, inside(node.domain), inside(node.body, frozenset({node.variable})))
    return node


def quote(value: Any) -> Any:
    """A term that spells out a value, so that a claim about a chosen value can be compared with a lemma."""
    if isinstance(value, Text) or type(value) is int:
        return Literal(value)
    if isinstance(value, Symbol):
        return Name(value.name)
    if isinstance(value, Vocalized):
        return Call("vocalize", (Literal(value.text),), (("vowels", quote(value.vowels)),))
    if isinstance(value, tuple):
        return ListOf(tuple(quote(item) for item in value))
    raise Misfit("a lemma cannot be cited for a claim about a list that is not written out")


def _spelled(node: Any, env: dict, ctx: Context) -> Any:
    """A claim or term as it will be compared with a lemma: defs written out, chosen values written in."""
    return substitute(resolve(node, ctx.definitions, frozenset(env)), {name: quote(value) for name, value in env.items()})


def cite(claim: Any, proof: Any, env: dict, ctx: Context) -> Step:
    """Establish a claim from a theorem already checked.  The match is by exact spelling."""
    if proof.name not in ctx.known:
        raise Misfit(f"{proof.name} cannot be cited: no theorem of that name has been checked before this one")
    lemma = ctx.known[proof.name]
    if lemma is None:
        raise Misfit(f"{proof.name} cannot be cited: it was not proved")
    if isinstance(proof, Cite):
        expected, how = lemma.statement, f"shown earlier, as the theorem {proof.name}"
    elif isinstance(proof, Part):
        if not isinstance(lemma.statement, All) or not 1 <= proof.index <= len(lemma.statement.parts):
            raise Misfit(f"part({proof.name}, {proof.index}) needs {proof.name} to have at least {proof.index} "
                         f"parts joined by 'and'; it says: {lemma.text}")
        expected, how = lemma.statement.parts[proof.index - 1], f"part {proof.index} of the theorem {proof.name}"
    else:
        general = lemma.statement
        if not isinstance(general, Quantified) or general.kind != "forall":
            raise Misfit(f"instance({proof.name}, …) needs {proof.name} to begin 'forall'; it says: {lemma.text}")
        value = evaluate(proof.value, env, ctx)
        domain = evaluate(general.domain, {}, ctx)
        if not isinstance(domain, (tuple, range, Lazy)) or value not in domain:
            raise Refuted(f"{show_value(value, 60)} is not in {show(general.domain)}, so {proof.name} does not cover it")
        expected = substitute(general.body, {general.variable: _spelled(proof.value, env, ctx)})
        how = (f"the theorem {proof.name} holds for every {general.variable} in {show(general.domain)}; "
               f"here {general.variable} is {show_value(value, 60)}")
    stated = show(_spelled(claim, env, ctx))
    if show(expected) != stated:
        raise Misfit(f"{show(proof)} does not establish this claim. It gives: {show(expected)}. "
                     f"The claim here is: {stated}")
    ctx.spend()
    ctx.inherit(lemma, proof.name)
    return Step(show(claim), how)


def check(claim: Any, proof: Any, env: dict, ctx: Context) -> Step:
    """Check that ``proof`` establishes ``claim``.  Returns the explanation, or raises :class:`Refuted`."""
    if isinstance(proof, (Cite, Part, Instance)):
        return cite(claim, proof, env, ctx)
    if isinstance(claim, Predicate):
        return Step(show(claim), "by definition", parts=[check(unfold(claim), proof, env, ctx)])
    if isinstance(proof, Decide):
        return decide(claim, env, ctx)
    if isinstance(proof, Split):
        if not isinstance(claim, All) or len(claim.parts) != len(proof.parts):
            raise Misfit(f"split with {len(proof.parts)} parts does not fit {show(claim)}: it needs a claim of "
                         f"{len(proof.parts)} parts joined by 'and'")
        return Step(show(claim), "each part in turn",
                    parts=[check(part, sub, env, ctx) for part, sub in zip(claim.parts, proof.parts)])
    if isinstance(proof, Case):
        if not isinstance(claim, Either) or not 1 <= proof.index <= len(claim.parts):
            raise Misfit(f"case({proof.index}, …) does not fit {show(claim)}: it needs a claim with at least "
                         f"{proof.index} alternatives joined by 'or'")
        return Step(show(claim), f"alternative {proof.index}",
                    parts=[check(claim.parts[proof.index - 1], proof.proof, env, ctx)])
    if isinstance(proof, Witness):
        if not isinstance(claim, Quantified) or claim.kind != "exists":
            raise Misfit(f"a witness does not fit {show(claim)}: it needs a claim that begins 'exists'")
        value, domain = evaluate(proof.value, env, ctx), _domain(claim, env, ctx)
        if value not in domain:
            raise Refuted(f"the witness {show_value(value, 60)} is not in {show(claim.domain)}")
        return Step(show(claim), f"witness {claim.variable} = {show_value(value, 60)}",
                    parts=[check(claim.body, proof.proof, {**env, claim.variable: value}, ctx)])
    raise KernelError(f"{proof!r} is not a proof")


def decide(claim: Any, env: dict, ctx: Context) -> Step:
    """Establish a claim by evaluating it, explaining the outcome part by part."""
    if isinstance(claim, Predicate):
        return Step(show(claim), "by definition", parts=[decide(unfold(claim), env, ctx)])
    if isinstance(claim, Compare):
        ctx.values = []
        try:
            left, right = _sides(claim, env, ctx)
            values = ctx.values
        finally:
            ctx.values = None
        outcome = f"{show_value(left, 60)} {claim.op} {show_value(right, 60)}"
        if not _COMPARE[claim.op](left, right):
            hint = ""
            if isinstance(left, Text) and _spelling(left) == _spelling(right):
                hint = " (they differ only in the shape of final letters)"
            raise Refuted(f"{show(claim)} is false: the left side is {show_value(left, 60)}, "
                          f"the right side is {show_value(right, 60)}{hint}")
        sides = (show(claim.left), show(claim.right))  # keep only the intermediate values
        return Step(show(claim), "evaluated", outcome, values=[v for v in values if v[0] not in sides])
    if isinstance(claim, All):
        return Step(show(claim), "each part evaluated", parts=[decide(part, env, ctx) for part in claim.parts])
    if isinstance(claim, Either):
        for number, part in enumerate(claim.parts, 1):
            if holds(part, env, ctx):
                return Step(show(claim), f"alternative {number} holds", parts=[decide(part, env, ctx)])
        raise Refuted(f"{show(claim)} is false: none of its alternatives holds")
    if isinstance(claim, Not):
        if holds(claim.body, env, ctx):
            raise Refuted(f"{show(claim)} is false: {show(claim.body)} holds")
        return Step(show(claim), "evaluated", "the inner claim is false")
    if isinstance(claim, Quantified):
        domain, tried = _domain(claim, env, ctx), 0
        for value in domain:
            tried += 1
            found = _try(claim, value, env, ctx)
            if found and claim.kind == "exists":
                return Step(show(claim), f"found {claim.variable} = {show_value(value, 60)} (candidate {tried})",
                            parts=[decide(claim.body, {**env, claim.variable: value}, ctx)])
            if not found and claim.kind == "forall":
                raise Refuted(f"{show(claim)} is false: it fails for {claim.variable} = {show_value(value, 60)}")
        if claim.kind == "exists":
            raise Refuted(f"{show(claim)} is false: none of the {tried} candidates satisfies it")
        return Step(show(claim), f"checked for all {tried} values of {claim.variable}")
    raise KernelError(f"{show(claim)} is not a claim")


def _spelling(text: Any) -> Any:
    from ..hebrew import fold
    return tuple(tuple(fold(w) for w in line) for line in text.lines) if isinstance(text, Text) else text

# -- certificates -------------------------------------------------------------

@dataclass
class Certificate:
    """The outcome of checking one theorem."""

    name: str
    statement: str  # the claim as the checker read it
    proof: str
    proved: bool
    problem: str = ""  # "", "false", "proof does not fit", "not well formed"
    reason: str = ""
    explanation: Step | None = None
    assumptions: list = field(default_factory=list)
    uses: list = field(default_factory=list)  # the lemmas it cites
    work: int = 0
    line: int = 0
    theorem: Any = field(default=None, repr=False, compare=False)  # what was checked, for anything that re-reads it
    definitions: dict | None = field(default=None, repr=False, compare=False)

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.statement.encode("utf-8")).hexdigest()

    def to_json(self) -> dict:
        return {"name": self.name, "statement": self.statement, "statement_sha256": self.sha256, "proof": self.proof,
                "proved": self.proved, "problem": self.problem, "reason": self.reason,
                "rests_on": [a.to_json() for a in self.assumptions], "uses": list(self.uses),
                "explanation": self.explanation.to_json() if self.explanation else None,
                "work": self.work, "kernel": VERSION}


def check_theorem(theorem: Theorem, definitions: dict | None = None, budget: int = BUDGET,
                  known: dict | None = None) -> Certificate:
    """Check one theorem.  Never raises for a bad claim or proof: the certificate says what went wrong.

    ``known`` holds the theorems that may be cited, by name.  If it is given,
    this theorem is added to it once proved, so that later theorems may cite it
    in turn.  Entries are made here and nowhere else: a theorem can be cited
    only if this function has checked it.
    """
    ctx = Context(definitions, budget, known)
    certificate = Certificate(theorem.name, show(theorem.statement), show(theorem.proof), False, line=theorem.line,
                              theorem=theorem, definitions=definitions)
    try:
        certificate.explanation = check(theorem.statement, theorem.proof, {}, ctx)
        certificate.proved = True
    except Misfit as error:
        certificate.problem, certificate.reason = "proof does not fit", str(error)
    except Refuted as error:
        certificate.problem, certificate.reason = "false", str(error)
    except KernelError as error:
        certificate.problem, certificate.reason = "not well formed", str(error)
    except RecursionError:
        certificate.problem, certificate.reason = "not well formed", "the claim is nested too deeply"
    certificate.assumptions, certificate.work, certificate.uses = ctx.summary(), ctx.work, list(ctx.uses)
    if known is not None:
        try:
            known[theorem.name] = (Proved(theorem.name, resolve(theorem.statement, ctx.definitions),
                                          tuple(certificate.assumptions)) if certificate.proved else None)
        except RecursionError:
            known[theorem.name] = None
    return certificate


def value_of(term: Any, definitions: dict | None = None, budget: int = BUDGET) -> tuple[Any, list[Assumption]]:
    """Evaluate a term on its own.  Raises :class:`KernelError` if it is not well formed."""
    ctx = Context(definitions, budget)
    return evaluate(term, {}, ctx), ctx.summary()
