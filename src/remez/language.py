"""Reading claims and proofs written as text.

This is a front end, not part of the kernel: it turns what a person or a
program wrote into the kernel's data (:mod:`remez.kernel.terms`).  The
kernel then writes the claim back in its own canonical spelling, so a reader
can confirm that what was checked is what was meant.

A file is a sequence of definitions and theorems::

    -- a comment runs to the end of the line
    def sea := torah("Exodus 14:19-21")

    theorem first_triplet : word(shem_72(sea), 1) = והו

    theorem delight_affliction :
        permutation(ענג, נגע) and hechrachi(ענג) = hechrachi(נגע)
    by split(witness([2, 3, 1], decide), decide)

Terms
    ``חסד``  a Hebrew word · ``"אל מלך נאמן"``  several words (``/`` starts a new verse)
    ``torah("Genesis 1:1")``  a place in the Torah · ``72``  a number · ``[2, 3, 1]``  a list
    ``pointed("אִבָ")``  Hebrew typed with its vowels · ``pointed_torah("Genesis 1:1")``  the Torah with its vowels
    ``vocalize(אב, vowels=[hiriq, qamats])``  vowels given by name
    ``atbash(x)``, ``shemi(x, milui=yod)``  a function, with settings as ``name=value``
    ``a + b``, ``a - b``, ``a * b``  arithmetic · ``1..22``  a range of numbers

Propositions
    ``s = t``  ``!=``  ``<``  ``<=``  ``>``  ``>=``
    ``P and Q``  ``P or Q``  ``not P``  ``(P)``
    ``exists x in LIST, P``  ``forall x in LIST, P``
    ``permutation(a, b)``  ``occurs(w, x)``  ``mishkal(a, b)``

Proofs
    ``decide``  ``split(p, …)``  ``case(n, p)``  ``witness(term, p)``
    A theorem with no ``by`` is proved by ``decide``.

Lemmas
    A theorem may cite one checked before it, by name:
    ``earlier_theorem``  ``part(earlier_theorem, 2)``  ``instance(earlier_theorem, term)``
    ``import "chart.kab"`` brings in another file's theorems, cited as ``chart.name``;
    ``import "path/file.kab" as short`` chooses the prefix.

Goals
    A goal for the prover (``remez solve``) is a proposition with holes: ``?x`` where a
    value, a setting or a function belongs.  ``hechrachi(?x) = 248``, ``wheel(אב, offset=?k) = תש``,
    ``?f(ענג) = נגע``.  Holes are not part of the language the kernel checks.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from . import hebrew
from .kernel.checker import PREDICATES
from .kernel.terms import (All, Arith, Call, Case, Cite, Compare, Decide, Either, Instance, ListOf, Literal, Name,
                           Not, Part, Pointed, Predicate, Quantified, Reference, Split, Text, Theorem, Witness)


class ParseError(Exception):
    def __init__(self, message: str, line: int) -> None:
        super().__init__(f"line {line}: {message}")
        self.line = line


_TOKEN = re.compile(r"""
    (?P<space>[\s‎‏‪-‮⁦-⁩]+)
  | (?P<comment>--[^\n]*)
  | (?P<string>"[^"\n]*")
  | (?P<hebrew>[֑-״]+)
  | (?P<number>\d+)
  | (?P<hole>\?[A-Za-z_][A-Za-z0-9_]*)
  | (?P<word>[A-Za-z_][A-Za-z0-9_]*)
  | (?P<mark>:=|\.\.|!=|<=|>=|[()\[\],:=<>+\-*.])
  | (?P<sign>[∧∨¬∃∀≠≤≥])
""", re.VERBOSE)

_SIGNS = {"∧": ("word", "and"), "∨": ("word", "or"), "¬": ("word", "not"), "∃": ("word", "exists"),
          "∀": ("word", "forall"), "≠": ("mark", "!="), "≤": ("mark", "<="), "≥": ("mark", ">=")}
_RESERVED = {"theorem", "def", "by", "and", "or", "not", "exists", "forall", "in",
             "decide", "split", "case", "witness", "part", "instance", "import", "as",
             "torah", "pointed", "pointed_torah"}
_VOWEL_MARKS = re.compile("[\u05b0-\u05bb\u05c7]")
_COMPARISONS = ("=", "!=", "<", "<=", ">", ">=")
#: Words that cannot name a theorem or an import.  (``torah`` can: an import may well be called that.)
_STRUCTURE = {"theorem", "def", "by", "and", "or", "not", "exists", "forall", "in", "import", "as",
              "decide", "split", "case", "witness", "part", "instance"}


@dataclass(frozen=True)
class Import:
    path: str  # as written, e.g. "chart.kab"
    name: str  # the prefix its theorems are cited by: chart.delight_affliction
    line: int


@dataclass
class Module:
    """Everything a theorem file says: what it imports, its definitions, and its theorems."""

    imports: list
    definitions: dict
    theorems: list


@dataclass(frozen=True)
class Token:
    kind: str
    text: str
    line: int


def tokenize(source: str) -> list[Token]:
    tokens, position, line = [], 0, 1
    while position < len(source):
        match = _TOKEN.match(source, position)
        if not match:
            raise ParseError(f"unexpected character {source[position]!r}", line)
        kind, text = match.lastgroup, match.group()
        if kind == "sign":
            kind, text = _SIGNS[text]
        if kind not in ("space", "comment"):
            tokens.append(Token(kind, text, line))
        line += match.group().count("\n")
        position = match.end()
    tokens.append(Token("end", "", line))
    return tokens


def text_literal(source: str, line: int = 0) -> Text:
    """Hebrew as typed, to a consonantal text: ``/`` separates verses.

    Vowel signs are not dropped silently.  A plain literal is consonants only,
    so text typed with vowels is refused here; ``pointed("…")`` keeps them.
    """
    if _VOWEL_MARKS.search(source):
        raise ParseError(f'{source} is written with vowels; write pointed("{source}") to keep them, '
                         "or type it without", line)
    lines = tuple(tuple(hebrew.words_of(part)) for part in source.split("/"))
    lines = tuple(words for words in lines if words)
    if source.strip() and not lines:
        raise ParseError(f'"{source}" contains no Hebrew letters', line)
    return Text(lines)


def is_hole(node) -> bool:
    """A hole is a name beginning with ``?``: a blank for the prover to fill.  The kernel refuses them."""
    return isinstance(node, Name) and node.name.startswith("?")


class Parser:
    def __init__(self, source: str, holes: bool = False) -> None:
        self.tokens = tokenize(source)
        self.at = 0
        self.holes = holes  # only a goal for the prover may contain ?holes

    # -- token handling ---------------------------------------------------
    @property
    def token(self) -> Token:
        return self.tokens[self.at]

    def peek(self, *texts: str) -> bool:
        return self.token.kind in ("word", "mark") and self.token.text in texts

    def take(self, *texts: str) -> Token | None:
        if self.peek(*texts):
            self.at += 1
            return self.tokens[self.at - 1]
        return None

    def expect(self, text: str) -> Token:
        token = self.take(text)
        if token is None:
            raise self.error(f"expected {text!r}")
        return token

    def error(self, message: str) -> ParseError:
        found = self.token.text or "the end of the text"
        return ParseError(f"{message}, but found {found!r}", self.token.line)

    def name(self, what: str) -> str:
        if self.token.kind != "word" or self.token.text in _RESERVED:
            raise self.error(f"expected {what}")
        self.at += 1
        return self.tokens[self.at - 1].text

    # -- files ------------------------------------------------------------
    def module(self) -> Module:
        imports: list[Import] = []
        definitions: dict = {}
        theorems: list[Theorem] = []
        while self.token.kind != "end":
            if self.peek("import"):
                line = self.expect("import").line
                if self.token.kind != "string":
                    raise self.error('expected a file in quotes, as in import "chart.kab"')
                path = self.token.text[1:-1]
                self.at += 1
                stem = re.sub(r"\.kab$", "", path.replace("\\", "/").rsplit("/", 1)[-1])
                # an entry of a shared library, 0007-israel-rearranged, is cited as israel_rearranged
                stem = re.sub(r"^\d+[-_]", "", stem).replace("-", "_")
                name = self.label("a name for the import") if self.take("as") else stem
                if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) or name in _STRUCTURE:
                    raise ParseError(f'"{path}" needs a name to be cited by: import "{path}" as some_name', line)
                if name in [i.name for i in imports]:
                    raise ParseError(f"two imports are both called {name}; rename one with 'as'", line)
                imports.append(Import(path, name, line))
            elif self.take("def"):
                name = self.name("a name for the definition")
                if name in definitions:
                    raise self.error(f"{name} is defined twice")
                self.expect(":=")
                definitions[name] = self.term()
            elif self.peek("theorem"):
                theorems.append(self.theorem())
            else:
                raise self.error("expected 'theorem' or 'def'")
        names = [t.name for t in theorems]
        for name in names:
            if names.count(name) > 1:
                raise ParseError(f"two theorems are named {name}", next(t.line for t in theorems if t.name == name))
        return Module(imports, definitions, theorems)

    def label(self, what: str) -> str:
        """A name for a theorem or an import: any word that is not part of the notation's structure."""
        if self.token.kind != "word" or self.token.text in _STRUCTURE:
            raise self.error(f"expected {what}")
        self.at += 1
        return self.tokens[self.at - 1].text

    def reference(self) -> str:
        """The name of a theorem to cite: its own name, or import.name for one from an imported file."""
        name = self.label("the name of a theorem")
        while self.take("."):
            name += "." + self.label("the name of a theorem")
        return name

    def theorem(self) -> Theorem:
        line = self.expect("theorem").line
        name = self.name("a name for the theorem")
        self.expect(":")
        statement = self.proposition()
        proof = self.proof() if self.take("by") else Decide()
        return Theorem(name, statement, proof, line)

    # -- propositions -----------------------------------------------------
    def proposition(self):
        parts = [self.conjunction()]
        while self.take("or"):
            parts.append(self.conjunction())
        return parts[0] if len(parts) == 1 else Either(tuple(parts))

    def conjunction(self):
        parts = [self.negation()]
        while self.take("and"):
            parts.append(self.negation())
        return parts[0] if len(parts) == 1 else All(tuple(parts))

    def negation(self):
        if self.take("not"):
            return Not(self.negation())
        if self.peek("exists", "forall"):
            kind = self.token.text
            self.at += 1
            variable = self.name("a variable name")
            self.expect("in")
            domain = self.term()
            self.expect(",")
            return Quantified(kind, variable, domain, self.proposition())  # reaches as far as it can
        return self.atom()

    def atom(self):
        if self.token.kind == "word" and self.token.text in PREDICATES and self.tokens[self.at + 1].text == "(":
            name = self.token.text
            self.at += 2
            args = self.arguments(settings=False)[0]
            return Predicate(name, args)
        if self.peek("("):  # a bracketed claim, unless it turns out to be a bracketed term
            start = self.at
            try:
                self.at += 1
                inner = self.proposition()
                self.expect(")")
                if not self.peek(*_COMPARISONS, "+", "-", "*", ".."):
                    return inner
            except ParseError:
                pass
            self.at = start
        left = self.term()
        for op in _COMPARISONS:
            if self.take(op):
                return Compare(op, left, self.term())
        raise self.error("expected a comparison such as '=' to complete the claim")

    # -- terms ------------------------------------------------------------
    def term(self):
        left = self.sum()
        if self.take(".."):
            return Arith("..", left, self.sum())
        return left

    def sum(self):
        left = self.product()
        while self.peek("+", "-"):
            op = self.token.text
            self.at += 1
            left = Arith(op, left, self.product())
        return left

    def product(self):
        left = self.unit()
        while self.take("*"):
            left = Arith("*", left, self.unit())
        return left

    def unit(self):
        token = self.token
        if token.kind == "number":
            self.at += 1
            return Literal(int(token.text))
        if self.peek("-") and self.tokens[self.at + 1].kind == "number":
            self.at += 2
            return Literal(-int(self.tokens[self.at - 1].text))
        if token.kind == "hebrew":
            self.at += 1
            text = text_literal(token.text, token.line)
            if len(text.words) != 1:
                raise ParseError(f"put {token.text} in quotes: it is not a single word", token.line)
            return Literal(text)
        if token.kind == "string":
            self.at += 1
            return Literal(text_literal(token.text[1:-1], token.line))
        if self.take("["):
            items = []
            while not self.take("]"):
                if items:
                    self.expect(",")
                items.append(self.term())
            return ListOf(tuple(items))
        if self.take("("):
            inner = self.term()
            self.expect(")")
            return inner
        if self.peek("torah", "pointed_torah", "pointed"):
            form = self.token.text
            self.at += 1
            self.expect("(")
            if self.token.kind != "string":
                raise self.error(f'expected quotes, as in {form}("…")')
            inside = self.token.text[1:-1]
            self.at += 1
            self.expect(")")
            if form == "pointed":
                return Pointed(inside)
            return Reference(" ".join(inside.split()), pointed=form == "pointed_torah")
        if token.kind == "hole" and not self.holes:
            raise ParseError(f"{token.text} is a hole. A claim to be checked must be complete; "
                             "holes are for 'remez solve', which fills them in", token.line)
        if token.kind == "hole" or (token.kind == "word" and token.text not in _RESERVED):
            self.at += 1
            if self.take("("):
                args, options = self.arguments(settings=True)
                return Call(token.text, args, options)
            return Name(token.text)
        raise self.error("expected a term (Hebrew, a number, a list, or a function)")

    def arguments(self, settings: bool) -> tuple[tuple, tuple]:
        """What stands between the brackets of a call, after the opening one."""
        args, options = [], []
        while not self.take(")"):
            if args or options:
                self.expect(",")
            if settings and self.token.kind == "word" and self.tokens[self.at + 1].text == "=" \
                    and self.tokens[self.at + 1].kind == "mark":
                name = self.token.text
                self.at += 2
                options.append((name, self.term()))
            elif options:
                raise self.error("values come before name=value settings")
            else:
                args.append(self.term())
        return tuple(args), tuple(options)

    # -- proofs -----------------------------------------------------------
    def proof(self):
        if self.take("decide"):
            return Decide()
        if self.take("split"):
            self.expect("(")
            parts = [self.proof()]
            while self.take(","):
                parts.append(self.proof())
            self.expect(")")
            return Split(tuple(parts))
        if self.take("case"):
            self.expect("(")
            if self.token.kind != "number":
                raise self.error("expected the number of the alternative")
            index = int(self.token.text)
            self.at += 1
            self.expect(",")
            inner = self.proof()
            self.expect(")")
            return Case(index, inner)
        if self.take("witness"):
            self.expect("(")
            value = self.term()
            inner = self.proof() if self.take(",") else Decide()
            self.expect(")")
            return Witness(value, inner)
        if self.take("part"):
            self.expect("(")
            name = self.reference()
            self.expect(",")
            if self.token.kind != "number":
                raise self.error("expected the number of the part")
            index = int(self.token.text)
            self.at += 1
            self.expect(")")
            return Part(name, index)
        if self.take("instance"):
            self.expect("(")
            name = self.reference()
            self.expect(",")
            value = self.term()
            self.expect(")")
            return Instance(name, value)
        if self.token.kind == "word" and self.token.text not in _STRUCTURE:
            return Cite(self.reference())
        raise self.error("expected a proof: decide, split(…), case(n, …), witness(…), or the name of an earlier theorem")

    def finish(self, node):
        if self.token.kind != "end":
            raise self.error("expected the end of the text")
        return node


def parse_module(source: str) -> Module:
    """Everything in a theorem file: its imports, definitions and theorems."""
    return Parser(source).module()


def parse_file(source: str) -> tuple[dict, list[Theorem]]:
    """The definitions and theorems of a file, leaving its imports aside."""
    module = parse_module(source)
    return module.definitions, module.theorems


def parse_term(source: str):
    parser = Parser(source)
    return parser.finish(parser.term())


def parse_proposition(source: str):
    parser = Parser(source)
    return parser.finish(parser.proposition())


def parse_proof(source: str):
    parser = Parser(source)
    return parser.finish(parser.proof())


def parse_goal(source: str):
    """A proposition that may contain holes (``?x``), for the prover."""
    parser = Parser(source, holes=True)
    return parser.finish(parser.proposition())


def parse_goal_term(source: str):
    parser = Parser(source, holes=True)
    return parser.finish(parser.term())
