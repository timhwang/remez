"""Sessions: a notebook for exploring.

A session records what was run while working something out: which tools, on
which text, with which settings, in what order.  It is the place for drafts,
dead ends and half-formed ideas, kept so that they can be traced and repeated.

A session makes no formal claims.  Its notes and its conclusion are free text
that nothing checks; ``verify`` confirms only that the recorded steps still
produce the recorded outputs.  To assert that something is *true*, state it as
a theorem and have the kernel check it (:mod:`kabbalah.proving`).

A session is a folder::

    sessions/20261210-093000-name-of-72/
        log.jsonl                 one JSON entry per line, append-only
        steps/0001-torah_read.tsv the full output of each step

Each entry records who ran which tool, with which parameters, on which input,
and the SHA-256 of what came out.  An input is always one of: a Torah
reference, literal text, or the output of an earlier step — so any output can
be traced back to the text it started from (:meth:`Session.lineage`).

Entries are chained: each carries the hash of the one before it, so a log
that has been edited after the fact no longer verifies.  And because every
tool is deterministic, :meth:`Session.verify` can re-run the whole session
from the Torah text and confirm that it reproduces the recorded outputs.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import pathlib
import re
import time
from dataclasses import dataclass
from typing import Any, Iterable

from . import registry
from .corpus import torah
from .registry import Result, ToolError
from .runner import check_steps, normalize_steps, resolve_input
from .text import Passage

INLINE_TEXT = 4000  # literal input longer than this is stored as a file


class SessionError(ToolError):
    pass


def sessions_root(root: str | os.PathLike | None = None) -> pathlib.Path:
    """Where sessions are kept: the given folder, $KABBALAH_SESSIONS, or ./sessions."""
    return pathlib.Path(root or os.environ.get("KABBALAH_SESSIONS") or pathlib.Path.cwd() / "sessions")


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def _digest(entry: dict) -> str:
    body = {k: v for k, v in entry.items() if k != "hash"}
    return hashlib.sha256(json.dumps(body, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass
class Step:
    """One logged step: its number, its log entry, and the result itself."""

    seq: int
    entry: dict
    result: Result


class Session:
    def __init__(self, directory: pathlib.Path) -> None:
        self.directory = pathlib.Path(directory)
        self.id = self.directory.name
        self.log_path = self.directory / "log.jsonl"
        if not self.log_path.exists():
            raise SessionError(f"no session at {self.directory}")

    # -- opening and creating ---------------------------------------------
    @classmethod
    def create(cls, title: str, purpose: str = "", actor: str = "user",
               root: str | os.PathLike | None = None) -> "Session":
        from . import __version__

        base = sessions_root(root)
        slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40] or "session"
        name = f"{datetime.datetime.now():%Y%m%d-%H%M%S}-{slug}"
        directory, n = base / name, 1
        while directory.exists():
            n += 1
            directory = base / f"{name}-{n}"
        (directory / "steps").mkdir(parents=True)
        (directory / "log.jsonl").touch()
        session = cls(directory)
        session._append({"type": "init", "kind": "exploration", "actor": actor, "title": title, "purpose": purpose,
                         "library": f"kabbalah {__version__}", "text": torah().fingerprint()})
        return session

    @classmethod
    def open(cls, session_id: str, root: str | os.PathLike | None = None) -> "Session":
        base = sessions_root(root)
        if (base / session_id / "log.jsonl").exists():
            return cls(base / session_id)
        matches = [p for p in cls._directories(base) if session_id in p.name]
        if len(matches) != 1:
            raise SessionError(f"{'no' if not matches else 'more than one'} session matches {session_id!r} in {base}")
        return cls(matches[0])

    @classmethod
    def all(cls, root: str | os.PathLike | None = None) -> list["Session"]:
        return [cls(p) for p in cls._directories(sessions_root(root))]

    @staticmethod
    def _directories(base: pathlib.Path) -> list[pathlib.Path]:
        return sorted(p.parent for p in base.glob("*/log.jsonl")) if base.exists() else []

    # -- the log ----------------------------------------------------------
    def entries(self) -> list[dict]:
        return [json.loads(line) for line in self.log_path.read_text(encoding="utf-8").splitlines() if line]

    def _append(self, entry: dict) -> dict:
        previous = self.entries()
        entry = {"seq": len(previous), "ts": _now(), **entry, "prev": previous[-1]["hash"] if previous else ""}
        entry["hash"] = _digest(entry)
        with self.log_path.open("a", encoding="utf-8") as log:
            log.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return entry

    @property
    def info(self) -> dict:
        entries = self.entries()
        first, final = entries[0], next((e for e in entries if e["type"] == "final"), None)
        return {"id": self.id, "title": first["title"], "purpose": first["purpose"], "created": first["ts"],
                "actor": first["actor"], "status": "closed" if final else "open",
                "steps": sum(e["type"] == "step" for e in entries), "path": str(self.directory)}

    def _entry(self, seq: int, kind: str = "step") -> dict:
        for entry in self.entries():
            if entry["seq"] == seq and entry["type"] == kind:
                return entry
        raise SessionError(f"session {self.id} has no {kind} numbered {seq}")

    def _require_open(self) -> list[dict]:
        entries = self.entries()
        if any(e["type"] == "final" for e in entries):
            raise SessionError(f"session {self.id} is closed; start a new session to continue")
        return entries

    def last_step(self, text_only: bool = False) -> int | None:
        steps = [e for e in self.entries() if e["type"] == "step"
                 and (not text_only or e["output"]["kind"] == "text")]
        return steps[-1]["seq"] if steps else None

    # -- running ----------------------------------------------------------
    def output(self, seq: int) -> Result:
        """Load the stored output of a step."""
        entry = self._entry(seq)
        content = (self.directory / entry["output"]["file"]).read_text(encoding="utf-8")
        if entry["output"]["kind"] == "text":
            label = f"step {seq}"
            return Result(entry["tool"], entry["params"], "text", passage=Passage.from_tsv(content, label),
                          summary=entry["output"]["summary"])
        return Result(entry["tool"], entry["params"], "data", data=json.loads(content),
                      summary=entry["output"]["summary"])

    def run(self, tool: str, *, ref: str | None = None, text: str | None = None, from_step: int | None = None,
            note: str = "", actor: str | None = None, **params: Any) -> Step:
        """Run a tool and log it.  ``from_step`` takes the text an earlier step produced."""
        entries = self._require_open()
        passage = None
        if from_step is not None:
            earlier = self._entry(int(from_step))
            if earlier["output"]["kind"] != "text":
                raise SessionError(f"step {from_step} ({earlier['tool']}) produced data, not text, "
                                   "so it cannot feed another tool")
            passage = self.output(int(from_step)).passage
        source, origin = resolve_input(tool, ref, text, passage)
        seq = len(entries)
        if origin["source"] == "passage":
            origin = {"source": "step", "step": int(from_step)}
        if source is not None:
            origin.update(sha256=source.fingerprint(), **source.counts())
            if origin["source"] == "text" and len(origin["text"]) > INLINE_TEXT:
                path = f"steps/{seq:04d}-input.txt"
                (self.directory / path).write_text(origin.pop("text"), encoding="utf-8")
                origin["file"] = path

        started = time.perf_counter()
        result = registry.call(tool, source, **params)
        elapsed = round((time.perf_counter() - started) * 1000)

        spec = registry.get(tool)
        content = result.content()
        path = f"steps/{seq:04d}-{tool}.{'tsv' if result.kind == 'text' else 'json'}"
        (self.directory / path).write_text(content, encoding="utf-8")
        output = {"kind": result.kind, "sha256": _sha(content), "file": path, "summary": result.summary}
        if result.kind == "text":
            output.update(result.passage.counts())
        entry = self._append({"type": "step", "actor": actor or entries[0]["actor"], "tool": tool,
                              "family": spec.family, "hebrew": spec.hebrew, "source": spec.source,
                              "params": result.params, "input": origin, "output": output,
                              "note": note, "ms": elapsed})
        return Step(entry["seq"], entry, result)

    def pipeline(self, steps: Iterable, *, ref: str | None = None, text: str | None = None,
                 from_step: int | None = None, note: str = "", actor: str | None = None) -> list[Step]:
        """Run tools in sequence, logging each as its own step fed by the one before.

        A step given as a dict may carry its own ``"note"``; otherwise ``note`` is used.
        """
        steps = list(steps)
        notes = [step.get("note") or note if isinstance(step, dict) else note for step in steps]
        normalized = check_steps(normalize_steps(steps))  # checked whole first, so a mistake logs nothing
        done: list[Step] = []
        for (name, params), why in zip(normalized, notes):
            if done:
                done.append(self.run(name, from_step=done[-1].seq, note=why, actor=actor, **params))
            else:
                done.append(self.run(name, ref=ref, text=text, from_step=from_step, note=why, actor=actor, **params))
        return done

    def note(self, text: str, step: int | None = None, actor: str | None = None) -> dict:
        """Record an observation or a reason, optionally about one step."""
        entries = self._require_open()
        if step is not None:
            self._entry(int(step))
        return self._append({"type": "note", "actor": actor or entries[0]["actor"], "text": text,
                             "step": int(step) if step is not None else None})

    def finalize(self, conclusion: str = "", step: int | None = None, actor: str | None = None) -> dict:
        """Name the final output (default: the last step), record the conclusion, and close the session.

        The conclusion is a free-text summary.  Nothing checks it; see the module docstring.
        """
        entries = self._require_open()
        step = int(step) if step is not None else self.last_step()
        if step is None:
            raise SessionError("nothing to finalize: the session has no steps")
        final = self._entry(step)
        return self._append({"type": "final", "actor": actor or entries[0]["actor"], "step": step,
                             "output_sha256": final["output"]["sha256"], "conclusion": conclusion,
                             "lineage": [e["seq"] for e in self.lineage(step)]})

    # -- tracing and checking ---------------------------------------------
    def lineage(self, step: int) -> list[dict]:
        """The chain of steps that produced a step's output, earliest first."""
        chain, entry = [], self._entry(int(step))
        while True:
            chain.append(entry)
            if entry["input"].get("source") != "step":
                return chain[::-1]
            entry = self._entry(entry["input"]["step"])

    def verify(self) -> dict:
        """Check the log's integrity and replay every step from the source text."""
        problems: list[str] = []
        entries = self.entries()
        previous = ""
        for position, entry in enumerate(entries):
            if entry.get("seq") != position:
                problems.append(f"entry {position}: sequence number is {entry.get('seq')}")
            if entry.get("prev") != previous:
                problems.append(f"entry {position}: does not follow the entry before it (chain broken)")
            if entry.get("hash") != _digest(entry):
                problems.append(f"entry {position}: contents do not match its hash (edited after logging)")
            previous = entry.get("hash", "")
        if entries and entries[0].get("text", {}).get("sha256") != torah().fingerprint()["sha256"]:
            problems.append("the Torah text in use differs from the text this session was run on")

        replayed: dict[int, Result] = {}
        for entry in (e for e in entries if e["type"] == "step"):
            seq, origin = entry["seq"], entry["input"]
            stored = self.directory / entry["output"]["file"]
            if not stored.exists():
                problems.append(f"step {seq}: output file {entry['output']['file']} is missing")
            elif _sha(stored.read_text(encoding="utf-8")) != entry["output"]["sha256"]:
                problems.append(f"step {seq}: stored output does not match the logged hash")
            try:
                if origin["source"] == "step":
                    source = replayed[origin["step"]].passage.relabel(f"step {origin['step']}")
                elif origin["source"] == "text":
                    text = origin["text"] if "text" in origin else (self.directory / origin["file"]).read_text("utf-8")
                    source = Passage.from_text(text, label="text")
                elif origin["source"] == "ref":
                    source = torah().select(origin["ref"])
                else:
                    source = None
                if source is not None and source.fingerprint() != origin["sha256"]:
                    problems.append(f"step {seq}: the input text no longer matches the logged input")
                result = registry.call(entry["tool"], source, **entry["params"])
                replayed[seq] = result
                if result.fingerprint() != entry["output"]["sha256"]:
                    problems.append(f"step {seq}: re-running {entry['tool']} gives a different output")
            except (ToolError, KeyError, OSError) as error:
                problems.append(f"step {seq}: could not be re-run ({error})")
        for entry in (e for e in entries if e["type"] == "final"):
            target = next((e for e in entries if e["seq"] == entry["step"] and e["type"] == "step"), None)
            if target is None or target["output"]["sha256"] != entry["output_sha256"]:
                problems.append("the final entry does not match the step it names")
        return {"session": self.id, "ok": not problems, "entries": len(entries), "steps_replayed": len(replayed),
                "problems": problems}

    # -- reporting --------------------------------------------------------
    def report(self) -> str:
        """The session as a Markdown document: what was done, in order, and how the result was reached."""
        entries, info = self.entries(), self.info
        lines = [f"# {info['title']}", ""]
        if info["purpose"]:
            lines += [info["purpose"], ""]
        lines += ["*An exploration log. It records what was run and can be replayed, but it proves nothing: "
                  "notes and conclusions here are unchecked. Formal claims are stated as theorems and checked "
                  "by the kernel (`kabbalah prove`, `kabbalah check`).*", ""]
        text = entries[0]["text"]
        lines += [f"- Session: `{self.id}` ({info['status']})", f"- Started: {info['created']} by {info['actor']}",
                  f"- Text: {text['title']}, {text['edition']}", f"- Library: {entries[0]['library']}", "", "## Steps", ""]
        for entry in entries[1:]:
            if entry["type"] == "step":
                origin = entry["input"]
                source = {"ref": lambda: origin["ref"], "step": lambda: f"output of step {origin['step']}",
                          "text": lambda: "text: " + _clip(origin.get("text", origin.get("file", ""))),
                          "none": lambda: "—"}[origin["source"]]()
                changed = {k: v for k, v in entry["params"].items() if v is not None}
                lines += [f"### {entry['seq']}. `{entry['tool']}` — {entry['hebrew']}",
                          f"- Input: {source}",
                          f"- Parameters: `{json.dumps(changed, ensure_ascii=False)}`",
                          f"- Output: {entry['output']['summary']}",
                          f"- Stored: `{entry['output']['file']}` (sha256 `{entry['output']['sha256'][:16]}…`)",
                          f"- By {entry['actor']} at {entry['ts']}, Pardes Rimmonim {entry['source']}"]
                if entry["note"]:
                    lines.append(f"- Note: {entry['note']}")
                lines.append("")
            elif entry["type"] == "note":
                about = f" (on step {entry['step']})" if entry["step"] is not None else ""
                lines += [f"> **Note{about}, {entry['actor']}:** {entry['text']}", ""]
            elif entry["type"] == "final":
                chain = " → ".join(f"{e['seq']} `{e['tool']}`" for e in self.lineage(entry["step"]))
                first = self.lineage(entry["step"])[0]["input"]
                start = first.get("ref") or ("typed text" if first["source"] == "text" else "no text input")
                lines += ["## Result", "", f"Final output: step {entry['step']}, reached by: {start} → {chain}", ""]
                result = self.output(entry["step"])
                lines += ["```", _clip(result.passage.text if result.kind == "text" else result.summary, 2000), "```", ""]
                if entry["conclusion"]:
                    lines += [entry["conclusion"], ""]
        return "\n".join(lines)


def _clip(text: str, length: int = 200) -> str:
    return text if len(text) <= length else text[: length - 1] + "…"


# -- the active session (used by the command line) ---------------------------

def set_active(session_id: str | None, root: str | os.PathLike | None = None) -> None:
    pointer = sessions_root(root) / ".active"
    if session_id is None:
        pointer.unlink(missing_ok=True)
    else:
        pointer.parent.mkdir(parents=True, exist_ok=True)
        pointer.write_text(session_id + "\n", encoding="utf-8")


def get_active(root: str | os.PathLike | None = None) -> Session | None:
    pointer = sessions_root(root) / ".active"
    if not pointer.exists():
        return None
    try:
        return Session.open(pointer.read_text(encoding="utf-8").strip(), root)
    except SessionError:
        return None
