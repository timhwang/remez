"""The language of claims, as plain data.

Three layers, each built from the one before:

* a **term** denotes a value: a text, a number, a list
      hechrachi(atbash(נגע))        torah("Genesis 1:1")        [2, 3, 1]
* a **proposition** is a claim about values, either true or false
      hechrachi(ענג) = hechrachi(נגע)        exists k in 0..21, wheel(אב, offset=k) = תש
* a **proof** is the evidence offered for a proposition
      decide        split(…, …)        witness([2, 3, 1], decide)        an_earlier_theorem

Nothing here computes anything.  :func:`show` writes any of them back out in
one fixed form, so a checker can always say exactly what it understood.
"""
from __future__ import annotations

import functools
import itertools
from dataclasses import dataclass
from typing import Any, Iterator

# -- values -------------------------------------------------------------------

@dataclass(frozen=True)
class Text:
    """Consonantal Hebrew: lines (verses) of words.  Two texts are equal when they are spelled alike."""

    lines: tuple[tuple[str, ...], ...]

    @functools.cached_property
    def words(self) -> tuple[str, ...]:
        return tuple(word for line in self.lines for word in line)

    @functools.cached_property
    def letters(self) -> str:
        return "".join(self.words)

    @functools.cached_property
    def word_starts(self) -> tuple[int, ...]:
        """For each word, how many letters come before it."""
        starts, at = [], 0
        for word in self.words:
            starts.append(at)
            at += len(word)
        return tuple(starts)

    @functools.cached_property
    def line_starts(self) -> tuple[int, ...]:
        """For each line, how many letters come before it."""
        starts, at = [], 0
        for line in self.lines:
            starts.append(at)
            at += sum(len(word) for word in line)
        return tuple(starts)

    def __str__(self) -> str:
        return " / ".join(" ".join(line) for line in self.lines)


@dataclass(frozen=True)
class Symbol:
    """A bare name used as a setting: ``alef``, ``thousands``, ``atbash``."""

    name: str


@dataclass(frozen=True)
class Vocalized:
    """Hebrew with its vowels: a text, and one vowel entry for each of its letters, in order.

    An entry is the name of a sign (``Symbol("qamats")``), ``Symbol("none")`` for a
    letter that carries no vowel, or a tuple of names for the rare letter that
    carries two signs.  Two vocalized texts are equal when the letters and the
    vowels agree at every position.
    """

    text: Text
    vowels: tuple


class Lazy:
    """A list that is not written out: it can be searched and counted through, but not printed whole."""


@dataclass(frozen=True)
class Orders(Lazy):
    """Every way of ordering the positions 1…n, without writing them all down."""

    n: int

    def __contains__(self, value: Any) -> bool:
        return (isinstance(value, tuple) and all(type(item) is int for item in value)
                and sorted(value) == list(range(1, self.n + 1)))

    def __iter__(self) -> Iterator[tuple[int, ...]]:
        return itertools.permutations(range(1, self.n + 1))


@dataclass(frozen=True)
class Patterns(Lazy):
    """Every way of giving one vowel from a set to each of n letters: kⁿ patterns."""

    n: int
    signs: tuple  # the Symbols to choose from
    label: str = ""

    def __contains__(self, value: Any) -> bool:
        return isinstance(value, tuple) and len(value) == self.n and all(item in self.signs for item in value)

    def __iter__(self) -> Iterator[tuple]:
        return itertools.product(self.signs, repeat=self.n)


# Numbers are plain ``int``.  A list is a ``tuple``, a ``range`` or a ``Lazy``.

# -- terms --------------------------------------------------------------------

@dataclass(frozen=True)
class Literal:
    value: Any  # Text or int


@dataclass(frozen=True)
class Reference:
    ref: str  # a place in the Torah, e.g. "Exodus 14:19-21"
    pointed: bool = False  # read with its vowels, as a vocalized text


@dataclass(frozen=True)
class Pointed:
    source: str  # Hebrew typed with vowel signs, kept exactly as typed


@dataclass(frozen=True)
class Name:
    name: str  # a bound variable, a ``def``, a constant, or a symbol


@dataclass(frozen=True)
class ListOf:
    items: tuple


@dataclass(frozen=True)
class Call:
    function: str
    args: tuple = ()
    options: tuple = ()  # ((name, term), …) in the order written


@dataclass(frozen=True)
class Arith:
    op: str  # + - * ..
    left: Any
    right: Any

# -- propositions -------------------------------------------------------------

@dataclass(frozen=True)
class Compare:
    op: str  # = != < <= > >=
    left: Any
    right: Any


@dataclass(frozen=True)
class All:
    parts: tuple  # P and Q and …


@dataclass(frozen=True)
class Either:
    parts: tuple  # P or Q or …


@dataclass(frozen=True)
class Not:
    body: Any


@dataclass(frozen=True)
class Quantified:
    kind: str  # "exists" or "forall"
    variable: str
    domain: Any  # a term whose value is a list
    body: Any


@dataclass(frozen=True)
class Predicate:
    name: str  # a named claim that unfolds to one of the forms above
    args: tuple

# -- proofs -------------------------------------------------------------------

@dataclass(frozen=True)
class Decide:
    """Evaluate the claim and see."""


@dataclass(frozen=True)
class Split:
    parts: tuple  # one proof for each part of an 'and'


@dataclass(frozen=True)
class Case:
    index: int  # which alternative of an 'or' holds, counted from 1
    proof: Any


@dataclass(frozen=True)
class Witness:
    value: Any  # a term: the thing claimed to exist
    proof: Any  # why the claim holds of it


@dataclass(frozen=True)
class Cite:
    name: str  # an earlier theorem whose statement is exactly this claim


@dataclass(frozen=True)
class Part:
    name: str  # an earlier theorem of the form P₁ and … and Pₙ
    index: int  # which part this claim is, counted from 1


@dataclass(frozen=True)
class Instance:
    name: str  # an earlier theorem of the form: forall x in LIST, P
    value: Any  # a term: the member of the list this claim is about


@dataclass(frozen=True)
class Theorem:
    name: str
    statement: Any
    proof: Any = Decide()
    line: int = 0

# -- writing them out ---------------------------------------------------------

_LEVEL = {"..": 1, "+": 2, "-": 2, "*": 3}


def show(node: Any, level: int = 0) -> str:
    """The one canonical spelling of a term, proposition or proof."""
    if isinstance(node, Literal):
        return show_value(node.value)
    if isinstance(node, Reference):
        return f'{"pointed_torah" if node.pointed else "torah"}("{node.ref}")'
    if isinstance(node, Pointed):
        return f'pointed("{node.source}")'
    if isinstance(node, Name):
        return node.name
    if isinstance(node, ListOf):
        return "[" + ", ".join(show(item) for item in node.items) + "]"
    if isinstance(node, Call):
        inside = [show(a) for a in node.args] + [f"{name}={show(term)}" for name, term in node.options]
        return f"{node.function}({', '.join(inside)})"
    if isinstance(node, Arith):
        mine = _LEVEL[node.op]
        text = (f"{show(node.left, mine)}..{show(node.right, mine + 1)}" if node.op == ".." else
                f"{show(node.left, mine)} {node.op} {show(node.right, mine + 1)}")
        return f"({text})" if mine < level else text
    if isinstance(node, Compare):
        return f"{show(node.left)} {node.op} {show(node.right)}"
    if isinstance(node, All):  # an 'and' inside an 'and' keeps its brackets: "(P and Q) and R" has two parts, not three
        text = " and ".join(show(part, 13) for part in node.parts)
        return f"({text})" if level > 12 else text
    if isinstance(node, Either):  # and so does an 'or' inside an 'or'
        text = " or ".join(show(part, 12) for part in node.parts)
        return f"({text})" if level > 11 else text
    if isinstance(node, Not):
        return f"not {show(node.body, 13)}"
    if isinstance(node, Quantified):
        text = f"{node.kind} {node.variable} in {show(node.domain)}, {show(node.body)}"
        return f"({text})" if level > 10 else text
    if isinstance(node, Predicate):
        return f"{node.name}({', '.join(show(a) for a in node.args)})"
    if isinstance(node, Decide):
        return "decide"
    if isinstance(node, Split):
        return f"split({', '.join(show(p) for p in node.parts)})"
    if isinstance(node, Case):
        return f"case({node.index}, {show(node.proof)})"
    if isinstance(node, Witness):
        return f"witness({show(node.value)}, {show(node.proof)})"
    if isinstance(node, Cite):
        return node.name
    if isinstance(node, Part):
        return f"part({node.name}, {node.index})"
    if isinstance(node, Instance):
        return f"instance({node.name}, {show(node.value)})"
    raise TypeError(f"not part of the language: {node!r}")


def show_value(value: Any, limit: int | None = None) -> str:
    """Write a value the way it would be typed."""
    if isinstance(value, Text):
        text = str(value)
        if limit and len(text) > limit:
            text = text[: limit - 1] + "…"
        return text if len(value.words) == 1 else f'"{text}"'
    if isinstance(value, Vocalized):
        return f"vocalize({show_value(value.text, limit)}, vowels={show_value(value.vowels, limit)})"
    if isinstance(value, Patterns):
        return f"vowel_patterns({value.n}, set={value.label})"
    if isinstance(value, Symbol):
        return value.name
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, Orders):
        return f"orders({value.n})"
    if isinstance(value, range):
        return f"{value.start}..{value.stop - 1}"
    if isinstance(value, tuple):
        shown = [show_value(item, limit) for item in (value[:8] if limit else value)]
        if limit and len(value) > 8:
            shown.append(f"… {len(value) - 8} more")
        return "[" + ", ".join(shown) + "]"
    raise TypeError(f"not a value: {value!r}")
