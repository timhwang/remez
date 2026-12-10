"""What the prover knows about the kernel's operations.

The kernel says what each operation *is*.  This file adds what a search needs
to know about them: which single-step moves to try, what each costs, and which
can be run backwards.  None of it is trusted.  A wrong entry here costs the
prover time or makes it miss a proof; it cannot make a false claim pass,
because everything the prover produces goes back through the kernel.

Costs follow the Ramak's ranking of the families.  Permutation keeps the
original letters and ranks highest, so it is cheapest; substitution comes
next; numerical equivalence last.  A move that needs a setting chosen for it
(a wheel offset, a shift, a filling) costs one more, since every free choice
makes a chance match more likely.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..kernel.definitions import DEFINITIONS, _data
from ..kernel.terms import Call, ListOf, Literal, Name

#: Cost of the final relation between the two sides of a link.
COST_EQUAL = 0  # the very same text
COST_PERMUTATION = 1  # the same letters in another order
COST_RECKONING = 3  # the same number under a reckoning with its default settings

PAIR_TABLES = tuple(name for name, table in _data("alphabets").items() if table["kind"] == "pairs")
GROUP_TABLES = tuple(name for name, table in _data("alphabets").items() if table["kind"] == "groups")
RING_TABLES = tuple(name for name, table in _data("alphabets").items() if table["kind"] == "sequence")


def plain_term(value: Any) -> Any:
    """A setting value (as the definitions take it) written as a term."""
    if isinstance(value, bool):
        return Name("true" if value else "false")
    if isinstance(value, int):
        return Literal(value)
    if isinstance(value, str):
        return Name(value)
    return ListOf(tuple(plain_term(item) for item in value))


@dataclass(frozen=True)
class Move:
    """One operation with its settings fixed, taking a text to a text or to a number."""

    function: str
    options: tuple = ()  # ((name, plain value), …)
    family: str = "temurah"
    cost: int = 2
    needs: str = ""  # "words" or "lines": only worth trying on a text that has several
    total_only: bool = False  # a reckoning whose value depends only on the ordinary total

    def term(self, inner: Any) -> Call:
        return Call(self.function, (inner,), tuple((name, plain_term(value)) for name, value in self.options))

    def apply(self, ctx: Any, value: Any) -> Any:
        ctx.stated = frozenset(name for name, _ in self.options)
        return DEFINITIONS[self.function].run(ctx, value, **dict(self.options))

    @property
    def label(self) -> str:
        settings = ", ".join(f"{name}={_show(value)}" for name, value in self.options)
        return f"{self.function}({settings})" if settings else self.function


def _show(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return "[" + ", ".join(map(_show, value)) + "]" if isinstance(value, tuple) else str(value)


def text_moves() -> list[Move]:
    """Every single step from a text to a text that the chain search tries."""
    moves = [Move(name) for name in PAIR_TABLES]  # atbash, albam, atbach, yashar
    moves += [Move("avgad"), Move("tashrak")]
    moves += [Move("avgad", (("shift", k),), cost=3) for k in range(2, 21)]  # two forward rings, k apart
    for name in GROUP_TABLES:  # achas_beta, ayak_bachar
        moves += [Move(name), Move(name, (("shift", 2),), cost=3)]
        moves += [Move(name, (("columns", pair),), cost=3) for pair in ((1, 2), (1, 3), (2, 3))]
    moves += [Move("wheel", (("offset", k),), cost=3) for k in range(21)]  # offset 21 is atbash
    moves.append(Move("reverse"))
    moves.append(Move("milui", family="gematria", cost=3))
    moves += [Move("milui", (("milui", f),), family="gematria", cost=4) for f in ("yod", "sag", "heh")]
    moves += [Move(name, family="notarikon", cost=3, needs="words") for name in ("initials", "finals", "interiors")]
    moves += [Move(name, family="notarikon", cost=3, needs="lines") for name in ("verse_initials", "verse_finals")]
    moves.append(Move("join", family="structure", cost=1, needs="words"))
    return moves


def reckonings() -> list[Move]:
    """Every way of turning a text into a number that the search compares by."""
    g, c = "gematria", COST_RECKONING
    return [
        Move("hechrachi", family=g, cost=c),
        Move("hechrachi", (("sofit", True),), g, c + 1),
        Move("kidmi", family=g, cost=c),
        Move("kidmi", (("sofit", True),), g, c + 1),
        Move("katan", family=g, cost=c, total_only=True),
        Move("katan", (("mode", "letters"),), g, c + 1),
        Move("katan", (("mode", "digits"),), g, c + 1, total_only=True),
        Move("katan", (("mode", "root"),), g, c + 1, total_only=True),
        Move("musafi", family=g, cost=c),
        Move("musafi", (("add", "word"),), g, c + 1, total_only=True),
        Move("meruba_klali", family=g, cost=c, total_only=True),
        Move("meruba_prati", family=g, cost=c),
        Move("shemi", family=g, cost=c),
        Move("shemi", (("milui", "yod"),), g, c + 1),
        Move("shemi", (("milui", "sag"),), g, c + 1),
        Move("shemi", (("milui", "heh"),), g, c + 1),
        Move("mispari", family=g, cost=c),
        Move("mispari", (("per", "total"),), g, c + 1, total_only=True),
        Move("gadol", family=g, cost=c),
    ]


def inverse(function: str, options: dict) -> tuple[str, dict] | None:
    """The operation that undoes this one, if there is one.  ``options`` holds plain values."""
    if function in PAIR_TABLES or function in ("wheel", "reverse"):
        return function, dict(options)  # these undo themselves
    if function in GROUP_TABLES + RING_TABLES + ("substitute",):
        if options.get("columns") is not None:
            return function, dict(options)
        return function, {**options, "shift": -options.get("shift", 1)}
    if function == "rearrange":
        order = options["order"]
        back = [0] * len(order)
        for new_place, old_place in enumerate(order, 1):
            back[old_place - 1] = new_place
        return function, {"order": tuple(back)}
    return None


#: Whole-number settings the prover may search over, with the values worth trying.
SETTING_RANGES = {
    ("wheel", "offset"): range(22),
    ("skip", "group"): range(1, 13),
    ("skip", "count"): range(1, 41),
    **{(name, "shift"): range(1, 22) for name in RING_TABLES + ("substitute",)},
    **{(name, "shift"): range(1, 4) for name in GROUP_TABLES},
}
