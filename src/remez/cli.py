"""Command line for the library.  Run ``remez --help``."""
from __future__ import annotations

import argparse
import json
import shlex
import sys

from . import agent, kernel, library, prover, proving, registry
from .corpus import torah
from .kernel import KernelError
from .narration import readable
from .language import ParseError
from .registry import FAMILIES, Result, ToolError
from .runner import pipeline, run
from .session import Session, get_active, sessions_root, set_active

EPILOG = """\
examples:
  remez tools                                   list every tool, by family
  remez describe temurah_achas_beta             parameters and source of one tool
  remez text "Exodus 14:19-21" --pointed        read the Torah
  remez run temurah_atbash --text יהוה          one tool on typed text
  remez run gematria_hechrachi --ref "Genesis 1:1" scope=word
  remez run torah_stats --ref Torah             a tool on the whole Torah
  remez pipe --ref "Genesis 1:1" temurah_albam "gematria_hechrachi scope=word"
  remez pipe --file examples/recipe.json        a long sequence kept in a JSON file

  formal claims, checked by the kernel:
  remez prove 'hechrachi(ענג) = hechrachi(נגע)'
  remez prove 'permutation(ענג, נגע)' --by 'witness([2, 3, 1])'
  remez prove 'hechrachi(atbash(ענג)) = hechrachi(גבורה)' --readable    …explained in plain English
  remez check theorems/                         check every theorem file in a folder
  remez prove 'A and B' --by 'split(chart.a, chart.b)' --import theorems/chart.kab    cite proved theorems
  remez eval 'hechrachi(atbash(נגע))'           the value of a term, and what it rests on
  remez definitions                             everything a claim may mention

  searching for proofs (whatever is found is checked by the kernel before it is shown):
  remez solve 'hechrachi(?x) = 248 and occurs(?x, torah("Torah"))'   fill the ?holes
  remez solve '?f(יהוה) = מצפץ'                 which move does this?
  remez link ענג נגע                            chains of moves that connect two texts
  remez link אברהם במדבר --out found.kab        …saved as a theorem file

  masorah, the shared library of checked theorems:
  remez library sync                            download the signed library, or bring it up to date
  remez library list --search ישראל             what is in it
  remez submit found.kab --title "What it shows" --passage "Genesis 32"     contribute a theorem file

  sessions, a notebook for exploring (they record what was run; they prove nothing):
  remez session new "Name of 72" --purpose "Derive the triplets"
  remez run temurah_shem_72 --note "three 72-letter verses"     (logged as step 1)
  remez run gematria_hechrachi --from 1 scope=word              (logged as step 2)
  remez session finalize --conclusion "..."
  remez session verify                          replay the session and check every hash
"""


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    # name=value parameters (and pipeline steps) may come after the options
    args, extra = parser.parse_known_args(argv)
    if extra and args.command == "run" and all("=" in item and not item.startswith("-") for item in extra):
        args.params += extra
    elif extra and args.command == "pipe" and not any(item.startswith("-") for item in extra):
        args.steps += extra
    elif extra:
        parser.error("unrecognized arguments: " + " ".join(extra))
    try:
        return args.handler(args) or 0
    except (ToolError, ParseError, KernelError, prover.Unsolvable, library.LibraryError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    except BrokenPipeError:
        return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="remez", description="The Ramak's letter operations on the Hebrew Torah.",
                                     epilog=EPILOG, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sessions", metavar="DIR", help="folder holding sessions (default ./sessions or $REMEZ_SESSIONS)")
    commands = parser.add_subparsers(dest="command", required=True, metavar="command")

    p = commands.add_parser("tools", help="list the tools")
    p.add_argument("--family", choices=FAMILIES)
    p.add_argument("--json", action="store_true", help="full descriptions as JSON")
    p.add_argument("--schema", action="store_true", help="tool definitions for a language-model agent")
    p.set_defaults(handler=cmd_tools)

    p = commands.add_parser("describe", help="show one tool in full")
    p.add_argument("tool")
    p.set_defaults(handler=cmd_describe)

    p = commands.add_parser("text", help="print part of the Torah")
    p.add_argument("ref", help='e.g. "Genesis 1:1-5", "Leviticus 19", "Torah"')
    p.add_argument("--pointed", action="store_true", help="with vowels and cantillation, as in the source")
    p.add_argument("--no-refs", action="store_true", help="omit the verse references")
    p.set_defaults(handler=cmd_text)

    def add_input(p: argparse.ArgumentParser) -> None:
        p.add_argument("--ref", help="Torah reference to work on")
        p.add_argument("--text", help="Hebrew text to work on ('-' reads standard input)")
        p.add_argument("--from", dest="from_step", type=int, metavar="STEP", help="output of an earlier session step")
        p.add_argument("--note", default="", help="why this step is run (stored in the session log)")
        p.add_argument("--session", metavar="ID", help="log to this session (default: the active one)")
        p.add_argument("--no-log", action="store_true", help="do not log even if a session is active")
        p.add_argument("--json", action="store_true", help="print the complete result as JSON")
        p.add_argument("--limit", type=int, default=20, help="rows or lines to show (0 = everything)")
        p.add_argument("--out", metavar="FILE", help="also write the complete output to a file")

    p = commands.add_parser("run", help="run one tool", description="Run one tool. Parameters are name=value.")
    p.add_argument("tool")
    p.add_argument("params", nargs="*", metavar="name=value")
    add_input(p)
    p.set_defaults(handler=cmd_run)

    p = commands.add_parser("pipe", help="run tools in sequence", formatter_class=argparse.RawDescriptionHelpFormatter,
                            description='Each step is a tool name with its parameters, quoted: "tool name=value".\n'
                                        "For a long sequence, write the steps in a JSON file and pass --file:\n\n"
                                        '  {"ref": "Genesis 1:1-5",\n'
                                        '   "steps": ["temurah_albam",\n'
                                        '             {"tool": "dilug_letters", "params": {"step": 3}, "note": "why"},\n'
                                        '             {"tool": "gematria_hechrachi", "params": {"scope": "verse"}}]}\n\n'
                                        "The file may also be just the list of steps. --ref, --text, --from and\n"
                                        "--note on the command line take precedence over the file.")
    p.add_argument("steps", nargs="*", metavar="step")
    p.add_argument("-f", "--file", metavar="FILE", help="read the steps (and optionally ref/text/note) from a JSON "
                                                         "file; '-' reads standard input")
    add_input(p)
    p.set_defaults(handler=cmd_pipe)

    p = commands.add_parser("call", help="run a tool from JSON arguments (for agents and scripts)")
    p.add_argument("tool")
    p.add_argument("arguments", nargs="?", default="{}", help='JSON, e.g. \'{"ref": "Genesis 1:1"}\'')
    p.add_argument("--session", metavar="ID")
    p.add_argument("--no-log", action="store_true")
    p.set_defaults(handler=cmd_call)

    p = commands.add_parser("check", help="check theorem files with the kernel",
                            description="Check every theorem in the files given (or in the .kab files of the folders "
                                        "given). Exits with status 1 if any theorem is not proved.")
    p.add_argument("paths", nargs="+", metavar="path")
    p.add_argument("--explain", action="store_true", help="show how each theorem was established, step by step")
    p.add_argument("--readable", action="store_true", help="explain each result in plain English, step by step")
    p.add_argument("--quiet", action="store_true", help="list only the theorems that failed")
    p.add_argument("--json", action="store_true", help="print the certificates as JSON")
    p.add_argument("--out", metavar="FILE", help="also write the certificates to a JSON file")
    p.add_argument("--budget", type=int, default=kernel.BUDGET, help="most work allowed per theorem")
    p.add_argument("--library", action="append", default=[], metavar="DIR",
                   help="a folder to look in for imported theorem files (may be repeated; also $REMEZ_LIBRARY)")
    p.set_defaults(handler=cmd_check)

    p = commands.add_parser("prove", help="state one claim and check it",
                            description="Check one claim. Without --by the claim is decided by evaluation. "
                                        "Exits with status 1 if it is not proved.")
    p.add_argument("claim", help="e.g. 'hechrachi(ענג) = hechrachi(נגע)'")
    p.add_argument("--by", metavar="PROOF", help="the proof, e.g. 'witness([2, 3, 1])'")
    p.add_argument("--import", dest="imports", action="append", default=[], metavar="FILE",
                   help="a theorem file whose theorems the proof may cite, as file_name.theorem_name (may be repeated)")
    p.add_argument("--readable", action="store_true", help="explain each result in plain English, step by step")
    p.add_argument("--json", action="store_true", help="print the certificate as JSON")
    p.add_argument("--budget", type=int, default=kernel.BUDGET)
    p.set_defaults(handler=cmd_prove)

    p = commands.add_parser("submit", help="contribute a theorem file to the shared library",
                            description="Submit a theorem file to the shared library. The file is checked here first; "
                                        "then it is given a number and a label and sent as a pull request, which "
                                        "merges by itself once the library's own check is clean. Needs git and the "
                                        "GitHub command line (gh), signed in to an account that may contribute.")
    p.add_argument("file", help="the theorem file (.kab)")
    p.add_argument("--exegesis", metavar="FILE", help="a Markdown file that explains it, kept beside the theorem file")
    p.add_argument("--title", help="what the entry shows; it also labels the file. Default: the file's own "
                                   "'-- Title:' line, or its first comment")
    p.add_argument("--passage", help="the part of the Torah it concerns, e.g. 'Genesis 32:23-33'")
    p.add_argument("--to", default=DEFAULT_LIBRARY, metavar="LIBRARY", help=f"the library (default: {DEFAULT_LIBRARY})")
    p.add_argument("--dry-run", action="store_true", help="prepare and check everything, and send nothing")
    p.add_argument("--wait", action="store_true", help="wait to see whether it merged")
    p.set_defaults(handler=cmd_submit)

    p = commands.add_parser("library", help="shared libraries of checked theorems: sync, list, verify",
                            description="A shared library is a repository of checked theorem files that many people "
                                        "add to. Its automated check signs a manifest of everything proved. After "
                                        "'sync', a theorem file can cite an entry: import \"masorah/0007-label\".")
    actions = p.add_subparsers(dest="action", metavar="action", required=True)
    a = actions.add_parser("sync", help="download the signed library, or bring it up to date, and verify it")
    a.add_argument("name", nargs="?", default=DEFAULT_LIBRARY)
    a.set_defaults(handler=cmd_library_sync)
    a = actions.add_parser("list", help="list the entries of the copy on this machine")
    a.add_argument("name", nargs="?", default=DEFAULT_LIBRARY)
    a.add_argument("--search", default="", metavar="TEXT", help="only entries that mention this (Hebrew or English)")
    a.add_argument("--json", action="store_true")
    a.set_defaults(handler=cmd_library_list)
    a = actions.add_parser("verify", help="check a copy against its signed manifest")
    a.add_argument("name", nargs="?", default=DEFAULT_LIBRARY)
    a.add_argument("--path", metavar="DIR", help="a copy somewhere else than the usual place")
    a.set_defaults(handler=cmd_library_verify)
    a = actions.add_parser("add", help="make another library known on this machine")
    a.add_argument("name")
    a.add_argument("repository", help="a GitHub owner/name, or any address git can clone")
    a.add_argument("--key", required=True, help="the public key the library signs with, or a file holding it")
    a.set_defaults(handler=cmd_library_add)
    a = actions.add_parser("tidy", help="for a library's maintainers: list what breaks the library's rules")
    a.add_argument("path", nargs="?", default=".")
    a.set_defaults(handler=cmd_library_tidy)
    a = actions.add_parser("check-submission", help="for a library's automated check: judge one submission")
    a.add_argument("--base", required=True, metavar="DIR", help="the library before the submission")
    a.add_argument("--head", required=True, metavar="DIR", help="the library with the submission applied")
    a.add_argument("--number", type=int, help=argparse.SUPPRESS)  # once the entry's number; no longer used
    a.set_defaults(handler=cmd_library_check_submission)
    a = actions.add_parser("manifest", help="for a library's automated check: check everything, write the manifest")
    a.add_argument("path", nargs="?", default=".")
    a.add_argument("--name", required=True, help="the library's name")
    a.add_argument("--commit", help="the commit being described")
    a.add_argument("--sign", metavar="KEYFILE", help="sign the manifest with this private key")
    a.set_defaults(handler=cmd_library_manifest)

    def add_search(p: argparse.ArgumentParser) -> None:
        p.add_argument("--limit", type=int, default=10, help="most results to show")
        p.add_argument("--pool", default="Torah", metavar="REF",
                       help="the text whose words are candidates and the base for base rates (default: Torah)")
        p.add_argument("--explain", action="store_true", help="show the kernel's full report for each result")
        p.add_argument("--readable", action="store_true", help="explain each result in plain English, step by step")
        p.add_argument("--out", metavar="FILE", help="write what is found as a theorem file")
        p.add_argument("--json", action="store_true", help="print the results as JSON")

    p = commands.add_parser("solve", help="fill the ?holes of a goal and prove the result",
                            description="Search for values that make a goal true. A goal is a claim with holes: "
                                        "?x where a value, a setting or a function belongs. Each result is a "
                                        "complete theorem with its proof, checked by the kernel. A goal without "
                                        "holes is simply proved, with witnesses found for you. Exits with status "
                                        "1 if nothing is found.")
    p.add_argument("goal", help="e.g. 'hechrachi(?x) = 248 and occurs(?x, torah(\"Torah\"))'")
    add_search(p)
    p.set_defaults(handler=cmd_solve)

    p = commands.add_parser("link", help="find chains of moves that connect two texts",
                            description="Apply every known move to the first text, to a small depth, and report "
                                        "each way the result matches the second: the same text, the same letters "
                                        "in another order, or the same value under a reckoning. Links are listed "
                                        "cheapest first, each with its base rate: how many words stand in the "
                                        "same relation. Each is a theorem checked by the kernel.")
    p.add_argument("source", help="a Hebrew word, quoted words, or torah(\"…\")")
    p.add_argument("target", help="a text, or a number")
    p.add_argument("--depth", type=int, default=2, help="most moves in a chain, 0–3 (default 2)")
    p.add_argument("--families", metavar="LIST", help="only these families, comma-separated: "
                                                      + ", ".join(prover.FAMILIES))
    p.add_argument("--max-shared", type=int, metavar="N", help="drop links whose relation more than N words share")
    add_search(p)
    p.set_defaults(handler=cmd_link)

    p = commands.add_parser("eval", help="evaluate a term with the kernel")
    p.add_argument("term", help="e.g. 'hechrachi(atbash(נגע))'")
    p.set_defaults(handler=cmd_eval)

    p = commands.add_parser("definitions", help="list everything a claim may mention")
    p.add_argument("--json", action="store_true")
    p.set_defaults(handler=cmd_definitions)

    p = commands.add_parser("session", help="a notebook for exploring: start, inspect, verify and close sessions",
                            description="Sessions record what was run while exploring, so drafts can be traced and "
                                        "repeated. They make no formal claims: to assert that something is true, "
                                        "state it as a theorem and check it with 'remez prove' or 'remez check'.")
    actions = p.add_subparsers(dest="action", required=True, metavar="action")
    a = actions.add_parser("new", help="start a session and make it active")
    a.add_argument("title")
    a.add_argument("--purpose", default="")
    a.add_argument("--actor", default="user", help='who is working, e.g. "user" or "agent:claude"')
    a.set_defaults(handler=cmd_session_new)
    a = actions.add_parser("list", help="list sessions")
    a.set_defaults(handler=cmd_session_list)
    a = actions.add_parser("use", help="make a session the active one")
    a.add_argument("id")
    a.set_defaults(handler=cmd_session_use)
    for name, helptext, handler in (("show", "print the log of a session, or one step's output", cmd_session_show),
                                    ("verify", "check the hash chain and replay every step", cmd_session_verify),
                                    ("report", "write the session as Markdown", cmd_session_report)):
        a = actions.add_parser(name, help=helptext)
        a.add_argument("id", nargs="?", help="session id or part of it (default: the active session)")
        if name == "show":
            a.add_argument("--step", type=int, help="print the complete output of this step")
            a.add_argument("--json", action="store_true", help="print the raw log entries")
        if name == "report":
            a.add_argument("--out", metavar="FILE", help="write to a file (default: report.md in the session folder)")
            a.add_argument("--stdout", action="store_true")
        a.set_defaults(handler=handler)
    a = actions.add_parser("note", help="add a note to the active session")
    a.add_argument("text")
    a.add_argument("--step", type=int)
    a.add_argument("--actor")
    a.set_defaults(handler=cmd_session_note)
    a = actions.add_parser("finalize", help="name the final output, record a summary, close the session")
    a.add_argument("--conclusion", default="", help="a free-text summary of what was found (not checked)")
    a.add_argument("--step", type=int, help="the step whose output is final (default: the last)")
    a.add_argument("--actor")
    a.set_defaults(handler=cmd_session_finalize)
    return parser

DEFAULT_LIBRARY = "masorah"

# -- helpers ---------------------------------------------------------------

def parse_params(pairs: list[str]) -> dict:
    params = {}
    for pair in pairs:
        name, equals, value = pair.partition("=")
        if not equals:
            raise ToolError(f"parameters are written name=value; got {pair!r}")
        try:
            params[name] = json.loads(value)
        except ValueError:
            params[name] = value
    return params


def pick_session(args: argparse.Namespace, required: bool = False, or_latest: bool = False) -> Session | None:
    if getattr(args, "no_log", False):
        return None
    chosen = getattr(args, "session", None) or getattr(args, "id", None)
    session = Session.open(chosen, args.sessions) if chosen else get_active(args.sessions)
    if session is None and or_latest:  # reading commands fall back to the most recent session
        session = (Session.all(args.sessions) or [None])[-1]
    if session is None and required:
        raise ToolError('no active session; start one with: remez session new "title"')
    return session


def read_text(args: argparse.Namespace) -> str | None:
    return sys.stdin.read() if args.text == "-" else args.text


def show(result: Result, args: argparse.Namespace) -> None:
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            handle.write(result.content())
    if args.json:
        print(json.dumps(result.to_json(), ensure_ascii=False, indent=1))
        return
    limit = args.limit or None
    if result.kind == "text":
        lines = result.passage.lines
        for line in lines[:limit]:
            print((f"{line.ref}\t" if line.ref and len(lines) > 1 else "") + " ".join(line.words))
        if limit and len(lines) > limit:
            print(f"… {len(lines) - limit} more lines (--limit 0 for all, --out FILE to save)")
    else:
        data = registry.compact(result.data, limit) if limit else result.data
        print(json.dumps(data, ensure_ascii=False, indent=1))
    print(f"[{result.tool}] {result.summary}", file=sys.stderr)

# -- commands --------------------------------------------------------------

def cmd_tools(args: argparse.Namespace) -> None:
    if args.schema:
        print(json.dumps(agent.tool_definitions(args.family), ensure_ascii=False, indent=1))
    elif args.json:
        print(json.dumps([t.describe() for t in registry.catalogue(args.family)], ensure_ascii=False, indent=1))
    else:
        for family, title in FAMILIES.items():
            tools = registry.catalogue(family) if args.family in (None, family) else []
            if tools:
                print(f"\n{title}")
                for t in tools:
                    kind = "→ text" if t.returns == "text" else "→ data"
                    first = t.summary.split(". ")[0].split(": ")[0].rstrip(".")
                    print(f"  {t.name:26} {kind}  {first if len(first) <= 88 else first[:87] + '…'}")
        print(f"\n{len(registry.catalogue(args.family))} tools. 'remez describe NAME' shows parameters.")


def cmd_describe(args: argparse.Namespace) -> None:
    t = registry.get(args.tool)
    print(f"{t.name} — {t.hebrew}")
    print(f"  family: {t.family}    source: Pardes Rimmonim {t.source}")
    print(f"  takes: {'text (--ref, --text or --from)' if t.takes == 'text' else 'no text, parameters only'}"
          f"    returns: {t.returns}")
    if t.default_ref:
        print(f"  default text: {t.default_ref}")
    print(f"\n  {t.summary}\n")
    for p in t.params:
        default = "required" if p.required else f"default {json.dumps(p.default, ensure_ascii=False)}"
        choices = f" [{' | '.join(map(str, p.choices))}]" if p.choices else ""
        print(f"  {p.name} ({p.type}, {default}){choices}\n      {p.help}")
    if t.example:
        print(f"\n  example: {t.example}")


def cmd_text(args: argparse.Namespace) -> None:
    for verse in torah().span(args.ref):
        body = " ".join(verse.pointed.split()).replace("־ ", "־") if args.pointed else " ".join(verse.words)
        print(body if args.no_refs else f"{verse.ref}\t{body}")


def cmd_run(args: argparse.Namespace) -> None:
    session, params = pick_session(args), parse_params(args.params)
    if session is None:
        if args.from_step is not None:
            raise ToolError("--from needs a session")
        show(run(args.tool, ref=args.ref, text=read_text(args), **params), args)
        return
    step = session.run(args.tool, ref=args.ref, text=read_text(args), from_step=args.from_step,
                       note=args.note, **params)
    show(step.result, args)
    print(f"logged as step {step.seq} of session {session.id}", file=sys.stderr)


def load_recipe(path: str) -> dict:
    """Read a JSON recipe: a list of steps, or an object with "steps" and optionally ref, text, from_step, note."""
    try:
        raw = sys.stdin.read() if path == "-" else open(path, encoding="utf-8").read()
        recipe = json.loads(raw)
    except OSError as error:
        raise ToolError(f"cannot read {path}: {error.strerror}") from None
    except ValueError as error:
        raise ToolError(f"{path} is not valid JSON: {error}") from None
    if isinstance(recipe, list):
        recipe = {"steps": recipe}
    unknown = set(recipe) - {"steps", "ref", "text", "from_step", "note", "title", "about"} if isinstance(recipe, dict) else {"?"}
    if unknown or not isinstance(recipe.get("steps"), list):
        raise ToolError(f"{path} must be a list of steps, or an object with a \"steps\" list and optionally "
                        "ref, text, from_step, note")
    for step in recipe["steps"]:
        if not (isinstance(step, str) or (isinstance(step, dict) and isinstance(step.get("tool"), str)
                                          and set(step) <= {"tool", "params", "note"})):
            raise ToolError(f"each step in {path} is a tool name or {{\"tool\": ..., \"params\": {{...}}, "
                            f"\"note\": ...}}; got {json.dumps(step, ensure_ascii=False)}")
    return recipe


def cmd_pipe(args: argparse.Namespace) -> None:
    recipe = load_recipe(args.file) if args.file else {"steps": []}
    if args.file == "-" and args.text == "-":
        raise ToolError("standard input cannot supply both the recipe and the text")
    steps = list(recipe["steps"])
    for spec in args.steps:  # steps on the command line follow those in the file
        name, *pairs = shlex.split(spec)
        steps.append({"tool": name, "params": parse_params(pairs)})
    if not steps:
        raise ToolError("no steps: give them as arguments or in a JSON file with --file")
    # the command line overrides where the file says the text comes from
    if args.ref is None and args.text is None and args.from_step is None:
        args.ref, args.text, args.from_step = recipe.get("ref"), recipe.get("text"), recipe.get("from_step")
    args.note = args.note or recipe.get("note", "")
    session = pick_session(args)
    if session is None:
        if args.from_step is not None:
            raise ToolError("--from needs a session")
        results = pipeline(steps, ref=args.ref, text=read_text(args))
    else:
        done = session.pipeline(steps, ref=args.ref, text=read_text(args), from_step=args.from_step, note=args.note)
        results = [s.result for s in done]
        print(f"logged as steps {done[0].seq}–{done[-1].seq} of session {session.id}", file=sys.stderr)
    for result in results[:-1]:
        print(f"[{result.tool}] {result.summary}", file=sys.stderr)
    show(results[-1], args)


def cmd_call(args: argparse.Namespace) -> int:
    try:
        arguments = json.loads(args.arguments)
    except ValueError as error:
        raise ToolError(f"arguments must be JSON: {error}") from None
    result = agent.handle(args.tool, arguments, session=pick_session(args))
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 1 if "error" in result else 0


def cmd_check(args: argparse.Namespace) -> int:
    files = proving.theorem_files(args.paths)
    if not files:
        raise ToolError(f"no {proving.EXTENSION} files in {', '.join(args.paths)}")
    loader = proving.Loader(args.budget, args.library)  # one run: each file is checked once
    reports = [proving.file_report(path, args.budget, loader) for path in files]
    as_json = [{**r, "certificates": [c.to_json() for c in r["certificates"]]} for r in reports]
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            json.dump(as_json, handle, ensure_ascii=False, indent=1)
    proved = failed = unreadable = 0
    for report in reports:
        certificates = report["certificates"]
        proved += sum(c.proved for c in certificates)
        failed += sum(not c.proved for c in certificates)
        unreadable += report["error"] is not None
        if args.json:
            continue
        print(f"{report['file']}")
        if report["error"]:
            print(f"  ✗ could not be read: {report['error']}")
        for certificate in certificates:
            if not (args.quiet and certificate.proved):
                text = readable(certificate) + "\n" if args.readable else proving.describe(certificate, args.explain)
                print("  " + text.replace("\n", "\n  "))
    if args.json:
        print(json.dumps(as_json, ensure_ascii=False, indent=1))
    else:
        print(f"\n{proved + failed} theorems: {proved} proved, {failed} not proved"
              + (f", {unreadable} file(s) unreadable" if unreadable else "") + f"  (kernel {kernel.VERSION})")
    return 1 if failed or unreadable else 0


def cmd_submit(args: argparse.Namespace) -> int:
    result = library.submit(library.get(args.to), args.file, args.exegesis, args.title, args.passage,
                            dry_run=args.dry_run, wait=args.wait, log=lambda message: print(message, file=sys.stderr))
    if args.dry_run:
        print(result["text"], end="")
    else:
        print(result["url"])
    return 1 if result["state"] in ("failed", "closed") else 0


def cmd_library_sync(args: argparse.Namespace) -> None:
    chosen = library.get(args.name)
    manifest = library.sync(chosen, log=lambda message: print(message, file=sys.stderr))
    print(f"{chosen.name}: {manifest['entries']} entries, {manifest['theorems']} theorems, signed "
          f"{manifest['generated']}; signature and files verified")
    print(f"kept in {chosen.home}")
    print(f'cite an entry with:  import "{chosen.name}/NNNN-label"   (remez library list shows them)')


def cmd_library_list(args: argparse.Namespace) -> None:
    manifest = library.manifest_of(library.get(args.name))
    found = library.search(manifest, args.search)
    if args.json:
        print(json.dumps(found, ensure_ascii=False, indent=1))
        return
    for entry in found:
        stem = entry["file"].rsplit("/", 1)[-1][:-4]
        print(f"{entry['id']}  {entry['title']}" + (f"  ({entry['passage']})" if entry["passage"] else ""))
        for theorem in entry["theorems"]:
            print(f"        {theorem['name']} : {theorem['statement']}")
        print(f'        import "{manifest["library"]}/{stem}"' + ("   has an exegesis" if entry["exegesis"] else ""))
    print(f"\n{len(found)} of {manifest['entries']} entries  ({manifest['library']}, signed {manifest['generated']})")


def cmd_library_verify(args: argparse.Namespace) -> None:
    chosen = library.get(args.name)
    manifest = library.verify(args.path or chosen.home, chosen.signer)
    print(f"{chosen.name}: the signature is good and all {manifest['entries']} entries match the manifest "
          f"(signed {manifest['generated']}, checked by kernel {manifest['checked_by']['kernel']})")


def cmd_library_add(args: argparse.Namespace) -> None:
    added = library.add(args.name, args.repository, args.key)
    print(f"{added.name} is now known here; fetch it with: remez library sync {added.name}")


def cmd_library_tidy(args: argparse.Namespace) -> int:
    wrong = library.problems(args.path)
    print("\n".join(wrong) if wrong else f"tidy: {len(library.entries(args.path))} entries, nothing out of place")
    return 1 if wrong else 0


def cmd_library_check_submission(args: argparse.Namespace) -> int:
    report = library.check_submission(args.base, args.head, kernel.BUDGET)
    for certificate in report["certificates"]:
        print(proving.describe(certificate))
    if report["problems"]:
        print("\nNot accepted:" if report["certificates"] else "Not accepted:")
        for problem in report["problems"]:
            print(f"- {problem}")
        return 1
    print(f"\nClean: {report['entry']} adds {len(report['certificates'])} theorem(s), all proved "
          f"(kernel {kernel.VERSION}).")
    return 0


def cmd_library_manifest(args: argparse.Namespace) -> int:
    import pathlib
    manifest, wrong = library.build_manifest(args.path, args.name, args.commit)
    if wrong:
        print("Not signed, because the library is not clean:", file=sys.stderr)
        for problem in wrong:
            print(f"- {problem}", file=sys.stderr)
        return 1
    root = pathlib.Path(args.path)
    (root / library.MANIFEST).write_text(library.manifest_text(manifest), encoding="utf-8")
    (root / library.INDEX).write_text(library.index(manifest), encoding="utf-8")
    if args.sign:
        library.sign(root / library.MANIFEST, args.sign)
    print(f"{manifest['entries']} entries, {manifest['theorems']} theorems, all proved; wrote {library.MANIFEST} and "
          f"{library.INDEX}" + (f", and signed it ({library.SIGNATURE})" if args.sign else ""))
    return 0


def cmd_prove(args: argparse.Namespace) -> int:
    certificate = proving.prove(args.claim, args.by, budget=args.budget, imports=args.imports)
    if args.json:
        print(json.dumps(certificate.to_json(), ensure_ascii=False, indent=1))
    else:
        print(readable(certificate) if args.readable else proving.describe(certificate, explain=True))
    return 0 if certificate.proved else 1


def show_search(search: prover.Search, args: argparse.Namespace, prefix: str) -> int:
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            handle.write(prover.as_theorems(search, prefix))
    if args.json:
        print(json.dumps(search.to_json(), ensure_ascii=False, indent=1))
        return 0 if search.found else 1
    more = "" if search.complete else " or more"
    shown = f" (showing {len(search.found)})" if search.total > len(search.found) else ""
    print(f"{search.goal}\n{search.total}{more} found{shown}." + "".join(f" {note}." for note in search.notes))
    for number, found in enumerate(search.found, 1):
        head = f"cost {found.cost}   " if found.cost is not None else ""
        filled = ", ".join(f"{hole} = {value}" for hole, value in found.filled.items())
        print(f"\n{number}. {head}{filled or found.statement}")
        if filled:
            print(f"   {found.statement}")
        print(f"   by {found.proof}")
        for note in found.notes + ([prover.base_rate(found)] if found.shared_by is not None else []):
            print(f"   {note}")
        if args.explain:
            print("   " + proving.describe(found.certificate, explain=True).replace("\n", "\n   "))
        if args.readable:
            print("\n   In plain words: " + readable(found.certificate).replace("\n", "\n   "))
    if search.found:
        print(f"\nEach result above is a theorem checked by the kernel (kernel {kernel.VERSION})."
              + (f" Saved to {args.out}." if args.out else ""))
    return 0 if search.found else 1


def cmd_solve(args: argparse.Namespace) -> int:
    return show_search(prover.solve(args.goal, pool=args.pool, limit=args.limit), args, "found")


def cmd_link(args: argparse.Namespace) -> int:
    families = tuple(f.strip() for f in args.families.split(",")) if args.families else None
    search = prover.link(args.source, args.target, depth=args.depth, families=families, pool=args.pool,
                         limit=args.limit, max_shared=args.max_shared)
    return show_search(search, args, "link")


def cmd_eval(args: argparse.Namespace) -> None:
    value, assumptions = proving.evaluate(args.term)
    print(kernel.show_value(value))
    print("\n".join(proving.rests_on(assumptions)), file=sys.stderr)


def cmd_definitions(args: argparse.Namespace) -> None:
    print(json.dumps(proving.vocabulary(), ensure_ascii=False, indent=1) if args.json else proving.describe_vocabulary())


def cmd_session_new(args: argparse.Namespace) -> None:
    session = Session.create(args.title, args.purpose, args.actor, args.sessions)
    set_active(session.id, args.sessions)
    print(f"session {session.id} started and active\n  {session.directory}\n"
          "  (a notebook: it records what you run. To assert a result, use 'remez prove'.)")


def cmd_session_list(args: argparse.Namespace) -> None:
    active = get_active(args.sessions)
    sessions = Session.all(args.sessions)
    if not sessions:
        print(f"no sessions in {sessions_root(args.sessions)}")
    for session in sessions:
        info = session.info
        mark = "*" if active and active.id == session.id else " "
        print(f"{mark} {info['id']:50} {info['status']:6} {info['steps']:3} steps  {info['title']}")


def cmd_session_use(args: argparse.Namespace) -> None:
    session = Session.open(args.id, args.sessions)
    set_active(session.id, args.sessions)
    print(f"session {session.id} is now active")


def cmd_session_show(args: argparse.Namespace) -> None:
    session = pick_session(args, required=True, or_latest=True)
    if args.step is not None:
        sys.stdout.write(session.output(args.step).content())
        return
    if args.json:
        print(json.dumps(session.entries(), ensure_ascii=False, indent=1))
        return
    info = session.info
    print(f"{info['title']}  [{info['id']}, {info['status']}]")
    if info["purpose"]:
        print(f"  {info['purpose']}")
    for entry in session.entries()[1:]:
        if entry["type"] == "step":
            brief = agent._brief(entry)
            params = " ".join(f"{k}={json.dumps(v, ensure_ascii=False)}" for k, v in brief["params"].items())
            print(f"\n{entry['seq']:>3}  {entry['tool']}  ← {brief['input']}   ({entry['actor']}, {entry['ts']})")
            if params:
                print(f"     {params}")
            print(f"     → {entry['output']['summary']}")
            print(f"     sha256 {entry['output']['sha256'][:16]}…  {entry['output']['file']}")
            if entry["note"]:
                print(f"     note: {entry['note']}")
        elif entry["type"] == "note":
            about = f" on step {entry['step']}" if entry["step"] is not None else ""
            print(f"\n{entry['seq']:>3}  note{about} ({entry['actor']}): {entry['text']}")
        else:
            chain = " → ".join(str(n) for n in entry["lineage"])
            print(f"\n{entry['seq']:>3}  FINAL: step {entry['step']} (lineage {chain})\n     {entry['conclusion']}")


def cmd_session_verify(args: argparse.Namespace) -> int:
    report = pick_session(args, required=True, or_latest=True).verify()
    if report["ok"]:
        print(f"verified: {report['entries']} entries, hash chain intact, "
              f"{report['steps_replayed']} steps replayed with identical output")
        return 0
    print(f"NOT verified: session {report['session']}")
    for problem in report["problems"]:
        print(f"  - {problem}")
    return 1


def cmd_session_report(args: argparse.Namespace) -> None:
    session = pick_session(args, required=True, or_latest=True)
    text = session.report()
    if args.stdout:
        print(text)
        return
    path = args.out or str(session.directory / "report.md")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    print(f"wrote {path}")


def cmd_session_note(args: argparse.Namespace) -> None:
    session = pick_session(args, required=True)
    entry = session.note(args.text, args.step, args.actor)
    print(f"note logged as entry {entry['seq']} of session {session.id}")


def cmd_session_finalize(args: argparse.Namespace) -> None:
    session = pick_session(args, required=True)
    entry = session.finalize(args.conclusion, args.step, args.actor)
    active = get_active(args.sessions)
    if active and active.id == session.id:
        set_active(None, args.sessions)
    print(f"session {session.id} closed; final output is step {entry['step']} "
          f"(lineage {' → '.join(map(str, entry['lineage']))})")


if __name__ == "__main__":
    sys.exit(main())
