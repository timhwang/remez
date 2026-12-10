"""Lemmas: citing theorems already proved, within a file and across imported files."""
import json
import pathlib

import pytest

import remez
from remez import cli, kernel, language, proving
from remez.narration import readable

ROOT = pathlib.Path(__file__).resolve().parent.parent


def check(source, **options):
    return {c.name: c for c in remez.check_source(source, **options)}


def write(folder, name, text):
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


# -- citing within a file ----------------------------------------------------------

def test_a_theorem_can_cite_one_proved_before_it():
    found = check("""
        theorem a : hechrachi(אברהם) = 248
        theorem b : hechrachi(במדבר) = 248
        theorem both : hechrachi(אברהם) = 248 and hechrachi(במדבר) = 248 by split(a, b)
    """)
    assert all(c.proved for c in found.values())
    assert found["both"].uses == ["a", "b"] and found["a"].uses == []
    assert found["both"].explanation.parts[0].how == "shown earlier, as the theorem a"


def test_citing_does_not_work_the_lemma_out_again():
    found = check("""
        theorem absent : not occurs(ענג, torah("Torah"))
        theorem again : 1 = 1 and not occurs(ענג, torah("Torah")) by split(decide, absent)
    """)
    assert found["absent"].work > 100_000 and found["again"].proved and found["again"].work < 10


def test_what_a_lemma_rests_on_is_inherited():
    found = check("""
        theorem name : shemi(יהוה) = 45
        theorem cited : shemi(יהוה) = 45 and 1 = 1 by split(name, decide)
        theorem plain : 1 = 1
    """)
    rests = lambda c: {(a.kind, a.name, a.value, a.stated) for a in c.assumptions}
    assert rests(found["cited"]) == rests(found["name"]) != set()
    assert ("convention", "milui, the filling of he and vav", "alef", False) in rests(found["cited"])
    assert found["plain"].assumptions == []


@pytest.mark.parametrize("proof, problem, reason", [
    ("later", "proof does not fit", "no theorem of that name has been checked before this one"),
    ("me", "proof does not fit", "no theorem of that name has been checked before this one"),
    ("nowhere", "proof does not fit", "no theorem of that name"),
    ("wrong", "proof does not fit", "it was not proved"),
    ("other", "proof does not fit", "does not establish this claim. It gives: hechrachi(אמן) = 91"),
])
def test_what_cannot_be_cited(proof, problem, reason):
    found = check(f"""
        theorem wrong : hechrachi(חסד) = 73
        theorem other : hechrachi(אמן) = 91
        theorem me : hechrachi(חסד) = 72 by {proof}
        theorem later : hechrachi(חסד) = 72
    """)
    assert not found["me"].proved and found["me"].problem == problem and reason in found["me"].reason
    assert found["later"].proved


def test_a_part_of_a_lemma():
    found = check("""
        theorem pair : hechrachi(חסד) = 72 and hechrachi(אמן) = 91
        theorem second : hechrachi(אמן) = 91 by part(pair, 2)
        theorem mixed_up : hechrachi(אמן) = 91 by part(pair, 1)
        theorem too_far : hechrachi(אמן) = 91 by part(pair, 3)
        theorem not_a_pair : hechrachi(אמן) = 91 by part(second, 1)
    """)
    assert found["second"].proved and found["second"].uses == ["pair"]
    assert "It gives: hechrachi(חסד) = 72" in found["mixed_up"].reason
    assert "at least 3 parts" in found["too_far"].reason and "at least 1 parts" in found["not_a_pair"].reason


def test_an_instance_of_a_lemma_about_every_member_of_a_list():
    found = check("""
        def verse_one := torah("Genesis 1:1")
        theorem every : forall w in words(verse_one), length(w) >= 2
        theorem one : length(word(verse_one, 2)) >= 2 by instance(every, word(verse_one, 2))
        theorem written_out : length(ברא) >= 2 by instance(every, ברא)
        theorem outsider : length(חסד) >= 2 by instance(every, חסד)
        theorem other_claim : length(ברא) >= 3 by instance(every, ברא)
        theorem not_general : length(ברא) >= 2 by instance(one, ברא)
    """)
    assert found["one"].proved and found["written_out"].proved
    assert found["outsider"].problem == "false" and "does not cover it" in found["outsider"].reason
    assert found["other_claim"].problem == "proof does not fit" and "It gives: length(ברא) >= 2" in found["other_claim"].reason
    assert "to begin 'forall'" in found["not_general"].reason
    assert "here w is ברא" in found["written_out"].explanation.how


def test_a_lemma_can_be_cited_for_a_chosen_witness():
    found = check("""
        theorem kindness : hechrachi(חסד) = 72
        theorem some_word : exists x in [אמן, חסד], hechrachi(x) = 72 by witness(חסד, kindness)
        theorem wrong_word : exists x in [אמן, חסד], hechrachi(x) = 72 by witness(אמן, kindness)
    """)
    assert found["some_word"].proved and found["some_word"].uses == ["kindness"]
    assert "It gives: hechrachi(חסד) = 72. The claim here is: hechrachi(אמן) = 72" in found["wrong_word"].reason


def test_definitions_are_written_out_before_matching(tmp_path):
    write(tmp_path, "first.kab", "def w := חסד\ntheorem value : hechrachi(w) = 72\n")
    found = check("""
        import "first.kab"
        def w := אמן
        theorem spelled_out : hechrachi(חסד) = 72 by first.value
        theorem same_name_other_word : hechrachi(w) = 72 by first.value
    """, folder=tmp_path)
    assert found["spelled_out"].proved  # the lemma is about חסד, whatever it was called there
    assert "The claim here is: hechrachi(אמן) = 72" in found["same_name_other_word"].reason  # here w means אמן


# -- across files -------------------------------------------------------------------

def test_the_repository_s_own_lemma_file():
    found = {c.name: c for c in remez.check_file(ROOT / "theorems" / "lemmas.kab")}
    assert len(found) == 5 and all(c.proved for c in found.values())
    together = found["delight_is_written_only_rearranged"]
    assert together.uses == ["delight_rearranges", "torah.affliction_is_written", "torah.delight_is_not_written"]
    assert together.work < 10 and {a.name for a in together.assumptions if a.kind == "text"} == {
        "Genesis", "Exodus", "Leviticus", "Numbers", "Deuteronomy"}
    assert found["the_middle_verse_has_72_letters"].uses == ["chart.three_verses_of_seventy_two"]
    assert found["affliction_reflected_is_strength"].uses == ["strength_is_216"]


def test_imports_are_found_beside_the_file_then_in_library_folders(tmp_path, monkeypatch):
    write(tmp_path, "project/near.kab", "theorem t : 1 = 1\n")
    write(tmp_path, "shelf/far.kab", "theorem t : 2 = 2\n")
    write(tmp_path, "attic/deep/old.kab", "theorem t : 3 = 3\n")
    main = write(tmp_path, "project/main.kab", """
        import "near.kab"
        import "far"
        import "deep/old.kab" as old
        theorem a : 1 = 1 by near.t
        theorem b : 2 = 2 by far.t
        theorem c : 3 = 3 by old.t
    """)
    with pytest.raises(language.ParseError, match='cannot find "far" to import'):
        remez.check_file(main)
    monkeypatch.setenv("REMEZ_LIBRARY", str(tmp_path / "attic"))
    assert [c.proved for c in remez.check_file(main, library=[tmp_path / "shelf"])] == [True, True, True]


def test_a_file_is_checked_once_and_circles_are_refused(tmp_path):
    write(tmp_path, "base.kab", "theorem t : 1 = 1\n")
    write(tmp_path, "left.kab", 'import "base.kab"\ntheorem t : 1 = 1 by base.t\n')
    write(tmp_path, "right.kab", 'import "base.kab"\ntheorem t : 1 = 1 by base.t\n')
    top = write(tmp_path, "top.kab", 'import "left.kab"\nimport "right.kab"\ntheorem t : 1 = 1 by left.t\n')
    loader = proving.Loader()
    assert loader.file(top).certificates[0].proved and len(loader.done) == 4
    assert loader.file(top) is loader.file(top)
    write(tmp_path, "one.kab", 'import "two.kab"\ntheorem t : 1 = 1\n')
    write(tmp_path, "two.kab", 'import "one.kab"\ntheorem t : 1 = 1\n')
    with pytest.raises(language.ParseError, match="imports go round in a circle: one.kab imports two.kab imports one.kab"):
        remez.check_file(tmp_path / "one.kab")


def test_only_what_is_imported_directly_and_was_proved_can_be_cited(tmp_path):
    write(tmp_path, "base.kab", "theorem good : 1 = 1\ntheorem bad : 1 = 2\n")
    write(tmp_path, "middle.kab", 'import "base.kab"\ntheorem mine : 1 = 1 by base.good\n')
    found = check("""
        import "middle.kab"
        theorem direct : 1 = 1 by middle.mine
        theorem through : 1 = 1 by base.good
        theorem deeper : 1 = 1 by middle.base.good
    """, folder=tmp_path)
    assert found["direct"].proved and not found["through"].proved and not found["deeper"].proved
    failed = check('import "base.kab"\ntheorem uses_bad : 1 = 2 by base.bad\n', folder=tmp_path)["uses_bad"]
    assert not failed.proved and "base.bad cannot be cited: it was not proved" in failed.reason


def test_the_same_name_in_two_files_does_not_clash(tmp_path):
    write(tmp_path, "a.kab", "theorem t : 1 = 1\n")
    found = check('import "a.kab"\ntheorem t : 2 = 2\ntheorem u : 1 = 1 by a.t\ntheorem v : 2 = 2 by t\n', folder=tmp_path)
    assert all(c.proved for c in found.values()) and found["u"].uses == ["a.t"] and found["v"].uses == ["t"]


# -- reading and reporting ---------------------------------------------------------

def test_citations_read_back_and_are_reported(tmp_path, capsys):
    module = language.parse_module((ROOT / "theorems" / "lemmas.kab").read_text(encoding="utf-8"))
    assert [(i.path, i.name) for i in module.imports] == [("chart.kab", "chart"), ("torah.kab", "torah")]
    for theorem in module.theorems:
        assert language.parse_proof(kernel.show(theorem.proof)) == theorem.proof
    certificates = {c.name: c for c in remez.check_file(ROOT / "theorems" / "lemmas.kab")}
    record = certificates["delight_is_written_only_rearranged"].to_json()
    assert record["uses"] == ["delight_rearranges", "torah.affliction_is_written", "torah.delight_is_not_written"]
    assert record["kernel"] == "3" and json.dumps(record, ensure_ascii=False)
    described = proving.describe(certificates["delight_is_written_only_rearranged"])
    assert "cites: delight_rearranges, torah.affliction_is_written, torah.delight_is_not_written" in described
    story = readable(certificates["delight_is_written_only_rearranged"])
    assert "This was established earlier, as the theorem “torah.delight_is_not_written”" in story
    assert "This result builds on these earlier theorems: delight_rearranges," in story
    assert "This is part 2 of the theorem “chart.reckoning_3_ordinary”" in readable(certificates["strength_is_216"])
    assert "is one of those cases, so it holds here" in readable(certificates["the_middle_verse_has_72_letters"])
    assert any(rule["rule"] == "instance(name, t)" for rule in proving.vocabulary()["proofs"])


def test_command_line(tmp_path, capsys):
    assert cli.main(["check", str(ROOT / "theorems"), "--quiet"]) == 0
    assert "63 theorems: 63 proved" in capsys.readouterr().out
    chart = str(ROOT / "theorems" / "chart.kab")
    assert cli.main(["prove", "permutation(ענג, נגע)", "--by", "part(chart.delight_affliction, 1)", "--import", chart]) == 0
    assert "cites: chart.delight_affliction" in capsys.readouterr().out
    assert cli.main(["prove", "permutation(ענג, נגע)", "--by", "part(chart.delight_affliction, 1)"]) == 1  # not imported
    from remez import agent
    cited = agent.handle("kernel_prove", {"claim": "permutation(ענג, נגע)", "proof": "part(chart.delight_affliction, 1)",
                                          "imports": [chart]})
    assert cited["proved"] and cited["uses"] == ["chart.delight_affliction"]
    assert "error" in agent.handle("kernel_prove", {"claim": "1 = 1", "proof": "x.y", "imports": ["no/such/file.kab"]})
    write(tmp_path, "shelf/base.kab", "theorem t : 1 = 1\n")
    main = write(tmp_path, "main.kab", 'import "base"\ntheorem t : 1 = 1 by base.t\n')
    assert cli.main(["check", str(main)]) == 1 and "cannot find" in capsys.readouterr().out
    assert cli.main(["check", str(main), "--library", str(tmp_path / "shelf")]) == 0
