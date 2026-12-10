"""Plain-English accounts of checked theorems."""
import pathlib

import pytest

import kabbalah
from kabbalah import agent, cli, kernel, prover
from kabbalah.narration import PHRASES, readable

ROOT = pathlib.Path(__file__).resolve().parent.parent
FALLBACK = "could not be put into plain words"


def told(claim, by=None):
    return readable(kabbalah.prove(claim, by))


SAMPLES = [  # between them these use every function the kernel defines
    'length(חסד) = 3 and word_count("אל מלך") = 2 and verse_count("אל / מלך") = 2',
    'words("אל מלך") = [אל, מלך] and verses("אל / מלך") = [אל, מלך] and word("אל מלך", 2) = מלך',
    'verse("אל / מלך", 1) = אל and join("אל מלך") = אלמלך and arrangements(אהיה) = 12',
    "rearrange(אבג, order=[3, 1, 2]) = גאב and exists o in orders(3), rearrange(אבג, order=o) = גאב",
    "atbash(יהוה) = מצפץ and albam(אב) = לם and atbach(א) = ט and yashar(ב) = א and avgad(יהוה) = כוזו",
    "avgad(א, shift=3) = ד and tashrak(בא) = את and achas_beta(אחס) = חסא and achas_beta(א, columns=[1, 3]) = ס",
    "ayak_bachar(איק) = יקא and substitute(אב, table=albam) = לם and substitute(אב, rows=[אב]) = בא",
    'wheel(אב, offset=20) = שר and reverse(יהוה) = הוהי and reverse("אל מלך", scope=verse) = "כלם לא"',
    'word(columns(torah("Exodus 14:19-21")), 1) = והו and word(shem_72(torah("Exodus 14:19-21")), 1) = והו',
    "hechrachi(חסד) = 72 and hechrachi(אדם, sofit=true) = 605 and katan(חסד) = 72 and katan(חסד, mode=letters) = 18",
    "katan(חסד, mode=digits) = 9 and katan(חסד, mode=root) = 9 and reduce(1080) = 81 and reduce(1080, mode=root) = 9",
    "kidmi(ד) = 10 and musafi(חסד) = 75 and musafi(חסד, add=word) = 73 and meruba_klali(דוד) = 196",
    'meruba_prati(דוד) = 68 and milui(יהוה) = "יוד הא ואו הא" and shemi(יהוה) = 45 and spell(10) = עשרה',
    "mispari(י) = 575 and mispari(י, per=total) = 575 and gadol(י) = 620 and gematria(חסד, method=musafi) = 75",
    'initials("אל מלך נאמן") = אמן and finals("אל מלך נאמן") = לכן and interiors("אל מלך נאמן") = "ל אם"',
    'verse_initials(torah("Genesis 1:1-2")) = בו and verse_finals(torah("Genesis 1:1-2")) = צם',
    'skip("הנסתרות ליהוה אלהינו", start=1, step=2, group=3) = "הסר תיו אהן"',
    "consonants(vocalize(אב, vowels=[hiriq, qamats])) = אב and vowels(vocalize(אב, vowels=[hiriq, none])) = [hiriq, none]",
    "signs(vocalize(אב, vowels=[hiriq, none])) = [hiriq] and vowel(vocalize(אב, vowels=[hiriq, none]), 1) = hiriq",
    "vowel_set(set=five) = [hiriq, shuruq, tsere, holam, qamats] and vocalizations(אב, set=six) = 36",
    "exists p in vowel_patterns(2), vocalize(אב, vowels=p) = vocalize(אב, vowels=[hiriq, qamats])",
]


def test_every_kernel_function_can_be_put_into_words():
    assert set(kernel.DEFINITIONS) <= set(PHRASES)
    used = set()
    for claim in SAMPLES:
        certificate = kabbalah.prove(claim)
        story = readable(certificate)
        assert certificate.proved and story.startswith("PROVED") and FALLBACK not in story, claim
        used |= {name for name in kernel.DEFINITIONS if f"{name}(" in claim}
        assert "the operation" not in story, claim  # nothing fell back to a bare function name
    assert used == set(kernel.DEFINITIONS), sorted(set(kernel.DEFINITIONS) - used)


@pytest.mark.parametrize("path", sorted((ROOT / "theorems").glob("*.kab")), ids=lambda p: p.name)
def test_every_stated_theorem_can_be_told(path):
    for certificate in kabbalah.check_file(path):
        story = readable(certificate)
        assert story.startswith("PROVED") and FALLBACK not in story, certificate.name
        assert "This result depends on" in story


def test_a_chain_is_told_step_by_step():
    story = told('hechrachi(finals(atbash("בינה מלאכותית"))) = hechrachi(מלאך)')
    for line in ["The claim is that the ordinary value of the last letters of the words of “בינה מלאכותית” under "
                 "Atbash equals the ordinary value of מלאך.",
                 "1. Start with “בינה מלאכותית”.",
                 "the second with the next-to-last, and so on): “שמטץ יכתלפאמא”.",
                 "3. Take the last letter of each word: צא.",
                 "4. Add up the ordinary values of the letters: 90 + 1 = 91.",
                 "2. Add up the ordinary values of the letters: 40 + 30 + 1 + 20 = 91.",
                 "Both sides come to 91, so the claim holds.",
                 "- the atbash table: את בש גר",
                 "counted as 20, 40, 50, 80, 90 (the usual default, not stated in the claim)"]:
        assert line in story, line


def test_witnesses_are_told_as_what_the_proof_points_to():
    story = told("permutation(ענג, נגע)", "witness([2, 3, 1])")
    assert "The proof gives the order in which to take the letters of ענג: 2nd, 3rd, 1st." in story
    assert "That gives נ, ג, ע, which spells נגע." in story
    assert "depends on nothing beyond the letters themselves" in story
    assert "The checker found an order" in told("permutation(ענג, נגע)")  # no witness given: the checker searched
    assert "it is word 9 of Genesis 17:5" in told('occurs(אברהם, torah("Genesis 17"))')
    assert "The proof says where: it is word 1 of Leviticus 13:9" in told('occurs(נגע, torah("Leviticus 13:9"))', "witness(1)")
    assert "אברהם totals 248 and has 5 letters; רזיאל totals 248 and has 5 letters" in told("mishkal(אברהם, רזיאל)")
    wheel = told("exists k in 0..21, wheel(אב, offset=k) = תש", "witness(21)")
    assert "The proof points to one: “k” = 21." in wheel and "turned to setting 21" in wheel


def test_parts_alternatives_absences_and_universals():
    parts = told("hechrachi(חסד) = 72 and length(חסד) = 3")
    assert "This claim has 2 parts" in parts and "Part 2. The claim is that the number of letters in חסד equals 3." in parts
    assert "Only one of the 2 alternatives needs to hold. Alternative 2 does" in told("1 = 2 or hechrachi(חסד) = 72")
    absent = told('not occurs(ענג, torah("Genesis 1"))')
    assert "Nothing can be pointed to in order to show an absence" in absent and "all 434 possibilities" in absent
    every = told('forall w in words(torah("Genesis 1:1")), length(w) >= 2')
    assert "a claim about all 7 of the words of Genesis 1:1" in every and "went through every one of them" in every
    assert "The comparison fails (72 against 73), so the denial holds." in told("not hechrachi(חסד) = 73")


def test_vowels_spellings_and_the_text_are_told():
    vowels = told('vowels(word(pointed_torah("Genesis 1:1"), 1)) = [sheva, tsere, none, hiriq, none, none]')
    assert "Start with the text of Genesis 1:1 with its vowels" in vowels and "List the vowel on each letter" in vowels
    assert "the text of Genesis as it stands in this edition (UXLC 2.6, build 27.7)" in vowels
    name = told("shemi(יהוה, milui=yod) = 72")
    assert "(he as הי, vav as ויו)" in name and "יוד 20 + הי 15 + ויו 22 + הי 15 = 72" in name
    assert "yod (stated in the claim)" in name and "these spellings of the letter names" in name
    assert "these spellings of numbers in words: 10 as עשרה" in told("mispari(י) = 575")
    assert "every 50th letter" in told('skip(torah("Genesis"), start=6, step=50, count=4) = תורה')


def test_a_refused_claim_is_told_plainly():
    false = told("hechrachi(חסד) = 73")
    assert false.startswith("NOT PROVED") and "The claim does not hold." in false
    assert "Add up the ordinary values of the letters: 8 + 60 + 4 = 72." in false
    assert "So the claim needs 72 to be equal to 73, and it is not." in false
    assert "wrong kind for this claim" in told("hechrachi(חסד) = 72", "witness(1)")
    assert "could not be evaluated as written" in told("hechrachi(72) = 1")


def test_readable_everywhere(tmp_path, capsys):
    assert cli.main(["prove", "hechrachi(atbash(ענג)) = hechrachi(גבורה)", "--readable"]) == 0
    assert "Both sides come to 216, so the claim holds." in capsys.readouterr().out
    assert cli.main(["check", str(ROOT / "theorems" / "chart.kab"), "--readable"]) == 0
    out = capsys.readouterr().out
    assert "PROVED (delight_affliction)" in out and FALLBACK not in out
    assert cli.main(["link", "ענג", "גבורה", "--max-shared", "50", "--limit", "1", "--readable"]) == 0
    assert "In plain words: PROVED" in capsys.readouterr().out
    assert cli.main(["solve", "atbash(?x) = מצפץ", "--readable"]) == 0
    assert "Apply Atbash" in capsys.readouterr().out
    assert "Both sides come to" in agent.handle("kernel_prove", {"claim": "hechrachi(חסד) = 72", "readable": True})["readable"]
    assert "readable" not in agent.handle("kernel_prove", {"claim": "hechrachi(חסד) = 72"})
    linked = agent.handle("prover_link", {"source": "ענג", "target": "נגע", "limit": 1, "readable": True})
    assert "which spells נגע" in linked["found"][0]["readable"]
    assert kabbalah.readable(prover.link("ענג", "נגע").found[0].certificate).startswith("PROVED")
