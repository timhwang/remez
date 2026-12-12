"""The kernel: what it accepts, what it refuses, what it reports, and what it is allowed to depend on."""
import ast
import json
import pathlib
import subprocess
import sys

import pytest

import remez
from remez import agent, cli, kernel, language, proving, tzeruf

ROOT = pathlib.Path(__file__).resolve().parent.parent
THEOREMS = sorted((ROOT / "theorems").glob("*.kab"))


def prove(claim, by=None, **options):
    return remez.prove(claim, by, **options)


def rests(claim, by=None):
    return {(a.kind, a.name): (a.value, a.stated) for a in prove(claim, by).assumptions}


# -- the theorem files ---------------------------------------------------------

@pytest.mark.parametrize("path", THEOREMS, ids=lambda p: p.name)
def test_every_stated_theorem_is_proved(path):
    certificates = remez.check_file(path)
    assert certificates and [c.name for c in certificates if not c.proved] == []


def test_the_chart_is_fully_stated():
    names = [c.name for c in remez.check_file(ROOT / "theorems" / "chart.kab")]
    assert len(names) >= 40 and {"delight_affliction", "the_72_triplets", "reckoning_9_fill_count_spell"} <= set(names)


def test_claims_read_back_exactly_as_written():
    for path in THEOREMS:
        _, theorems = language.parse_file(path.read_text(encoding="utf-8"))
        for theorem in theorems:
            assert language.parse_proposition(kernel.show(theorem.statement)) == theorem.statement, theorem.name
            assert language.parse_proof(kernel.show(theorem.proof)) == theorem.proof, theorem.name


# -- the rules -------------------------------------------------------------------

def test_decide_accepts_what_is_true_and_refuses_what_is_false():
    assert prove("hechrachi(חסד) = 72").proved
    refused = prove("hechrachi(חסד) = 73")
    assert not refused.proved and refused.problem == "false" and "72" in refused.reason


def test_split_needs_one_proof_for_each_part():
    assert prove("1 = 1 and 2 = 2", "split(decide, decide)").proved
    assert prove("1 = 1 and 2 = 2", "split(decide)").problem == "proof does not fit"
    assert prove("1 = 1 and 2 = 3", "split(decide, decide)").problem == "false"
    assert prove("1 = 1 or 2 = 2", "split(decide, decide)").problem == "proof does not fit"


def test_case_must_name_an_alternative_that_holds():
    assert prove("1 = 2 or 2 = 2", "case(2, decide)").proved
    assert prove("1 = 2 or 2 = 2", "case(1, decide)").problem == "false"
    assert prove("1 = 2 or 2 = 2", "case(3, decide)").problem == "proof does not fit"


def test_a_witness_is_checked_not_trusted():
    assert prove("permutation(ענג, נגע)", "witness([2, 3, 1])").proved
    wrong = prove("permutation(ענג, נגע)", "witness([1, 2, 3])")
    assert wrong.problem == "false" and "ענג" in wrong.reason
    outside = prove("permutation(ענג, נגע)", "witness([2, 3, 3])")
    assert outside.problem == "false" and "not in" in outside.reason
    assert prove("exists k in 0..21, wheel(אב, offset=k) = תש", "witness(22)").problem == "false"
    assert prove("1 = 1", "witness(1)").problem == "proof does not fit"


def test_decide_finds_and_reports_a_witness_itself():
    found = prove("exists k in 0..21, wheel(אב, offset=k) = תש")
    assert found.proved and "k = 21" in found.explanation.how
    assert prove("exists k in 0..20, wheel(אב, offset=k) = תש").problem == "false"


def test_quantifiers_negation_and_arithmetic():
    assert prove("forall w in [אמן, סוכה, מלאך], hechrachi(w) = 91").proved
    failed = prove("forall w in [אמן, חסד], hechrachi(w) = 91")
    assert failed.problem == "false" and "חסד" in failed.reason
    assert prove("not hechrachi(חסד) = 73 and (1 + 2) * 3 = 9 and 10 - 4 > 5").proved
    assert prove('not occurs(ענג, torah("Genesis 1"))').proved


def test_named_claims_unfold_to_their_definitions():
    step = prove("mishkal(אברהם, רזיאל)", "split(decide, decide)").explanation
    assert step.how == "by definition" and "hechrachi(אברהם) = hechrachi(רזיאל) and" in step.parts[0].claim
    assert not prove("mishkal(חסד, אמן)").proved


def test_ill_formed_claims_are_refused_with_a_reason():
    for claim, expect in [("hechrachi(72) = 1", "works on a text"), ("nosuch(חסד) = 1", "unknown function"),
                          ("hechrachi(חסד) = חסד", "compares a number with a text"), ("x = 1", "unknown name"),
                          ("hechrachi(חסד, mode=letters) = 1", "no setting"), ("wheel(אב) = אב", "needs offset="),
                          ("rearrange(אבג, order=[1, 2]) = אבג", "3 letters"), ("חסד < אמן", "compares numbers"),
                          ('length(torah("Psalms 1")) = 1', "unknown book"), ("shemi(אב, milui=zzz) = 1", "unknown name"),
                          ("katan(אב, mode=alef) = 1", "must be one of")]:
        refused = prove(claim)
        assert refused.problem == "not well formed" and expect in refused.reason, (claim, refused.reason)


def test_spelling_must_match_exactly():
    assert prove("atbash(יהוה) = מצפץ").proved
    refused = prove("atbash(יהוה) = מצפצ")
    assert not refused.proved and "final letters" in refused.reason


def test_a_claim_reads_back_as_it_was_written():
    """The spelling keeps the brackets of an 'and' inside an 'and', so a proof found for a claim still fits it."""
    from remez.kernel import terms
    for claim, spelled in [("(1 = 1 and 2 = 2) and 3 = 3", "(1 = 1 and 2 = 2) and 3 = 3"),
                           ("1 = 1 and (2 = 2 and 3 = 3)", "1 = 1 and (2 = 2 and 3 = 3)"),
                           ("(1 = 1 or 2 = 3) or 3 = 4", "(1 = 1 or 2 = 3) or 3 = 4"),
                           ("1 = 1 and 2 = 2 and 3 = 3", "1 = 1 and 2 = 2 and 3 = 3"),
                           ("(1 = 1 and 2 = 2) or 3 = 4", "1 = 1 and 2 = 2 or 3 = 4"),
                           ("1 = 1 and (2 = 2 or 3 = 4)", "1 = 1 and (2 = 2 or 3 = 4)"),
                           ("not (1 = 2 and 2 = 2)", "not (1 = 2 and 2 = 2)")]:
        stated = language.parse_proposition(claim)
        assert terms.show(stated) == spelled and language.parse_proposition(spelled) == stated
    # a proof that splits the way the claim is bracketed checks against the claim as the kernel spells it
    assert prove("(permutation(ענג, נגע) and 1 = 1) and 2 = 2", "split(split(witness([2, 3, 1]), decide), decide)").proved
    found = remez.solve("(permutation(ענג, ?x) and ?x != ענג) and hechrachi(חסד) = 72", limit=1).found[0]
    assert found.statement.startswith("(permutation(ענג, ") and prove(found.statement, found.proof).proved
    # and the parts of the bracketed claim are two, not three
    nested = remez.check_source("theorem a : (1 = 1 and 2 = 2) and 3 = 3\ntheorem b : 3 = 3 by part(a, 2)\n"
                                "theorem c : 1 = 1 and 2 = 2 by part(a, 1)")
    assert [certificate.proved for certificate in nested] == [True, True, True]


def test_work_is_bounded():
    assert prove("exists o in orders(9), rearrange(אבגדהוזחט, order=o) = טחזוהדגבא").problem == "not well formed"
    assert prove("exists o in orders(9), rearrange(אבגדהוזחט, order=o) = טחזוהדגבא",
                 "witness([9, 8, 7, 6, 5, 4, 3, 2, 1])").proved  # the witness makes it one check


def test_unparseable_text_is_an_error_not_a_verdict():
    for bad in ["hechrachi(חסד)", "1 = ", "אל מלך = 1", "1 = 1 by"]:
        with pytest.raises(language.ParseError):
            prove(bad)
    with pytest.raises(language.ParseError):
        remez.check_source("theorem a : 1 = 1\ntheorem a : 2 = 2")


# -- what a result rests on ------------------------------------------------------

def test_plain_letter_claims_rest_on_nothing():
    assert prove("permutation(ענג, נגע) and hechrachi(ענג) = hechrachi(נגע)").assumptions == []


def test_spelling_and_filling_are_reported_only_where_they_matter():
    name = rests("shemi(יהוה) = 45")
    assert name[("convention", "milui, the filling of he and vav")] == ("alef", False)
    assert name[("letter name", "ה")] == ("הא", None)
    assert rests("shemi(יהוה, milui=yod) = 72")[("convention", "milui, the filling of he and vav")] == ("yod", True)
    assert ("convention", "milui, the filling of he and vav") not in rests("shemi(דם) = 514")  # no he or vav
    assert rests("shemi(ת, names=[תיו]) = 416")[("letter name", "ת")] == ("תיו", True)


def test_final_letter_convention_is_reported_only_when_a_final_letter_is_valued():
    assert rests("hechrachi(אדם) = 45")[("convention", "final letters ך ם ן ף ץ")] == ("counted as 20, 40, 50, 80, 90", False)
    assert rests("hechrachi(אדם, sofit=true) = 605")[("convention", "final letters ך ם ן ף ץ")][1] is True
    assert rests("hechrachi(חסד) = 72") == {}


def test_text_alphabet_and_number_words_are_reported():
    found = rests('atbash(word(torah("Genesis 1:1"), 1)) = שגתבמא and mispari(י) = 575 and spell(26) = "עשרים וששה"')
    assert found[("text", "Genesis")][0].startswith("UXLC 2.6")
    assert remez.torah().manifest["books"][0]["sha256"] in found[("text", "Genesis")][0]
    assert found[("alphabet", "atbash")][0].startswith("את בש גר")
    assert found[("number word", "10")] == ("עשרה", None) and found[("number word", "26")] == ("עשרים וששה", None)
    assert found[("convention", "compound number words")] == ("joined with ו", False)
    assert ("text", "Exodus") not in found


def test_group_alphabets_report_which_neighbour_was_taken():
    assert rests("achas_beta(א) = ח")[("convention", "achas_beta, places moved within a group")] == ("1", False)
    assert rests("achas_beta(א, shift=2) = ס")[("convention", "achas_beta, places moved within a group")] == ("2", True)
    assert not [key for key in rests("atbash(א) = ת") if key[0] == "convention"]


# -- the tools and the kernel agree -----------------------------------------------

SAMPLES = ["Genesis 1", "Exodus 14:19-21", "Deuteronomy 32:1-9", "Numbers 10:33-36"]


def kernel_text(term):
    return remez.evaluate(term)[0].lines


def tool_text(tool, ref, **params):
    return tuple(line.words for line in remez.run(tool, ref=ref, **params).passage.lines)


@pytest.mark.parametrize("ref", SAMPLES)
def test_substitutions_agree(ref):
    t = f'torah("{ref}")'
    for name in ("avgad", "tashrak", "atbash", "albam", "atbach", "yashar", "achas_beta", "ayak_bachar"):
        assert kernel_text(f"{name}({t})") == tool_text(f"temurah_{name}", ref), name
    assert kernel_text(f"avgad({t}, shift=5)") == tool_text("temurah_avgad", ref, shift=5)
    assert kernel_text(f"achas_beta({t}, shift=2)") == tool_text("temurah_achas_beta", ref, shift=2)
    assert kernel_text(f"ayak_bachar({t}, columns=[1, 3])") == tool_text("temurah_ayak_bachar", ref, from_column=1, to_column=3)
    assert kernel_text(f"substitute({t}, rows=[אב, גדה])") == tool_text("temurah_custom", ref, rows=["אב", "גדה"])
    for offset in range(22):
        for fixed in (True, False):
            assert kernel_text(f"wheel({t}, offset={offset}, pair_fixed={str(fixed).lower()})") == \
                tool_text("temurah_wheel", ref, offset=offset, pair_fixed=fixed)
    for scope in ("word", "verse", "passage"):
        assert kernel_text(f"reverse({t}, scope={scope})") == tool_text("temurah_reverse", ref, scope=scope)


@pytest.mark.parametrize("ref", SAMPLES)
def test_selections_agree(ref):
    t = f'torah("{ref}")'
    for name in ("initials", "finals", "interiors", "verse_initials", "verse_finals"):
        assert kernel_text(f"{name}({t})") == tool_text(f"notarikon_{name}", ref), name
    assert kernel_text(f"skip({t}, start=3, step=7, count=40, group=4)") == \
        tool_text("dilug_letters", ref, start=3, step=7, count=40, group=4)
    assert kernel_text(f"skip({t}, start=30, step=-2)") == tool_text("dilug_letters", ref, start=30, step=-2)
    for filling in ("alef", "yod", "sag", "heh"):
        assert kernel_text(f"milui({t}, milui={filling})") == tool_text("gematria_milui", ref, milui=filling)


@pytest.mark.parametrize("ref", SAMPLES + ["Torah"])
def test_reckonings_agree(ref):
    t = f'torah("{ref}")'
    cases = [("katan", {}), ("katan", {"mode": "letters"}), ("katan", {"mode": "digits"}), ("katan", {"mode": "root"}),
             ("kidmi", {}), ("kidmi", {"sofit": True}), ("hechrachi", {}), ("hechrachi", {"sofit": True}),
             ("musafi", {}), ("musafi", {"add": "word"}), ("musafi", {"add": "words"}),
             ("musafi", {"add": "letters_and_word"}), ("meruba_klali", {}), ("meruba_prati", {"sofit": True}),
             ("shemi", {}), ("shemi", {"milui": "yod"}), ("mispari", {}), ("mispari", {"per": "total"}),
             ("mispari", {"conjunction": False, "sofit": True}), ("gadol", {}), ("gadol", {"milui": "heh"})]
    for method, params in cases:
        if ref == "Torah" and params.get("per") == "total":
            continue  # the Torah's total is past the largest number either side can spell
        settings = "".join(f", {k}={str(v).lower() if isinstance(v, bool) else v}" for k, v in params.items())
        mine = remez.evaluate(f"{method}({t}{settings})")[0]
        theirs = remez.run(f"gematria_{method}", ref=ref, **params).data["results"][0]["value"]
        assert mine == theirs, (method, params)


def test_number_words_rearrangement_and_counts_agree():
    for number in list(range(1, 1200)) + [1999, 2000, 2001, 10000, 11000, 12345, 304850, 999999]:
        for conjunction in (True, False):
            mine = str(remez.evaluate(f"spell({number}, conjunction={str(conjunction).lower()})")[0])
            assert mine == remez.run("gematria_spell_number", number=number, conjunction=conjunction).data["words"]
    for number in (0, 9, 999, 1000, 1080, 5 * 216, 304850, 999999999):
        for mode in ("thousands", "digits", "root"):
            assert remez.evaluate(f"reduce({number}, mode={mode})")[0] == \
                remez.run("gematria_reduce_number", number=number, mode=mode).data["value"]
    for word in ("אבג", "אהיה", "אאבבגג", "בראשית", "ממלכת"):
        assert remez.evaluate(f"arrangements({word})")[0] == tzeruf.arrangements(word)
        assert str(remez.evaluate(f"rearrange({word}, order={list(range(len(word), 0, -1))})")[0]) == \
            remez.run("tzeruf_rearrange", text=word, order=list(range(len(word), 0, -1))).passage.text
    assert kernel_text('shem_72(torah("Exodus 14:19-21"))') == tool_text("temurah_shem_72", "Exodus 14:19-21")


def test_every_kernel_function_names_a_real_tool():
    tools = {t.name for t in remez.catalogue()}
    assert {d.tool for d in kernel.DEFINITIONS.values() if d.tool} <= tools


# -- what the kernel is allowed to depend on --------------------------------------

def test_the_kernel_imports_only_its_trusted_base():
    allowed = {"hebrew", "corpus", "terms", "definitions", "checker"}
    for path in (ROOT / "src" / "remez" / "kernel").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and node.level:
                origin = (node.module or "").split(".")[0]
                names = {origin} if origin else {alias.name for alias in node.names}
                assert names <= allowed, f"{path.name} imports {names - allowed}"
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                modules = [alias.name for alias in node.names] if isinstance(node, ast.Import) else [node.module]
                assert all(m.split(".")[0] in sys.stdlib_module_names for m in modules), f"{path.name}: {modules}"


def test_checking_a_proof_loads_none_of_the_tools():
    program = (
        "import sys\n"
        "from remez.kernel import *\n"
        "word = lambda s: Literal(Text(((s,),)))\n"
        "claim = All((Predicate('permutation', (word('ענג'), word('נגע'))),"
        " Compare('=', Call('hechrachi', (Call('atbash', (Reference('Genesis 1:1'),)),)), Literal(3541))))\n"
        "proof = Split((Witness(ListOf((Literal(2), Literal(3), Literal(1))), Decide()), Decide()))\n"
        "assert check_theorem(Theorem('t', claim, proof)).proved\n"
        "print(sorted(m for m in sys.modules if m.startswith('remez')))\n")
    done = subprocess.run([sys.executable, "-c", program], capture_output=True, text=True,
                          env={"PYTHONPATH": str(ROOT / "src"), "PYTHONIOENCODING": "utf-8"})
    assert done.returncode == 0, done.stderr
    loaded = set(json.loads(done.stdout.replace("'", '"')))
    assert loaded == {"remez", "remez.hebrew", "remez.text", "remez.corpus", "remez.kernel",
                      "remez.kernel.terms", "remez.kernel.definitions", "remez.kernel.checker"}


# -- the outer faces ---------------------------------------------------------------

def test_certificates_are_complete_and_stable():
    record = prove("permutation(ענג, נגע)", "witness([2, 3, 1])").to_json()
    assert record["proved"] and record["kernel"] == kernel.VERSION and len(record["statement_sha256"]) == 64
    assert record["statement"] == "permutation(ענג, נגע)" and record["proof"] == "witness([2, 3, 1], decide)"
    assert record["explanation"]["parts"][0]["how"] == "witness order = [2, 3, 1]"
    assert json.loads(json.dumps(record, ensure_ascii=False)) == record


def test_command_line(tmp_path, capsys):
    assert cli.main(["prove", "hechrachi(ענג) = hechrachi(נגע)"]) == 0
    assert cli.main(["prove", "permutation(ענג, נגע)", "--by", "witness([2, 3, 1])"]) == 0
    assert cli.main(["prove", "hechrachi(חסד) = 73"]) == 1
    assert cli.main(["prove", "hechrachi(חסד) ="]) == 1
    assert cli.main(["eval", "hechrachi(atbash(נגע))"]) == 0
    assert "216" in capsys.readouterr().out
    assert cli.main(["definitions"]) == 0 and "hechrachi(text" in capsys.readouterr().out
    good, bad, broken = tmp_path / "good.kab", tmp_path / "bad.kab", tmp_path / "broken.kab"
    good.write_text("def w := חסד\ntheorem a : hechrachi(w) = 72\ntheorem b : length(w) = 3\n", encoding="utf-8")
    bad.write_text("theorem a : hechrachi(חסד) = 73\n", encoding="utf-8")
    broken.write_text("theorem a hechrachi\n", encoding="utf-8")
    out = tmp_path / "certificates.json"
    assert cli.main(["check", str(good), "--out", str(out), "--explain"]) == 0
    assert [c["proved"] for c in json.loads(out.read_text(encoding="utf-8"))[0]["certificates"]] == [True, True]
    assert cli.main(["check", str(bad)]) == 1 and cli.main(["check", str(broken)]) == 1
    assert cli.main(["check", str(tmp_path)]) == 1  # a folder: every .kab file in it
    assert "3 theorems: 2 proved, 1 not proved, 1 file(s) unreadable" in capsys.readouterr().out


def test_agent_can_state_and_check_claims():
    names = [d["name"] for d in agent.tool_definitions()]
    assert {"kernel_prove", "kernel_evaluate", "kernel_vocabulary"} <= set(names)
    proved = agent.handle("kernel_prove", {"claim": "permutation(ענג, נגע)", "proof": "witness([2, 3, 1])"})
    assert proved["proved"] and proved["rests_on"] == []
    assert agent.handle("kernel_prove", {"claim": "hechrachi(חסד) = 73"})["problem"] == "false"
    assert "error" in agent.handle("kernel_prove", {"claim": "hechrachi(חסד"})
    assert agent.handle("kernel_evaluate", {"term": "atbash(יהוה)"})["value"] == "מצפץ"
    assert any(f["name"] == "hechrachi" for f in agent.handle("kernel_vocabulary", {})["functions"])
    assert proving.vocabulary()["proofs"][0]["rule"] == "decide"


# -- vowels ------------------------------------------------------------------------

VOWEL_TABLE = json.loads((ROOT / "src" / "remez" / "data" / "vowels.json").read_text(encoding="utf-8"))
MARK = {name: sign["marks"][0] for name, sign in VOWEL_TABLE["signs"].items() if sign["marks"]}
DOT = "\u05bc"


def value(term):
    return remez.evaluate(term)[0]


def names(term):
    return [e.name if isinstance(e, kernel.Symbol) else [s.name for s in e] for e in value(term)]


def test_the_vowel_table_is_a_strict_mapping():
    marks = [mark for sign in VOWEL_TABLE["signs"].values() for mark in sign["marks"]]
    ignored = [chr(int(code, 16)) for group in VOWEL_TABLE["ignored"].values() for code in group]
    assert len(marks) == len(set(marks)) and not set(marks) & set(ignored)  # one mark, one name
    assert len(VOWEL_TABLE["signs"]) == 12 and [n for n, s in VOWEL_TABLE["signs"].items() if not s["marks"]] == ["shuruq"]
    for members in VOWEL_TABLE["sets"].values():
        assert set(members) <= set(VOWEL_TABLE["signs"]) and len(members) == len(set(members))
    assert VOWEL_TABLE["sets"]["five"] == ["hiriq", "shuruq", "tsere", "holam", "qamats"]
    assert [len(m) for m in VOWEL_TABLE["sets"].values()] == [5, 6, 12]


def test_every_sign_is_read_by_its_name():
    for name, mark in MARK.items():
        assert names(f'vowels(pointed("א{mark}"))') == [name]
    assert names(f'vowels(pointed("בו{DOT}"))') == ["none", "shuruq"]            # a vav with a dot and no vowel sign
    assert names(f'vowels(pointed("צו{MARK["qamats"]}{DOT}ה"))') == ["none", "qamats", "none"]  # a doubled vav keeps its vowel
    assert names('vowels(pointed("ו\u05ba"))') == ["holam"] and names('vowels(pointed("א\u05c7"))') == ["qamats"]
    assert names(f'vowels(pointed("ב{DOT}{MARK["sheva"]}ר\u0591ש\u05c1"))') == ["sheva", "none", "none"]  # marks ignored
    assert names(f'vowels(pointed("נ{MARK["qamats"]}{MARK["patah"]}"))') == [["qamats", "patah"]]


def test_reading_vowels_is_strict():
    for claim, expect in [
            (f'length(pointed("אx{MARK["hiriq"]}")) = 1', "cannot read the character U+0078"),
            (f'length(pointed("{MARK["hiriq"]}א")) = 1', "before any letter"),
            ('length(pointed("abc")) = 1', "cannot read"), ('length(pointed("")) = 0', "no Hebrew letters"),
            ("vocalize(אב, vowels=[hiriq]) = vocalize(אב, vowels=[hiriq])", "1 vowels were given for 2 letters"),
            ("vocalize(א, vowels=[atbash]) = vocalize(א, vowels=[hiriq])", "a vowel is one of"),
            (f'atbash(pointed("א{MARK["hiriq"]}")) = ת', "drop the vowels first with consonants"),
            (f'hechrachi(pointed("א{MARK["hiriq"]}")) = 1', "drop the vowels first"),
            ("vowels(אב) = [none, none]", "give it vowels with vocalize"),
            (f'pointed("א{MARK["hiriq"]}") = א', "compares a vocalized text with a text"),
            ("vocalizations(אב, set=seven) = 49", "unknown name")]:
        refused = prove(claim)
        assert refused.problem == "not well formed" and expect in refused.reason, (claim, refused.reason)
    with pytest.raises(language.ParseError, match="written with vowels"):
        prove(f'hechrachi(א{MARK["hiriq"]}ב) = 3')
    with pytest.raises(language.ParseError, match="written with vowels"):
        prove(f'hechrachi("אב ג{MARK["patah"]}") = 6')


def test_vowels_by_name_and_as_written_are_the_same_thing():
    typed = f'pointed("א{MARK["hiriq"]}ב{MARK["qamats"]}")'
    assert prove(f"vocalize(אב, vowels=[hiriq, qamats]) = {typed}").proved
    assert not prove(f"vocalize(אב, vowels=[hiriq, patah]) = {typed}").proved
    assert not prove(f"vocalize(אג, vowels=[hiriq, qamats]) = {typed}").proved
    assert prove(f"consonants({typed}) = אב and vowels({typed}) = [hiriq, qamats] and vowel({typed}, 2) = qamats").proved
    assert prove("vocalize(אב, vowels=[none, sheva]) != vocalize(אב, vowels=[sheva, none])").proved
    shown = kernel.show_value(value(typed))
    assert shown == "vocalize(אב, vowels=[hiriq, qamats])" and value(shown) == value(typed)  # prints back as a term


def test_vocalized_text_can_be_taken_apart_with_its_vowels():
    verse = 'pointed_torah("Genesis 1:1")'
    assert prove(f"vowels(word({verse}, 1)) = [sheva, tsere, none, hiriq, none, none]").proved
    assert prove(f"word_count({verse}) = 7 and length({verse}) = 28 and verse_count({verse}) = 1").proved
    assert prove(f'consonants(word({verse}, 2)) = ברא and vowels(word({verse}, 2)) = [qamats, qamats, none]').proved
    assert prove(f'forall w in words({verse}), length(vowels(w)) = length(w)').problem == "not well formed"  # a list has no length
    assert prove('verse(pointed_torah("Genesis 1:1-2"), 2) = pointed_torah("Genesis 1:2")').proved
    assert prove(f"vowels(join(word({verse}, 1))) = vowels(word({verse}, 1))").proved
    assert names(f"signs(word({verse}, 1))") == ["sheva", "tsere", "hiriq"]


def test_vowel_patterns():
    assert prove("vocalizations(אב, set=five) = 25 and vocalizations(אבג) = 125 and vocalizations(אב, set=twelve) = 144").proved
    found = prove(f'exists p in vowel_patterns(2), vocalize(אב, vowels=p) = pointed("א{MARK["hiriq"]}ב{MARK["qamats"]}")')
    assert found.proved and "p = [hiriq, qamats]" in found.explanation.how
    claim = "exists p in vowel_patterns(2), vocalize(אב, vowels=p) = vocalize(אב, vowels=[hiriq, sheva])"
    assert prove(claim).problem == "false"  # sheva is not one of the five
    assert prove(claim, "witness([hiriq, sheva])").problem == "false" and "not in" in prove(claim, "witness([hiriq, sheva])").reason
    assert prove(claim.replace("vowel_patterns(2)", "vowel_patterns(2, set=six)"), "witness([hiriq, sheva])").proved
    assert prove("exists s in vowel_set(set=six), s = sheva").proved and not prove("exists s in vowel_set(), s = sheva").proved


def test_vowel_results_say_what_they_rest_on():
    found = rests(f'vocalizations(אב) = 25 and vowel(pointed("א{MARK["hiriq"]}"), 1) = hiriq')
    assert found[("vowel set", "five")] == ("hiriq, shuruq, tsere, holam, qamats", None)
    assert found[("convention", "vowels read from the page")][0].startswith("by written sign")
    assert rests("vocalize(אב, vowels=[hiriq, qamats]) = vocalize(אב, vowels=[hiriq, qamats])") == {}
    assert ("text", "Genesis") in rests('vowel(pointed_torah("Genesis 1:1"), 1) = sheva')


def test_the_whole_torah_reads_through_the_mapping():
    whole = value('pointed_torah("Torah")')
    assert whole.text == value('torah("Torah")') and len(whole.vowels) == 304850
    counts = {}
    for entry in whole.vowels:
        key = entry.name if isinstance(entry, kernel.Symbol) else "two signs"
        counts[key] = counts.get(key, 0) + 1
    assert counts == {"none": 97585, "qamats": 39118, "sheva": 36675, "patah": 30617, "hiriq": 25474, "segol": 22478,
                      "holam": 20091, "tsere": 15796, "shuruq": 7770, "hataf_patah": 6940, "hataf_segol": 1116,
                      "qubuts": 1068, "hataf_qamats": 118, "two signs": 4}
    assert names('vowel(word(pointed_torah("Deuteronomy 3:22"), 2), 1)') == ["hiriq", "sheva"]
    assert names('vowels(word(pointed_torah("Genesis 8:17"), 14))') == ["none"] * 4  # a ketiv: written without vowels


def test_the_vowel_tool_and_the_kernel_agree():
    for chosen in ("five", "six", "twelve"):
        row = remez.run("tzeruf_vowels", text="אבג", vowels=chosen, limit=2000).data["results"][0]
        patterns = [[s.name for s in p] for p in value(f"vowel_patterns(3, set={chosen})")]
        assert row["patterns"] == patterns and row["count"] == len(patterns) == value(f"vocalizations(אבג, set={chosen})")
        for form, pattern in zip(row["forms"], row["patterns"]):
            if "shuruq" not in pattern:  # a written shuruq adds a vav, so only the names say it exactly
                assert value(f'pointed("{form}")') == value(f"vocalize(אבג, vowels=[{', '.join(pattern)}])")
    assert "vocalize(text, vowels=…)" in proving.describe_vocabulary()
