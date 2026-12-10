"""The prover: search for proofs, and hand whatever is found to the kernel.

    proofs.py   build a proof for a complete claim, computing witnesses directly
    solve.py    fill the ?holes of a goal
    link.py     find chains of moves that connect two texts
    moves.py    the moves to try, their costs, and which can be undone
    pool.py     the Torah's words as candidates, with lookup tables

Nothing here is trusted.  The prover may be clever, incomplete or wrong; none
of that can make a false claim pass, because every result it returns is a
complete theorem that :mod:`kabbalah.kernel` has checked.  The kernel does not
import this package.
"""
from .link import FAMILIES, base_rate, link
from .proofs import find_proof
from .solve import Found, Search, Unsolvable, solve


def as_theorems(search: Search, prefix: str = "found") -> str:
    """What a search found, as a theorem file that ``kabbalah check`` can verify on its own."""
    lines = [f"-- Found by the prover for: {search.goal}", f"-- {'; '.join(search.notes)}", ""]
    for number, found in enumerate(search.found, 1):
        remarks = list(found.notes) + ([f"cost {found.cost}"] if found.cost is not None else []) + \
            ([base_rate(found)] if found.shared_by is not None else [])
        lines += [f"-- {remark}" for remark in remarks if remark]
        lines += [f"theorem {prefix}_{number} : {found.statement}", f"by {found.proof}", ""]
    return "\n".join(lines)


__all__ = ["FAMILIES", "Found", "Search", "Unsolvable", "as_theorems", "base_rate", "find_proof", "link", "solve"]
