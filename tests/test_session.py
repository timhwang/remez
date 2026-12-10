"""Sessions: every step is logged, traceable to its source, and replayable."""
import json

import pytest

import kabbalah
from kabbalah import agent, cli
from kabbalah.session import Session, SessionError


@pytest.fixture
def session(tmp_path):
    return Session.create("Name of 72", purpose="derive the triplets", actor="tester", root=tmp_path)


def test_steps_are_logged_with_input_parameters_and_output(session):
    first = session.run("temurah_shem_72", note="three verses of 72 letters")
    second = session.run("gematria_hechrachi", from_step=first.seq, scope="word")
    entries = session.entries()
    assert [e["type"] for e in entries] == ["init", "step", "step"]
    assert entries[1]["input"]["ref"] == "Exodus 14:19-21" and entries[1]["note"] == "three verses of 72 letters"
    assert entries[2]["input"] == {"source": "step", "step": 1, "sha256": entries[1]["output"]["sha256"],
                                   "verses": 1, "words": 72, "letters": 216}
    assert entries[2]["params"] == {"scope": "word", "sofit": False}  # defaults are written out
    assert session.output(first.seq).passage.words[0] == "והו"
    assert session.output(second.seq).data["results"][0]["value"] == 17


def test_final_output_traces_back_to_the_source(session):
    done = session.pipeline(["temurah_atbash", "notarikon_initials", "gematria_hechrachi"], ref="Genesis 1:1")
    session.note("the initials under Atbash", step=done[1].seq)
    final = session.finalize("a worked chain", step=done[-1].seq)
    assert final["lineage"] == [1, 2, 3]
    assert [e["tool"] for e in session.lineage(3)] == ["temurah_atbash", "notarikon_initials", "gematria_hechrachi"]
    assert session.lineage(3)[0]["input"]["ref"] == "Genesis 1:1"
    assert session.info["status"] == "closed"
    with pytest.raises(SessionError):
        session.run("torah_read", ref="Genesis 1:1")
    report = session.report()
    assert "Genesis 1:1 → 1 `temurah_atbash` → 2 `notarikon_initials` → 3 `gematria_hechrachi`" in report


def test_verify_replays_the_session(session):
    session.run("temurah_albam", text="אב")
    session.run("tzeruf_permutations", from_step=1)
    session.run("temurah_gates_231", gap=1)
    session.run("gematria_hechrachi", from_step=1)  # whole-passage scope, fed by a step
    session.run("gematria_shemi", ref="Genesis 1:1", scope="verse")
    assert session.verify() == {"session": session.id, "ok": True, "entries": 6, "steps_replayed": 5, "problems": []}


def test_verify_detects_an_edited_log(session):
    session.run("temurah_atbash", text="יהוה")
    lines = session.log_path.read_text(encoding="utf-8").splitlines()
    entry = json.loads(lines[1])
    entry["params"]["final_forms"] = False
    session.log_path.write_text("\n".join([lines[0], json.dumps(entry, ensure_ascii=False)]) + "\n", encoding="utf-8")
    problems = session.verify()["problems"]
    assert any("edited after logging" in p for p in problems)
    assert any("different output" in p for p in problems)


def test_verify_detects_a_changed_output_file(session):
    step = session.run("temurah_atbash", text="יהוה")
    (session.directory / step.entry["output"]["file"]).write_text("\tשקר\n", encoding="utf-8")
    assert any("stored output" in p for p in session.verify()["problems"])


def test_data_cannot_feed_a_text_tool(session):
    session.run("gematria_hechrachi", text="חסד")
    with pytest.raises(SessionError):
        session.run("temurah_atbash", from_step=1)


def test_agent_interface(session):
    definitions = agent.tool_definitions()
    names = [d["name"] for d in definitions]
    assert len(names) == len(set(names)) and "temurah_atbash" in names and "session_finalize" in names
    assert all(set(d) == {"name", "description", "input_schema"} for d in definitions)
    assert all(len(d["name"]) <= 64 and d["name"].replace("_", "").isalnum() for d in definitions)

    first = agent.handle("temurah_atbash", {"text": "יהוה", "note": "pilot"}, session=session)
    assert first["step"] == 1 and first["text"] == "מצפץ"
    second = agent.handle("gematria_hechrachi", {"from_step": 1}, session=session)
    assert second["data"]["results"][0]["value"] == 300
    assert "error" in agent.handle("temurah_atbash", {"shift": 2, "text": "א"}, session=session)
    assert "error" in agent.handle("no_such_tool", {})
    assert agent.handle("session_log", {}, session=session)["entries"][0]["tool"] == "temurah_atbash"
    assert agent.handle("session_finalize", {"conclusion": "done"}, session=session)["lineage"] == [1, 2]
    assert agent.handle("temurah_atbash", {"text": "יהוה"})["text"] == "מצפץ"  # works without a session too


def test_large_results_are_shortened_for_the_agent_but_stored_whole(session):
    reply = agent.handle("gematria_hechrachi", {"ref": "Genesis", "scope": "word"}, session=session, max_rows=5)
    assert len(reply["data"]["results"]) == 6 and "more" in reply["data"]["results"][-1]
    assert len(session.output(1).data["results"]) == 20613


def test_command_line(tmp_path, capsys):
    base = ["--sessions", str(tmp_path)]
    assert cli.main(base + ["session", "new", "pilot"]) == 0
    assert cli.main(base + ["run", "temurah_atbash", "--text", "יהוה", "--note", "first"]) == 0
    assert cli.main(base + ["pipe", "--from", "1", "temurah_reverse", "gematria_hechrachi scope=word"]) == 0
    assert cli.main(base + ["call", "tzeruf_is_permutation", '{"a": "ענג", "b": "נגע"}']) == 0
    assert cli.main(base + ["session", "finalize", "--conclusion", "ok"]) == 0
    (session,) = Session.all(tmp_path)
    assert [e["type"] for e in session.entries()] == ["init", "step", "step", "step", "step", "final"]
    assert cli.main(base + ["session", "verify", session.id]) == 0
    assert cli.main(base + ["run", "temurah_atbash", "--text", "יהוה"]) == 0  # no active session: runs unlogged
    assert len(session.entries()) == 6
    assert cli.main(base + ["run", "temurah_atbash"]) == 1  # no text given
    assert "מצפץ" in capsys.readouterr().out


def test_pipe_reads_a_json_recipe(tmp_path, capsys):
    base = ["--sessions", str(tmp_path / "sessions")]
    recipe = tmp_path / "recipe.json"
    recipe.write_text(json.dumps({"ref": "Genesis 1:1-2", "note": "from the file", "steps": [
        "temurah_atbash",
        {"tool": "notarikon_initials", "params": {"per": "verse"}, "note": "its own note"},
        {"tool": "gematria_hechrachi", "params": {"scope": "verse"}}]}), encoding="utf-8")
    assert cli.main(base + ["session", "new", "recipe"]) == 0
    assert cli.main(base + ["pipe", "--file", str(recipe)]) == 0
    assert cli.main(base + ["pipe", "--file", str(recipe), "--ref", "Exodus 1:1", "gematria_find value=1"]) == 1
    (session,) = Session.all(tmp_path / "sessions")
    steps = [e for e in session.entries() if e["type"] == "step"]
    assert [e["tool"] for e in steps] == ["temurah_atbash", "notarikon_initials", "gematria_hechrachi"]
    assert [e["note"] for e in steps] == ["from the file", "its own note", "from the file"]
    assert steps[0]["input"]["ref"] == "Genesis 1:1-2" and steps[2]["input"]["step"] == 2

    bare = tmp_path / "bare.json"  # just a list; the text comes from the command line
    bare.write_text('["temurah_albam", "temurah_albam"]', encoding="utf-8")
    assert cli.main(base + ["pipe", "-f", str(bare), "--text", "אב", "--no-log"]) == 0
    assert capsys.readouterr().out.strip().endswith("אב")

    bad = tmp_path / "bad.json"
    bad.write_text('{"steps": [{"tool": "temurah_atbash", "parms": {}}]}', encoding="utf-8")
    assert cli.main(base + ["pipe", "-f", str(bad), "--text", "אב"]) == 1
    typo = tmp_path / "typo.json"  # a mistake in a later step must not leave earlier steps logged
    typo.write_text('["temurah_atbash", {"tool": "gematria_hechrachi", "params": {"scop": "word"}}]', encoding="utf-8")
    assert cli.main(base + ["pipe", "-f", str(typo), "--text", "אב"]) == 1
    assert len([e for e in session.entries() if e["type"] == "step"]) == 3
