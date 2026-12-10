"""Hebrew letter primitives: the alphabet, final forms, and ordinary values.

Everything else in the library is built on these few functions.  Letters are
handled as plain consonants; vowels, cantillation and punctuation are removed
by :func:`words_of`.
"""
from __future__ import annotations

FINAL_TO_MEDIAL = {"ך": "כ", "ם": "מ", "ן": "נ", "ף": "פ", "ץ": "צ"}
MEDIAL_TO_FINAL = {medial: final for final, medial in FINAL_TO_MEDIAL.items()}

#: The 22 letters, alef to tav, in medial form.
ALPHABET = "".join(chr(c) for c in range(0x05D0, 0x05EB) if chr(c) not in FINAL_TO_MEDIAL)
#: The five final shapes in alphabetical order (kaf, mem, nun, pe, tsadi).
FINALS = "".join(MEDIAL_TO_FINAL[c] for c in ALPHABET if c in MEDIAL_TO_FINAL)

LETTERS = frozenset(ALPHABET) | frozenset(FINALS)
MAQAF = "־"

#: Ordinary values: alef–tet 1–9, yod–tsadi 10–90, qof–tav 100–400.
VALUES = {letter: (i % 9 + 1) * 10 ** (i // 9) for i, letter in enumerate(ALPHABET)}
#: Values of the final shapes when they continue the hundreds (500–900).
FINAL_VALUES = {final: 500 + 100 * i for i, final in enumerate(FINALS)}


def is_letter(char: str) -> bool:
    return char in LETTERS


def fold(text: str) -> str:
    """Replace final shapes by their medial letters."""
    return "".join(FINAL_TO_MEDIAL.get(c, c) for c in text)


def finalize(word: str) -> str:
    """Write a word the usual way: medial shapes inside, a final shape at the end."""
    word = fold(word)
    if word and word[-1] in MEDIAL_TO_FINAL:
        word = word[:-1] + MEDIAL_TO_FINAL[word[-1]]
    return word


def index(letter: str) -> int:
    """Position in the alphabet, alef = 0 … tav = 21 (final shapes count as medial)."""
    return ALPHABET.index(FINAL_TO_MEDIAL.get(letter, letter))


def value(letter: str, sofit: bool = False) -> int:
    """Ordinary value of one letter.  With ``sofit`` the final shapes are 500–900."""
    if sofit and letter in FINAL_VALUES:
        return FINAL_VALUES[letter]
    return VALUES[FINAL_TO_MEDIAL.get(letter, letter)]


def words_of(text: str) -> list[str]:
    """Consonantal words of a stretch of Hebrew.

    Vowels, cantillation and punctuation are dropped; a maqaf separates words.
    """
    cleaned = "".join(c if c in LETTERS else " " if c.isspace() or c == MAQAF else "" for c in text)
    return cleaned.split()


def has_hebrew(text: str) -> bool:
    return any(c in LETTERS for c in text)
