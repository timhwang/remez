"""The Torah text and the reference grammar used to select parts of it.

    torah().select("Genesis 1:1")            one verse
    torah().select("Exodus 14:19-21")        verses in a chapter
    torah().select("Genesis 1:1-2:3")        across chapters
    torah().select("Leviticus 19")           a chapter;  "Leviticus 18-20" chapters
    torah().select("Deuteronomy")            a book;     "Genesis-Exodus" books
    torah().select("Torah")                  everything
    torah().select("Genesis 1:1; Exodus 20:2")   several selections joined

The text lives in ``data/torah`` beside this file (see SOURCE.md there).
"""
from __future__ import annotations

import functools
import json
import pathlib
import re
from dataclasses import dataclass

from . import hebrew
from .text import Line, Passage

DATA = pathlib.Path(__file__).resolve().parent / "data"

BOOKS = {
    "Genesis": ("בראשית", "bereshit", "bereishit"),
    "Exodus": ("שמות", "shemot", "shmot"),
    "Leviticus": ("ויקרא", "vayikra"),
    "Numbers": ("במדבר", "bamidbar", "bemidbar"),
    "Deuteronomy": ("דברים", "devarim", "dt"),
}
WHOLE = ("torah", "all", "*", "תורה")


class ReferenceError_(ValueError):
    """A reference that does not point into the Torah."""


@dataclass(frozen=True)
class TorahVerse:
    book: str
    chapter: int
    verse: int
    pointed: str  # as published, with vowels and cantillation
    marker: str  # "פ" or "ס" when an open or closed paragraph break follows

    @property
    def ref(self) -> str:
        return f"{self.book} {self.chapter}:{self.verse}"

    @property
    def words(self) -> tuple[str, ...]:
        return tuple(hebrew.words_of(self.pointed))


class Torah:
    def __init__(self, directory: pathlib.Path = DATA / "torah") -> None:
        self.directory = directory
        self.manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        self.verses: list[TorahVerse] = []
        self._at: dict[tuple[str, int, int], int] = {}
        for entry in self.manifest["books"]:
            for row in (directory / entry["file"]).read_text(encoding="utf-8").splitlines():
                ref, pointed, marker = row.split("\t")
                chapter, verse = (int(n) for n in ref.split(":"))
                self._at[(entry["book"], chapter, verse)] = len(self.verses)
                self.verses.append(TorahVerse(entry["book"], chapter, verse, pointed, marker))

    def fingerprint(self) -> dict:
        """Edition and checksums of the text in use, for session logs."""
        return {
            "title": self.manifest["title"],
            "edition": "{version}, build {build}".format(**self.manifest["books"][0]),
            "sha256": {b["book"]: b["sha256"] for b in self.manifest["books"]},
        }

    # -- selection --------------------------------------------------------
    def span(self, reference: str) -> list[TorahVerse]:
        verses: list[TorahVerse] = []
        for part in re.split(r"[;\n]", reference):
            if part.strip():
                first, last = self._range(part.strip())
                verses.extend(self.verses[first : last + 1])
        if not verses:
            raise ReferenceError_("empty reference")
        return verses

    def select(self, reference: str) -> Passage:
        """The consonantal text of a reference, as a :class:`Passage`."""
        lines = tuple(Line(v.words, v.ref) for v in self.span(reference))
        return Passage(lines, " ".join(reference.split()))

    # -- reference grammar ------------------------------------------------
    def _range(self, text: str) -> tuple[int, int]:
        if text.lower() in WHOLE:
            return 0, len(self.verses) - 1
        left, dash, right = (s.strip() for s in re.sub(r"[–—]", "-", text).partition("-"))
        book, chapter, verse = self._point(left)
        first, last = self._bounds(book, chapter, verse)
        if not dash:
            return first, last
        if re.match(r"^\d+$", right):  # "1:1-5" verses, "1-3" chapters
            end = (book, chapter, int(right)) if verse else (book, int(right), None)
        elif re.match(r"^\d+:\d+$", right):  # "1:1-2:3"
            end = (book, *(int(n) for n in right.split(":")))
        else:  # "Genesis 50-Exodus 1", "Genesis-Exodus"
            end = self._point(right)
        last = self._bounds(*end)[1]
        if last < first:
            raise ReferenceError_(f"{text!r} ends before it begins")
        return first, last

    def _point(self, text: str) -> tuple[str, int | None, int | None]:
        match = re.match(r"^(\D+?)\s*(\d+)?(?::(\d+))?$", text)
        if not match:
            raise ReferenceError_(f"cannot read the reference {text!r}")
        name, chapter, verse = match.groups()
        return self._book(name), int(chapter) if chapter else None, int(verse) if verse else None

    @staticmethod
    def _book(name: str) -> str:
        key = name.strip().lower().rstrip(".")
        for book, aliases in BOOKS.items():
            if key in aliases or (len(key) >= 2 and book.lower().startswith(key)):
                return book
        raise ReferenceError_(f"unknown book {name.strip()!r}; the books are {', '.join(BOOKS)}")

    def _bounds(self, book: str, chapter: int | None, verse: int | None) -> tuple[int, int]:
        """First and last verse positions of a book, chapter or verse."""
        keys = [k for k in self._at if k[0] == book and chapter in (None, k[1]) and verse in (None, k[2])]
        if not keys:
            where = f"{book} {chapter}" + (f":{verse}" if verse else "")
            raise ReferenceError_(f"{where} is not in the Torah")
        return self._at[keys[0]], self._at[keys[-1]]


@functools.lru_cache(maxsize=1)
def torah() -> Torah:
    return Torah()


def expression(text: str) -> Passage:
    """Read a tool argument that may be Hebrew text or a Torah reference."""
    if hebrew.has_hebrew(text) and text.strip().lower() not in WHOLE and not _is_hebrew_reference(text):
        return Passage.from_text(text, label=" ".join(text.split()))
    return torah().select(text)


def _is_hebrew_reference(text: str) -> bool:
    """A Hebrew book name followed by a chapter number is a reference, not a phrase."""
    return bool(re.match(r"^\s*(%s)\s*\d" % "|".join(names[0] for names in BOOKS.values()), text))
