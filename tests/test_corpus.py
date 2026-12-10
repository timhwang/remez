"""The Torah text: completeness, integrity, and the reference grammar."""
import hashlib

import pytest

import kabbalah
from kabbalah import hebrew
from kabbalah.corpus import ReferenceError_, torah


def test_the_whole_torah_is_present():
    whole = torah().select("Torah")
    assert whole.counts() == {"verses": 5853, "words": 79982, "letters": 304850}
    books = {b["book"]: (b["chapters"], b["verses"], b["letters"]) for b in torah().manifest["books"]}
    assert books == {"Genesis": (50, 1533, 78069), "Exodus": (40, 1213, 63531), "Leviticus": (27, 859, 44795),
                     "Numbers": (36, 1289, 63545), "Deuteronomy": (34, 959, 54910)}


def test_files_match_their_recorded_checksums():
    for book in torah().manifest["books"]:
        content = (torah().directory / book["file"]).read_bytes()
        assert hashlib.sha256(content).hexdigest() == book["sha256"], book["book"]


def test_only_letters_reach_the_tools():
    whole = torah().select("Torah")
    assert set(whole.letters) <= hebrew.LETTERS
    assert all(c not in hebrew.FINAL_TO_MEDIAL for word in whole.words for c in word[:-1])  # finals only at word ends


def test_first_and_last_verses():
    assert torah().select("Genesis 1:1").text == "בראשית ברא אלהים את השמים ואת הארץ"
    assert torah().select("Deuteronomy 34:12").words[-1] == "ישראל"


def test_written_form_is_kept_where_the_reading_differs():
    assert "הוצא" in torah().select("Genesis 8:17").words  # ketiv; the qere היצא is in qere.tsv


@pytest.mark.parametrize("reference, verses", [
    ("Genesis 1:1", 1), ("Exodus 14:19-21", 3), ("Genesis 1:31-2:3", 4), ("Leviticus 19", 37), ("Numbers 1-2", 88),
    ("Deuteronomy", 959), ("Genesis-Exodus", 2746), ("Genesis 50:26-Exodus 1:1", 2), ("gen 1:1; ex 20:2", 2),
    ("דברים 6:4", 1), ("Torah", 5853)])
def test_reference_grammar(reference, verses):
    assert torah().select(reference).counts()["verses"] == verses


@pytest.mark.parametrize("reference", ["Genesis 51", "Psalms 1", "Genesis 1:99", "Genesis 3-1", ""])
def test_bad_references_are_refused(reference):
    with pytest.raises(ReferenceError_):
        torah().select(reference)


def test_tools_run_on_the_entire_torah():
    whole = torah().select("Torah")
    assert kabbalah.run("temurah_atbash", passage=whole).passage.counts() == whole.counts()
    per_word = kabbalah.run("gematria_hechrachi", passage=whole, scope="word").data["results"]
    total = kabbalah.run("gematria_hechrachi", passage=whole).data["results"][0]["value"]
    assert len(per_word) == 79982 and sum(r["value"] for r in per_word) == total
    assert len(kabbalah.run("notarikon_verse_initials", passage=whole).passage.letters) == 5853


def test_a_sequence_of_tools():
    results = kabbalah.pipeline(["temurah_atbash", "notarikon_initials", ("gematria_hechrachi", {"scope": "verse"})],
                                ref="Genesis 1:1-3")
    assert [r.kind for r in results] == ["text", "text", "data"]
    assert results[1].passage.lines[0].ref == "Genesis 1:1"
    assert len(results[2].data["results"]) == 3
    with pytest.raises(kabbalah.ToolError):
        kabbalah.pipeline(["gematria_hechrachi", "temurah_atbash"], ref="Genesis 1:1")
