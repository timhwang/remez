"""What each operation *is*: the definitions the kernel evaluates.

This file is the mathematical content of the kernel.  Every function a claim
may mention is defined here, directly from letters, values and positions, and
independently of the tools in the rest of the library.  The tools are for
exploring and are not trusted; a claim is true only if these definitions say so.

Two rules keep the definitions honest:

* **Results are written one way.**  A text produced by a 22-letter operation
  has final shapes (ך ם ן ף ץ) at word ends and nowhere else.  Equality of
  texts is equality of spelling, so there is never a question of which
  spelling a result has.  (אי״ק בכ״ר is the exception: there the final shapes
  are letters in their own right, and are read and written as spelled.)
* **Choices are declared.**  Wherever a definition depends on something that
  could have been otherwise — an edition of the text, a spelling, a
  convention — it calls ``ctx.rests_on(...)``.  That is how a checked claim
  knows what it rests on.
"""
from __future__ import annotations

import functools
import json
import math
from collections import Counter
from dataclasses import dataclass
from typing import Any, Callable

from .. import hebrew
from ..corpus import DATA
from ..hebrew import ALPHABET, FINAL_TO_MEDIAL, FINALS
from .terms import Orders, Patterns, Symbol, Text, Vocalized


class KernelError(Exception):
    """The claim is not well formed: an unknown name, a wrong type, or too much work to decide."""


REQUIRED = object()


@dataclass(frozen=True)
class Option:
    kind: str  # "int", "bool", "symbol", "list"
    default: Any = REQUIRED
    choices: tuple = ()
    doc: str = ""


@dataclass(frozen=True)
class Definition:
    name: str
    family: str
    takes: tuple[str, ...]  # types of the positional arguments: "text", "vocalized", "written" (either), "int"
    returns: str
    doc: str
    run: Callable
    options: dict
    tool: str | None  # the exploring tool that does the same thing, if there is one


DEFINITIONS: dict[str, Definition] = {}


def define(name: str, family: str, takes: tuple[str, ...], returns: str, doc: str, tool: str | None = None,
           **options: Option) -> Callable:
    def register(function: Callable) -> Callable:
        assert name not in DEFINITIONS, name
        DEFINITIONS[name] = Definition(name, family, takes, returns, doc, function, options, tool)
        return function

    return register


@functools.lru_cache(maxsize=None)
def _data(name: str) -> dict:
    return json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))


def _each_word(x: Text, change: Callable[[str], str]) -> Text:
    return Text(tuple(tuple(change(word) for word in line) for line in x.lines))


def _lines(lines: list[list[str]]) -> Text:
    """A text from lines of words, leaving out anything empty."""
    kept = (tuple(word for word in line if word) for line in lines)
    return Text(tuple(line for line in kept if line))


# shared options
SOFIT = Option("bool", False, doc="count the final shapes ך ם ן ף ץ as 500–900 instead of 20, 40, 50, 80, 90")
MILUI = Option("symbol", "alef", ("alef", "yod", "sag", "heh"), "how he and vav are spelled out")
NAMES = Option("list", None, doc="your own letter names, e.g. [תיו]; each replaces the name of its first letter")
CONJUNCTION = Option("bool", True, doc="join the last part of a compound number word with ו")

# =============================================================================
# Structure: taking a text apart.  These work on plain and on vocalized text.
# =============================================================================

def _letters_of(x: Any) -> Text:
    """The consonantal text underneath: the text itself, or a vocalized text without its vowels."""
    return x.text if isinstance(x, Vocalized) else x


def _part(x: Any, lines: tuple, first_letter: int) -> Any:
    """Some whole lines or words of x, keeping the vowels that belong to them."""
    part = Text(lines)
    if isinstance(x, Vocalized):
        return Vocalized(part, x.vowels[first_letter:first_letter + len(part.letters)])
    return part


@define("length", "structure", ("written",), "int", "The number of letters.")
def length(ctx, x: Any) -> int:
    return len(_letters_of(x).letters)


@define("word_count", "structure", ("written",), "int", "The number of words.")
def word_count(ctx, x: Any) -> int:
    return len(_letters_of(x).words)


@define("verse_count", "structure", ("written",), "int", "The number of lines (verses).")
def verse_count(ctx, x: Any) -> int:
    return len(_letters_of(x).lines)


@define("words", "structure", ("written",), "list", "The words, as a list to quantify over.")
def words(ctx, x: Any) -> tuple:
    text = _letters_of(x)
    return tuple(_part(x, ((w,),), at) for w, at in zip(text.words, text.word_starts))


@define("verses", "structure", ("written",), "list", "The lines (verses), as a list to quantify over.")
def verses(ctx, x: Any) -> tuple:
    text = _letters_of(x)
    return tuple(_part(x, (line,), at) for line, at in zip(text.lines, text.line_starts))


@define("word", "structure", ("written", "int"), "written", "The n-th word, counted from 1 across the whole text.")
def word(ctx, x: Any, n: int) -> Any:
    text = _letters_of(x)
    if not 1 <= n <= len(text.words):
        raise KernelError(f"word {n} does not exist: the text has {len(text.words)} words")
    return _part(x, ((text.words[n - 1],),), text.word_starts[n - 1])


@define("verse", "structure", ("written", "int"), "written", "The n-th line (verse), counted from 1.")
def verse(ctx, x: Any, n: int) -> Any:
    text = _letters_of(x)
    if not 1 <= n <= len(text.lines):
        raise KernelError(f"verse {n} does not exist: the text has {len(text.lines)} lines")
    return _part(x, (text.lines[n - 1],), text.line_starts[n - 1])


@define("join", "structure", ("written",), "written", "All the letters run together as one word.")
def join(ctx, x: Any) -> Any:
    joined = _lines([[hebrew.finalize(_letters_of(x).letters)]])
    return Vocalized(joined, x.vowels) if isinstance(x, Vocalized) else joined

# =============================================================================
# Tzeruf: the same letters in another order
# =============================================================================

@define("rearrange", "tzeruf", ("text",), "text",
        "Each word rewritten with its letters in the given order: order=[2, 3, 1] puts the second letter "
        "first. Every word must have exactly as many letters as the order.",
        tool="tzeruf_rearrange", order=Option("list", doc="the original positions, counted from 1, in their new sequence"))
def rearrange(ctx, x: Text, order: tuple) -> Text:
    if order not in Orders(len(order)):
        raise KernelError(f"order must use each position 1–{len(order)} exactly once")

    def change(word: str) -> str:
        letters = hebrew.fold(word)
        if len(letters) != len(order):
            raise KernelError(f"the order has {len(order)} positions but {word} has {len(letters)} letters")
        return hebrew.finalize("".join(letters[n - 1] for n in order))

    return _each_word(x, change)


@define("orders", "tzeruf", ("int",), "list", "Every ordering of the positions 1…n, as a list to quantify over.")
def orders(ctx, n: int) -> Orders:
    if n < 0:
        raise KernelError("orders(n) needs n ≥ 0")
    return Orders(n)


@define("arrangements", "tzeruf", ("text",), "int",
        "How many different written forms the letters have: n! divided by the factorial of each repeat.",
        tool="tzeruf_count")
def arrangements(ctx, x: Text) -> int:
    letters = hebrew.fold(x.letters)
    total = math.factorial(len(letters))
    for repeat in Counter(letters).values():
        total //= math.factorial(repeat)
    return total

# =============================================================================
# Temurah: one letter exchanged for another
# =============================================================================

def cycle_table(rows: list[str], shift: int = 1, columns: tuple | None = None) -> dict[str, str]:
    """Rows of letters are cycles: each letter becomes the one ``shift`` places along its row.

    With ``columns=(a, b)`` only those two columns exchange and every other letter stays.
    """
    flat = "".join(rows)
    if len(set(flat)) != len(flat) or not all(hebrew.is_letter(c) for c in flat):
        raise KernelError("an alphabet table must contain Hebrew letters only, each at most once")
    table = {}
    for row in rows:
        if columns is not None:
            a, b = columns
            if 1 <= a <= len(row) and 1 <= b <= len(row):
                table[row[a - 1]], table[row[b - 1]] = row[b - 1], row[a - 1]
        else:
            for place, letter in enumerate(row):
                table[letter] = row[(place + shift) % len(row)]
    return table


def _exchange(x: Text, table: dict[str, str]) -> Text:
    if any(letter in FINAL_TO_MEDIAL for letter in table):  # the table names final shapes: read and write as spelled
        return _each_word(x, lambda w: "".join(table.get(c, c) for c in w))
    return _each_word(x, lambda w: hebrew.finalize("".join(table.get(c, c) for c in hebrew.fold(w))))


_SHIFT = Option("int", 1, doc="how many places each letter moves along its row")
_COLUMNS = Option("list", None, doc="[a, b]: exchange only these two columns of the groups; replaces shift")


@define("substitute", "temurah", ("text",), "text",
        "Replace every letter by a table. Give table= (a named alphabet) or rows= (your own, e.g. [אב, גד]). "
        "Each row is a cycle and a letter becomes the one 'shift' places along its row.",
        tool="temurah_custom", table=Option("symbol", None), rows=Option("list", None), shift=_SHIFT, columns=_COLUMNS)
def substitute(ctx, x: Text, table: str | None = None, rows: tuple | None = None, shift: int = 1,
               columns: tuple | None = None) -> Text:
    if (table is None) == (rows is None):
        raise KernelError("substitute needs exactly one of table= or rows=")
    if table is not None:
        if table not in _data("alphabets"):
            raise KernelError(f"no alphabet named {table}; the alphabets are {', '.join(_data('alphabets'))}")
        name, letters = table, list(_data("alphabets")[table]["rows"])
    else:
        if not all(isinstance(row, Text) for row in rows):
            raise KernelError("rows must be a list of Hebrew words, e.g. [אב, גד]")
        name, letters = "given rows", [row.letters for row in rows]
    if columns is not None and (len(columns) != 2 or not all(type(c) is int for c in columns) or columns[0] == columns[1]):
        raise KernelError("columns must name two different columns, e.g. [1, 3]")
    ctx.rests_on("alphabet", name, " ".join(letters))
    if len(letters) > 1 and any(len(row) > 2 for row in letters):  # in groups of three, which neighbour is a choice
        if columns is None:
            ctx.rests_on("convention", f"{name}, places moved within a group", str(shift), option="shift")
        else:
            ctx.rests_on("convention", f"{name}, columns exchanged", f"{columns[0]} and {columns[1]}", option="columns")
    return _exchange(x, cycle_table(letters, shift, columns))


def _named_alphabet(name: str, table: dict) -> None:
    grouped = table["kind"] != "pairs"
    options = {"shift": _SHIFT} if grouped else {}
    if table["kind"] == "groups":
        options["columns"] = _COLUMNS

    @define(name, "temurah", ("text",), "text", f"{table['hebrew']} — {table['about']}", tool=f"temurah_{name}", **options)
    def run(ctx, x: Text, shift: int = 1, columns: tuple | None = None) -> Text:
        return substitute(ctx, x, table=name, shift=shift, columns=columns)


for _name, _table in _data("alphabets").items():
    _named_alphabet(_name, _table)


@define("wheel", "temurah", ("text",), "text",
        "A forward ring against a reversed ring: at offset k the letter numbered i (alef = 0) becomes letter "
        "(k − i) mod 22. Offset 21 is Atbash. At even offsets two letters face themselves.",
        tool="temurah_wheel", offset=Option("int", doc="the setting, 0–21"),
        pair_fixed=Option("bool", True, doc="exchange the two self-facing letters of an even offset with each other"))
def wheel(ctx, x: Text, offset: int, pair_fixed: bool = True) -> Text:
    if not 0 <= offset <= 21:
        raise KernelError("the wheel has settings 0 to 21")
    table = {ALPHABET[i]: ALPHABET[(offset - i) % 22] for i in range(22)}
    fixed = [letter for letter, facing in table.items() if letter == facing]
    if fixed:
        ctx.rests_on("convention", "wheel, the two self-facing letters",
                     "exchange with each other" if pair_fixed else "stay as they are", option="pair_fixed")
        if pair_fixed:
            table[fixed[0]], table[fixed[1]] = fixed[1], fixed[0]
    return _exchange(x, table)


@define("reverse", "temurah", ("text",), "text",
        "The letters in reverse order: within each word, across each verse, or across the whole passage.",
        tool="temurah_reverse", scope=Option("symbol", "word", ("word", "verse", "passage")))
def reverse(ctx, x: Text, scope: str = "word") -> Text:
    lines = [list(line) for line in x.lines]
    if scope != "word":
        lines = [line[::-1] for line in lines]
    if scope == "passage":
        lines = lines[::-1]
    return _lines([[hebrew.finalize(w[::-1]) for w in line] for line in lines])


@define("columns", "temurah", ("text",), "text",
        "Set lines of equal length in rows and read down the columns, one word per column. Each line is "
        "read 'forward' or 'backward'; by default they alternate, starting forward. On Exodus 14:19–21 "
        "this gives the 72 triplets.",
        tool="temurah_shem_72", directions=Option("list", None, doc="e.g. [forward, backward, forward]"))
def columns(ctx, x: Text, directions: tuple | None = None) -> Text:
    rows = [hebrew.fold("".join(line)) for line in x.lines]
    if len(rows) < 2 or len({len(row) for row in rows}) != 1:
        raise KernelError("the lines must all have the same number of letters; they have "
                          + ", ".join(str(len(row)) for row in rows))
    chosen = [d.name if isinstance(d, Symbol) else None for d in directions] if directions is not None else \
             ["forward" if i % 2 == 0 else "backward" for i in range(len(rows))]
    if len(chosen) != len(rows) or any(d not in ("forward", "backward") for d in chosen):
        raise KernelError(f"give one direction, forward or backward, for each of the {len(rows)} lines")
    ctx.rests_on("convention", "columns, direction of each line", ", ".join(chosen), option="directions")
    rows = [row if d == "forward" else row[::-1] for row, d in zip(rows, chosen)]
    return _lines([[hebrew.finalize("".join(column)) for column in zip(*rows)]])


DEFINITIONS["shem_72"] = Definition("shem_72", "temurah", ("text",), "text", "Another name for columns (שם ע״ב).",
                                    columns, DEFINITIONS["columns"].options, "temurah_shem_72")

# =============================================================================
# Gematria: a spelling turned into a number
# =============================================================================

def _values(ctx, x: Text, sofit: bool) -> list[int]:
    letters = x.letters
    if any(c in FINAL_TO_MEDIAL for c in letters):  # only now does the choice affect the result
        ctx.rests_on("convention", "final letters ך ם ן ף ץ",
                     "counted as 500, 600, 700, 800, 900" if sofit else "counted as 20, 40, 50, 80, 90", option="sofit")
    return [hebrew.value(c, sofit) for c in letters]


def _fold_number(n: int, mode: str) -> int:
    if n < 0:
        raise KernelError("only a number ≥ 0 can be reduced")
    if mode == "thousands":
        while n >= 1000:
            n = n // 1000 + n % 1000
    elif mode in ("digits", "root"):
        while n >= 10:
            n = sum(int(d) for d in str(n))
            if mode == "digits":
                break
    return n


def _letter_names(ctx, x: Text, milui: str, names: tuple | None) -> list[str]:
    """The spelled-out name of every letter of the text, in order."""
    spellings = _data("spellings")
    table = {**spellings["letter_names"], **spellings["milui"][milui]}
    own = set()
    for name in names or ():
        if not isinstance(name, Text) or len(name.words) != 1:
            raise KernelError("names must be a list of single Hebrew words, e.g. [תיו]")
        letter = hebrew.fold(name.letters[0])
        table[letter] = name.letters
        own.add(letter)
    spelled = []
    for letter in hebrew.fold(x.letters):
        spelled.append(table[letter])
        ctx.rests_on("letter name", letter, table[letter], option="names" if letter in own else None)
        if letter in spellings["milui"][milui] and letter not in own:  # he or vav: the filling matters
            ctx.rests_on("convention", "milui, the filling of he and vav", milui, option="milui")
    return spelled


def number_words(ctx, n: int, conjunction: bool) -> list[str]:
    """The Hebrew words for a number from 1 to 999,999, in the counting forms (עשרה for ten)."""
    if not 0 < n < 1_000_000:
        raise KernelError(f"cannot write {n} in Hebrew words; numbers from 1 to 999,999 can be written")
    forms = _data("spellings")["number_words"]
    parts: list[str] = []
    thousands, rest = divmod(n, 1000)
    if thousands:
        parts.append(forms["thousands"][thousands - 1] if thousands <= 10 else
                     " ".join(number_words(ctx, thousands, conjunction)) + " " + forms["thousand"])
    hundreds, rest = divmod(rest, 100)
    if hundreds:
        parts.append(forms["hundreds"][hundreds - 1])
    if 10 < rest < 20:
        parts.append(forms["units"][rest - 11] + " " + forms["teen"])
    else:
        tens, units = divmod(rest, 10)
        if tens:
            parts.append(forms["tens"][tens - 1])
        if units:
            parts.append(forms["units"][units - 1])
    if len(parts) > 1:
        ctx.rests_on("convention", "compound number words", "joined with ו" if conjunction else "not joined",
                     option="conjunction")
        if conjunction:
            parts[-1] = forms["and"] + parts[-1]
    spelled = " ".join(parts).split()
    ctx.rests_on("number word", str(n), " ".join(spelled))
    return spelled


def _plain(word: str) -> int:
    return sum(hebrew.value(c) for c in word)


@define("katan", "gematria", ("text",), "int",
        "Reckoning 1, מספר המעוגל הכללי. Reduce a higher decimal place to units. mode=thousands counts each "
        "thousand of the total as one; letters reduces each letter to its own digit; digits adds the "
        "digits of the total once; root repeats until one digit.",
        tool="gematria_katan", mode=Option("symbol", "thousands", ("thousands", "letters", "digits", "root")), sofit=SOFIT)
def katan(ctx, x: Text, mode: str = "thousands", sofit: bool = False) -> int:
    ctx.rests_on("convention", "katan, what is reduced", mode, option="mode")
    values = _values(ctx, x, sofit)
    if mode == "letters":
        return sum(int(str(v)[0]) for v in values)
    return _fold_number(sum(values), mode)


@define("reduce", "gematria", ("int",), "int",
        "Reckoning 1 applied to a number: count a higher decimal place as units (1080 → 81).",
        tool="gematria_reduce_number", mode=Option("symbol", "thousands", ("thousands", "digits", "root")))
def reduce(ctx, n: int, mode: str = "thousands") -> int:
    ctx.rests_on("convention", "reduce, what is reduced", mode, option="mode")
    return _fold_number(n, mode)


@define("kidmi", "gematria", ("text",), "int",
        "Reckoning 2, מספר הקדמי. For each letter, the sum of the ordinary values from alef through it.",
        tool="gematria_kidmi", sofit=SOFIT)
def kidmi(ctx, x: Text, sofit: bool = False) -> int:
    _values(ctx, x, sofit)
    running, through = 0, {}
    for letter in ALPHABET + (FINALS if sofit else ""):
        running += hebrew.value(letter, sofit)
        through[letter] = running
    return sum(through[c if sofit else hebrew.fold(c)] for c in x.letters)


@define("hechrachi", "gematria", ("text",), "int",
        "Reckoning 3, מספר הכרחי. The sum of the ordinary values of the letters.",
        tool="gematria_hechrachi", sofit=SOFIT)
def hechrachi(ctx, x: Text, sofit: bool = False) -> int:
    return sum(_values(ctx, x, sofit))


@define("musafi", "gematria", ("text",), "int",
        "Reckoning 4, מספר מוספי. The ordinary total plus the number of letters, or one for the word, "
        "or the number of words, or letters and one.",
        tool="gematria_musafi", add=Option("symbol", "letters", ("letters", "word", "words", "letters_and_word")), sofit=SOFIT)
def musafi(ctx, x: Text, add: str = "letters", sofit: bool = False) -> int:
    ctx.rests_on("convention", "musafi, what is added", add.replace("_", " "), option="add")
    values = _values(ctx, x, sofit)
    extra = {"letters": len(values), "word": 1, "words": len(x.words), "letters_and_word": len(values) + 1}[add]
    return sum(values) + extra


@define("meruba_klali", "gematria", ("text",), "int",
        "Reckoning 5, מספר המרובע הכללי. Add the letters, then square the total.",
        tool="gematria_meruba_klali", sofit=SOFIT)
def meruba_klali(ctx, x: Text, sofit: bool = False) -> int:
    return sum(_values(ctx, x, sofit)) ** 2


@define("meruba_prati", "gematria", ("text",), "int",
        "Reckoning 6, מספר המרובע הפרטי. Square each letter's value, then add.",
        tool="gematria_meruba_prati", sofit=SOFIT)
def meruba_prati(ctx, x: Text, sofit: bool = False) -> int:
    return sum(v * v for v in _values(ctx, x, sofit))


@define("milui", "gematria", ("text",), "text",
        "Every letter expanded into its spelled-out name, as text.",
        tool="gematria_milui", milui=MILUI, names=NAMES)
def milui_text(ctx, x: Text, milui: str = "alef", names: tuple | None = None) -> Text:
    return _lines([_letter_names(ctx, Text((line,)), milui, names) for line in x.lines])


@define("shemi", "gematria", ("text",), "int",
        "Reckoning 7, מספר שמיי. Spell out the name of each letter and add the letters of the names.",
        tool="gematria_shemi", milui=MILUI, names=NAMES)
def shemi(ctx, x: Text, milui: str = "alef", names: tuple | None = None) -> int:
    return sum(_plain(name) for name in _letter_names(ctx, x, milui, names))


@define("spell", "gematria", ("int",), "text",
        "A number written as Hebrew number words.", tool="gematria_spell_number", conjunction=CONJUNCTION)
def spell(ctx, n: int, conjunction: bool = True) -> Text:
    return _lines([number_words(ctx, n, conjunction)])


@define("mispari", "gematria", ("text",), "int",
        "Reckoning 8, מספר המספריי. Write each letter's value (or the total) as a Hebrew number word and "
        "add the letters of that word.",
        tool="gematria_mispari", per=Option("symbol", "letter", ("letter", "total")), conjunction=CONJUNCTION, sofit=SOFIT)
def mispari(ctx, x: Text, per: str = "letter", conjunction: bool = True, sofit: bool = False) -> int:
    ctx.rests_on("convention", "mispari, the number spelled is that of", "each letter" if per == "letter" else "the total",
                 option="per")
    values = _values(ctx, x, sofit)
    numbers = values if per == "letter" else [sum(values)]
    return sum(_plain(w) for n in numbers for w in number_words(ctx, n, conjunction))


@define("gadol", "gematria", ("text",), "int",
        "Reckoning 9, מספר הגדול. Spell each letter's name, take its value, write that value as a number "
        "word, and count the letters of the number word.",
        tool="gematria_gadol", milui=MILUI, names=NAMES, conjunction=CONJUNCTION)
def gadol(ctx, x: Text, milui: str = "alef", names: tuple | None = None, conjunction: bool = True) -> int:
    filled = [_plain(name) for name in _letter_names(ctx, x, milui, names)]
    return sum(_plain(w) for n in filled for w in number_words(ctx, n, conjunction))


RECKONINGS = ("katan", "kidmi", "hechrachi", "musafi", "meruba_klali", "meruba_prati", "shemi", "mispari", "gadol")


@define("gematria", "gematria", ("text",), "int",
        "Any of the nine reckonings by name, with its default settings. Lets a claim range over reckonings: "
        "exists m in reckonings, gematria(a, method=m) = gematria(b, method=m).",
        method=Option("symbol", choices=RECKONINGS))
def gematria(ctx, x: Text, method: str) -> int:
    return DEFINITIONS[method].run(ctx, x)

# =============================================================================
# Notarikon and skips: letters chosen by position
# =============================================================================

@define("initials", "notarikon", ("text",), "text",
        "ראשי תיבות. The first letter of every word, gathered into one word for each verse.", tool="notarikon_initials")
def initials(ctx, x: Text) -> Text:
    return _lines([[hebrew.finalize("".join(w[0] for w in line))] for line in x.lines])


@define("finals", "notarikon", ("text",), "text",
        "סופי תיבות. The last letter of every word, gathered into one word for each verse.", tool="notarikon_finals")
def finals(ctx, x: Text) -> Text:
    return _lines([[hebrew.finalize("".join(w[-1] for w in line))] for line in x.lines])


@define("interiors", "notarikon", ("text",), "text",
        "תוכי תיבות. The inside letters of every word (all but the first and last), each word's interior "
        "kept as a separate word, in word order.", tool="notarikon_interiors")
def interiors(ctx, x: Text) -> Text:
    ctx.rests_on("convention", "interiors, order of the letters taken", "word order")
    return _lines([[hebrew.finalize(w[1:-1]) for w in line if len(w) > 2] for line in x.lines])


@define("verse_initials", "notarikon", ("text",), "text",
        "ראשי פסוקים. The first letter of every verse, as one word.", tool="notarikon_verse_initials")
def verse_initials(ctx, x: Text) -> Text:
    return _lines([[hebrew.finalize("".join(line[0][0] for line in x.lines))]])


@define("verse_finals", "notarikon", ("text",), "text",
        "סופי פסוקים. The last letter of every verse, as one word.", tool="notarikon_verse_finals")
def verse_finals(ctx, x: Text) -> Text:
    return _lines([[hebrew.finalize("".join(line[-1][-1] for line in x.lines))]])


@define("skip", "notarikon", ("text",), "text",
        "דילוג אותיות. Ignoring spaces, take the letter at 'start' (counted from 1) and every 'step'-th "
        "letter after it; 'count' stops early; 'group' writes the letters taken in words of that size.",
        tool="dilug_letters", start=Option("int"), step=Option("int"),
        count=Option("int", None), group=Option("int", None))
def skip(ctx, x: Text, start: int, step: int, count: int | None = None, group: int | None = None) -> Text:
    letters = x.letters
    if start < 1 or step == 0 or (group is not None and group < 1) or (count is not None and count < 0):
        raise KernelError("skip needs start ≥ 1, a step other than 0, and group ≥ 1 if given")
    places = range(start, len(letters) + 1, step) if step > 0 else range(start, 0, step)
    taken = "".join(letters[p - 1] for p in list(p for p in places if p <= len(letters))[:count])
    chunks = [taken[i:i + group] for i in range(0, len(taken), group)] if group else [taken]
    return _lines([[hebrew.finalize(chunk) for chunk in chunks]])


# =============================================================================
# Vowels: text with a vowel on each letter
# =============================================================================
#
# A vowel is a *written sign*, named: qamats, patah, sheva …  It is what stands
# on the page, not how it is pronounced, so the two readings of sheva or of
# qamats are one sign here.  The mapping between marks and names is the table
# in data/vowels.json, and it is the only one: every function below goes
# through it.  The other operations of the kernel act on consonants and refuse
# a vocalized text; drop the vowels with consonants(…) first.

NONE = Symbol("none")


@functools.lru_cache(maxsize=1)
def _vowel_marks() -> tuple[dict, frozenset, frozenset]:
    """(mark → sign name, marks that are ignored, marks that separate words)."""
    table = _data("vowels")
    names = {mark: name for name, sign in table["signs"].items() for mark in sign["marks"]}
    ignored = frozenset(chr(int(code, 16)) for group in table["ignored"].values() for code in group)
    separators = frozenset(chr(int(code, 16)) for group in table["word_separators"].values() for code in group)
    return names, ignored, separators


def _vowel_set(ctx, name: str) -> tuple:
    members = _data("vowels")["sets"][name]
    ctx.rests_on("vowel set", name, ", ".join(members))
    return tuple(Symbol(member) for member in members)


def _check_entry(entry: Any) -> None:
    signs = _data("vowels")["signs"]
    single = isinstance(entry, Symbol) and (entry == NONE or entry.name in signs)
    several = (isinstance(entry, tuple) and len(entry) > 1
               and all(isinstance(e, Symbol) and e.name in signs for e in entry))
    if not (single or several):
        raise KernelError("a vowel is one of " + ", ".join(signs) + ", or none (or a list of two signs on one letter)")


def read_pointing(ctx, source: str, where: str = "") -> tuple[tuple, tuple]:
    """Read one line of Hebrew written with vowel signs: its words, and the vowel of each letter.

    This is the strict mapping from the page to named vowels.  Every character
    must be a letter, a vowel sign, a word separator, or a mark the table lists
    as ignored; anything else is refused.
    """
    names, ignored, separators = _vowel_marks()
    rule = _data("vowels")["shuruq"]
    found_words: list[str] = []
    found_vowels: list[Any] = []
    letters: list[str] = []
    marks: list[list[str]] = []

    def end_word() -> None:
        if letters:
            found_words.append("".join(letters))
            for letter, on_it in zip(letters, marks):
                signs = [m for m in on_it if m != rule["mark"]]
                if not signs:
                    shuruq = letter == rule["letter"] and rule["mark"] in on_it
                    found_vowels.append(Symbol("shuruq") if shuruq else NONE)
                else:
                    found_vowels.append(Symbol(signs[0]) if len(signs) == 1 else tuple(Symbol(m) for m in signs))
            letters.clear()
            marks.clear()

    for char in source:
        if hebrew.is_letter(char):
            letters.append(char)
            marks.append([])
        elif char.isspace() or char in separators:
            end_word()
        elif char in names or char == rule["mark"]:
            if char in names and not letters:
                raise KernelError(f"{where}a vowel sign stands before any letter")
            if letters:
                marks[-1].append(names.get(char, char))
        elif char not in ignored:
            raise KernelError(f"{where}cannot read the character U+{ord(char):04X} in vocalized text")
    end_word()
    ctx.rests_on("convention", "vowels read from the page",
                 "by written sign; dagesh, shin and sin dots, meteg and cantillation are ignored; "
                 "a vav with a dot and no vowel sign is shuruq")
    return tuple(found_words), tuple(found_vowels)


def vocalized_from(ctx, lines: list[str], where: str = "") -> Vocalized:
    """A vocalized text from lines of pointed Hebrew."""
    all_lines, all_vowels = [], []
    for line in lines:
        line_words, line_vowels = read_pointing(ctx, line, where)
        if line_words:
            all_lines.append(line_words)
            all_vowels.extend(line_vowels)
    if not all_lines:
        raise KernelError(f"{where}there are no Hebrew letters to read")
    return Vocalized(Text(tuple(all_lines)), tuple(all_vowels))


_SET = Option("symbol", "five", tuple(_data("vowels")["sets"]), "which set of vowel signs")


@define("vocalize", "vowels", ("text",), "vocalized",
        "Give each letter of a text a vowel, by name: vocalize(אב, vowels=[hiriq, qamats]). The list has one "
        "entry per letter; 'none' leaves a letter bare.",
        vowels=Option("list", doc="one vowel name for each letter, in order"))
def vocalize(ctx, x: Text, vowels: tuple) -> Vocalized:
    if len(vowels) != len(x.letters):
        raise KernelError(f"{len(vowels)} vowels were given for {len(x.letters)} letters")
    for entry in vowels:
        _check_entry(entry)
    return Vocalized(x, vowels)


@define("consonants", "vowels", ("vocalized",), "text", "A vocalized text without its vowels.")
def consonants(ctx, v: Vocalized) -> Text:
    return v.text


@define("vowels", "vowels", ("vocalized",), "list",
        "The vowel of each letter, in order, as a list of names. A bare letter gives 'none'.")
def vowels_of(ctx, v: Vocalized) -> tuple:
    return v.vowels


@define("signs", "vowels", ("vocalized",), "list",
        "The vowel signs in the order written, leaving out the letters that carry none.")
def signs_of(ctx, v: Vocalized) -> tuple:
    return tuple(sign for entry in v.vowels if entry != NONE
                 for sign in (entry if isinstance(entry, tuple) else (entry,)))


@define("vowel", "vowels", ("vocalized", "int"), "symbol", "The vowel of the n-th letter, counted from 1.")
def vowel(ctx, v: Vocalized, n: int) -> Any:
    if not 1 <= n <= len(v.vowels):
        raise KernelError(f"letter {n} does not exist: the text has {len(v.vowels)} letters")
    return v.vowels[n - 1]


@define("vowel_set", "vowels", (), "list",
        "The vowel signs of a named set, in order: five (ḥiriq, shuruq, tsere, ḥolam, qamats), six (with sheva), "
        "or twelve.", set=_SET)
def vowel_set(ctx, set: str = "five") -> tuple:
    return _vowel_set(ctx, set)


@define("vowel_patterns", "vowels", ("int",), "list",
        "צירוף הניקוד. Every way of giving one vowel of the set to each of n letters, as a list to quantify over.",
        tool="tzeruf_vowels", set=_SET)
def vowel_patterns(ctx, n: int, set: str = "five") -> Patterns:
    if n < 0:
        raise KernelError("vowel_patterns(n) needs n ≥ 0")
    return Patterns(n, _vowel_set(ctx, set), set)


@define("vocalizations", "vowels", ("text",), "int",
        "How many vocalized forms a text has when each letter takes one vowel of the set: k to the power n.",
        tool="tzeruf_vowels", set=_SET)
def vocalizations(ctx, x: Text, set: str = "five") -> int:
    return len(_vowel_set(ctx, set)) ** len(x.letters)


#: Names that stand for a fixed list, to quantify over.
CONSTANTS = {
    "tables": tuple(Symbol(name) for name in _data("alphabets")),
    "reckonings": tuple(Symbol(name) for name in RECKONINGS),
    "vowel_signs": tuple(Symbol(name) for name in _data("vowels")["signs"]),
}

#: Every bare name that is a setting rather than a variable.
SYMBOLS = ({"true", "false", "forward", "backward", "none"} | set(_data("alphabets")) | set(RECKONINGS)
           | set(_data("vowels")["signs"])
           | {choice for d in DEFINITIONS.values() for o in d.options.values() for choice in o.choices})
