"""Notarikon and skips (נוטריקון ודילוג): select letters by position.
Pardes Rimmonim, Gate 30, chapters 1 and 8.

Nothing is reordered or replaced; letters are picked out by where they stand
in a word, in a verse, or along the run of the text.
"""
from __future__ import annotations

from . import hebrew
from .corpus import expression
from .registry import FINAL_FORMS, Param, ToolError, scope_param, tool
from .text import Line, Passage

PER = Param("per", "string", "verse", "Gather the selected letters into one word for each verse, or one "
                                      "word for the whole passage.", choices=("verse", "passage"))


def _write(word: str, final_forms: bool) -> str:
    return hebrew.finalize(word) if final_forms else hebrew.fold(word)


def _gather(passage: Passage, pick, per: str, final_forms: bool) -> Passage:
    """Build one word per verse (or per passage) from the letters ``pick`` returns for each word."""
    lines = [Line((_write("".join(pick(w) for w in line.words), final_forms),), line.ref) for line in passage.lines]
    lines = [line for line in lines if line.words[0]]
    if per == "passage":
        lines = [Line((_write("".join(line.words[0] for line in lines), final_forms),))]
    return Passage(tuple(lines), passage.label)


@tool("notarikon_initials", family="notarikon", hebrew="ראשי תיבות", source="30.8",
      summary="Take the first letter of every word.", params=(PER, FINAL_FORMS),
      example="אל מלך נאמן → אמן")
def initials_tool(passage: Passage, per: str, final_forms: bool) -> Passage:
    return _gather(passage, lambda word: word[0], per, final_forms)


@tool("notarikon_finals", family="notarikon", hebrew="סופי תיבות", source="30.8",
      summary="Take the last letter of every word.", params=(PER, FINAL_FORMS),
      example="אל מלך נאמן → לכן")
def finals_tool(passage: Passage, per: str, final_forms: bool) -> Passage:
    return _gather(passage, lambda word: word[-1], per, final_forms)


@tool("notarikon_interiors", family="notarikon", hebrew="תוכי תיבות", source="30.8",
      summary="Take the inside letters of every word (everything but the first and last), in word order. "
              "Each word's interior stays a separate word unless 'join' is on. The source gives its "
              "example's result (מלא) without stating an ordering rule; this tool keeps word order.",
      params=(Param("join", "boolean", False, "Run the interiors of each verse together into one word."), FINAL_FORMS),
      example="אל מלך נאמן → ל אמ")
def interiors_tool(passage: Passage, join: bool, final_forms: bool) -> Passage:
    if join:
        return _gather(passage, lambda word: word[1:-1], "verse", final_forms)
    lines = [Line(tuple(_write(w[1:-1], final_forms) for w in line.words if len(w) > 2), line.ref)
             for line in passage.lines]
    return Passage(tuple(line for line in lines if line.words), passage.label)


UNIT = Param("unit", "string", "letter", "Take the first/last letter of each verse, or its whole first/last word.",
             choices=("letter", "word"))


@tool("notarikon_verse_initials", family="notarikon", hebrew="ראשי פסוקים", source="30.8",
      summary="Take the opening of every verse: its first letter, or its first word.", params=(UNIT, FINAL_FORMS),
      example="Genesis 1:1–2 → ב, ו")
def verse_initials_tool(passage: Passage, unit: str, final_forms: bool) -> Passage:
    return _verse_edges(passage, 0, unit, final_forms)


@tool("notarikon_verse_finals", family="notarikon", hebrew="סופי פסוקים", source="30.8",
      summary="Take the ending of every verse: its last letter, or its last word.", params=(UNIT, FINAL_FORMS),
      example="Genesis 1:1–2 → ץ, ם")
def verse_finals_tool(passage: Passage, unit: str, final_forms: bool) -> Passage:
    return _verse_edges(passage, -1, unit, final_forms)


def _verse_edges(passage: Passage, edge: int, unit: str, final_forms: bool) -> Passage:
    if unit == "word":
        return Passage(tuple(Line((line.words[edge],), line.ref) for line in passage.lines), passage.label)
    letters = "".join(line.words[edge][edge] for line in passage.lines)
    return Passage((Line((_write(letters, final_forms),)),), passage.label)


@tool("notarikon_check", family="notarikon", hebrew="בדיקת נוטריקון", source="30.8", takes="none", returns="data",
      summary="Test a proposed expansion: do the first (or last) letters of the phrase spell the word?",
      params=(Param("word", "string", None, "The short word.", required=True),
              Param("phrase", "string", None, "The phrase it is said to stand for (Hebrew text or a reference).",
                    required=True),
              Param("position", "string", "initials", "Which letters of the phrase to read.",
                    choices=("initials", "finals"))),
      example="word=אמן phrase='אל מלך נאמן' → true")
def check_tool(word: str, phrase: str, position: str) -> dict:
    words = expression(phrase).words
    read = hebrew.fold("".join(w[0] if position == "initials" else w[-1] for w in words))
    wanted = hebrew.fold("".join(hebrew.words_of(word)))
    return {"word": wanted, "phrase": " ".join(words), "position": position, "read": read, "matches": read == wanted,
            "summary": f"the {position} of {' '.join(words)} read {read}: "
                       + ("matches" if read == wanted else f"does not match {wanted}")}


@tool("dilug_letters", family="notarikon", hebrew="דילוג אותיות", source="30.8",
      summary="Skip along the letters, ignoring spaces: start at one letter and take every n-th after it, "
              "or take the exact positions you list. The letters taken can be grouped into words of a "
              "fixed size.",
      params=(scope_param("passage", "Positions are counted afresh in each unit."),
              Param("start", "integer", 1, "Position of the first letter taken, counted from 1."),
              Param("step", "integer", 2, "Take every step-th letter (2 = every other letter). Negative "
                                          "steps count backward from 'start'."),
              Param("count", "integer", None, "Stop after this many letters (default: to the end)."),
              Param("positions", "array", None, "Take exactly these positions instead of start/step."),
              Param("group", "integer", None, "Write the letters taken in words of this many letters."),
              FINAL_FORMS),
      example="הנסתרות ליהוה אלהינו, start 1 step 2 group 3 → הסר תיו אהן")
def dilug_tool(passage: Passage, scope: str, start: int, step: int, count: int | None, positions: list | None,
               group: int | None, final_forms: bool) -> Passage:
    if step == 0 or start < 1:
        raise ToolError("'start' counts from 1 and 'step' cannot be 0")
    if group is not None and group < 1:
        raise ToolError("'group' must be at least 1")

    def take(letters: str) -> tuple[str, ...]:
        if positions:
            places = [int(p) for p in positions]
            if any(not 1 <= p <= len(letters) for p in places):
                raise ToolError(f"a position is outside the {len(letters)} letters of the unit")
        else:
            places = list(range(start, len(letters) + 1, step) if step > 0 else range(start, 0, step))
            places = [p for p in places if p <= len(letters)][:count]
        taken = "".join(letters[p - 1] for p in places)
        chunks = [taken[i:i + group] for i in range(0, len(taken), group)] if group else [taken]
        return tuple(_write(chunk, final_forms) for chunk in chunks if chunk)

    if scope == "passage":
        lines = [Line(take(passage.letters))]
    elif scope == "verse":
        lines = [Line(take(line.letters), line.ref) for line in passage.lines]
    else:
        lines = [Line(tuple(part for word in line.words for part in take(word)), line.ref) for line in passage.lines]
    return Passage(tuple(line for line in lines if line.words), passage.label)
