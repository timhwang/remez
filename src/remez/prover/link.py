"""Chain search: find sequences of moves that connect one text to another.

    link("ענג", "נגע")          how is delight connected to affliction?
    link("אברהם", "248")         which chains bring this word to this number?

From the first text the search applies every move it knows, then every move
to each result, to a small depth.  Each text reached is compared with the
target in three ways: is it the same text, is it the same letters in another
order, does it have the same value under some reckoning.

Two things are reported with every link, because with this many moves almost
any two words can be connected somehow:

* its **cost**: the sum of the costs of its moves and its final relation (see
  :mod:`moves`).  Cheaper links are listed first.
* its **base rate**: how many words of the pool (the distinct words of the
  Torah, by default) stand in exactly the same relation.  A relation shared by
  thousands of words says little.
"""
from __future__ import annotations

from typing import Any

from .. import hebrew
from ..kernel.checker import check_theorem, evaluate
from ..kernel.definitions import KernelError
from ..kernel.terms import Call, Compare, Predicate, Text, Theorem, show
from ..language import parse_term
from . import moves
from .pool import pool as pool_of
from .proofs import find_proof, searching
from .solve import Found, Search, Unsolvable, _letters_key

FAMILIES = ("tzeruf", "temurah", "gematria", "notarikon")
MAX_DEPTH = 3


#: A relation shared by more than this share of the pool is called common.
COMMON = 0.01
#: For a number as target, base rates are worked out for this many of the cheapest links only.
WINDOW = 60


def link(source: Any, target: Any, depth: int = 2, families: tuple | None = None, pool: str = "Torah",
         limit: int = 10, max_shared: int | None = None) -> Search:
    """Find chains of at most ``depth`` moves from ``source`` whose result matches ``target``.

    ``families`` restricts which families may be used (default: all four).
    ``max_shared`` drops links whose relation is shared by more words of the
    pool than that.  Links are ordered by cost, and at equal cost the rarer
    relation comes first.  Every link returned is a complete theorem that the
    kernel has checked.
    """
    source = parse_term(source) if isinstance(source, str) else source
    target = parse_term(target) if isinstance(target, str) else target
    if not 0 <= depth <= MAX_DEPTH:
        raise Unsolvable(f"depth must be between 0 and {MAX_DEPTH}")
    allowed = set(families or FAMILIES)
    if not allowed <= set(FAMILIES):
        raise Unsolvable(f"the families are {', '.join(FAMILIES)}")
    ctx = searching()
    try:
        start, goal = evaluate(source, {}, ctx), evaluate(target, {}, ctx)
    except KernelError as error:
        raise Unsolvable(str(error)) from None
    if not isinstance(start, Text) or not (isinstance(goal, Text) or type(goal) is int):
        raise Unsolvable("a link runs from a text to a text or to a number")

    steps = [m for m in moves.text_moves() if m.family in allowed or m.family == "structure"]
    measures = moves.reckonings() if "gematria" in allowed else []

    # every text within reach, with the cheapest chain found to it
    reached: dict[Text, tuple[int, tuple]] = {start: (0, ())}
    frontier = [start]
    for _ in range(depth):
        fresh = []
        for text in frontier:
            cost, chain = reached[text]
            for move in steps:
                if (move.needs == "words" and len(text.words) < 2) or (move.needs == "lines" and len(text.lines) < 2):
                    continue
                try:
                    result = move.apply(ctx, text)
                except KernelError:
                    continue
                if not result.letters:
                    continue
                if result not in reached:
                    fresh.append(result)
                if result not in reached or cost + move.cost < reached[result][0]:
                    reached[result] = (cost + move.cost, chain + (move,))
        frontier = fresh

    # compare each with the target, cheapest chains first
    hits, compared = [], 0
    goal_values = {} if not isinstance(goal, Text) else {m: _measure(m, ctx, goal) for m in measures}
    goal_has_final = isinstance(goal, Text) and any(c in hebrew.FINAL_TO_MEDIAL for c in goal.letters)
    seen_letters: set = set()
    for text, (cost, chain) in sorted(reached.items(), key=lambda item: (item[1][0], len(item[1][1]))):
        if isinstance(goal, Text):
            compared += 1
            if text == goal:
                hits.append((cost + moves.COST_EQUAL, chain, "equal", None))
                continue
        # Every other relation looks only at which letters there are, not their order.  A text with
        # the same letters as one already compared (a reversal, say) would only repeat its links.
        has_final = any(c in hebrew.FINAL_TO_MEDIAL for c in text.letters)
        letters = (_letters_key(text), len(text.words))
        repeat = letters in seen_letters
        seen_letters.add(letters)
        if isinstance(goal, Text) and "tzeruf" in allowed and not repeat and letters[0] == _letters_key(goal):
            compared += 1
            hits.append((cost + moves.COST_PERMUTATION, chain, "permutation", None))
            continue  # the same letters give the same value under every reckoning
        plain_match = False
        for measure in measures:
            by_shape = dict(measure.options).get("sofit", False)  # counts final shapes, so order matters
            if by_shape and not (has_final or goal_has_final):
                continue  # no final letters: the same as the plain reckoning
            if repeat and not by_shape:
                continue
            compared += 1
            mine = _measure(measure, ctx, text)
            wanted = goal_values[measure] if isinstance(goal, Text) else goal
            if mine is None or mine != wanted:
                continue
            if measure.total_only and plain_match:
                continue  # follows from the ordinary totals being equal
            if (plain_match and measure.function == "musafi" and not measure.options and isinstance(goal, Text)
                    and len(text.letters) == len(goal.letters)):
                continue  # equal totals and equal lengths: adding the number of letters changes nothing
            plain_match = plain_match or (measure.function == "hechrachi" and not measure.options)
            hits.append((cost + measure.cost, chain, "value", measure))

    words = pool_of(pool)
    hits.sort(key=lambda hit: (hit[0], len(hit[1]), hit[3].label if hit[3] else ""))
    search = Search(f"{show(source)} → {show(target)}", total=len(hits))
    search.notes.append(f"{len(reached):,} texts reached in at most {depth} move{'s' if depth != 1 else ''}; "
                        f"{compared:,} comparisons made; base rates are counted among the {len(words):,} "
                        f"distinct words of {words.reference}")
    if not isinstance(goal, Text) and len(hits) > WINDOW:  # these base rates need a table for each chain
        hits = hits[:WINDOW]
    rated = [(cost, _shared_by(words, chain, relation, measure, ctx, start, goal), chain, relation, measure)
             for cost, chain, relation, measure in hits]
    if max_shared is not None:
        rated = [hit for hit in rated if hit[1] <= max_shared]
        search.total = len(rated)
    rated.sort(key=lambda hit: (hit[0], hit[1], len(hit[2])))
    for cost, shared, chain, relation, measure in rated:
        if len(search.found) >= limit:
            break
        moved = source
        for move in chain:
            moved = move.term(moved)
        if relation == "equal":
            statement = Compare("=", moved, target)
        elif relation == "permutation":
            statement = Predicate("permutation", (moved, target))
        elif isinstance(goal, Text):
            same_length = not measure.options and measure.function == "hechrachi" and \
                len(_apply(chain, ctx, start).letters) == len(goal.letters)
            statement = (Predicate("mishkal", (moved, target)) if same_length else
                         Compare("=", measure.term(moved), measure.term(target)))
        else:
            statement = Compare("=", measure.term(moved), target)
        proof = find_proof(statement, ctx=ctx)
        if proof is None:
            continue
        certificate = check_theorem(Theorem(f"link_{len(search.found) + 1}", statement, proof))
        if not certificate.proved:
            continue
        route = " then ".join(m.label for m in chain) or "no moves"
        ends = {"equal": "the same text", "permutation": "the same letters in another order"}.get(
            relation, f"the same value under {measure.label}" if measure else "")
        search.found.append(Found(show(statement), show(proof), certificate, cost=cost,
                                  notes=[f"{route}; then {ends}"], shared_by=shared, pool_size=len(words)))
    return search


def base_rate(found: Found) -> str:
    """The base rate of a link, in words."""
    if found.shared_by is None:
        return ""
    if found.shared_by == 0:
        return "no word of the pool stands in this relation (the target is not itself one of its words)"
    share = found.shared_by / found.pool_size
    text = f"shared by {found.shared_by:,} of {found.pool_size:,} words"
    return text + (f" — common ({share:.0%} of them), so weak evidence" if share > COMMON else "")


def _measure(measure: moves.Move, ctx: Any, text: Text) -> Any:
    try:
        return measure.apply(ctx, text)
    except KernelError:
        return None


def _apply(chain: tuple, ctx: Any, text: Text) -> Text:
    for move in chain:
        text = move.apply(ctx, text)
    return text


def _shared_by(words: Any, chain: tuple, relation: str, measure: Any, ctx: Any, start: Text, goal: Any) -> int:
    """How many words of the pool could stand where the target stands (or, for a number, where the source stands)."""
    if isinstance(goal, Text):
        moved = _apply(chain, ctx, start)
        if relation == "equal":
            return len(words.table("itself", lambda w: w).get(moved, []))
        if relation == "permutation":
            return len(words.table("letters", _letters_key).get(_letters_key(moved), []))
        return len(words.table(measure.label, lambda w: measure.apply(ctx, w)).get(_measure(measure, ctx, moved), []))
    name = " ".join(m.label for m in chain + (measure,))
    return len(words.table(name, lambda w: measure.apply(ctx, _apply(chain, ctx, w))).get(goal, []))
