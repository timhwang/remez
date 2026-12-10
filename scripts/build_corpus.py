#!/usr/bin/env python3
"""Download the Torah from Tanach.us (UXLC) and rebuild ``src/kabbalah/data/torah``.

The repository already contains the built text; run this only to refresh it
or to audit how it was produced.  Standard library only.

    python scripts/build_corpus.py            # download and rebuild
    python scripts/build_corpus.py --cache D  # reuse XML already saved in D

If Python cannot verify the site's certificate on your machine, fetch the five
files yourself and the script will use them:

    for b in Genesis Exodus Leviticus Numbers Deuteronomy; do
        curl -o .cache/uxlc/$b.xml https://www.tanach.us/Books/$b.xml; done

Decisions made here (see data/torah/SOURCE.md):

* One line per verse: ``chapter:verse <TAB> text <TAB> marker``.
* Words keep their vowels and cantillation exactly as published.
* Where the scroll's written form (ketiv) differs from the read form (qere),
  the *ketiv* goes in the text, because letter operations act on what is
  written.  The qere readings are listed in ``qere.tsv``.
* The open/closed paragraph marks (פ / ס) go in the third column, never in the
  text, so they can not be mistaken for letters.  Inverted nuns are dropped.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import urllib.request
import xml.etree.ElementTree as ET

BOOKS = ["Genesis", "Exodus", "Leviticus", "Numbers", "Deuteronomy"]
URL = "https://www.tanach.us/Books/{book}.xml"
ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "src" / "kabbalah" / "data" / "torah"
LETTERS = re.compile("[א-ת]")


def fetch(book: str, cache: pathlib.Path) -> bytes:
    path = cache / f"{book}.xml"
    if not path.exists():
        cache.mkdir(parents=True, exist_ok=True)
        request = urllib.request.Request(URL.format(book=book), headers={"User-Agent": "torah-corpus-builder"})
        with urllib.request.urlopen(request, timeout=60) as response:
            path.write_bytes(response.read())
    return path.read_bytes()


def word_text(element: ET.Element) -> str:
    """Text of a <w>/<k>/<q>, keeping special-size letters, dropping <x> note marks."""
    parts = [element.text or ""]
    for child in element:
        if child.tag != "x":
            parts.append(word_text(child))
        parts.append(child.tail or "")
    return "".join(parts).strip()


def build_book(number: int, book: str, raw: bytes) -> dict:
    tree = ET.fromstring(raw)
    edition = tree.find(".//editionStmt/edition")
    lines, qere, letters, words, verses = [], [], 0, 0, 0
    for chapter in tree.iter("c"):
        for verse in chapter.findall("v"):
            ref = f"{chapter.get('n')}:{verse.get('n')}"
            tokens, marker = [], ""
            for element in verse:
                if element.tag in ("w", "k"):
                    tokens.append(word_text(element))
                elif element.tag == "q":
                    # the qere follows its ketiv; record it beside the text
                    qere.append((ref, len(tokens), tokens[-1] if tokens else "", word_text(element)))
                elif element.tag == "pe":
                    marker = "פ"
                elif element.tag == "samekh":
                    marker = "ס"
            text = " ".join(tokens)
            assert "\t" not in text and "\n" not in text
            lines.append(f"{ref}\t{text}\t{marker}")
            letters += len(LETTERS.findall(text))
            words += len(tokens)
            verses += 1
    name = f"{number:02d}-{book.lower()}.tsv"
    payload = ("\n".join(lines) + "\n").encode("utf-8")
    (OUT / name).write_bytes(payload)
    return {
        "book": book,
        "file": name,
        "edition": " ".join((edition.text or "").split()) if edition is not None else "",
        "version": edition.findtext("version") if edition is not None else "",
        "build": edition.findtext("build") if edition is not None else "",
        "chapters": len(list(tree.iter("c"))),
        "verses": verses,
        "words": words,
        "letters": letters,
        "sha256": hashlib.sha256(payload).hexdigest(),
        "source_url": URL.format(book=book),
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "qere": qere,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--cache", type=pathlib.Path, default=ROOT / ".cache" / "uxlc")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    books, qere_lines = [], ["book\tverse\tword\tketiv\tqere"]
    for number, book in enumerate(BOOKS, 1):
        info = build_book(number, book, fetch(book, args.cache))
        for ref, index, ketiv, qere in info.pop("qere"):
            qere_lines.append(f"{book}\t{ref}\t{index}\t{ketiv}\t{qere}")
        books.append(info)
        print(f"{book:12} {info['verses']:5} verses {info['words']:6} words {info['letters']:7} letters")
    (OUT / "qere.tsv").write_text("\n".join(qere_lines) + "\n", encoding="utf-8")
    manifest = {
        "title": "Torah, Unicode/XML Leningrad Codex",
        "publisher": "Tanach.us Inc.",
        "books": books,
        "totals": {key: sum(b[key] for b in books) for key in ("chapters", "verses", "words", "letters")},
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("total", manifest["totals"])


if __name__ == "__main__":
    main()
