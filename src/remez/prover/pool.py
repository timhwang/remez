"""The words the prover draws candidates from, and lookup tables over them.

When a goal asks for "some word such that …", the candidates are the distinct
words of a stretch of the Torah (by default all of it).  A lossy operation
such as gematria cannot be run backwards, so the prover builds a table instead:
every candidate's value, once, and then looks answers up.
"""
from __future__ import annotations

import functools
from typing import Any, Callable

from ..corpus import torah
from ..kernel.terms import Text


class Pool:
    def __init__(self, reference: str) -> None:
        self.reference = reference
        self.count: dict[str, int] = {}  # occurrences of each word
        self.place: dict[str, int] = {}  # position of its first occurrence, counted from 1
        self.where: dict[str, str] = {}  # the same, as verse and word number
        position = 0
        for verse in torah().span(reference):
            for number, word in enumerate(verse.words, 1):
                position += 1
                if word not in self.count:
                    self.place[word], self.where[word] = position, f"{verse.ref} word {number}"
                self.count[word] = self.count.get(word, 0) + 1
        self.words: tuple[Text, ...] = tuple(Text(((word,),)) for word in self.count)
        self._tables: dict[str, dict] = {}

    def __len__(self) -> int:
        return len(self.words)

    def table(self, name: str, key: Callable[[Text], Any]) -> dict:
        """The candidates grouped by ``key``, built on first use.  A candidate the key rejects is left out."""
        if name not in self._tables:
            table: dict = {}
            for word in self.words:
                try:
                    table.setdefault(key(word), []).append(word)
                except Exception:  # the operation does not apply to this word
                    continue
            self._tables[name] = table
        return self._tables[name]

    def describe(self, word: Text) -> str:
        letters = word.words[0]
        times = self.count[letters]
        return f"{letters}: {times} occurrence{'s' if times != 1 else ''}, first at {self.where[letters]}"


@functools.lru_cache(maxsize=8)
def pool(reference: str = "Torah") -> Pool:
    return Pool(" ".join(reference.split()))
