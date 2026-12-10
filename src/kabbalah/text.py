"""The value every tool works on: a :class:`Passage` of lines made of words.

A line is normally a verse and carries its reference (``Genesis 1:1``).  Text
typed by hand becomes a passage too, one line per line of input.  Keeping word
and verse boundaries is what lets notarikon and verse-level tools run on the
output of an earlier substitution.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Callable, Iterator

from . import hebrew

SCOPES = ("word", "verse", "passage")


@dataclass(frozen=True)
class Line:
    words: tuple[str, ...]
    ref: str | None = None

    @property
    def letters(self) -> str:
        return "".join(self.words)


@dataclass(frozen=True)
class Unit:
    """A stretch of text a tool treats as one thing: a word, a verse or the whole passage."""

    label: str
    words: tuple[str, ...]

    @property
    def letters(self) -> str:
        return "".join(self.words)

    @property
    def text(self) -> str:
        return " ".join(self.words)


@dataclass(frozen=True)
class Passage:
    lines: tuple[Line, ...]
    label: str = ""

    # -- construction -----------------------------------------------------
    @classmethod
    def from_text(cls, text: str, label: str = "") -> "Passage":
        lines = [Line(tuple(hebrew.words_of(row))) for row in text.splitlines()]
        return cls(tuple(line for line in lines if line.words), label)

    @classmethod
    def from_tsv(cls, tsv: str, label: str = "") -> "Passage":
        lines = []
        for row in tsv.splitlines():
            ref, _, words = row.partition("\t")
            lines.append(Line(tuple(words.split()), ref or None))
        return cls(tuple(lines), label)

    # -- views ------------------------------------------------------------
    @property
    def text(self) -> str:
        return "\n".join(" ".join(line.words) for line in self.lines)

    @property
    def letters(self) -> str:
        return "".join(line.letters for line in self.lines)

    @property
    def words(self) -> tuple[str, ...]:
        return tuple(word for line in self.lines for word in line.words)

    def counts(self) -> dict:
        return {
            "verses": len(self.lines),
            "words": sum(len(line.words) for line in self.lines),
            "letters": sum(len(word) for line in self.lines for word in line.words),
        }

    def to_tsv(self) -> str:
        """One line per verse, ``reference<TAB>words``.  This is the stored and hashed form."""
        return "".join(f"{line.ref or ''}\t{' '.join(line.words)}\n" for line in self.lines)

    def fingerprint(self) -> str:
        return hashlib.sha256(self.to_tsv().encode("utf-8")).hexdigest()

    def preview(self, length: int = 120) -> str:
        flat = " / ".join(" ".join(line.words) for line in self.lines[:50])
        return flat if len(flat) <= length else flat[: length - 1] + "…"

    def units(self, scope: str) -> Iterator[Unit]:
        """Cut the passage into words, verses, or one single unit."""
        if scope == "passage":
            yield Unit(self.label or "passage", self.words)
        elif scope == "verse":
            for number, line in enumerate(self.lines, 1):
                yield Unit(line.ref or f"line {number}", line.words)
        elif scope == "word":
            for number, line in enumerate(self.lines, 1):
                for position, word in enumerate(line.words, 1):
                    yield Unit(f"{line.ref or f'line {number}'} #{position}", (word,))
        else:
            raise ValueError(f"scope must be one of {SCOPES}, not {scope!r}")

    # -- rebuilding -------------------------------------------------------
    def map_words(self, change: Callable[[str], str]) -> "Passage":
        """Apply ``change`` to every word, keeping lines and references."""
        return Passage(
            tuple(Line(tuple(change(word) for word in line.words), line.ref) for line in self.lines),
            self.label,
        )

    def relabel(self, label: str) -> "Passage":
        return Passage(self.lines, label)
