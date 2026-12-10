"""Temurah (תמורה): exchange one letter for another.  Pardes Rimmonim, Gate 30, chapters 5–7.

Positions are kept; a table supplies the replacement for each letter.  Every
table here, whether a ring, a list of pairs or a list of groups, is treated
the same way: **each row is a cycle, and a letter becomes the letter 'shift'
places along its own row**.  A pair is a cycle of two, so shifting swaps it.
The named alphabets are stored in ``data/alphabets.json``; an alphabet added
to that file becomes a ``temurah_<name>`` tool with no code.
"""
from __future__ import annotations

import functools
import json

from . import hebrew
from .corpus import DATA
from .hebrew import ALPHABET
from .registry import FINAL_FORMS, Param, ToolError, scope_param, tool
from .text import Line, Passage


@functools.lru_cache(maxsize=1)
def alphabets() -> dict:
    return json.loads((DATA / "alphabets.json").read_text(encoding="utf-8"))

# ---------------------------------------------------------------------------
# The engine
# ---------------------------------------------------------------------------

def mapping_from_rows(rows: list[str], shift: int = 1, columns: tuple[int, int] | None = None) -> dict[str, str]:
    """Build the letter → letter table from rows of letters.

    With ``columns=(a, b)`` only those two columns (counted from 1) are
    exchanged and all other letters stay; otherwise every letter moves
    ``shift`` places along its row, wrapping at the end.
    """
    flat = "".join(rows)
    if len(set(flat)) != len(flat):
        raise ToolError("a letter appears twice in the alphabet table")
    if any(not hebrew.is_letter(c) for c in flat):
        raise ToolError("alphabet rows may contain Hebrew letters only")
    mapping = {}
    for row in rows:
        if columns:
            a, b = columns
            if 1 <= a <= len(row) and 1 <= b <= len(row):
                mapping[row[a - 1]], mapping[row[b - 1]] = row[b - 1], row[a - 1]
        else:
            for i, letter in enumerate(row):
                mapping[letter] = row[(i + shift) % len(row)]
    return mapping


def substitute(word: str, mapping: dict[str, str], final_forms: bool = True) -> str:
    """Replace each letter of a word.

    If the table names final shapes (as אי״ק בכ״ר does) the word is read and
    written exactly as spelled.  Otherwise final shapes are read as their
    medial letters, and ``final_forms`` decides how the result is written.
    """
    if any(letter in hebrew.FINAL_TO_MEDIAL for letter in mapping):
        return "".join(mapping.get(c, c) for c in word)
    out = "".join(mapping.get(c, c) for c in hebrew.fold(word))
    return hebrew.finalize(out) if final_forms else out


def wheel_mapping(offset: int, pair_fixed: bool = True) -> dict[str, str]:
    """A forward ring against a reversed ring: at offset k, letter i faces letter (k − i) mod 22."""
    mapping = {ALPHABET[i]: ALPHABET[(offset - i) % 22] for i in range(22)}
    fixed = [letter for letter, facing in mapping.items() if letter == facing]
    if pair_fixed and len(fixed) == 2:
        mapping[fixed[0]], mapping[fixed[1]] = fixed[1], fixed[0]
    return mapping


def wheel_row(offset: int) -> dict:
    """One setting of the reflected wheel, laid out as on the lookup table."""
    plain = wheel_mapping(offset, pair_fixed=False)
    pairs = [a + b for a, b in plain.items() if hebrew.index(a) < hebrew.index(b)]
    fixed = [a for a, b in plain.items() if a == b]
    return {"offset": offset, "opposite_alef": plain[ALPHABET[0]], "pairs": pairs,
            "extra_pair": "".join(fixed) or None}


def direction(sequence: str) -> str:
    places = [hebrew.index(c) + (22 if c in hebrew.FINAL_TO_MEDIAL else 0) for c in sequence]
    if len(places) < 2:
        return "single"
    steps = {b > a for a, b in zip(places, places[1:])}
    return "mixed" if len(steps) == 2 else "ascending" if steps == {True} else "descending"

# ---------------------------------------------------------------------------
# The named alphabets, one tool each
# ---------------------------------------------------------------------------

SHIFT = Param("shift", "integer", 1, "How many places each letter moves along its row (negative moves back).")
FROM_COLUMN = Param("from_column", "integer", None,
                    "With to_column: exchange only these two columns of the groups (counted from 1) and "
                    "leave every other letter. Replaces 'shift'.")
TO_COLUMN = Param("to_column", "integer", None, "See from_column.")

_SUMMARIES = {
    "avgad": "Advance each letter to the next in the alphabet (tav returns to alef). With 'shift' k this is "
             "two forward rings set k places apart.",
    "tashrak": "Read along the reversed alphabet: each letter becomes the one before it (alef returns to tav).",
    "atbash": "Reflect the alphabet: first letter with last, second with next-to-last, and so inward.",
    "albam": "Exchange the halves of the alphabet: each of the first eleven letters with the one eleven places on.",
    "atbach": "Exchange by the Atbaḥ table: אט בח גז דו, then הנ יצ כפ לע מס קת רש.",
    "yashar": "Exchange adjacent letters of the straight alphabet: אב גד הו …",
    "achas_beta": "Move within the column groups אחס בטע גיפ דכצ הלק ומר זנשת. By default each letter becomes "
                  "the next of its group; or name two columns to exchange.",
    "ayak_bachar": "Move within the decimal groups איק בכר גלש … (units, tens, hundreds). Final shapes are "
                   "distinct letters worth 500–900 and are read and written as spelled.",
}
_EXAMPLES = {"avgad": "יהוה → כוזו", "atbash": "יהוה → מצפץ", "albam": "אב → לם",
             "yashar": "ב → א (under avgad it would be ג)", "achas_beta": "א → ח → ס → א",
             "ayak_bachar": "א → י → ק → א", "atbach": "א ↔ ט", "tashrak": "ב → א"}


def _register(name: str, table: dict) -> None:
    grouped = table["kind"] != "pairs"
    with_columns = table["kind"] == "groups"
    params = ((SHIFT,) if grouped else ()) + ((FROM_COLUMN, TO_COLUMN) if with_columns else ())
    if not any(c in hebrew.FINAL_TO_MEDIAL for c in "".join(table["rows"])):
        params += (FINAL_FORMS,)

    @tool(f"temurah_{name}", family="temurah", hebrew=table["hebrew"], source=table["source"],
          summary=_SUMMARIES.get(name, table.get("about", "")), params=params, example=_EXAMPLES.get(name, ""))
    def run(passage: Passage, shift: int = 1, from_column: int | None = None, to_column: int | None = None,
            final_forms: bool = True) -> Passage:
        mapping = mapping_from_rows(table["rows"], shift, _columns(from_column, to_column))
        return passage.map_words(lambda word: substitute(word, mapping, final_forms))


def _columns(from_column: int | None, to_column: int | None) -> tuple[int, int] | None:
    if from_column is None and to_column is None:
        return None
    if from_column is None or to_column is None or from_column == to_column:
        raise ToolError("give both from_column and to_column, and make them different")
    return from_column, to_column


for _name, _table in alphabets().items():
    _register(_name, _table)

# ---------------------------------------------------------------------------
# Wheels, custom tables and reversal
# ---------------------------------------------------------------------------

@tool("temurah_wheel", family="temurah", hebrew="גלגל ביושר ובהפך", source="30.5–6",
      summary="Substitute by one of the 22 settings of a forward ring against a reversed ring. At offset k "
              "the letter numbered i (alef = 0) faces letter (k − i) mod 22; offset 21 is Atbash. At even "
              "offsets two letters face themselves, and by default those two exchange with each other.",
      params=(Param("offset", "integer", None, "The setting of the wheel, 0–21.", required=True),
              Param("pair_fixed", "boolean", True, "Exchange the two self-facing letters of an even offset "
                                                   "(the 'extra pair'). Turn off to leave them unchanged."),
              FINAL_FORMS),
      example="offset 21 = Atbash; offset 20 begins אש בר")
def wheel_tool(passage: Passage, offset: int, pair_fixed: bool, final_forms: bool) -> Passage:
    if not 0 <= offset <= 21:
        raise ToolError("the wheel has settings 0 to 21")
    mapping = wheel_mapping(offset, pair_fixed)
    return passage.map_words(lambda word: substitute(word, mapping, final_forms))


@tool("temurah_custom", family="temurah", hebrew="אלפא ביתא אחרת", source="30.5–6",
      summary="Substitute by an alphabet you supply. Give the rows of the table (pairs, groups or one long "
              "ring); each letter becomes the letter 'shift' places along its row. Letters you leave out "
              "stay as they are.",
      params=(Param("rows", "array", None, "The rows of the table, e.g. [\"אל\", \"בת\", \"גש\"].", required=True),
              SHIFT, FROM_COLUMN, TO_COLUMN, FINAL_FORMS),
      example="rows=[\"אב\",\"גד\"] exchanges א↔ב and ג↔ד")
def custom_tool(passage: Passage, rows: list, shift: int, from_column: int | None, to_column: int | None,
                final_forms: bool) -> Passage:
    mapping = mapping_from_rows([str(r) for r in rows], shift, _columns(from_column, to_column))
    return passage.map_words(lambda word: substitute(word, mapping, final_forms))


@tool("temurah_reverse", family="temurah", hebrew="הפוך", source="30.6",
      summary="Write the letters in reverse order: within each word, across each verse, or across the "
              "whole passage.",
      params=(scope_param("word"), FINAL_FORMS), example="יהוה → הוהי")
def reverse_tool(passage: Passage, scope: str, final_forms: bool) -> Passage:
    def flip(word: str) -> str:
        return hebrew.finalize(word[::-1]) if final_forms else hebrew.fold(word)[::-1]

    lines = passage.lines
    if scope != "word":
        lines = tuple(Line(line.words[::-1], line.ref) for line in lines)
    if scope == "passage":
        lines = lines[::-1]
    return Passage(lines, passage.label).map_words(flip)


@tool("temurah_shem_72", family="temurah", hebrew="שם ע״ב", source="30.7", default_ref="Exodus 14:19-21",
      summary="Build the 72 triplets: set three verses of equal length in rows, read the first and third "
              "forward and the middle one backward, and take one letter from each column. Works on any "
              "lines of equal length; the default text is Exodus 14:19–21.",
      params=(Param("directions", "array", None, "Reading direction of each line, 'forward' or 'backward' "
                                                  "(default: forward, backward, forward, alternating)."),
              FINAL_FORMS),
      example="Exodus 14:19–21 → והו ילי סיט …")
def shem_72_tool(passage: Passage, directions: list | None, final_forms: bool) -> Passage:
    rows = [hebrew.fold(line.letters) for line in passage.lines]
    if len(rows) < 2 or len({len(r) for r in rows}) != 1:
        raise ToolError("the lines must all have the same number of letters; they have "
                        + ", ".join(str(len(r)) for r in rows))
    directions = directions or ["forward" if i % 2 == 0 else "backward" for i in range(len(rows))]
    if len(directions) != len(rows) or any(d not in ("forward", "backward") for d in directions):
        raise ToolError(f"give one direction ('forward' or 'backward') for each of the {len(rows)} lines")
    rows = [r if d == "forward" else r[::-1] for r, d in zip(rows, directions)]
    names = ["".join(column) for column in zip(*rows)]
    return Passage((Line(tuple(hebrew.finalize(n) if final_forms else n for n in names)),), passage.label)

# ---------------------------------------------------------------------------
# Tables: tools that build and describe alphabets
# ---------------------------------------------------------------------------

@tool("temurah_table", family="temurah", hebrew="לוח האלפא ביתא", source="30.5", takes="none", returns="data",
      summary="Show a named alphabet: its rows and the full letter-for-letter table it produces. Use it to "
              "see exactly what a substitution will do before running it.",
      params=(Param("alphabet", "string", None, "Which alphabet.", required=True, choices=tuple(alphabets())),
              SHIFT, FROM_COLUMN, TO_COLUMN),
      example="alphabet=albam")
def table_tool(alphabet: str, shift: int, from_column: int | None, to_column: int | None) -> dict:
    table = alphabets()[alphabet]
    mapping = mapping_from_rows(table["rows"], shift, _columns(from_column, to_column))
    return {"alphabet": alphabet, "hebrew": table["hebrew"], "source": table["source"], "about": table["about"],
            "rows": table["rows"], "mapping": mapping,
            "summary": f"{table['hebrew']}: " + " ".join(table["rows"])}


@tool("temurah_wheel_table", family="temurah", hebrew="כ״ב גלגולים", source="30.5–6", takes="none", returns="data",
      summary="The lookup table of the reflected wheel: for each of the 22 settings, the letter facing "
              "alef, the pairs that line up, and the extra pair of self-facing letters at even settings.",
      params=(Param("offset", "integer", None, "One setting, 0–21 (default: all 22)."),),
      example="offset=2 → אג דת הש … with extra pair במ")
def wheel_table_tool(offset: int | None) -> dict:
    if offset is not None and not 0 <= offset <= 21:
        raise ToolError("the wheel has settings 0 to 21")
    rows = [wheel_row(k) for k in ([offset] if offset is not None else range(22))]
    return {"settings": rows,
            "summary": f"{len(rows)} wheel setting(s); offset {rows[0]['offset']} begins {' '.join(rows[0]['pairs'][:3])}"}


@tool("temurah_gates_231", family="temurah", hebrew="רל״א שערים פנים ואחור", source="30.5–6", takes="none",
      returns="data",
      summary="The 231 gates: every pair of different letters, listed by how far apart the two letters "
              "stand. Read forward (אב) or backward (בא).",
      params=(Param("gap", "integer", None, "Only the pairs this many places apart, 1–21 (default: all)."),
              Param("backward", "boolean", False, "Write each pair in its reversed direction.")),
      example="gap=1 → אב בג גד … שת")
def gates_tool(gap: int | None, backward: bool) -> dict:
    if gap is not None and not 1 <= gap <= 21:
        raise ToolError("gap must be between 1 and 21")
    groups = []
    for distance in ([gap] if gap else range(1, 22)):
        pairs = [ALPHABET[i] + ALPHABET[i + distance] for i in range(22 - distance)]
        groups.append({"gap": distance, "pairs": [p[::-1] for p in pairs] if backward else pairs})
    total = sum(len(g["pairs"]) for g in groups)
    return {"direction": "backward" if backward else "forward", "count": total, "gaps": groups,
            "summary": f"{total} gates; gap {groups[0]['gap']}: {' '.join(groups[0]['pairs'][:5])} …"}


@tool("temurah_three_rings", family="temurah", hebrew="שלשה עגולים ביושר", source="30.6", takes="none",
      returns="data",
      summary="Set three forward rings at chosen offsets and read the letters that line up. With the "
              "second ring 7 places on and the third 14, the columns begin אחס בטע גיפ.",
      params=(Param("second", "integer", 7, "Offset of the second ring, 1–21."),
              Param("third", "integer", 14, "Offset of the third ring, 1–21."),
              Param("wrap", "boolean", False, "Also list the columns where a ring has passed tav and begun again.")),
      example="second=7 third=14 → אחס בטע גיפ דכצ הלק ומר זנש")
def three_rings_tool(second: int, third: int, wrap: bool) -> dict:
    if not (1 <= second <= 21 and 1 <= third <= 21):
        raise ToolError("ring offsets must be between 1 and 21")
    columns = ["".join(ALPHABET[(i + k) % 22] for k in (0, second, third))
               for i in range(22) if wrap or i + max(second, third) < 22]
    return {"offsets": [0, second, third], "columns": columns,
            "summary": f"{len(columns)} aligned columns: {' '.join(columns[:7])}"}


@tool("temurah_direction", family="temurah", hebrew="עולה ויורד", source="30.7", takes="none", returns="data",
      summary="Read ascent and descent: for an alphabet table, report whether each column climbs the "
              "alphabet, descends it, or neither. The computation gives the direction only; the spiritual "
              "rank the Ramak attaches to each pattern is his exposition.",
      params=(Param("alphabet", "string", None, "A named alphabet (or give 'rows').", choices=tuple(alphabets())),
              Param("rows", "array", None, "Rows of your own table instead of a named alphabet.")),
      example="atbash → first column ascending, second descending")
def direction_tool(alphabet: str | None, rows: list | None) -> dict:
    if (alphabet is None) == (rows is None):
        raise ToolError("give either 'alphabet' or 'rows'")
    rows = [str(r) for r in rows] if rows else alphabets()[alphabet]["rows"]
    if len(rows) == 1:  # a single ring is read along its length
        columns = [{"column": 1, "letters": rows[0], "direction": direction(rows[0])}]
    else:
        width = max(len(r) for r in rows)
        columns = []
        for c in range(width):
            letters = "".join(r[c] for r in rows if len(r) > c)
            columns.append({"column": c + 1, "letters": letters, "direction": direction(letters)})
    return {"alphabet": alphabet, "rows": rows, "columns": columns,
            "summary": ", ".join(f"column {c['column']} {c['direction']}" for c in columns)}
