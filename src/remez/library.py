"""Shared libraries of checked theorems: the rules a library keeps, its signed manifest, syncing and submitting.

A library is a git repository of theorem files that many people add to.  The
one this package knows by default is *masorah*.

    theorems/0007-israel-rearranged.kab     an entry: one theorem file, numbered and labelled
    theorems/0007-israel-rearranged.md      its exegesis, if it has one (prose; nothing checks it)

How an entry gets in, and what the pieces here do:

1. ``remez submit FILE.kab`` checks the file on your machine, gives it the
   next number in the library and a label, and opens a pull request that adds
   it (:func:`submit`).
2. The library's automated check runs :func:`check_submission` on the pull
   request: it may only add one entry, and every theorem in it must be proved
   by the kernel.  If the check is clean the pull request merges by itself.
3. After each merge the library checks everything again, writes a manifest of
   what was proved (:func:`build_manifest`) and signs it (:func:`sign`).  The
   signed copy is published on its own branch.
4. ``remez library sync`` downloads the signed copy and verifies the signature
   and every file against the manifest (:func:`sync`, :func:`verify`).  After
   that a theorem file can ``import "masorah/0007-israel-rearranged"``.

None of this is trusted by the kernel.  A signature says who vouches for a
batch and that it has not been altered; it never stands in for a proof.
Whatever a file imports from a library is proved again by the kernel in the run
that uses it.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass

from . import kernel, language
from .language import ParseError

FOLDER = "theorems"
MANIFEST = "MANIFEST.json"
SIGNATURE = "MANIFEST.json.sig"
INDEX = "INDEX.md"
NAMESPACE = "remez-library"  # what a signature is declared to be for, so it cannot be reused elsewhere
FORMAT = 1
LARGEST = 200_000  # bytes; an entry is a page of text, not a data file
ENTRY = re.compile(r"^(\d{4,})-([a-z0-9]+(?:-[a-z0-9]+)*)\.(kab|md)$")
_HEADER = re.compile(r"^--\s*(title|passage)\s*:\s*(.*?)\s*$", re.IGNORECASE)
_IMPORT = re.compile(r'^(\s*import\s+")([^"]+)(".*)$')


class LibraryError(Exception):
    """Something about a library is wrong, or a step of working with one failed."""


# -- which libraries there are ----------------------------------------------------------

@dataclass(frozen=True)
class Library:
    """Where a library lives and whose signature it carries."""

    name: str
    repository: str  # a GitHub "owner/name", or any address or path git can clone
    signer: str  # the public key its manifests are signed with: "ssh-ed25519 AAAA…"
    signed: str = "signed"  # the branch that carries the signed copy
    main: str = "main"  # the branch that submissions are merged into

    @property
    def home(self) -> pathlib.Path:
        """Where the signed copy is kept on this machine."""
        return home() / "libraries" / self.name

    @property
    def hosted(self) -> bool:
        """Whether this is a GitHub repository named as owner/name (and not a path or an address)."""
        return re.fullmatch(r"[\w.-]+/[\w.-]+", self.repository) is not None and not os.path.exists(self.repository)

    @property
    def address(self) -> str:
        return f"https://github.com/{self.repository}.git" if self.hosted else self.repository


def home() -> pathlib.Path:
    """The folder this machine keeps libraries in: ``$REMEZ_HOME``, or ``~/.remez``."""
    return pathlib.Path(os.environ.get("REMEZ_HOME") or pathlib.Path.home() / ".remez")


def libraries() -> dict[str, Library]:
    """The libraries known here: those that come with the package, then those added on this machine."""
    known: dict[str, Library] = {}
    for source in (pathlib.Path(__file__).parent / "data" / "libraries.json", home() / "libraries.json"):
        if source.is_file():
            for name, fields in json.loads(source.read_text(encoding="utf-8")).items():
                known[name] = Library(name, **fields)
    return known


def get(name: str) -> Library:
    known = libraries()
    if name not in known:
        raise LibraryError(f"no library called {name}; known here: {', '.join(known) or 'none'}")
    return known[name]


def add(name: str, repository: str, signer: str) -> Library:
    """Make a library known on this machine.  ``signer`` is its public key, or a file holding it."""
    if not re.fullmatch(r"[a-z][a-z0-9_]*", name):
        raise LibraryError("a library's name is lower-case letters, digits and underscores, starting with a letter")
    if os.path.isfile(signer):
        signer = pathlib.Path(signer).read_text(encoding="utf-8")
    library = Library(name, repository, _public_key(signer))
    path = home() / "libraries.json"
    known = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    known[name] = {"repository": library.repository, "signer": library.signer}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(known, indent=1) + "\n", encoding="utf-8")
    return library


def locate(path: str) -> pathlib.Path | None:
    """The file that ``import "LIBRARY/ENTRY"`` names, if that library has been synced to this machine."""
    name, slash, rest = path.replace("\\", "/").partition("/")
    if not slash or name not in libraries():
        return None
    folder = get(name).home / FOLDER
    for candidate in (folder / rest, folder / f"{rest}.kab"):
        if candidate.is_file():
            return candidate
    if not folder.is_dir():
        raise LibraryError(f"the library {name} is not on this machine yet; fetch it with: remez library sync {name}")
    return None

# -- entries, and the rules a library keeps ---------------------------------------------

@dataclass(frozen=True)
class Entry:
    """One numbered theorem file, with its exegesis if it has one."""

    number: int
    slug: str
    kab: pathlib.Path
    md: pathlib.Path | None = None

    @property
    def stem(self) -> str:
        return f"{self.number:04d}-{self.slug}"


def slug(title: str) -> str:
    """The label a title gives a file: lower-case words joined by hyphens."""
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60].strip("-")


def header(source: str) -> dict:
    """The labelled comment lines at the top of a theorem file: ``-- Title: …`` and ``-- Passage: …``."""
    found: dict = {}
    for line in source.splitlines():
        if line.strip() and not line.lstrip().startswith("--"):
            break
        match = _HEADER.match(line.strip())
        if match and match.group(1).lower() not in found:
            found[match.group(1).lower()] = match.group(2)
    return found


def entries(root: str | pathlib.Path) -> list[Entry]:
    """The entries of a library, in order of number.  Files that break the naming rule are left out."""
    folder = pathlib.Path(root) / FOLDER
    found = []
    for path in sorted(folder.glob("*.kab")) if folder.is_dir() else []:
        match = ENTRY.match(path.name)
        if match:
            exegesis = path.with_suffix(".md")
            found.append(Entry(int(match.group(1)), match.group(2), path, exegesis if exegesis.is_file() else None))
    return sorted(found, key=lambda entry: entry.number)


def problems(root: str | pathlib.Path) -> list[str]:
    """Everything about a library's files that breaks its rules.  An empty list means it is tidy.

    The rules: every file in ``theorems/`` is ``NNNN-label.kab`` or
    ``NNNN-label.md``; a number is used once; an exegesis sits beside the
    theorem file it explains; a theorem file opens with ``-- Title: …``, and
    its label is that title; it imports only other entries, by name.
    """
    folder = pathlib.Path(root) / FOLDER
    found: list[str] = []
    if not folder.is_dir():
        return []  # a library with no entries yet
    numbers: dict[int, str] = {}
    names = sorted(item.name for item in folder.iterdir())
    for name in names:
        path = folder / name
        where = f"{FOLDER}/{name}"
        match = ENTRY.match(name)
        if path.is_symlink() or not path.is_file():
            found.append(f"{where}: only ordinary files belong here, not folders or links")
            continue
        if not match:
            found.append(f"{where}: files are named NNNN-label.kab or NNNN-label.md, "
                         "as in 0007-israel-rearranged.kab")
            continue
        if path.stat().st_size > LARGEST:
            found.append(f"{where}: larger than {LARGEST:,} bytes")
            continue
        try:
            source = path.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            found.append(f"{where}: not UTF-8 text")
            continue
        number, label, kind = int(match.group(1)), match.group(2), match.group(3)
        if kind == "md":
            if f"{name[:-3]}.kab" not in names:
                found.append(f"{where}: an exegesis needs its theorem file beside it, {name[:-3]}.kab")
            continue
        if number in numbers:
            found.append(f"{where}: the number {number:04d} is already used by {numbers[number]}")
        numbers[number] = name
        title = header(source).get("title")
        if not title:
            found.append(f"{where}: the file must open with a line of the form  -- Title: what it shows")
        elif slug(title) != label:
            found.append(f"{where}: the label does not match the title; with this title the file is "
                         f"{number:04d}-{slug(title)}.kab")
        try:
            imports = language.parse_module(source).imports
        except ParseError as error:
            found.append(f"{where}: {error}")
            continue
        for item in imports:
            target = item.path.removesuffix(".kab")
            if not ENTRY.match(f"{target}.kab") or f"{target}.kab" not in names:
                found.append(f'{where}: line {item.line}: import "{item.path}" does not name an entry of this '
                             'library; inside the library an import is written as  import "NNNN-label"')
    return found


def _tree(root: pathlib.Path) -> dict[str, str]:
    """Every file under a folder (leaving out .git), with a hash of what it holds.  Links are not followed."""
    found = {}
    for folder, folders, files in os.walk(root):
        if pathlib.Path(folder) == root:  # git's own records, a folder or (in a worktree) a file
            folders[:] = [name for name in folders if name != ".git"]
            files = [name for name in files if name != ".git"]
        for name in files + [f for f in folders if (pathlib.Path(folder) / f).is_symlink()]:
            path = pathlib.Path(folder) / name
            held = ("link:" + os.readlink(path)).encode() if path.is_symlink() else path.read_bytes()
            found[path.relative_to(root).as_posix()] = hashlib.sha256(held).hexdigest()
    return found


def parts(statement) -> list[str]:
    """The parts of a statement that are joined by "and", each written the kernel's way.

    ``statement`` is a statement as text, or one already parsed.  Two statements that differ only in
    spacing, or in the order of their parts, have the same parts.
    """
    from .kernel import terms
    node = language.parse_proposition(statement) if isinstance(statement, str) else statement

    def split(node) -> list:
        return [piece for part in node.parts for piece in split(part)] if isinstance(node, terms.All) else [node]
    return [terms.show(piece) for piece in split(node)]


def holdings(root: str | pathlib.Path) -> dict[str, str]:
    """Every part of every theorem a library holds, with the entry that holds it.

    An entry that makes definitions of its own is left out: its statements lean on those definitions,
    so the same words could mean something else in another file.
    """
    held: dict[str, str] = {}
    for entry in entries(root):
        try:
            module = language.parse_module(entry.kab.read_text(encoding="utf-8"))
        except (OSError, ParseError):
            continue
        if module.definitions:
            continue
        for theorem in module.theorems:
            for part in parts(theorem.statement):
                held.setdefault(part, entry.stem)
    return held


def already(statement, held: dict[str, str]) -> list[str]:
    """The entries that already hold a statement: those in which each of its parts is proved, if every part is.

    Empty if any part of it is new.  So a theorem that adds one thing to what the library holds is not
    a repeat, and one that only gathers what is already there, or restates it, is.
    """
    pieces = parts(statement)
    if not held or not pieces or any(piece not in held for piece in pieces):
        return []
    return list(dict.fromkeys(held[piece] for piece in pieces))


def _repeats(path: pathlib.Path, held: dict[str, str]) -> list[str]:
    """What is wrong with a theorem file on the score of repeating the library: one line for each theorem that does."""
    try:
        module = language.parse_module(path.read_text(encoding="utf-8"))
    except (OSError, ParseError):
        return []  # a file that cannot be read is reported as that, elsewhere
    if module.definitions:
        return []
    found = []
    for theorem in module.theorems:
        there = already(theorem.statement, held)
        if there:
            found.append(f"the theorem {theorem.name} is already in the library: every part of it is proved in "
                         f"{', '.join(there)}. Cite that entry instead of proving it again, or submit a theorem "
                         "that goes further.")
    return found


def next_number(root: str | pathlib.Path) -> int:
    """The number the next entry of a library takes: one more than the highest there, starting from 1."""
    return max((entry.number for entry in entries(root)), default=0) + 1


def check_submission(base: str | pathlib.Path, head: str | pathlib.Path, budget: int = kernel.BUDGET) -> dict:
    """Judge a submission: ``head`` is the library with the submission applied, ``base`` the library before it.

    A submission is clean when it adds exactly one new entry (a theorem file,
    and optionally its exegesis), numbered one more than the highest number in
    ``base``, changes nothing else, leaves the library tidy, and every theorem
    in the new file is proved by the kernel.  So the entries of a library are
    numbered 1, 2, 3 and so on in the order they were accepted, with none
    skipped.  A theorem the library already holds is refused too: one whose
    every part is proved in entries already there (:func:`already`).
    Returns ``{"problems": [...], "entry": name, "certificates": [...]}``.

    Two submissions waiting at once both claim the same number.  The first to
    be accepted keeps it; the library has to check the second again against
    the library as it then stands (on GitHub: require a pull request's branch
    to be up to date before it merges), and that check fails here.
    """
    from . import proving
    base, head = pathlib.Path(base), pathlib.Path(head)
    before, after = _tree(base), _tree(head)
    found: list[str] = []
    for path in sorted(before):
        if path not in after:
            found.append(f"{path}: removed. A submission adds one entry and removes nothing.")
        elif after[path] != before[path]:
            found.append(f"{path}: changed. " + ("An entry is not changed once it is in the library."
                                                 if path.startswith(FOLDER + "/") else
                                                 "A submission changes nothing outside theorems/."))
    added = sorted(path for path in after if path not in before)
    outside = [path for path in added if not path.startswith(FOLDER + "/")]
    found += [f"{path}: added outside {FOLDER}/. A submission adds one entry and nothing else." for path in outside]
    files = [path for path in added if path not in outside and path.endswith(".kab")]
    extra = [path for path in added if path not in outside and not path.endswith(".kab")]
    report: dict = {"problems": found, "entry": None, "certificates": []}
    if len(files) != 1:
        found.append(f"a submission adds exactly one theorem file; this one adds {len(files)}"
                     + (": " + ", ".join(files) if files else ""))
        return report
    report["entry"] = files[0]
    name = files[0].rsplit("/", 1)[-1]
    match = ENTRY.match(name)
    found += [f"{path}: the only file that may come with {name} is its exegesis, {name[:-4]}.md"
              for path in extra if path != files[0][:-4] + ".md"]
    number = next_number(base)
    if match and int(match.group(1)) != number:
        found.append(f"{files[0]}: the number must be the next one in the library, {number:04d}; "
                     f"the file should be {number:04d}-{match.group(2)}.kab. If another entry was "
                     "accepted while this one was waiting, submit it again.")
    found += problems(head)
    found += [f"{files[0]}: {repeat}" for repeat in _repeats(head / files[0], holdings(base))]
    if found:
        return report
    outcome = proving.file_report(head / files[0], budget)
    report["certificates"] = outcome["certificates"]
    if outcome["error"]:
        found.append(f"{files[0]}: {outcome['error']}")
    elif not outcome["certificates"]:
        found.append(f"{files[0]}: the file states no theorems")
    for certificate in outcome["certificates"]:
        if not certificate.proved:
            found.append(f"{files[0]}: the theorem {certificate.name} is not proved ({certificate.problem}): "
                         f"{certificate.reason}")
    return report

# -- the manifest: what the library vouches for ---------------------------------------------

def build_manifest(root: str | pathlib.Path, name: str, commit: str | None = None,
                   budget: int = kernel.BUDGET) -> tuple[dict, list[str]]:
    """Check every entry and write down what was proved.

    Returns the manifest and a list of what is wrong.  A manifest is only fit
    to sign when that list is empty.
    """
    from . import __version__, proving
    root = pathlib.Path(root)
    wrong = problems(root)
    loader = proving.Loader(budget)  # one run: an entry that others import is checked once
    listed = []
    for entry in entries(root):
        where = f"{FOLDER}/{entry.kab.name}"
        source = entry.kab.read_bytes()
        outcome = proving.file_report(entry.kab, budget, loader)
        if outcome["error"]:
            wrong.append(f"{where}: {outcome['error']}")
        wrong += [f"{where}: the theorem {c.name} is not proved ({c.problem}): {c.reason}"
                  for c in outcome["certificates"] if not c.proved]
        labels = header(source.decode("utf-8", "replace"))
        listed.append({
            "number": entry.number, "id": f"{entry.number:04d}", "file": where,
            "sha256": hashlib.sha256(source).hexdigest(),
            "title": labels.get("title", ""), "passage": labels.get("passage", ""),
            "exegesis": None if entry.md is None else {
                "file": f"{FOLDER}/{entry.md.name}", "sha256": hashlib.sha256(entry.md.read_bytes()).hexdigest(),
                "checked": False},
            "imports": [pathlib.Path(item["file"]).stem for item in outcome["imports"]],
            "theorems": [{"name": c.name, "statement": c.statement, "statement_sha256": c.sha256, "proof": c.proof,
                          "proved": c.proved, "rests_on": [a.to_json() for a in c.assumptions], "cites": list(c.uses)}
                         for c in outcome["certificates"]],
        })
    text = json.loads((pathlib.Path(__file__).parent / "data" / "torah" / "manifest.json").read_text(encoding="utf-8"))
    manifest = {
        "library": name, "format": FORMAT, "commit": commit,
        "generated": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "checked_by": {"remez": __version__, "kernel": kernel.VERSION},
        "text": {"title": text["title"], "books": [{"book": b["book"], "version": b["version"], "build": b["build"],
                                                    "sha256": b["sha256"]} for b in text["books"]]},
        "entries": len(listed), "theorems": sum(len(e["theorems"]) for e in listed),
        "contents": listed,
    }
    return manifest, wrong


def manifest_text(manifest: dict) -> str:
    """A manifest as the exact text that is written to MANIFEST.json and signed."""
    return json.dumps(manifest, ensure_ascii=False, indent=1) + "\n"


def index(manifest: dict) -> str:
    """The manifest as a page to read: every entry, with its theorems."""
    lines = [f"# {manifest['library']}: index", "",
             f"{manifest['entries']} entries, {manifest['theorems']} theorems. Every theorem listed here was proved by "
             f"the kernel of remez (kernel {manifest['checked_by']['kernel']}, remez "
             f"{manifest['checked_by']['remez']}). This page is written by the library's automated check; "
             f"[{MANIFEST}]({MANIFEST}) holds the same in full and is what the signature covers.", ""]
    for entry in manifest["contents"]:
        stem = entry["file"].rsplit("/", 1)[-1][:-4]
        lines += [f"## {entry['id']}. {entry['title']}", ""]
        if entry["passage"]:
            lines += [f"*{entry['passage']}*", ""]
        lines += [f"- `{theorem['name']}`: `{theorem['statement']}`" for theorem in entry["theorems"]]
        links = f"[theorem file]({entry['file']})"
        if entry["exegesis"]:
            links += f", [exegesis]({entry['exegesis']['file']})"
        lines += ["", f'{links}. To cite it: `import "{manifest["library"]}/{stem}"`', ""]
    return "\n".join(lines)

# -- signatures ---------------------------------------------------------------------------------

def _public_key(text: str) -> str:
    """The key itself, ``type base64``, from a line that may also carry a name or a comment."""
    for line in text.splitlines():
        match = re.search(r"\b((?:ssh|ecdsa|sk)-[\w@.-]+)\s+([A-Za-z0-9+/=]{40,})", line)
        if match:
            return f"{match.group(1)} {match.group(2)}"
    raise LibraryError("that is not a public key; one looks like: ssh-ed25519 AAAAC3Nza…")


def sign(manifest: str | pathlib.Path, key: str | pathlib.Path) -> pathlib.Path:
    """Sign a manifest file with a private key file.  Writes ``MANIFEST.json.sig`` beside it."""
    manifest = pathlib.Path(manifest)
    signature = manifest.with_name(manifest.name + ".sig")
    signature.unlink(missing_ok=True)
    _run(["ssh-keygen", "-Y", "sign", "-f", str(key), "-n", NAMESPACE, str(manifest)])
    return signature


def check_signature(manifest: str | pathlib.Path, signer: str) -> None:
    """Raise :class:`LibraryError` unless the manifest carries a good signature by ``signer``."""
    manifest = pathlib.Path(manifest)
    signature = manifest.with_name(manifest.name + ".sig")
    if not manifest.is_file() or not signature.is_file():
        raise LibraryError(f"{manifest.parent} has no signed manifest ({MANIFEST} and {SIGNATURE})")
    with tempfile.TemporaryDirectory() as folder:
        allowed = pathlib.Path(folder) / "allowed_signers"
        allowed.write_text(f'library namespaces="{NAMESPACE}" {_public_key(signer)}\n', encoding="utf-8")
        outcome = subprocess.run(["ssh-keygen", "-Y", "verify", "-f", str(allowed), "-I", "library", "-n", NAMESPACE,
                                  "-s", str(signature)], input=manifest.read_bytes(), capture_output=True)
    if outcome.returncode != 0:
        raise LibraryError(f"the signature on {manifest} is not valid for this library's key: it was not signed by "
                           "the library, or it has been altered since")


def verify(root: str | pathlib.Path, signer: str) -> dict:
    """Check a downloaded library: the signature on its manifest, then every file against the manifest.

    Returns the manifest.  Raises :class:`LibraryError` if anything does not
    match.  This confirms the copy is the one the library published; it does
    not prove any theorem again (``remez check`` does that).
    """
    root = pathlib.Path(root)
    check_signature(root / MANIFEST, signer)
    manifest = json.loads((root / MANIFEST).read_text(encoding="utf-8"))
    expected = {}
    for entry in manifest["contents"]:
        expected[entry["file"]] = entry["sha256"]
        if entry["exegesis"]:
            expected[entry["exegesis"]["file"]] = entry["exegesis"]["sha256"]
    actual = {path: digest for path, digest in _tree(root).items() if path.startswith(FOLDER + "/")}
    for path in sorted(set(expected) | set(actual)):
        if path not in actual:
            raise LibraryError(f"{path} is listed in the signed manifest but is missing")
        if path not in expected:
            raise LibraryError(f"{path} is not in the signed manifest: it was added after signing")
        if actual[path] != expected[path]:
            raise LibraryError(f"{path} does not match the signed manifest: it was changed after signing")
    return manifest

# -- keeping a copy in step ---------------------------------------------------------------------

def sync(library: Library, log=lambda message: None) -> dict:
    """Download the signed copy of a library, or bring the copy here up to date, and verify it.

    The copy lives in ``library.home`` and belongs to this command: anything
    changed there by hand is discarded.  If what was downloaded does not
    verify, the copy is put back as it was and :class:`LibraryError` is raised.
    """
    target = library.home
    if not (target / ".git").is_dir():
        if target.exists():
            raise LibraryError(f"{target} exists but is not a copy of the library; move it away and try again")
        target.parent.mkdir(parents=True, exist_ok=True)
        log(f"downloading {library.name} from {library.repository}")
        try:
            _clone(library, library.signed, target)
        except LibraryError as error:
            shutil.rmtree(target, ignore_errors=True)
            raise LibraryError(f"could not download the signed copy of {library.name} (branch {library.signed} of "
                               f"{library.repository}). Either nothing has been signed yet, or the library is private and you are "
                               f"not signed in to an account that can read it (gh auth login).\n"
                               f"{error}") from None
        before = None
    else:
        before = _run(["git", "rev-parse", "HEAD"], cwd=target).strip()
        log(f"updating {library.name}")
        _run(["git", "fetch", "--quiet", "origin", library.signed], cwd=target)
        _run(["git", "reset", "--quiet", "--hard", "FETCH_HEAD"], cwd=target)
        _run(["git", "clean", "--quiet", "-fd"], cwd=target)
    try:
        manifest = verify(target, library.signer)
    except LibraryError:
        if before:
            _run(["git", "reset", "--quiet", "--hard", before], cwd=target)
        else:
            shutil.rmtree(target, ignore_errors=True)
        raise
    return manifest


def manifest_of(library: Library) -> dict:
    """The manifest of the copy on this machine."""
    path = library.home / MANIFEST
    if not path.is_file():
        raise LibraryError(f"the library {library.name} is not on this machine yet; fetch it with: "
                           f"remez library sync {library.name}")
    return json.loads(path.read_text(encoding="utf-8"))


def search(manifest: dict, text: str = "") -> list[dict]:
    """The entries whose title, passage, theorem names or statements contain ``text`` (all of them if empty)."""
    wanted = text.lower()
    return [entry for entry in manifest["contents"]
            if wanted in " ".join([entry["id"], entry["title"], entry["passage"]]
                                  + [f"{t['name']} {t['statement']}" for t in entry["theorems"]]).lower()]

# -- submitting -------------------------------------------------------------------------------------

def prepare(source: str, root: str | pathlib.Path, number: int, title: str | None = None, passage: str | None = None,
            exegesis: str | None = None, library: str | None = None) -> Entry:
    """Write a theorem file into a library as entry ``number``, numbered and labelled by the library's rules.

    The title comes from ``title``, or the file's own ``-- Title:`` line, or
    its first comment.  Imports of other entries are rewritten to the form used
    inside the library.  Nothing is checked here.
    """
    lines = source.replace("\r\n", "\n").split("\n")
    labels = header(source)
    first = next((line.strip() for line in lines if line.strip()), "")
    opening = first[2:].strip() if first.startswith("--") and not _HEADER.match(first) else ""
    from_opening = not title and "title" not in labels and bool(opening)
    title = " ".join((title or labels.get("title") or opening).split())
    if not title:
        raise LibraryError("the entry needs a title: pass --title, or open the file with  -- Title: what it shows")
    label = slug(title)
    if not label:
        raise LibraryError(f"the title {title!r} gives no label for the file; use a title with English words in it")
    passage = " ".join((passage or labels.get("passage") or "").split())
    body = []
    for line in lines:
        if _HEADER.match(line.strip()):
            continue  # the header is written afresh below
        if from_opening and line.strip() == first:
            from_opening = False  # the comment that served as the title becomes the title line
            continue
        match = _IMPORT.match(line)
        if match:
            target = match.group(2).replace("\\", "/")
            if library and target.startswith(f"{library}/"):
                target = target[len(library) + 1:]
            line = f"{match.group(1)}{target.rsplit('/', 1)[-1].removesuffix('.kab')}{match.group(3)}"
        body.append(line)
    while body and not body[0].strip():
        body.pop(0)
    if body and not body[0].lstrip().startswith("--"):
        body.insert(0, "")  # a blank line between the header and the theorems
    text = "\n".join([f"-- Title: {title}"] + ([f"-- Passage: {passage}"] if passage else [])
                     + body).rstrip("\n") + "\n"
    folder = pathlib.Path(root) / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    kab = folder / f"{number:04d}-{label}.kab"
    kab.write_text(text, encoding="utf-8")
    md = None
    if exegesis is not None:
        md = kab.with_suffix(".md")
        md.write_text(exegesis.rstrip("\n") + "\n", encoding="utf-8")
    return Entry(number, label, kab, md)


def submit(library: Library, path: str | pathlib.Path, exegesis: str | pathlib.Path | None = None,
           title: str | None = None, passage: str | None = None, dry_run: bool = False, wait: bool = False,
           log=print) -> dict:
    """Submit a theorem file to a library as a pull request that merges by itself once the library's check is clean.

    The file is checked here first, and nothing is sent unless every theorem in
    it is proved.  With ``dry_run`` everything is prepared and checked, and
    nothing is sent.  Needs ``git`` and the GitHub command line, ``gh``, signed
    in to an account that may contribute to the library.
    """
    from . import proving
    path = pathlib.Path(path)
    if not path.is_file():
        raise LibraryError(f"there is no file {path}")
    source = path.read_text(encoding="utf-8")
    words = None if exegesis is None else pathlib.Path(exegesis).read_text(encoding="utf-8")

    log(f"checking {path.name} here first")
    _refuse(proving.file_report(path), path.name)
    if not library.hosted:
        raise LibraryError(f"submitting needs a library on GitHub; {library.name} is at {library.repository}")
    for tool in ("git", "gh"):
        if shutil.which(tool) is None:
            raise LibraryError(f"submitting needs the {tool} command, which is not installed")

    with tempfile.TemporaryDirectory() as folder:
        clone = pathlib.Path(folder) / library.name
        log(f"fetching {library.name}")
        _clone(library, library.main, clone)
        number = next_number(clone)
        held = holdings(clone)  # what the library holds before this entry is laid beside it
        entry = prepare(source, clone, number, title, passage, words, library.name)
        repeated = _repeats(entry.kab, held)
        if repeated:
            raise LibraryError(f"{path.name}: not submitted, because " + " ".join(repeated))
        wrong = problems(clone)
        if wrong:
            raise LibraryError("the entry does not fit the library:\n  " + "\n  ".join(wrong))
        _refuse(proving.file_report(entry.kab), entry.kab.name)  # as the library will check it
        heading = header(entry.kab.read_text(encoding="utf-8"))["title"]
        result = {"number": number, "file": f"{FOLDER}/{entry.kab.name}", "title": heading,
                  "exegesis": f"{FOLDER}/{entry.md.name}" if entry.md else None, "url": None, "state": "prepared"}
        if dry_run:
            log(f"would submit {result['file']}" + (f" with {result['exegesis']}" if entry.md else "")
                + f" to {library.repository} (the number is the next one; it holds unless another entry "
                  "is accepted first)")
            result["text"] = entry.kab.read_text(encoding="utf-8")
            return result

        def files(entry: Entry) -> list[str]:
            return [str(p.relative_to(clone)) for p in (entry.kab, entry.md) if p]

        branch = f"submit/{entry.stem}-{hashlib.sha256(source.encode()).hexdigest()[:6]}"
        _run(["git", "checkout", "--quiet", "-b", branch], cwd=clone)
        _run(["git", "add", "--"] + files(entry), cwd=clone)
        _run(["git", "commit", "--quiet", "-m", f"Add {entry.number:04d}: {heading}"], cwd=clone)
        _run(["git", "push", "--quiet", "--set-upstream", "origin", branch], cwd=clone)
        body = (f"Adds `{result['file']}`" + (f" with its exegesis `{result['exegesis']}`" if entry.md else "")
                + ".\n\nSubmitted with `remez submit`. It merges by itself once the library's check is clean.")
        url = _run(["gh", "pr", "create", "--repo", library.repository, "--base", library.main, "--head", branch,
                    "--title", f"{entry.number:04d}: {heading}", "--body", body]).strip().splitlines()[-1]
        actual = int(url.rstrip("/").rsplit("/", 1)[-1])  # the pull request's number, which is not the entry's
        result.update(pull_request=actual, url=url, state="submitted")
        log(f"submitted as {url}")
        _run(["gh", "pr", "merge", str(actual), "--repo", library.repository, "--auto", "--squash", "--delete-branch"])
        log("it will merge by itself once the library's check is clean")
        if wait:
            log("waiting for the library's check")
            result["state"] = _outcome(library, actual)
            log({"merged": "merged: the check was clean. The signed copy follows in a minute or two; "
                           f"then: remez library sync {library.name}",
                 "failed": f"the check found problems; they are written on the pull request: {url}",
                 "behind": f"another entry was accepted first and took the number {entry.number:04d}. Close "
                           f"the pull request ({url}) and run remez submit again: it will take the next number.",
                 "closed": "the pull request was closed without merging"}.get(
                     result["state"], f"still waiting on the check; see {url}"))
    return result


def _outcome(library: Library, number: int, limit: int = 600) -> str:
    """Wait for a pull request to merge or its check to fail: 'merged', 'failed', 'closed', 'behind' or 'open'.

    'behind' means the library changed while this was waiting, so it can no longer merge as it is.
    """
    waited = 0
    while True:
        seen = json.loads(_run(["gh", "pr", "view", str(number), "--repo", library.repository, "--json",
                                "state,statusCheckRollup,mergeStateStatus"]))
        if seen["state"] != "OPEN":
            return seen["state"].lower()
        if seen.get("mergeStateStatus") == "BEHIND":
            return "behind"
        if any(check.get("conclusion") in ("FAILURE", "CANCELLED", "TIMED_OUT")
               for check in seen.get("statusCheckRollup") or []):
            return "failed"
        if waited >= limit:
            return "open"
        time.sleep(10)
        waited += 10


def _refuse(outcome: dict, name: str) -> None:
    """Raise unless a file was read and every theorem in it was proved."""
    if outcome["error"]:
        raise LibraryError(f"{name}: {outcome['error']}")
    if not outcome["certificates"]:
        raise LibraryError(f"{name} states no theorems")
    failed = [c for c in outcome["certificates"] if not c.proved]
    if failed:
        raise LibraryError(f"{name}: not submitted, because the kernel did not prove "
                           + "; ".join(f"{c.name} ({c.problem}): {c.reason}" for c in failed))

# -- helpers ------------------------------------------------------------------------------------------

def _clone(library: Library, branch: str, target: pathlib.Path) -> None:
    """Download one branch of a library.

    A public library needs nothing but git.  A private one needs a sign-in,
    which the GitHub command line brings, so gh is tried first when it is
    installed.  If gh is there and cannot do it (most often because nobody is
    signed in to it), plain git is tried before giving up.
    """
    plain = ["git", "clone", "--quiet", "--branch", branch, "--single-branch", library.address, str(target)]
    if not (library.hosted and shutil.which("gh")):
        _run(plain, quiet=True)
        return
    try:
        _run(["gh", "repo", "clone", library.repository, str(target), "--", "--quiet", "--branch", branch,
              "--single-branch"])
    except LibraryError as first:
        shutil.rmtree(target, ignore_errors=True)
        try:
            _run(plain, quiet=True)
        except LibraryError:
            shutil.rmtree(target, ignore_errors=True)
            raise first from None  # what gh said is the more useful of the two


def _run(command: list[str], cwd: pathlib.Path | None = None, quiet: bool = False) -> str:
    """Run a command and return what it printed.  ``quiet``: fail at once where git would stop to ask for a password."""
    try:
        outcome = subprocess.run(command, cwd=cwd, capture_output=True, text=True,
                                 env={**os.environ, "GIT_TERMINAL_PROMPT": "0"} if quiet else None,
                                 stdin=subprocess.DEVNULL if quiet else None)
    except FileNotFoundError:
        raise LibraryError(f"this needs the {command[0]} command, which is not installed") from None
    if outcome.returncode != 0:
        raise LibraryError(f"{' '.join(command[:3])} … failed: {(outcome.stderr or outcome.stdout).strip()}")
    return outcome.stdout
