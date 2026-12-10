"""Every worked example in the chart "The Ramak's moves" (Pardes Rimmonim, Gate 30).

Each test is one row of the chart, so a failure names the move that broke.
"""
import pytest

import kabbalah
from kabbalah import hebrew, temurah, tzeruf


def text(tool, source, **params):
    return kabbalah.run(tool, text=source, **params).passage.text


def data(tool, source=None, **params):
    return kabbalah.run(tool, text=source, **params).data


def value(method, source, **params):
    return data(f"gematria_{method}", source, **params)["results"][0]["value"]


# -- Tzeruf, chapters 1–4 -----------------------------------------------------

def test_reorder_distinct_letters():
    forms = data("tzeruf_permutations", "אבג")["results"][0]["forms"]
    assert forms == ["אבג", "אגב", "באג", "בגא", "גאב", "גבא"]


def test_generate_by_first_letter():
    blocks = data("tzeruf_blocks", "שלמה")["results"][0]["blocks"]
    assert [b["leading"] for b in blocks] == list("שלמה")
    assert [len(b["forms"]) for b in blocks] == [6, 6, 6, 6]


@pytest.mark.parametrize("letters, written", [("אהיה", 12), ("אאבב", 6), ("אאבבג", 30), ("אאבבגג", 90)])
def test_repeated_letters(letters, written):
    row = data("tzeruf_count", letters)["results"][0]
    assert row["written"] == written
    assert len(set(tzeruf.permutations(letters))) == written


def test_source_discrepancy_is_preserved():
    row = data("tzeruf_count", "אאבבגג")["results"][0]
    assert (row["transmitted"], row["written"], row["transmitted_agrees"]) == (60, 90, False)


def test_identical_letters_distinguished_by_role():
    row = data("tzeruf_spiritual", "יהוה")["results"][0]
    assert (row["written"], row["positional"], len(set(row["forms"]))) == (12, 24, 24)


def test_leading_letter():
    rows = data("tzeruf_dominant", "אין אני", base="אין", sefirot={"א": "Keter"})["results"]
    assert [r["leading"] for r in rows] == ["א", "א"]
    assert [r["remainder_order"] for r in rows] == ["straight", "reversed"]
    assert rows[0]["sefirah"] == "Keter"


@pytest.mark.parametrize("letters, vowels, count", [("אב", "five", 25), ("אבג", "five", 125), ("אב", "six", 36),
                                                    ("אב", "twelve", 144)])
def test_vowel_permutation(letters, vowels, count):
    row = data("tzeruf_vowels", letters, vowels=vowels, limit=1000)["results"][0]
    assert row["count"] == count == len(set(row["forms"]))


def test_pilot_delight_and_affliction():
    check = data("tzeruf_is_permutation", a="ענג", b="נגע")
    assert check["is_permutation"] and check["value_a"] == check["value_b"] == 123
    assert text("tzeruf_rearrange", "ענג", order=check["order"]) == "נגע"
    assert text("tzeruf_rearrange", "ענג", index=check["index"]) == "נגע"


def test_rank_and_unrank_agree():
    for letters in ("אבגד", "אהיה", "אאבבגג"):
        forms = list(tzeruf.permutations(letters))
        assert [tzeruf.unrank(letters, i) for i in range(len(forms))] == forms
        assert [tzeruf.rank(letters, f) for f in forms] == list(range(len(forms)))


# -- Temurah, chapters 5–7 ----------------------------------------------------

def test_advance_one_letter():
    assert text("temurah_avgad", "יהוה") == "כוזו"


def test_reflect_the_alphabet():
    assert text("temurah_atbash", "יהוה") == "מצפץ"
    assert temurah.alphabets()["atbash"]["rows"][:3] == ["את", "בש", "גר"]


def test_straight_pairs_differ_from_successor():
    assert text("temurah_yashar", "ב") == "א"
    assert text("temurah_avgad", "ב") == "ג"


def test_grouped_columns():
    assert temurah.alphabets()["achas_beta"]["rows"] == ["אחס", "בטע", "גיפ", "דכצ", "הלק", "ומר", "זנשת"]
    assert text("temurah_achas_beta", "אחס", final_forms=False) == "חסא"
    assert text("temurah_achas_beta", "אחס", from_column=1, to_column=3, final_forms=False) == "סחא"
    assert text("temurah_achas_beta", "זנשת", final_forms=False) == "נשתז"


def test_units_tens_hundreds_keep_finals_distinct():
    rows = temurah.alphabets()["ayak_bachar"]["rows"]
    assert rows[:2] == ["איק", "בכר"] and len("".join(rows)) == 27
    assert [hebrew.value(c, sofit=True) for c in rows[4]] == [5, 50, 500]
    assert text("temurah_ayak_bachar", "איק") == "יקא"
    assert text("temurah_ayak_bachar", "הנ") == "נך"


def test_exchange_halves():
    assert text("temurah_albam", "אב") == "לם"
    assert text("temurah_albam", "אב", final_forms=False) == "למ"


def test_atbach_pairs():
    rows = temurah.alphabets()["atbach"]["rows"]
    assert rows == ["אט", "בח", "גז", "דו", "הנ", "יצ", "כפ", "לע", "מס", "קת", "רש"]
    assert all(sum(map(hebrew.value, pair)) == 10 for pair in rows[:4])


def test_reverse_alphabet_and_reversed_name():
    assert temurah.alphabets()["tashrak"]["rows"][0].startswith("תשרק")
    assert text("temurah_tashrak", "בא") == "את"
    assert text("temurah_reverse", "יהוה") == "הוהי"


def test_substitutions_undo_themselves():
    sample = kabbalah.torah().select("Genesis 1")
    for name in ("atbash", "albam", "atbach", "yashar"):
        once = kabbalah.run(f"temurah_{name}", passage=sample).passage
        assert kabbalah.run(f"temurah_{name}", passage=once).passage == sample
    forward = kabbalah.run("temurah_avgad", passage=sample).passage
    assert kabbalah.run("temurah_tashrak", passage=forward).passage == sample


def test_231_gates():
    gates = data("temurah_gates_231")
    assert gates["count"] == 231
    assert gates["gaps"][0]["pairs"][:2] == ["אב", "בג"] and gates["gaps"][0]["pairs"][-1] == "שת"
    assert data("temurah_gates_231", gap=1, backward=True)["gaps"][0]["pairs"][0] == "בא"


def test_three_forward_rings():
    assert data("temurah_three_rings")["columns"][:2] == ["אחס", "בטע"]


def test_reflected_wheel_settings():
    table = data("temurah_wheel_table")["settings"]
    assert len(table) == 22
    assert table[21]["pairs"][:2] == ["את", "בש"] and table[20]["pairs"][:2] == ["אש", "בר"]
    assert table[2]["extra_pair"] == "במ" and table[0]["extra_pair"] == "אל" and table[1]["extra_pair"] is None
    assert table[1]["pairs"] == "אב גת דש הר וק זצ חפ טע יס כנ למ".split()
    every = [frozenset(p) for row in table for p in row["pairs"]]
    assert len(every) == len(set(every)) == 231  # each pair of unlike letters exactly once
    assert text("temurah_wheel", "יהוה", offset=21) == text("temurah_atbash", "יהוה")
    assert text("temurah_wheel", "במ", offset=2, final_forms=False) == "מב"
    assert text("temurah_wheel", "במ", offset=2, pair_fixed=False, final_forms=False) == "במ"


def test_ascent_and_descent():
    directions = lambda name: [c["direction"] for c in data("temurah_direction", alphabet=name)["columns"]]
    assert directions("achas_beta")[:3] == ["ascending"] * 3
    assert directions("atbash") == ["ascending", "descending"]
    assert directions("tashrak") == ["descending"]


def test_72_triplets():
    verses = kabbalah.torah().select("Exodus 14:19-21")
    assert [len(line.letters) for line in verses.lines] == [72, 72, 72]
    names = kabbalah.run("temurah_shem_72").passage.words
    assert len(names) == 72 and names[0] == "והו"
    assert (verses.lines[0].letters[0], verses.lines[1].letters[-1], verses.lines[2].letters[0]) == ("ו", "ה", "ו")


# -- Gematria, chapter 8 ------------------------------------------------------

def test_1_reduce_higher_place():
    assert data("gematria_reduce_number", number=5 * 216)["value"] == 81 == value("hechrachi", "אנכי")


def test_2_sum_through_the_letter():
    assert value("kidmi", "ד") == 10 and value("kidmi", "כ") == 75


def test_3_ordinary_values():
    assert value("hechrachi", "חסד") == 72
    assert value("hechrachi", "גבורה") == value("hechrachi", "אריה") == 216


def test_4_add_letters_or_word():
    assert value("musafi", "חסד", add="letters") == 75 and value("musafi", "חסד", add="word") == 73


def test_5_and_6_one_input_two_rules():
    assert value("meruba_klali", "דוד") == 196 and value("meruba_prati", "דוד") == 68
    assert value("meruba_prati", "ג") == 9


def test_7_letter_names():
    assert text("gematria_milui", "יהוה") == "יוד הא ואו הא"
    assert value("shemi", "יהוה") == 45 == value("hechrachi", "אדם")
    assert [value("shemi", "יהוה", milui=m) for m in ("yod", "sag", "alef", "heh")] == [72, 63, 45, 52]


def test_8_number_word():
    assert value("mispari", "י") == 575
    assert data("gematria_spell_number", number=10)["words"] == "עשרה"


def test_9_fill_count_spell():
    assert value("gadol", "י") == 620 == value("hechrachi", "כתר")


def test_match_value_and_length():
    match = data("gematria_compare", a="אברהם", b="רזיאל")
    assert match["a"]["value"] == match["b"]["value"] == 248 and match["mishkal"]


def test_join_and_split_by_value():
    joined = data("gematria_join", "חיים")["results"]
    assert joined[0]["result"] == "חכם" and joined[0]["joined"] == "יי" and joined[0]["letter"] == "כ"
    assert "חיים" in [r["result"] for r in data("gematria_split", "חכם", position=2)["results"]]
    assert value("hechrachi", "חיים") == value("hechrachi", "חכם") == 68


def test_combine_names():
    combined = data("gematria_combine", names=["יהוה", "אדני"], targets=["אמן", "סוכה", "מלאך"])
    assert [n["value"] for n in combined["names"]] == [26, 65] and combined["sum"] == 91
    assert all(t["equal"] for t in combined["targets"])


# -- Notarikon and skips ------------------------------------------------------

PHRASE = "אל מלך נאמן"


def test_word_initials_endings_interiors():
    assert text("notarikon_initials", PHRASE) == "אמן"
    assert text("notarikon_finals", PHRASE) == "לכן"
    assert text("notarikon_finals", PHRASE, final_forms=False) == "לכנ"
    assert text("notarikon_interiors", PHRASE, final_forms=False) == "ל אמ"
    assert data("notarikon_check", word="אמן", phrase=PHRASE)["matches"]


def test_verse_openings_and_endings():
    opening = kabbalah.run("notarikon_verse_initials", ref="Genesis 1:1-2", final_forms=False).passage.text
    ending = kabbalah.run("notarikon_verse_finals", ref="Genesis 1:1-2", final_forms=False).passage.text
    assert opening == "בו" and ending == "צמ"
    last_words = kabbalah.run("notarikon_verse_finals", ref="Genesis 1:1-2", unit="word").passage.words
    assert [w[-1] for w in last_words] == ["ץ", "ם"]


def test_letters_at_intervals():
    full_spelling = "הנסתרות ליהוה אלהינו"
    assert text("dilug_letters", full_spelling, start=1, step=2, group=3, final_forms=False) == "הסר תיו אהנ"
    assert kabbalah.torah().select("Deuteronomy 29:28").words[0] == "הנסתרת"  # the Torah's own, shorter spelling
