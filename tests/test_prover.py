"""The prover: it finds proofs, and nothing it reports escapes the kernel."""
import json

import pytest

import kabbalah
from kabbalah import agent, cli, kernel, language, prover
from kabbalah.prover import moves
from kabbalah.prover.pool import pool
from kabbalah.prover.proofs import searching


def checked_again(found):
    """Re-read a result as text and have the kernel check it from scratch."""
    return kabbalah.prove(found.statement, by=found.proof).proved


def statements(search):
    return [f.statement for f in search.found]


# -- proofs for complete claims ----------------------------------------------------

@pytest.mark.parametrize("claim, proof", [
    ("permutation(ענג, נגע)", "witness([2, 3, 1], decide)"),
    ("permutation(אבגדהוזחט, טחזוהדגבא)", "witness([9, 8, 7, 6, 5, 4, 3, 2, 1], decide)"),
    ('occurs(אברהם, torah("Genesis 17:5"))', "witness(9, decide)"),
    ("exists k in 0..21, wheel(אב, offset=k) = תש", "witness(21, decide)"),
    ("1 = 2 or mishkal(אברהם, רזיאל)", "case(2, decide)"),
    ("hechrachi(חסד) = 72 and not 1 = 2", "decide"),
    ("exists p in vowel_patterns(2), vocalize(אב, vowels=p) = vocalize(אב, vowels=[hiriq, qamats])",
     "witness([hiriq, qamats], decide)"),
])
def test_witnesses_are_found(claim, proof):
    found = prover.find_proof(language.parse_proposition(claim))
    assert kernel.show(found) == proof
    assert kabbalah.prove(claim, by=proof).proved


def test_no_proof_is_offered_for_a_false_or_malformed_claim():
    for claim in ("hechrachi(חסד) = 73", "permutation(ענג, חסד)", "exists k in 0..20, wheel(אב, offset=k) = תש",
                  "hechrachi(72) = 1", 'occurs(ענג, torah("Genesis"))'):
        assert prover.find_proof(language.parse_proposition(claim)) is None
    search = prover.solve("hechrachi(חסד) = 73")
    assert search.found == [] and "the left side is 72" in search.notes[0]


def test_a_witness_reaches_where_deciding_gives_up():
    claim = "permutation(אבגדהוזחטי, יטחזוהדגבא)"  # ten letters: 3,628,800 orderings
    assert kabbalah.prove(claim).problem == "not well formed"  # too much work to decide
    (found,) = prover.solve(claim).found
    assert found.certificate.proved and checked_again(found)


# -- filling holes -----------------------------------------------------------------

def test_a_word_is_found_by_its_value():
    search = prover.solve('hechrachi(?x) = 248 and occurs(?x, torah("Torah"))', limit=30)
    tool = kabbalah.run("gematria_find", ref="Torah", value=248).data
    assert search.total == len(search.found) == tool["distinct"] == 20 and search.complete
    assert search.found[0].filled == {"?x": "אברהם"}  # the most frequent first
    assert "116 occurrences, first at Genesis 17:5 word 9" in search.found[0].notes[0]
    assert all(f.certificate.proved and checked_again(f) for f in search.found)
    assert "12,829 distinct words of Torah" in search.notes[0]


def test_a_smaller_pool_can_be_named():
    search = prover.solve('hechrachi(?x) = 248 and occurs(?x, torah("Genesis 17"))')
    assert [f.filled["?x"] for f in search.found] == ["אברהם"]
    assert [f.filled["?x"] for f in prover.solve("permutation(ענג, ?x)", pool="Leviticus 13").found] == ["נגע"]


@pytest.mark.parametrize("goal, filled", [
    ("atbash(?x) = מצפץ", {"?x": "יהוה"}),                      # run backwards
    ("avgad(atbash(?x)) = שגת", {"?x": "גשב"}),                # two steps backwards
    ("achas_beta(?x, shift=2) = אחס", {"?x": "חסא"}),
    ("rearrange(?x, order=[2, 3, 1]) = נגע", {"?x": "ענג"}),
    ("hechrachi(אברהם) = ?n", {"?n": "248"}),                   # directly
    ('?t = initials("אל מלך נאמן")', {"?t": "אמן"}),
    ("wheel(אב, offset=?k) = תש", {"?k": "21"}),                # by trying
    ("shemi(יהוה, milui=?m) = 72", {"?m": "yod"}),
    ("substitute(אב, table=?t) = לם", {"?t": "albam"}),
    ("rearrange(ענג, order=?o) = נגע", {"?o": "[2, 3, 1]"}),    # computed
    ("vocalize(אב, vowels=?p) = vocalize(אב, vowels=[hiriq, qamats])", {"?p": "[hiriq, qamats]"}),
    ("?f(יהוה) = מצפץ", {"?f": "atbash"}),                      # which move?
    ("?f(חסד) = 75", {"?f": "musafi"}),
    ("?f(יהוה) = 72", {"?f": "shemi(milui=yod)"}),
])
def test_each_kind_of_hole(goal, filled):
    search = prover.solve(goal)
    assert search.found and search.found[0].filled == filled
    assert all(f.certificate.proved and checked_again(f) for f in search.found)


def test_two_holes_and_two_steps():
    both = prover.solve("?f(ענג) = ?f(נגע) and ?f(ענג) = 123")
    assert "hechrachi" in [f.filled["?f"] for f in both.found]
    chain = prover.solve("?g(?f(ענג)) = 216", limit=50)
    assert "hechrachi(atbash(ענג)) = 216" in statements(chain)
    pair = prover.solve('mishkal(?x, ?y) and occurs(?x, torah("Genesis 1:1")) and occurs(?y, torah("Genesis 1:2"))')
    assert pair.found and all(f.certificate.proved for f in pair.found)


def test_letters_at_equal_intervals():
    search = prover.solve('skip(torah("Genesis"), start=?s, step=?d, count=4) = תורה', limit=500)
    assert {"?s": "6", "?d": "50"} in [f.filled for f in search.found]
    assert all(f.certificate.proved for f in search.found[:20])
    fixed = prover.solve('skip(torah("Genesis"), start=6, step=?d, count=4) = תורה')
    assert [f.filled["?d"] for f in fixed.found] == ["50", "133"]


def test_goals_the_prover_cannot_attack_are_refused_plainly():
    with pytest.raises(prover.Unsolvable, match="cannot search for rows="):
        prover.solve("substitute(אב, rows=?r) = בא")
    with pytest.raises(prover.Unsolvable, match="two different ways"):
        prover.solve("?f(אב) = ?f")
    with pytest.raises(prover.Unsolvable, match="unknown function"):
        prover.solve("?f(אב, shift=?k) = בג")


def test_holes_are_only_for_the_prover():
    with pytest.raises(language.ParseError, match="is a hole"):
        kabbalah.prove("hechrachi(?x) = 248")
    with pytest.raises(language.ParseError, match="is a hole"):
        kabbalah.check_source("theorem t : hechrachi(?x) = 248")
    hole = language.parse_goal("hechrachi(?x) = 248")
    assert kernel.check_theorem(kernel.Theorem("t", hole)).problem == "not well formed"  # the kernel itself refuses


# -- chains ------------------------------------------------------------------------

def test_the_cheapest_link_comes_first():
    search = prover.link("ענג", "נגע")
    first = search.found[0]
    assert (first.statement, first.proof, first.cost) == ("permutation(ענג, נגע)", "witness([2, 3, 1], decide)", 1)
    assert [f.cost for f in search.found] == sorted(f.cost for f in search.found)
    assert all(f.certificate.proved and checked_again(f) for f in search.found)
    assert "texts reached in at most 2 moves" in search.notes[0]


def test_base_rates_are_real_counts():
    first = prover.link("אברהם", "במדבר").found[0]
    assert (first.statement, first.cost, first.shared_by, first.pool_size) == ("mishkal(אברהם, במדבר)", 3, 20, 12829)
    assert first.shared_by == kabbalah.run("gematria_find", ref="Torah", like="אברהם").data["distinct"]
    number = prover.link("אברהם", "248", depth=1).found[0]
    assert (number.statement, number.shared_by) == ("hechrachi(אברהם) = 248", 20)
    assert "common" in prover.base_rate(prover.link("שלום", "משה").found[0])
    assert "common" not in prover.base_rate(first)
    assert prover.link("יהוה", "מצפץ").found[0].shared_by == 0  # מצפץ is not a word of the Torah


def test_links_through_moves():
    assert prover.link("יהוה", "מצפץ").found[0].statement == "atbash(יהוה) = מצפץ"
    assert "hechrachi(atbash(ענג)) = hechrachi(גבורה)" in statements(prover.link("ענג", "גבורה"))
    assert prover.link('"אל מלך נאמן"', "אמן", depth=1).found[0].statement == 'initials("אל מלך נאמן") = אמן'
    assert prover.link("חיים", "חכם", depth=0).found[0].statement == "hechrachi(חיים) = hechrachi(חכם)"
    assert prover.link('torah("Genesis 1:1")', "2701", depth=0).found[0].statement == 'hechrachi(torah("Genesis 1:1")) = 2701'


def test_search_can_be_narrowed():
    assert prover.link("ענג", "גבורה", families=("temurah",)).found == []  # no reckoning allowed, so no link
    only_tzeruf = prover.link("ענג", "נגע", families=("tzeruf",))
    assert statements(only_tzeruf) == ["permutation(ענג, נגע)"]
    rare = prover.link("ענג", "גבורה", max_shared=50)
    assert rare.found and all(f.shared_by <= 50 for f in rare.found)
    assert len(prover.link("ענג", "גבורה", depth=1).found) <= len(prover.link("ענג", "גבורה", depth=2, limit=99).found)
    for bad in ({"depth": 4}, {"families": ("alchemy",)}):
        with pytest.raises(prover.Unsolvable):
            prover.link("ענג", "נגע", **bad)
    with pytest.raises(prover.Unsolvable):
        prover.link("5", "נגע")


def test_reversals_do_not_repeat_a_link():
    found = statements(prover.link("אברהם", "במדבר", limit=50))
    assert "mishkal(אברהם, במדבר)" in found and "mishkal(reverse(אברהם), במדבר)" not in found
    assert "musafi(אברהם) = musafi(במדבר)" not in found  # follows from the mishkal


# -- what the prover knows about the moves -------------------------------------------

def test_every_move_is_a_real_kernel_operation():
    ctx, sample = searching(), kernel.Text((("בראשית", "ברא", "אלהים"), ("את", "השמים")))
    for move in moves.text_moves() + moves.reckonings():
        assert move.function in kernel.DEFINITIONS and move.apply(ctx, sample) is not None, move.label
        assert kabbalah.evaluate(kernel.show(move.term(kernel.Literal(sample))))[0] == move.apply(ctx, sample)
    labels = [m.label for m in moves.text_moves()]
    assert len(labels) == len(set(labels))


def test_moves_said_to_be_undoable_really_are():
    ctx = searching()
    words = [w for w in pool("Genesis 1-3").words]
    for move in moves.text_moves():
        back = moves.inverse(move.function, dict(move.options))
        if back is None:
            assert move.function in ("milui", "initials", "finals", "interiors", "verse_initials", "verse_finals", "join")
            continue
        undo = moves.Move(back[0], tuple(back[1].items()))
        for word in words:
            assert undo.apply(ctx, move.apply(ctx, word)) == word, (move.label, str(word))
    assert moves.inverse("rearrange", {"order": (2, 3, 1)}) == ("rearrange", {"order": (3, 1, 2)})


# -- the outer faces -----------------------------------------------------------------

def test_what_is_found_can_be_saved_and_checked_independently(tmp_path, capsys):
    out = tmp_path / "found.kab"
    assert cli.main(["link", "ענג", "נגע", "--limit", "5", "--out", str(out)]) == 0
    saved = kabbalah.check_file(out)
    assert len(saved) == 5 and all(c.proved for c in saved) and saved[0].statement == "permutation(ענג, נגע)"
    assert cli.main(["check", str(out)]) == 0
    assert cli.main(["solve", 'hechrachi(?x) = 248 and occurs(?x, torah("Torah"))', "--limit", "3", "--out", str(out)]) == 0
    assert [c.proved for c in kabbalah.check_file(out)] == [True, True, True]
    assert cli.main(["solve", "?f(יהוה) = מצפץ", "--explain"]) == 0
    assert cli.main(["solve", "hechrachi(חסד) = 73"]) == 1
    assert cli.main(["solve", "substitute(אב, rows=?r) = בא"]) == 1
    assert cli.main(["link", "ענג", "גבורה", "--families", "temurah"]) == 1
    assert cli.main(["link", "אברהם", "248", "--depth", "1", "--json"]) == 0
    assert "checked by the kernel" in capsys.readouterr().out


def test_agent_can_search():
    names = [d["name"] for d in agent.tool_definitions()]
    assert {"prover_solve", "prover_link"} <= set(names)
    solved = agent.handle("prover_solve", {"goal": "?f(יהוה) = מצפץ"})
    assert solved["found"][0]["filled"] == {"?f": "atbash"} and solved["found"][0]["proved"]
    linked = agent.handle("prover_link", {"source": "אברהם", "target": "במדבר", "limit": 2})
    assert linked["found"][0]["shared_by"] == 20 and linked["found"][0]["cost"] == 3
    assert json.dumps(linked, ensure_ascii=False)
    assert "error" in agent.handle("prover_solve", {"goal": "substitute(אב, rows=?r) = בא"})
    assert kabbalah.solve("atbash(?x) = מצפץ").found[0].filled == {"?x": "יהוה"}
    assert kabbalah.link("ענג", "נגע").found[0].cost == 1
