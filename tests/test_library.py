"""Shared libraries: the rules an entry keeps, judging a submission, the signed manifest, syncing, citing."""
import json
import pathlib
import shutil
import subprocess

import pytest

import remez
from remez import cli, library
from remez.library import Library, LibraryError

DELIGHT = '-- Title: Delight rearranged\n-- Passage: Leviticus 13:9\n\ntheorem delight : permutation(ענג, נגע)\nby witness([2, 3, 1])\n'
MERCY = "-- Mercy is seventy-two\n-- a note that stays\n\ntheorem mercy : hechrachi(חסד) = 72\n"
needs_ssh = pytest.mark.skipif(shutil.which("ssh-keygen") is None or shutil.which("git") is None,
                               reason="needs ssh-keygen and git")


def git(folder, *arguments):
    return subprocess.run(["git", "-c", "user.name=test", "-c", "user.email=test@example.com", *arguments], cwd=folder,
                          check=True, capture_output=True, text=True).stdout


def a_library(root: pathlib.Path) -> pathlib.Path:
    """A tidy library of two entries, the second citing the first."""
    library.prepare(DELIGHT, root, 1, exegesis="Delight and affliction share their letters.")
    library.prepare('import "masorah/0001-delight-rearranged"\n\ntheorem again : permutation(ענג, נגע)\n'
                    "by delight_rearranged.delight\n", root, 2, title="Delight, cited", library="masorah")
    (root / "README.md").write_text("a library\n")
    return root


def with_submission(tmp_path, change) -> tuple[pathlib.Path, pathlib.Path]:
    base = a_library(tmp_path / "base")
    head = tmp_path / "head"
    shutil.copytree(base, head)
    change(head)
    return base, head


@pytest.fixture
def key(tmp_path):
    path = tmp_path / "keys" / "signing"
    path.parent.mkdir()
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "test", "-f", str(path)], check=True)
    return path, path.with_suffix(".pub").read_text()

# -- numbering and labelling -----------------------------------------------------------------------

def test_an_entry_is_numbered_and_labelled_from_its_title(tmp_path):
    entry = library.prepare(DELIGHT, tmp_path, 7)
    assert entry.kab.name == "0007-delight-rearranged.kab" and entry.md is None and entry.stem == "0007-delight-rearranged"
    assert entry.kab.read_text() == DELIGHT  # already in the library's form: left as it is
    assert library.header(DELIGHT) == {"title": "Delight rearranged", "passage": "Leviticus 13:9"}
    # a first comment serves as the title, and other comments are kept
    entry = library.prepare(MERCY, tmp_path, 8, passage="Exodus 34:6", exegesis="Why it matters.\n\n")
    assert entry.kab.name == "0008-mercy-is-seventy-two.kab" and entry.md.name == "0008-mercy-is-seventy-two.md"
    assert entry.kab.read_text() == ("-- Title: Mercy is seventy-two\n-- Passage: Exodus 34:6\n-- a note that stays\n\n"
                                     "theorem mercy : hechrachi(חסד) = 72\n")
    assert entry.md.read_text() == "Why it matters.\n"
    # a title given outright wins, and is tidied into a label
    assert library.prepare(MERCY, tmp_path, 9, title="  Ḥesed: 'mercy' = 72!  ").kab.name == "0009-esed-mercy-72.kab"
    assert library.slug("Israel rearranged: 'a head to me' and 'song of God'") == "israel-rearranged-a-head-to-me-and-song-of-god"
    with pytest.raises(LibraryError, match="needs a title"):
        library.prepare("theorem t : 1 = 1\n", tmp_path, 10)
    with pytest.raises(LibraryError, match="English words"):
        library.prepare("theorem t : 1 = 1\n", tmp_path, 10, title="חסד")
    assert [e.number for e in library.entries(tmp_path)] == [7, 8, 9]


def test_imports_are_rewritten_to_the_form_used_inside_the_library(tmp_path):
    root = a_library(tmp_path)
    text = (root / "theorems" / "0002-delight-cited.kab").read_text()
    assert 'import "0001-delight-rearranged"\n' in text and "masorah/" not in text
    assert library.problems(root) == []
    assert all(c.proved for c in remez.check_file(root / "theorems" / "0002-delight-cited.kab"))


def test_a_numbered_entry_is_cited_by_its_label(tmp_path):
    root = a_library(tmp_path)
    (certificate,) = remez.check_file(root / "theorems" / "0002-delight-cited.kab")
    assert certificate.uses == ["delight_rearranged.delight"]
    aside = tmp_path / "aside.kab"
    aside.write_text('import "theorems/0001-delight-rearranged" as d\ntheorem t : permutation(ענג, נגע) by d.delight\n')
    assert remez.check_file(aside)[0].proved  # 'as' still names it otherwise

# -- the rules a library keeps ------------------------------------------------------------------------

def test_what_makes_a_library_untidy(tmp_path):
    root = a_library(tmp_path)
    folder = root / "theorems"
    (folder / "notes.txt").write_text("x")
    (folder / "0003-Bad_Name.kab").write_text(DELIGHT)
    (folder / "0001-another.kab").write_text("-- Title: Another\ntheorem t : 1 = 1\n")
    (folder / "0004-orphan.md").write_text("no theorem file")
    (folder / "0005-untitled.kab").write_text("theorem t : 1 = 1\n")
    (folder / "0006-wrong-label.kab").write_text("-- Title: Something else\ntheorem t : 1 = 1\n")
    (folder / "0007-reaches-out.kab").write_text('-- Title: Reaches out\nimport "../README.md" as r\nimport "0099-nowhere"\n'
                                                 "theorem t : 1 = 1\n")
    (folder / "0008-broken.kab").write_text("-- Title: Broken\ntheorem t : 1 = \n")
    (folder / "sub").mkdir()
    wrong = "\n".join(library.problems(root))
    for expected in ["notes.txt: files are named NNNN-label.kab", "0003-Bad_Name.kab: files are named",
                     "0001-delight-rearranged.kab: the number 0001 is already used by 0001-another.kab",
                     "0004-orphan.md: an exegesis needs its theorem file beside it, 0004-orphan.kab",
                     "0005-untitled.kab: the file must open with a line of the form  -- Title:",
                     "0006-wrong-label.kab: the label does not match the title; with this title the file is "
                     "0006-something-else.kab",
                     '0007-reaches-out.kab: line 2: import "../README.md" does not name an entry',
                     '0007-reaches-out.kab: line 3: import "0099-nowhere" does not name an entry',
                     "0008-broken.kab: line ", "sub: only ordinary files belong here"]:
        assert expected in wrong, expected
    assert library.problems(tmp_path / "nothing") == []  # a library with no entries yet is tidy

# -- judging a submission ---------------------------------------------------------------------------------

def test_a_clean_submission(tmp_path):
    base, head = with_submission(tmp_path, lambda head: library.prepare(MERCY, head, 3, exegesis="Why."))
    report = library.check_submission(base, head)
    assert report["problems"] == [] and report["entry"] == "theorems/0003-mercy-is-seventy-two.kab"
    assert [c.name for c in report["certificates"]] == ["mercy"] and report["certificates"][0].proved
    # one that cites an entry already in the library
    cites = ('import "0001-delight-rearranged"\ntheorem t : permutation(ענג, נגע) and hechrachi(ענג) = 123\n'
             'by split(delight_rearranged.delight, decide)\n')
    base, head = with_submission(tmp_path / "b", lambda head: library.prepare(cites, head, 3, title="Cited again"))
    assert library.check_submission(base, head)["problems"] == []


@pytest.mark.parametrize("change, expected", [
    (lambda head: library.prepare(MERCY, head, 4), "the number must be the next one in the library, 0003; the file should "
                                                   "be 0003-mercy-is-seventy-two.kab"),
    (lambda head: library.prepare("theorem wrong : hechrachi(חסד) = 73\n", head, 3, title="A false sum"),
     "the theorem wrong is not proved (false)"),
    (lambda head: library.prepare("theorem t : 1 = \n", head, 3, title="Broken"), "0003-broken.kab: line"),
    (lambda head: library.prepare("-- only a comment\n", head, 3, title="Empty"), "the file states no theorems"),
    (lambda head: (library.prepare(MERCY, head, 3), library.prepare(DELIGHT, head, 4)),
     "a submission adds exactly one theorem file; this one adds 2"),
    (lambda head: None, "a submission adds exactly one theorem file; this one adds 0"),
    (lambda head: (library.prepare(MERCY, head, 3), (head / "theorems" / "0001-delight-rearranged.kab").write_text(MERCY)),
     "0001-delight-rearranged.kab: changed. An entry is not changed once it is in the library."),
    (lambda head: (library.prepare(MERCY, head, 3), (head / "theorems" / "0001-delight-rearranged.md").unlink()),
     "0001-delight-rearranged.md: removed. A submission adds one entry and removes nothing."),
    (lambda head: (library.prepare(MERCY, head, 3), (head / "README.md").write_text("mine now")),
     "README.md: changed. A submission changes nothing outside theorems/."),
    (lambda head: (library.prepare(MERCY, head, 3), (head / ".github" / "workflows").mkdir(parents=True),
                   (head / ".github" / "workflows" / "sign.yml").write_text("on: push")),
     ".github/workflows/sign.yml: added outside theorems/"),
    (lambda head: (library.prepare(MERCY, head, 3), (head / "theorems" / "0003-other.md").write_text("x")),
     "0003-other.md: the only file that may come with 0003-mercy-is-seventy-two.kab is its exegesis"),
    (lambda head: (library.prepare(MERCY, head, 3), (head / "theorems" / "0003-mercy-is-seventy-two.md").symlink_to("/etc/hosts")),
     "only ordinary files belong here, not folders or links"),
])
def test_what_a_submission_may_not_do(tmp_path, change, expected):
    base, head = with_submission(tmp_path, change)
    report = library.check_submission(base, head)
    assert expected in "\n".join(report["problems"]), report["problems"]


AGAIN = "theorem again : hechrachi(ענג) = 123\n"  # true, and not something the test library holds


def test_entries_are_numbered_in_the_order_they_are_accepted(tmp_path):
    assert library.next_number(tmp_path / "empty") == 1  # the first entry of a new library
    base = a_library(tmp_path / "base")
    assert library.next_number(base) == 3
    # two submissions wait at once, and both take the next number
    mine, yours = tmp_path / "mine", tmp_path / "yours"
    shutil.copytree(base, mine)
    shutil.copytree(base, yours)
    library.prepare(MERCY, mine, library.next_number(mine))
    library.prepare(AGAIN, yours, library.next_number(yours), title="Delight again")
    assert library.check_submission(base, mine)["problems"] == [] == library.check_submission(base, yours)["problems"]
    # mine is accepted first. Checked again against the library as it now stands, yours has lost its number
    after = tmp_path / "after"
    shutil.copytree(mine, after)
    shutil.copy(yours / "theorems" / "0003-delight-again.kab", after / "theorems")
    said = "\n".join(library.check_submission(mine, after)["problems"])
    assert "0003-delight-again.kab: the number must be the next one in the library, 0004" in said
    assert "If another entry was accepted while this one was waiting, submit it again." in said
    # sent again with the next number, it is clean, and nothing is skipped
    again = tmp_path / "again"
    shutil.copytree(mine, again)
    library.prepare(AGAIN, again, library.next_number(again), title="Delight again")
    assert library.check_submission(mine, again)["problems"] == []
    assert [entry.number for entry in library.entries(again)] == [1, 2, 3, 4]


def test_a_theorem_the_library_already_holds_is_refused(tmp_path):
    base = a_library(tmp_path / "base")
    library.prepare(MERCY, base, 3)  # a third entry, so that the library holds two different things
    held = library.holdings(base)
    assert held == {"permutation(ענג, נגע)": "0001-delight-rearranged", "hechrachi(חסד) = 72": "0003-mercy-is-seventy-two"}
    # the parts of a statement are what "and" joins, written the kernel's way, whatever the spacing or the order
    assert library.parts("hechrachi( חסד )=72  and  permutation(ענג,נגע)") == ["hechrachi(חסד) = 72", "permutation(ענג, נגע)"]
    assert library.already("permutation(ענג,נגע)", held) == ["0001-delight-rearranged"]
    assert library.already("permutation(ענג, נגע) and hechrachi(ענג) = 123", held) == []  # one part of it is new
    assert library.already("hechrachi(ענג) = 123", held) == [] and library.already("permutation(ענג, נגע)", {}) == []

    def judged(source, title):
        root = tmp_path / title.replace(" ", "-")
        head = root / "head"
        shutil.copytree(base, head)
        library.prepare(source, head, library.next_number(head), title=title)
        return library.check_submission(base, head)

    # the same theorem under another name, another title and another proof: refused, and nothing is run
    report = judged("theorem pleasure : permutation(ענג,נגע)\nby witness([2, 3, 1], decide)\n", "Pleasure and plague")
    assert report["certificates"] == [] and len(report["problems"]) == 1
    assert ("0004-pleasure-and-plague.kab: the theorem pleasure is already in the library: every part of it is proved "
            "in 0001-delight-rearranged. Cite that entry instead of proving it again") in report["problems"][0]
    # a theorem that only gathers what two entries already hold is a repeat as well, and both are named
    report = judged("theorem both : hechrachi(חסד) = 72 and permutation(ענג, נגע)\n", "Both at once")
    assert "every part of it is proved in 0003-mercy-is-seventy-two, 0001-delight-rearranged" in report["problems"][0]
    # one that goes further is clean, and so is one that says something else about the same words
    assert judged(f"theorem further : permutation(ענג, נגע) and hechrachi(ענג) = 123\n", "Further")["problems"] == []
    assert judged("theorem value : hechrachi(ענג) = 123\n", "Its value")["problems"] == []
    # of several theorems in one file, the repeat is the one named
    report = judged("theorem fresh : hechrachi(ענג) = 123\ntheorem stale : permutation(ענג, נגע)\n", "Two theorems")
    assert len(report["problems"]) == 1 and "the theorem stale is already in the library" in report["problems"][0]
    # a file that makes its own definitions is not compared: its words may not mean what the library's do
    assert library._repeats(tmp_path / "missing.kab", held) == []


def test_two_submissions_of_one_theorem_cannot_both_get_in(tmp_path):
    base = a_library(tmp_path / "base")
    mine, yours = tmp_path / "mine", tmp_path / "yours"
    shutil.copytree(base, mine)
    shutil.copytree(base, yours)
    library.prepare(MERCY, mine, 3)
    library.prepare("theorem kindness : hechrachi(חסד) = 72\n", yours, 3, title="Kindness")
    assert library.check_submission(base, mine)["problems"] == [] == library.check_submission(base, yours)["problems"]
    # mine is accepted; yours, sent again with the next number, is checked against the library as it now stands
    after = tmp_path / "after"
    shutil.copytree(mine, after)
    library.prepare("theorem kindness : hechrachi(חסד) = 72\n", after, 4, title="Kindness")
    said = "\n".join(library.check_submission(mine, after)["problems"])
    assert "the theorem kindness is already in the library: every part of it is proved in 0003-mercy-is-seventy-two" in said


def test_a_submission_cannot_cite_what_is_outside_the_library(tmp_path):
    (tmp_path / "secret.kab").write_text("theorem s : 1 = 1\n")
    reaching = 'import "../../secret" as s\ntheorem t : 1 = 1 by s.s\n'

    def change(head):
        entry = library.prepare(reaching, head, 3, title="Reaching")
        entry.kab.write_text(entry.kab.read_text().replace('"secret"', '"../../secret"'))  # put back by hand
    base, head = with_submission(tmp_path, change)
    report = library.check_submission(base, head)
    assert 'import "../../secret" does not name an entry' in "\n".join(report["problems"])
    assert report["certificates"] == []  # nothing was run

# -- the manifest and its signature ----------------------------------------------------------------------------

def test_the_manifest_says_what_was_proved(tmp_path):
    root = a_library(tmp_path)
    manifest, wrong = library.build_manifest(root, "masorah", commit="abc123")
    assert wrong == [] and (manifest["entries"], manifest["theorems"], manifest["commit"]) == (2, 2, "abc123")
    assert manifest["checked_by"] == {"remez": remez.__version__, "kernel": remez.kernel.VERSION}
    assert [b["book"] for b in manifest["text"]["books"]][0] == "Genesis" and len(manifest["text"]["books"][0]["sha256"]) == 64
    first, second = manifest["contents"]
    assert (first["id"], first["file"], first["title"], first["passage"]) == \
        ("0001", "theorems/0001-delight-rearranged.kab", "Delight rearranged", "Leviticus 13:9")
    assert first["exegesis"]["file"] == "theorems/0001-delight-rearranged.md" and first["exegesis"]["checked"] is False
    assert first["theorems"][0]["statement"] == "permutation(ענג, נגע)" and first["theorems"][0]["proved"]
    assert second["imports"] == ["0001-delight-rearranged"] and second["theorems"][0]["cites"] == ["delight_rearranged.delight"]
    assert second["exegesis"] is None
    page = library.index(manifest)
    assert "## 0001. Delight rearranged" in page and "- `delight`: `permutation(ענג, נגע)`" in page
    assert 'To cite it: `import "masorah/0002-delight-cited"`' in page and "[exegesis](theorems/0001-delight-rearranged.md)" in page
    assert [e["id"] for e in library.search(manifest, "ענג")] == ["0001", "0002"]
    assert [e["id"] for e in library.search(manifest, "leviticus")] == ["0001"] and library.search(manifest, "nothing") == []
    # a library with a theorem that does not hold is not fit to sign
    (root / "theorems" / "0003-false.kab").write_text("-- Title: False\ntheorem f : 1 = 2\n")
    assert "0003-false.kab: the theorem f is not proved (false)" in "\n".join(library.build_manifest(root, "masorah")[1])


@needs_ssh
def test_signing_and_verifying(tmp_path, key):
    private, public = key
    root = a_library(tmp_path / "library")
    manifest, _ = library.build_manifest(root, "masorah")
    (root / library.MANIFEST).write_text(library.manifest_text(manifest))
    with pytest.raises(LibraryError, match="has no signed manifest"):
        library.verify(root, public)
    assert library.sign(root / library.MANIFEST, private).name == "MANIFEST.json.sig"
    assert library.verify(root, public)["entries"] == 2
    assert library.verify(root, f"masorah {public.strip()} a comment")["entries"] == 2  # the key, however it is written

    other = tmp_path / "other"
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(other)], check=True)
    with pytest.raises(LibraryError, match="not valid for this library's key"):
        library.verify(root, other.with_suffix(".pub").read_text())
    with pytest.raises(LibraryError, match="not a public key"):
        library.verify(root, "nonsense")

    entry = root / "theorems" / "0001-delight-rearranged.kab"
    entry.write_text(entry.read_text() + "-- altered\n")
    with pytest.raises(LibraryError, match="0001-delight-rearranged.kab does not match the signed manifest"):
        library.verify(root, public)
    entry.write_text(DELIGHT)
    (root / "theorems" / "0009-slipped-in.kab").write_text("-- Title: Slipped in\ntheorem t : 1 = 1\n")
    with pytest.raises(LibraryError, match="0009-slipped-in.kab is not in the signed manifest"):
        library.verify(root, public)
    (root / "theorems" / "0009-slipped-in.kab").unlink()
    (root / "theorems" / "0001-delight-rearranged.md").unlink()
    with pytest.raises(LibraryError, match="is listed in the signed manifest but is missing"):
        library.verify(root, public)
    library.prepare(DELIGHT, root, 1, exegesis="Delight and affliction share their letters.")
    assert library.verify(root, public)
    (root / library.MANIFEST).write_text(library.manifest_text({**manifest, "theorems": 99}))
    with pytest.raises(LibraryError, match="not valid for this library's key"):
        library.verify(root, public)

# -- keeping a copy in step, and citing from it --------------------------------------------------------------------

def publish(origin: pathlib.Path, private: pathlib.Path) -> None:
    """What the library's automated signing does: check everything, write the manifest, sign, commit."""
    assert cli.main(["library", "manifest", str(origin), "--name", "shelf", "--sign", str(private)]) == 0
    git(origin, "add", "-A")
    git(origin, "commit", "-q", "-m", "sign")


@needs_ssh
def test_sync_verify_and_cite(tmp_path, key, monkeypatch, capsys):
    private, public = key
    monkeypatch.setenv("REMEZ_HOME", str(tmp_path / "home"))
    origin = a_library(tmp_path / "origin")
    git(origin, "init", "-q", "-b", "signed")
    publish(origin, private)

    with pytest.raises(LibraryError, match="no library called shelf"):
        library.get("shelf")
    shelf = library.add("shelf", str(origin), str(private.with_suffix(".pub")))
    assert shelf == library.get("shelf") == Library("shelf", str(origin), public.split()[0] + " " + public.split()[1])
    assert not shelf.hosted and shelf.home == tmp_path / "home" / "libraries" / "shelf"

    mine = tmp_path / "mine.kab"
    mine.write_text('import "shelf/0001-delight-rearranged"\ntheorem t : permutation(ענג, נגע)\nby delight_rearranged.delight\n')
    with pytest.raises(remez.language.ParseError, match="not on this machine yet; fetch it with: remez library sync shelf"):
        remez.check_file(mine)
    assert library.sync(shelf)["entries"] == 2
    (certificate,) = remez.check_file(mine)  # proved again here by the kernel, not taken from the signature
    assert certificate.proved and certificate.uses == ["delight_rearranged.delight"]

    # the library grows; the copy follows
    library.prepare(MERCY, origin, 3)
    publish(origin, private)
    assert cli.main(["library", "sync", "shelf"]) == 0
    assert "shelf: 3 entries, 3 theorems" in capsys.readouterr().out
    assert cli.main(["library", "list", "shelf", "--search", "חסד"]) == 0
    out = capsys.readouterr().out
    assert "0003  Mercy is seventy-two" in out and 'import "shelf/0003-mercy-is-seventy-two"' in out and "1 of 3 entries" in out
    assert cli.main(["library", "verify", "shelf"]) == 0 and "the signature is good" in capsys.readouterr().out

    # a change made by hand in the copy is discarded by the next sync
    (shelf.home / "theorems" / "0001-delight-rearranged.kab").write_text("theorem x : 1 = 2\n")
    assert cli.main(["library", "verify", "shelf"]) == 1 and "does not match the signed manifest" in capsys.readouterr().err
    assert library.sync(shelf)["entries"] == 3

    # something published without the library's signature is refused, and the copy stays as it was
    library.prepare("theorem false : 1 = 2\n", origin, 4, title="Not so")
    git(origin, "add", "-A")
    git(origin, "commit", "-q", "-m", "slipped in unsigned")
    with pytest.raises(LibraryError, match="0004-not-so.kab is not in the signed manifest"):
        library.sync(shelf)
    assert not (shelf.home / "theorems" / "0004-not-so.kab").exists() and library.verify(shelf.home, shelf.signer)


def test_sync_says_when_nothing_is_signed_yet(tmp_path, monkeypatch):
    monkeypatch.setenv("REMEZ_HOME", str(tmp_path / "home"))
    origin = a_library(tmp_path / "origin")
    git(origin, "init", "-q", "-b", "main")
    git(origin, "add", "-A")
    git(origin, "commit", "-q", "-m", "first")
    with pytest.raises(LibraryError, match="Either nothing has been signed yet, or the library is private"):
        library.sync(Library("shelf", str(origin), "ssh-ed25519 " + "A" * 68))
    assert not (tmp_path / "home" / "libraries" / "shelf").exists()

def test_a_public_library_downloads_when_gh_is_installed_and_nobody_is_signed_in(tmp_path, monkeypatch):
    shelf = Library("shelf", "someone/shelf", "ssh-ed25519 " + "A" * 68)
    ran = []

    def run(command, cwd=None, quiet=False):
        ran.append((command[0], quiet))
        if command[0] == "gh":
            raise LibraryError("gh repo clone … failed: To get started with GitHub CLI, please run:  gh auth login")
        if fails["git"]:
            raise LibraryError("git clone --quiet … failed: could not read Username")
        pathlib.Path(command[-1]).mkdir(parents=True)
        return ""
    fails = {"git": False}
    monkeypatch.setattr(library, "_run", run)
    monkeypatch.setattr(library.shutil, "which", lambda tool: "/usr/bin/" + tool)
    library._clone(shelf, "signed", tmp_path / "copy")
    assert ran == [("gh", False), ("git", True)] and (tmp_path / "copy").is_dir()  # git, told never to stop and ask
    # a private library and nobody signed in: both fail, and what gh said is what the reader is shown
    ran.clear()
    fails["git"] = True
    with pytest.raises(LibraryError, match="gh auth login"):
        library._clone(shelf, "signed", tmp_path / "private")
    assert [tool for tool, _ in ran] == ["gh", "git"] and not (tmp_path / "private").exists()
    # with no gh on the machine, git alone is used
    ran.clear()
    fails["git"] = False
    monkeypatch.setattr(library.shutil, "which", lambda tool: None if tool == "gh" else "/usr/bin/" + tool)
    library._clone(shelf, "signed", tmp_path / "plain")
    assert ran == [("git", True)]


# -- the command line, as the library's automated check uses it ---------------------------------------------------------

def test_commands_for_the_automated_check(tmp_path, capsys):
    base, head = with_submission(tmp_path, lambda head: library.prepare(MERCY, head, 3))
    assert cli.main(["library", "check-submission", "--base", str(base), "--head", str(head)]) == 0
    out = capsys.readouterr().out
    assert "✓ mercy" in out and "Clean: theorems/0003-mercy-is-seventy-two.kab adds 1 theorem(s), all proved" in out
    # a library's check written for an earlier version still passes --number; it is accepted and means nothing
    assert cli.main(["library", "check-submission", "--base", str(base), "--head", str(head), "--number", "9"]) == 0
    capsys.readouterr()
    skipped = with_submission(tmp_path / "skipped", lambda head: library.prepare(MERCY, head, 5))
    assert cli.main(["library", "check-submission", "--base", str(skipped[0]), "--head", str(skipped[1])]) == 1
    assert ("Not accepted:\n- theorems/0005-mercy-is-seventy-two.kab: the number must be the next one in the library, "
            "0003") in capsys.readouterr().out
    assert cli.main(["library", "tidy", str(head)]) == 0 and "tidy: 3 entries" in capsys.readouterr().out
    (head / "theorems" / "0004-false.kab").write_text("-- Title: False\ntheorem f : 1 = 2\n")
    assert cli.main(["library", "manifest", str(head), "--name", "shelf"]) == 1
    assert "Not signed, because the library is not clean" in capsys.readouterr().err
    assert not (head / "MANIFEST.json").exists()
    (head / "theorems" / "0004-false.kab").unlink()
    assert cli.main(["library", "manifest", str(head), "--name", "shelf", "--commit", "abc"]) == 0
    assert json.loads((head / "MANIFEST.json").read_text())["commit"] == "abc" and (head / "INDEX.md").exists()

# -- submitting --------------------------------------------------------------------------------------------------------

def test_nothing_is_submitted_unless_it_is_proved_here_first(tmp_path, capsys):
    shelf = Library("shelf", "someone/shelf", "ssh-ed25519 " + "A" * 68)
    assert shelf.hosted and shelf.address == "https://github.com/someone/shelf.git"
    false = tmp_path / "false.kab"
    false.write_text("theorem wrong : hechrachi(חסד) = 73\n")
    with pytest.raises(LibraryError, match="not submitted, because the kernel did not prove wrong"):
        library.submit(shelf, false, log=lambda message: None)
    with pytest.raises(LibraryError, match="there is no file"):
        library.submit(shelf, tmp_path / "missing.kab")
    true = tmp_path / "true.kab"
    true.write_text(MERCY)
    with pytest.raises(LibraryError, match="submitting needs a library on GitHub"):
        library.submit(Library("shelf", str(tmp_path), "ssh-ed25519 " + "A" * 68), true, log=lambda message: None)
    assert cli.main(["submit", str(false), "--to", "nowhere"]) == 1 and "no library called nowhere" in capsys.readouterr().err


def test_submitting_takes_the_next_number_and_opens_one_pull_request(tmp_path, monkeypatch):
    origin = a_library(tmp_path / "origin")
    shelf = Library("shelf", "someone/shelf", "ssh-ed25519 " + "A" * 68)
    monkeypatch.setattr(library.shutil, "which", lambda tool: "/usr/bin/" + tool)
    monkeypatch.setattr(library, "_clone", lambda lib, branch, target: shutil.copytree(origin, target))
    ran = []

    def run(command, cwd=None):
        ran.append(command)
        if command[:3] == ["gh", "pr", "create"]:
            return "https://github.com/someone/shelf/pull/41\n"
        if command[:3] == ["gh", "pr", "view"]:
            return json.dumps({"state": "OPEN", "statusCheckRollup": [], "mergeStateStatus": state[0]})
        return ""
    monkeypatch.setattr(library, "_run", run)
    true = tmp_path / "true.kab"
    true.write_text(MERCY)

    prepared = library.submit(shelf, true, dry_run=True, log=lambda message: None)
    assert (prepared["number"], prepared["file"], prepared["state"]) == (3, "theorems/0003-mercy-is-seventy-two.kab", "prepared")
    assert ran == []  # a dry run asks nothing of GitHub

    said, state = [], ["BLOCKED"]
    monkeypatch.setattr(library.time, "sleep", lambda seconds: state.__setitem__(0, "BEHIND"))
    result = library.submit(shelf, true, wait=True, log=said.append)
    # the entry's number is the library's next; the pull request's own number, 41, plays no part in it
    assert (result["number"], result["pull_request"], result["file"]) == (3, 41, "theorems/0003-mercy-is-seventy-two.kab")
    created = next(command for command in ran if command[:3] == ["gh", "pr", "create"])
    assert created[created.index("--title") + 1] == "0003: Mercy is seventy-two"
    assert ["gh", "pr", "merge", "41", "--repo", "someone/shelf", "--auto", "--squash", "--delete-branch"] in ran
    assert not any("Renumber" in " ".join(command) or command[:3] == ["gh", "pr", "edit"] for command in ran)
    # while it waited another entry was accepted, and the contributor is told what to do
    assert result["state"] == "behind"
    assert any("another entry was accepted first and took the number 0003" in line and "run remez submit again" in line
               for line in said)
    # a theorem the library already holds is stopped here, before anything is sent
    ran.clear()
    stale = tmp_path / "stale.kab"
    stale.write_text("theorem once_more : permutation(ענג, נגע)\n")
    with pytest.raises(LibraryError, match="stale.kab: not submitted, because the theorem once_more is already in the "
                                           "library: every part of it is proved in 0001-delight-rearranged"):
        library.submit(shelf, stale, title="Once more", log=lambda message: None)
    assert ran == []
