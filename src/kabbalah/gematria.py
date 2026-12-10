"""Gematria (גימטריא): turn a spelling into a number.  Pardes Rimmonim, Gate 30, chapter 8.

The nine reckonings are numbered as the Ramak numbers them.  Two of them
expand what is written before counting — a letter into its name, a number
into its Hebrew word — and there the spelling is part of the calculation, so
every such choice is a parameter and is recorded with the result.
"""
from __future__ import annotations

import itertools

from . import hebrew
from .corpus import expression
from .hebrew import ALPHABET, VALUES
from .registry import FINAL_FORMS, Param, ToolError, check_budget, scope_param, tool
from .text import Line, Passage, Unit

# ---------------------------------------------------------------------------
# Spellings
# ---------------------------------------------------------------------------

#: Letter names (milui).  He and vav vary by system; see MILUI.
LETTER_NAMES = dict(zip(ALPHABET, (
    "אלף בית גימל דלת הא ואו זין חית טית יוד כף למד מם נון סמך עין פא צדי קוף ריש שין תו").split()))

#: The four classical fillings of the divine Name differ only in he and vav.
MILUI = {
    "alef": {"ה": "הא", "ו": "ואו"},  # מ״ה = 45
    "yod": {"ה": "הי", "ו": "ויו"},  # ע״ב = 72
    "sag": {"ה": "הי", "ו": "ואו"},  # ס״ג = 63
    "heh": {"ה": "הה", "ו": "וו"},  # ב״ן = 52
}

UNITS = "אחד שנים שלשה ארבעה חמשה ששה שבעה שמנה תשעה".split()
TENS = "עשרה עשרים שלשים ארבעים חמשים ששים שבעים שמנים תשעים".split()
HUNDREDS = ["מאה", "מאתים"] + [f"{w} מאות" for w in "שלש ארבע חמש שש שבע שמנה תשע".split()]
THOUSANDS = ["אלף", "אלפים"] + [f"{w} אלפים" for w in "שלשת ארבעת חמשת ששת שבעת שמנת תשעת עשרת".split()]


def letter_names(milui: str = "alef", spellings: dict | None = None) -> dict[str, str]:
    names = {**LETTER_NAMES, **MILUI[milui]}
    for letter, name in (spellings or {}).items():
        if letter not in names or not hebrew.has_hebrew(str(name)):
            raise ToolError(f"spellings must map a letter to its Hebrew name, not {letter!r}: {name!r}")
        names[letter] = "".join(hebrew.words_of(str(name)))
    return names


def number_words(number: int, conjunction: bool = True, overrides: dict | None = None) -> list[str]:
    """The Hebrew words for a number, in the counting forms the chapter uses (עשרה for ten).

    ``conjunction`` puts ו before the last part of a compound (עשרים וששה),
    which adds six to the count.  ``overrides`` replaces the spelling of any
    whole number, e.g. ``{"10": "עשר"}``.
    """
    overrides = {int(k): str(v) for k, v in (overrides or {}).items()}
    if number in overrides:
        return overrides[number].split()
    if not 0 < number < 1_000_000:
        raise ToolError(f"cannot write {number} in Hebrew words; the speller covers 1 to 999,999")
    parts: list[str] = []
    thousands, rest = divmod(number, 1000)
    if thousands:
        if thousands in overrides:
            parts.append(overrides[thousands] + " אלף")
        elif thousands <= 10:
            parts.append(THOUSANDS[thousands - 1])
        else:
            parts.append(" ".join(number_words(thousands, conjunction, overrides)) + " אלף")
    hundreds, rest = divmod(rest, 100)
    if hundreds:
        parts.append(overrides.get(hundreds * 100, HUNDREDS[hundreds - 1]))
    if rest in overrides:
        parts.append(overrides[rest])
    elif 10 < rest < 20:
        parts.append(f"{overrides.get(rest - 10, UNITS[rest - 11])} עשר")
    else:
        tens, units = divmod(rest, 10)
        if tens:
            parts.append(overrides.get(tens * 10, TENS[tens - 1]))
        if units:
            parts.append(overrides.get(units, UNITS[units - 1]))
    if conjunction and len(parts) > 1:
        parts[-1] = "ו" + parts[-1]
    return " ".join(parts).split()

# ---------------------------------------------------------------------------
# The nine reckonings.  Each takes the words of one unit and returns
# (value, working), where the working shows how the value was reached.
# ---------------------------------------------------------------------------

def _values(words: tuple[str, ...], sofit: bool) -> list[int]:
    return [hebrew.value(c, sofit) for word in words for c in word]


def _sum(numbers: list[int]) -> str:
    return " + ".join(map(str, numbers)) + (f" = {sum(numbers)}" if len(numbers) > 1 else "")


def word_value(word: str, sofit: bool = False) -> int:
    return sum(hebrew.value(c, sofit) for c in word)


def fold_number(number: int, mode: str = "thousands") -> tuple[int, str]:
    """Reduce a number by counting a higher decimal place as units."""
    steps = [str(number)]
    if mode == "thousands":
        while number >= 1000:
            high, low = divmod(number, 1000)
            number = high + low
            steps.append(f"{high} + {low} = {number}")
    elif mode in ("digits", "root"):
        while number >= 10:
            digits = [int(d) for d in str(number)]
            number = sum(digits)
            steps.append(_sum(digits))
            if mode == "digits":
                break
    else:
        raise ToolError("mode must be thousands, digits or root")
    return number, " → ".join(steps)


def katan(words, sofit=False, mode="thousands", **_):
    values = _values(words, sofit)
    if mode == "letters":  # each letter by its own digit: י = 1, ק = 1
        small = [int(str(v)[0]) for v in values]
        return sum(small), _sum(small)
    value, working = fold_number(sum(values), mode)
    return value, (_sum(values).split(" = ")[0] + " = " if len(values) > 1 else "") + working


def kidmi(words, sofit=False, **_):
    order = ALPHABET + (hebrew.FINALS if sofit else "")
    running, table = 0, {}
    for letter in order:
        running += hebrew.value(letter, sofit)
        table[letter] = running
    values = [table[c if sofit else hebrew.fold(c)] for word in words for c in word]
    return sum(values), _sum(values)


def hechrachi(words, sofit=False, **_):
    values = _values(words, sofit)
    return sum(values), _sum(values)


def musafi(words, sofit=False, add="letters", **_):
    values = _values(words, sofit)
    extra = {"letters": len(values), "word": 1, "words": len(words), "letters_and_word": len(values) + 1}[add]
    total = sum(values) + extra
    return total, f"{sum(values)} + {extra} ({add.replace('_', ' ')}) = {total}"


def meruba_klali(words, sofit=False, **_):
    values = _values(words, sofit)
    return sum(values) ** 2, f"({' + '.join(map(str, values))})² = {sum(values)}² = {sum(values) ** 2}"


def meruba_prati(words, sofit=False, **_):
    values = _values(words, sofit)
    return sum(v * v for v in values), " + ".join(f"{v}²" for v in values) + f" = {sum(v * v for v in values)}"


def shemi(words, milui="alef", spellings=None, **_):
    names = letter_names(milui, spellings)
    spelled = [names[hebrew.fold(c)] for word in words for c in word]
    values = [word_value(n) for n in spelled]
    return sum(values), " + ".join(f"{n} {v}" for n, v in zip(spelled, values)) + f" = {sum(values)}"


def mispari(words, sofit=False, per="letter", conjunction=True, number_spellings=None, **_):
    values = _values(words, sofit)
    numbers = values if per == "letter" else [sum(values)]
    spelled = [" ".join(number_words(n, conjunction, number_spellings)) for n in numbers]
    counts = [word_value(s.replace(" ", "")) for s in spelled]
    return sum(counts), " + ".join(f"{n} {s} {c}" for n, s, c in zip(numbers, spelled, counts)) + f" = {sum(counts)}"


def gadol(words, milui="alef", spellings=None, conjunction=True, number_spellings=None, **_):
    names = letter_names(milui, spellings)
    spelled = [names[hebrew.fold(c)] for word in words for c in word]
    filled = [word_value(n) for n in spelled]
    number_names = [" ".join(number_words(n, conjunction, number_spellings)) for n in filled]
    counts = [word_value(s.replace(" ", "")) for s in number_names]
    working = " + ".join(f"{n} {v} {s} {c}" for n, v, s, c in zip(spelled, filled, number_names, counts))
    return sum(counts), working + f" = {sum(counts)}"


SOFIT = Param("sofit", "boolean", False, "Count the final shapes ך ם ן ף ץ as 500–900 instead of 20, 40, 50, 80, 90.")
MILUI_PARAM = Param("milui", "string", "alef", "How he and vav are spelled out: alef (הא ואו), yod (הי ויו), "
                                                 "sag (הי ואו) or heh (הה וו).", choices=tuple(MILUI))
SPELLINGS = Param("spellings", "object", None, "Your own letter-name spellings, e.g. {\"ת\": \"תיו\"}; "
                                                "they override the defaults.")
CONJUNCTION = Param("conjunction", "boolean", True, "Join the last part of a compound number word with ו "
                                                    "(עשרים וששה). This adds 6 to the count.")
NUMBER_SPELLINGS = Param("number_spellings", "object", None,
                         "Your own spellings of number words, e.g. {\"10\": \"עשר\"}.")

#: name → (number, Hebrew name, function, extra parameters, summary, example)
RECKONINGS: dict[str, tuple] = {
    "katan": (1, "מספר המעוגל הכללי", katan, (
        SOFIT, Param("mode", "string", "thousands",
                     "thousands: count each thousand of the total as one (1,080 → 81), as in the chapter. "
                     "letters: reduce every letter to its own digit (י = 1, ק = 1). "
                     "digits: add the decimal digits of the total once. root: repeat until one digit.",
                     choices=("thousands", "letters", "digits", "root"))),
        "Reduce a higher decimal place to units (also called mispar katan).", "1,080 → 1 + 80 = 81"),
    "kidmi": (2, "מספר הקדמי", kidmi, (SOFIT,),
              "For each letter, add the ordinary values from alef through that letter.", "ד → 10, כ → 75"),
    "hechrachi": (3, "מספר הכרחי", hechrachi, (SOFIT,),
                  "Add the ordinary values of the letters.", "חסד → 72"),
    "musafi": (4, "מספר מוספי", musafi, (
        SOFIT, Param("add", "string", "letters", "What is added to the ordinary total: the number of letters, "
                                                 "one for the word, the number of words, or letters plus one.",
                     choices=("letters", "word", "words", "letters_and_word"))),
        "Add the count of letters, or one for the word, to the ordinary total.", "חסד → 75 or 73"),
    "meruba_klali": (5, "מספר המרובע הכללי", meruba_klali, (SOFIT,),
                     "Add the letters first, then square the total.", "דוד → 14² = 196"),
    "meruba_prati": (6, "מספר המרובע הפרטי", meruba_prati, (SOFIT,),
                     "Square each letter's value, then add the squares.", "דוד → 16 + 36 + 16 = 68"),
    "shemi": (7, "מספר שמיי", shemi, (MILUI_PARAM, SPELLINGS),
              "Spell out the name of each letter (milui) and add the letters of the names.",
              "יהוה → יוד הא ואו הא = 45"),
    "mispari": (8, "מספר המספריי", mispari, (
        SOFIT, Param("per", "string", "letter", "Spell the number of each letter, or of the unit's total.",
                     choices=("letter", "total")), CONJUNCTION, NUMBER_SPELLINGS),
        "Write each value as a Hebrew number word and add the letters of that word.", "י → עשרה = 575"),
    "gadol": (9, "מספר הגדול", gadol, (MILUI_PARAM, SPELLINGS, CONJUNCTION, NUMBER_SPELLINGS),
              "Spell each letter's name, take its value, write that value as a number word, and count again.",
              "י → יוד 20 → עשרים = 620"),
}


def reckon(method: str, words: tuple[str, ...], **options) -> tuple[int, str]:
    if method not in RECKONINGS:
        raise ToolError(f"unknown reckoning {method!r}; the nine are {', '.join(RECKONINGS)}")
    return RECKONINGS[method][2](words, **options)


def _register(method: str) -> None:
    number, name, function, extra, summary, example = RECKONINGS[method]

    @tool(f"gematria_{method}", family="gematria", hebrew=name, source=f"30.8, reckoning {number}", returns="data",
          summary=f"{summary} This is reckoning {number} of the nine.", params=(scope_param("passage"),) + extra, example=example)
    def run(passage: Passage, scope: str, **options) -> dict:
        units = list(passage.units(scope))
        show_working = len(units) <= 500
        rows = []
        for unit in units:
            value, working = function(unit.words, **options)
            row = {"unit": unit.label, "text": _short(unit), "value": value}
            if show_working and len(unit.letters) <= 24:
                row["working"] = working
            rows.append(row)
        first = rows[0]
        return {"reckoning": number, "method": method, "hebrew": name, "scope": scope, "results": rows,
                "summary": (f"{name}: {first['text']} = {first['value']}" if len(rows) == 1 else
                            f"{name}: {len(rows)} {scope}s; first {first['text']} = {first['value']}")}


def _short(unit: Unit) -> str:
    return unit.text if len(unit.text) <= 80 else unit.text[:79] + "…"


for _method in RECKONINGS:
    _register(_method)

METHOD = Param("method", "string", "hechrachi", "Which of the nine reckonings to use (with its default settings).",
               choices=tuple(RECKONINGS))

# ---------------------------------------------------------------------------
# Supporting tools: reduce a number, spell a number, expand letters
# ---------------------------------------------------------------------------

@tool("gematria_reduce_number", family="gematria", hebrew="מספר המעוגל הכללי", source="30.8, reckoning 1",
      takes="none", returns="data",
      summary="Apply reckoning 1 to a number you already have, such as a product: count a higher decimal "
              "place as units and show the step.",
      params=(Param("number", "integer", None, "The number to reduce.", required=True),
              Param("mode", "string", "thousands", "thousands (1,080 → 81), digits (once) or root (to one digit).",
                    choices=("thousands", "digits", "root"))),
      example="number=1080 → 81, the value of אנכי")
def reduce_number_tool(number: int, mode: str) -> dict:
    value, working = fold_number(number, mode)
    return {"number": number, "mode": mode, "value": value, "working": working, "summary": working}


@tool("gematria_spell_number", family="gematria", hebrew="שם המספר", source="30.8, reckonings 8–9", takes="none",
      returns="data",
      summary="Write a number as Hebrew number words, exactly as reckonings 8 and 9 will spell it, with its "
              "ordinary value.",
      params=(Param("number", "integer", None, "The number to write, 1–999,999.", required=True),
              CONJUNCTION, NUMBER_SPELLINGS),
      example="number=20 → עשרים (620)")
def spell_number_tool(number: int, conjunction: bool, number_spellings: dict | None) -> dict:
    words = number_words(number, conjunction, number_spellings)
    value = sum(word_value(w) for w in words)
    return {"number": number, "words": " ".join(words), "value": value,
            "summary": f"{number} = {' '.join(words)} ({value})"}


@tool("gematria_milui", family="gematria", hebrew="מילוי", source="30.8, reckoning 7",
      summary="Expand every letter into its spelled-out name, as text. Follow it with a reckoning, or apply "
              "it twice for the filling of the filling.",
      params=(MILUI_PARAM, SPELLINGS), example="יהוה → יוד הא ואו הא")
def milui_tool(passage: Passage, milui: str, spellings: dict | None) -> Passage:
    names = letter_names(milui, spellings)
    return Passage(tuple(Line(tuple(names[hebrew.fold(c)] for c in line.letters), line.ref)
                         for line in passage.lines), passage.label)

# ---------------------------------------------------------------------------
# Numerical relationships
# ---------------------------------------------------------------------------

@tool("gematria_compare", family="gematria", hebrew="חלק המשקל", source="30.8", takes="none", returns="data",
      summary="Compare two expressions under the same reckoning, and compare their letter counts. Equal "
              "value with equal length is the Ramak's preferred match (mishkal).",
      params=(Param("a", "string", None, "First expression: Hebrew text or a Torah reference.", required=True),
              Param("b", "string", None, "Second expression.", required=True), METHOD, SOFIT),
      example="אברהם and רזיאל → both 248, both five letters")
def compare_tool(a: str, b: str, method: str, sofit: bool) -> dict:
    sides = []
    for text in (a, b):
        passage = expression(text)
        options = {"sofit": sofit} if SOFIT in RECKONINGS[method][3] else {}
        value, _ = reckon(method, passage.words, **options)
        sides.append({"text": passage.label or passage.preview(60), "value": value, "letters": len(passage.letters)})
    same_value, same_length = sides[0]["value"] == sides[1]["value"], sides[0]["letters"] == sides[1]["letters"]
    verdict = ("equal value and equal length (mishkal)" if same_value and same_length else
               "equal value, different length" if same_value else "different values")
    return {"method": method, "a": sides[0], "b": sides[1], "equal_value": same_value,
            "equal_length": same_length, "mishkal": same_value and same_length,
            "summary": f"{sides[0]['text']} = {sides[0]['value']} ({sides[0]['letters']} letters), "
                       f"{sides[1]['text']} = {sides[1]['value']} ({sides[1]['letters']} letters): {verdict}"}


@tool("gematria_combine", family="gematria", hebrew="חיבור שני שמות", source="30.8", takes="none", returns="data",
      summary="Add the values of two or more names and compare the sum with candidate words.",
      params=(Param("names", "array", None, "The expressions to add (Hebrew text or references).", required=True),
              Param("targets", "array", None, "Words to test against the sum."), METHOD),
      example="names=[יהוה, אדני] → 91; targets אמן, סוכה, מלאך all match")
def combine_tool(names: list, targets: list | None, method: str) -> dict:
    parts = []
    for name in names:
        passage = expression(str(name))
        parts.append({"text": passage.label or passage.preview(60), "value": reckon(method, passage.words)[0]})
    total = sum(p["value"] for p in parts)
    tested = []
    for target in targets or []:
        passage = expression(str(target))
        value = reckon(method, passage.words)[0]
        tested.append({"text": passage.label or passage.preview(60), "value": value, "equal": value == total})
    working = " + ".join(f"{p['text']} {p['value']}" for p in parts) + f" = {total}"
    matches = [t["text"] for t in tested if t["equal"]]
    return {"method": method, "names": parts, "sum": total, "targets": tested,
            "summary": working + (f"; equal to {', '.join(matches)}" if matches else "")}


_LETTER_FOR = {value: letter for letter, value in VALUES.items()}


@tool("gematria_join", family="gematria", hebrew="חיבור אותיות", source="30.8", returns="data",
      summary="Join letters into one letter of the same value. Lists every way neighbouring letters of each "
              "word can be merged, or merges the positions you choose.",
      params=(Param("positions", "array", None, "Positions (from 1) of the letters to merge in each word; "
                                                 "default: try every run of neighbours."),
              Param("max_run", "integer", 4, "Longest run of neighbouring letters to try."), FINAL_FORMS),
      example="חיים → חכם (two yods, 10 + 10, become kaf, 20)")
def join_tool(passage: Passage, positions: list | None, max_run: int, final_forms: bool) -> dict:
    rows = []
    for unit in passage.units("word"):
        letters = hebrew.fold(unit.letters)
        if positions:
            chosen = sorted({int(p) for p in positions})
            if chosen[0] < 1 or chosen[-1] > len(letters):
                continue
            runs = [chosen]
        else:
            runs = [list(range(i + 1, j + 1)) for i in range(len(letters))
                    for j in range(i + 2, min(i + max_run, len(letters)) + 1)]
        for run in runs:
            total = sum(VALUES[letters[p - 1]] for p in run)
            if total in _LETTER_FOR:
                kept = [c for i, c in enumerate(letters, 1) if i not in run[1:]]
                kept[run[0] - 1] = _LETTER_FOR[total]
                result = "".join(kept)
                rows.append({"unit": unit.label, "word": unit.letters, "positions": run,
                             "joined": "".join(letters[p - 1] for p in run), "value": total,
                             "letter": _LETTER_FOR[total],
                             "result": hebrew.finalize(result) if final_forms else result})
        check_budget(len(rows), "gematria_join")
    return {"move": "חיבור", "results": rows,
            "summary": f"{len(rows)} joining(s)" + (f": {rows[0]['word']} → {rows[0]['result']}" if rows else "")}


@tool("gematria_split", family="gematria", hebrew="פירוד אותיות", source="30.8", returns="data",
      summary="Split one letter into several letters with the same total. Lists every split of each letter "
              "of each word, or of the one position you choose.",
      params=(Param("position", "integer", None, "Position (from 1) of the letter to split; default: every letter."),
              Param("parts", "integer", 2, "How many letters to split into (2 or 3)."), FINAL_FORMS),
      example="חכם → חיים (kaf, 20, becomes two yods)")
def split_tool(passage: Passage, position: int | None, parts: int, final_forms: bool) -> dict:
    if parts not in (2, 3):
        raise ToolError("parts must be 2 or 3")
    splits: dict[int, list[str]] = {}
    for combo in itertools.combinations_with_replacement(sorted(VALUES, key=VALUES.get, reverse=True), parts):
        total = sum(VALUES[c] for c in combo)
        if total in _LETTER_FOR:
            splits.setdefault(total, []).append("".join(combo))
    rows = []
    for unit in passage.units("word"):
        letters = hebrew.fold(unit.letters)
        for place, letter in enumerate(letters, 1):
            if position not in (None, place):
                continue
            for pieces in splits.get(VALUES[letter], []):
                result = letters[: place - 1] + pieces + letters[place:]
                rows.append({"unit": unit.label, "word": unit.letters, "position": place, "letter": letter,
                             "value": VALUES[letter], "split": pieces,
                             "result": hebrew.finalize(result) if final_forms else result})
        check_budget(len(rows), "gematria_split")
    return {"move": "פירוד", "results": rows,
            "summary": f"{len(rows)} split(s)" + (f": {rows[0]['word']} → {rows[0]['result']}" if rows else "")}


@tool("gematria_find", family="gematria", hebrew="חיפוש שווי מספר", source="30.8", returns="data",
      summary="Search the selected text for words (or whole verses) with a given value under any reckoning. "
              "Give the value, or an expression to match; 'same_length' keeps only matches of equal length "
              "(mishkal).",
      params=(Param("value", "integer", None, "The number to look for."),
              Param("like", "string", None, "Or: an expression whose value (and length) to match."),
              METHOD, scope_param("word", "Use word or verse."),
              Param("same_length", "boolean", False, "With 'like': keep only matches with the same number of letters."),
              Param("limit", "integer", 5, "The most references to list for each match.")),
      example="like=אברהם over Genesis → every word totalling 248")
def find_tool(passage: Passage, value: int | None, like: str | None, method: str, scope: str,
              same_length: bool, limit: int) -> dict:
    if (value is None) == (like is None):
        raise ToolError("give exactly one of 'value' or 'like'")
    if scope == "passage":
        raise ToolError("gematria_find searches by word or by verse")
    length = None
    if like is not None:
        model = expression(like)
        value, length = reckon(method, model.words)[0], len(model.letters)
    function, found, occurrences = RECKONINGS[method][2], {}, 0
    cache: dict[tuple, int] = {}
    for unit in passage.units(scope):
        if same_length and length is not None and len(unit.letters) != length:
            continue
        if unit.words not in cache:
            cache[unit.words] = function(unit.words)[0]
        if cache[unit.words] == value:
            occurrences += 1
            entry = found.setdefault(unit.words, {"text": _short(unit), "letters": len(unit.letters),
                                                  "occurrences": 0, "refs": []})
            entry["occurrences"] += 1
            if len(entry["refs"]) < limit:
                entry["refs"].append(unit.label)
    matches = sorted(found.values(), key=lambda e: -e["occurrences"])
    return {"method": method, "value": value, "scope": scope, "like": like, "distinct": len(matches),
            "occurrences": occurrences, "results": matches,
            "summary": f"{occurrences} {scope}(s) with value {value} ({len(matches)} distinct): "
                       + ", ".join(m["text"] for m in matches[:8])}
