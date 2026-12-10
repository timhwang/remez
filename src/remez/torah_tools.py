"""Tools for the text itself: read a selection, count it."""
from __future__ import annotations

from collections import Counter

from . import hebrew
from .registry import Param, tool
from .text import Passage


@tool("torah_read", family="torah", hebrew="מקרא", source="—",
      summary="Return the selected text unchanged (consonants only). Use it to look at a passage, or as the "
              "first logged step of a session so the starting text is on record.",
      example="ref='Genesis 1:1'")
def read_tool(passage: Passage) -> Passage:
    return passage


@tool("torah_stats", family="torah", hebrew="מניין", source="—", returns="data",
      summary="Count the verses, words and letters of the selection, with the frequency of each letter and "
              "of the final shapes.",
      params=(Param("top_words", "integer", 10, "How many of the most frequent words to list."),),
      example="ref=Torah → 304,850 letters")
def stats_tool(passage: Passage, top_words: int) -> dict:
    counts = passage.counts()
    letters = Counter(passage.letters)
    folded = Counter(hebrew.fold(passage.letters))
    words = Counter(passage.words)
    return {**counts,
            "letter_frequency": {c: folded[c] for c in hebrew.ALPHABET},
            "final_shapes": {c: letters[c] for c in hebrew.FINALS},
            "distinct_words": len(words),
            "most_frequent_words": [{"word": w, "occurrences": n} for w, n in words.most_common(top_words)],
            "summary": f"{counts['verses']:,} verses, {counts['words']:,} words, {counts['letters']:,} letters"}
