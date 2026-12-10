"""A checked theorem, told in plain English.

The formal notation is exact but takes learning.  This module retells a
theorem for someone who has not learned it: what is being claimed, how each
side is worked out step by step, what the proof points to, and what the
result depends on.

    remez prove 'hechrachi(atbash(ענג)) = hechrachi(גבורה)' --readable

It is a convenience for readers and is not part of the kernel.  It only ever
describes a certificate the kernel has already issued, and it recomputes the
values it shows with the kernel's own evaluator, so the story it tells cannot
drift from what was checked.  If it cannot describe something, it says so and
points to the formal explanation.
"""
from __future__ import annotations

from typing import Any

from .corpus import torah
from .kernel.checker import Certificate, Context, evaluate, holds, unfold
from .kernel.definitions import DEFINITIONS, SYMBOLS, KernelError, _data
from .kernel.terms import (All, Arith, Call, Case, Cite, Compare, Decide, Either, Instance, Lazy, ListOf, Literal,
                           Name, Not, Part, Pointed, Predicate, Quantified, Reference, Split, Symbol, Text, Vocalized,
                           Witness, show, show_value)

# -- small helpers ------------------------------------------------------------

def _quote(value: Any, limit: int = 70) -> str:
    """A value as it should appear in a sentence."""
    if isinstance(value, Text):
        text = str(value)
        if len(text) > limit:
            text = text[: limit - 1] + "…"
        return text if len(value.words) == 1 else f"“{text}”"
    if isinstance(value, Vocalized):
        return f"{_quote(value.text, limit)} with the vowels {_listing(value.vowels)}"
    if isinstance(value, (tuple, range, Lazy)) and not isinstance(value, Lazy):
        return _listing(value)
    return show_value(value, limit)


def _listing(items: Any) -> str:
    if isinstance(items, str):  # a name standing in for a list not yet chosen
        return items
    shown = [("(both " + " and ".join(_quote(part) for part in i) + ")" if isinstance(i, tuple) else _quote(i))
             for i in list(items)[:12]]
    if len(items) > 12:
        shown.append(f"… ({len(items)} in all)")
    return ", ".join(shown)


def _place(reference: str) -> str:
    return "the whole Torah" if reference.lower() in ("torah", "all", "*") else reference


def _ordinal(n: int) -> str:
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def _rows(name: str) -> str:
    return " ".join(_data("alphabets")[name]["rows"])


_FILLING = {"alef": "he as הא, vav as ואו", "yod": "he as הי, vav as ויו", "sag": "he as הי, vav as ואו",
            "heh": "he as הה, vav as וו"}
_FINALS = ", counting the final letters ך ם ן ף ץ as 500 to 900"


def _sofit(o: dict) -> str:
    return _FINALS if o.get("sofit") else ""


def _moved(o: dict) -> str:
    k = o.get("shift", 1)
    return "the next" if k == 1 else f"the one {abs(k)} places {'on' if k > 0 else 'back'}"


def _group_step(name: str, title: str, o: dict) -> str:
    if o.get("columns"):
        a, b = o["columns"]
        return f"Apply {title} (groups {_rows(name)}): exchange the letters in places {a} and {b} of each group"
    return f"Apply {title} (groups {_rows(name)}): each letter becomes {_moved(o)} in its group"

# -- how each operation is put into words -------------------------------------
# name → function of (settings, extra arguments) giving
#        (a noun phrase with {x} for what it is applied to, an instruction for the step)

PHRASES = {
    # structure
    "length": lambda o, a: ("the number of letters in {x}", "Count the letters"),
    "word_count": lambda o, a: ("the number of words in {x}", "Count the words"),
    "verse_count": lambda o, a: ("the number of verses in {x}", "Count the verses"),
    "words": lambda o, a: ("the words of {x}", "List the words"),
    "verses": lambda o, a: ("the verses of {x}", "List the verses"),
    "word": lambda o, a: (f"word {a[0]} of {{x}}", f"Take word {a[0]}"),
    "verse": lambda o, a: (f"verse {a[0]} of {{x}}", f"Take verse {a[0]}"),
    "join": lambda o, a: ("{x} run together as one word", "Run all the letters together as one word"),
    # tzeruf
    "rearrange": lambda o, a: (f"{{x}} with its letters in the order {_listing(o['order'])}",
                               f"Rearrange the letters of each word: take them in the order {_listing(o['order'])}"),
    "orders": lambda o, a: ("the possible orderings of {x} letters", "List every possible ordering of that many letters"),
    "arrangements": lambda o, a: ("the number of ways the letters of {x} can be arranged",
                                  "Count the different arrangements of its letters (a repeated letter is not counted twice)"),
    # temurah
    "atbash": lambda o, a: ("{x} under Atbash",
                            "Apply Atbash (the first letter of the alphabet exchanges with the last, the second "
                            "with the next-to-last, and so on)"),
    "albam": lambda o, a: ("{x} under Albam",
                           "Apply Albam (each letter exchanges with the one eleven places away in the alphabet)"),
    "atbach": lambda o, a: ("{x} under Atbaḥ", f"Apply Atbaḥ (letters exchange in the pairs {_rows('atbach')})"),
    "yashar": lambda o, a: ("{x} with neighbouring letters of the alphabet exchanged",
                            "Exchange neighbouring letters of the alphabet (א with ב, ג with ד, and so on)"),
    "avgad": lambda o, a: (f"{{x}} with each letter replaced by {_moved(o)} in the alphabet",
                           f"Replace each letter by {_moved(o)} in the alphabet (going round from ת to א)"),
    "tashrak": lambda o, a: (f"{{x}} with each letter replaced by {_moved(o)} in the reversed alphabet",
                             f"Replace each letter by {_moved(o)} in the alphabet read backwards, ת to א "
                             "(so each letter steps back)"),
    "achas_beta": lambda o, a: ("{x} under אח״ס בט״ע", _group_step("achas_beta", "אח״ס בט״ע", o)),
    "ayak_bachar": lambda o, a: ("{x} under אי״ק בכ״ר", _group_step("ayak_bachar", "אי״ק בכ״ר", o)),
    "substitute": lambda o, a: (
        "{x} under " + (f"the {o['table']} table" if o.get("table") else f"the table {_listing(o['rows'])}"),
        "Replace each letter using " + (f"the {o['table']} table ({_rows(o['table'])})" if o.get("table")
                                        else f"the table {_listing(o['rows'])}")
        + (f", exchanging places {o['columns'][0]} and {o['columns'][1]} of each row" if o.get("columns")
           else f": each letter becomes {_moved(o)} in its row")),
    "wheel": lambda o, a: (f"{{x}} on the reflected wheel at setting {o['offset']}",
                           f"Set the alphabet read backwards against the alphabet read forwards, turned to setting "
                           f"{o['offset']}, and exchange each letter with the one facing it"),
    "reverse": lambda o, a: {
        "word": ("{x} with each word written backwards", "Write each word backwards"),
        "verse": ("{x} with each verse written backwards", "Write each verse backwards, letter by letter"),
        "passage": ("{x} written backwards", "Write the whole passage backwards, letter by letter"),
    }[o.get("scope", "word")],
    "columns": lambda o, a: ("the columns of {x}",
                             "Set the lines one above another, reading them "
                             + (_listing(o["directions"]) if o.get("directions") else "forward and backward by turns")
                             + ", and read down each column to make a word"),
    # gematria
    "hechrachi": lambda o, a: ("the ordinary value of {x}", "Add up the ordinary values of the letters" + _sofit(o)),
    "katan": lambda o, a: {
        "thousands": ("the reduced value of {x}", "Add up the ordinary values of the letters, counting each thousand as one"),
        "letters": ("the value of {x} with each letter reduced to a single digit",
                    "Reduce each letter to a single digit (10 and 100 count as 1, 20 and 200 as 2, and so on) and add them"),
        "digits": ("the digit sum of the value of {x}", "Add up the ordinary values, then add the digits of that total"),
        "root": ("the digital root of the value of {x}",
                 "Add up the ordinary values, then keep adding the digits of the total until one digit is left"),
    }[o.get("mode", "thousands")],
    "reduce": lambda o, a: {
        "thousands": ("{x} with its thousands counted as units", "Count each thousand as one and add it to what is left"),
        "digits": ("the digit sum of {x}", "Add its digits"),
        "root": ("the digital root of {x}", "Keep adding its digits until one digit is left"),
    }[o.get("mode", "thousands")],
    "kidmi": lambda o, a: ("the cumulative value of {x}",
                           "For each letter, add the values of every letter from א up to it; then add those totals" + _sofit(o)),
    "musafi": lambda o, a: (lambda extra: (f"the ordinary value of {{x}} plus {extra}",
                                           f"Add up the ordinary values of the letters{_sofit(o)}, then add {extra}"))(
        {"letters": "the number of its letters", "word": "one for the word", "words": "the number of its words",
         "letters_and_word": "the number of its letters and one more"}[o.get("add", "letters")]),
    "meruba_klali": lambda o, a: ("the square of the ordinary value of {x}",
                                  "Add up the ordinary values of the letters and multiply the total by itself"),
    "meruba_prati": lambda o, a: ("the sum of the squared letter values of {x}",
                                  "Multiply each letter's value by itself and add the results"),
    "milui": lambda o, a: ("{x} with each letter spelled out by name",
                           f"Spell out the name of each letter ({_FILLING[o.get('milui', 'alef')]})"),
    "shemi": lambda o, a: ("the value of {x} with its letters spelled out",
                           f"Spell out the name of each letter ({_FILLING[o.get('milui', 'alef')]}) and add up all "
                           "the letters of those names"),
    "spell": lambda o, a: ("{x} written in Hebrew words", "Write the number in Hebrew words"),
    "mispari": lambda o, a: (("the value of the number-words for the letters of {x}",
                              "Write each letter's value as a Hebrew number word and add up the letters of those words")
                             if o.get("per", "letter") == "letter" else
                             ("the value of the number-words for the total of {x}",
                              "Add up the ordinary values, write the total in Hebrew number words, and add up the "
                              "letters of those words")),
    "gadol": lambda o, a: ("the great value of {x}",
                           f"Spell out each letter's name ({_FILLING[o.get('milui', 'alef')]}), take the value of each "
                           "name, write that value as a Hebrew number word, and add up the letters of those words"),
    "gematria": lambda o, a: (f"the {o['method']} value of {{x}}", f"Take its value under the {o['method']} reckoning"),
    # notarikon and skips
    "initials": lambda o, a: ("the first letters of the words of {x}", "Take the first letter of each word"),
    "finals": lambda o, a: ("the last letters of the words of {x}", "Take the last letter of each word"),
    "interiors": lambda o, a: ("the inside letters of the words of {x}",
                               "Take the inside letters of each word (everything but its first and last letter)"),
    "verse_initials": lambda o, a: ("the first letters of the verses of {x}", "Take the first letter of each verse"),
    "verse_finals": lambda o, a: ("the last letters of the verses of {x}", "Take the last letter of each verse"),
    "skip": lambda o, a: (
        f"every {_ordinal(abs(o['step']))} letter of {{x}}, starting from letter {o['start']}",
        f"Ignoring the spaces, start at letter {o['start']} and take every {_ordinal(abs(o['step']))} letter"
        + (" going backwards" if o["step"] < 0 else "")
        + (f", {o['count']} letters in all" if o.get("count") is not None else "")
        + (f", written in groups of {o['group']}" if o.get("group") else "")),
    # vowels
    "vocalize": lambda o, a: (f"{{x}} with the vowels {_listing(o['vowels'])}",
                              f"Give its letters these vowels, in order: {_listing(o['vowels'])}"),
    "consonants": lambda o, a: ("the letters of {x}, leaving the vowels out", "Drop the vowels and keep the letters"),
    "vowels": lambda o, a: ("the vowels of {x}", "List the vowel on each letter ('none' where a letter has no vowel)"),
    "signs": lambda o, a: ("the vowel signs of {x}", "List the vowel signs in order, skipping letters that have none"),
    "vowel": lambda o, a: (f"the vowel on letter {a[0]} of {{x}}", f"Take the vowel on letter {a[0]}"),
    "vowel_set": lambda o, a: (f"the {o.get('set', 'five')} vowels", f"List the {o.get('set', 'five')} vowels"),
    "vowel_patterns": lambda o, a: (f"the ways of giving one of the {o.get('set', 'five')} vowels to each of {{x}} letters",
                                    "List every such pattern of vowels"),
    "vocalizations": lambda o, a: (f"the number of ways of vocalizing {{x}} with the {o.get('set', 'five')} vowels",
                                   f"Count the vocalized forms: one of the {o.get('set', 'five')} vowels on each letter"),
}
PHRASES["shem_72"] = PHRASES["columns"]

_COMPARE = {"=": "equals", "!=": "does not equal", "<": "is less than", "<=": "is at most",
            ">": "is greater than", ">=": "is at least"}

# -- the narrator -------------------------------------------------------------

class Narrator:
    def __init__(self, definitions: dict | None = None) -> None:
        self.ctx = Context(definitions, budget=20_000_000)
        self.definitions = definitions or {}

    def value(self, term: Any, env: dict) -> Any:
        return evaluate(term, env, self.ctx)

    def _plain(self, term: Any, env: dict) -> Any:
        """A setting's value in plain form.  A variable not yet chosen is shown by its name, in quotes."""
        if isinstance(term, Name) and term.name not in env and term.name not in self.definitions:
            try:
                value = self.value(term, env)
            except KernelError:
                return f"“{term.name}”"
        else:
            value = self.value(term, env)
        if isinstance(value, Symbol):
            return value.name == "true" if value.name in ("true", "false") else value.name
        return value

    def _settings(self, call: Call, env: dict) -> tuple[dict, list]:
        return ({name: self._plain(term, env) for name, term in call.options},
                [self._plain(arg, env) for arg in call.args[1:]])

    def _phrase(self, call: Call, env: dict) -> tuple[str, str]:
        if call.function in PHRASES:
            try:
                return PHRASES[call.function](*self._settings(call, env))
            except (KeyError, TypeError, IndexError, ValueError, KernelError):
                pass
        settings = ", ".join(f"{name}={show(term)}" for name, term in call.options)
        label = call.function + (f" ({settings})" if settings else "")
        return f"the result of the operation {label} on {{x}}", f"Apply the operation {label}"

    # ---- noun phrases: what a term is, in a few words
    def noun(self, term: Any, env: dict) -> str:
        if isinstance(term, Literal):
            return _quote(term.value)
        if isinstance(term, Reference):
            return _place(term.ref) + (" with its vowels" if term.pointed else "")
        if isinstance(term, Pointed):
            return f"“{term.source}” as vocalized"
        if isinstance(term, Name):
            if term.name in env:
                return _quote(env[term.name])
            if term.name in self.definitions:
                return self.noun(self.definitions[term.name], env)
            if term.name in SYMBOLS:
                return term.name
            return {"reckonings": "the nine reckonings", "tables": "the named alphabets",
                    "vowel_signs": "the twelve vowel signs"}.get(term.name, f"“{term.name}”")
        if isinstance(term, ListOf):
            return ", ".join(self.noun(item, env) for item in term.items)
        if isinstance(term, Arith):
            if term.op == "..":
                return f"the numbers from {self.noun(term.left, env)} to {self.noun(term.right, env)}"
            word = {"+": "plus", "-": "minus", "*": "times"}[term.op]
            return f"{self.noun(term.left, env)} {word} {self.noun(term.right, env)}"
        if isinstance(term, Call):
            noun, _ = self._phrase(term, env)
            return noun.format(x=self.noun(term.args[0], env)) if term.args else noun
        return show(term)

    # ---- steps: how a term's value is worked out
    def steps(self, term: Any, env: dict) -> tuple[list[str], Any]:
        value = self.value(term, env)
        if isinstance(term, Reference):
            return [f"Start with the text of {_place(term.ref)}{' with its vowels' if term.pointed else ''}: "
                    f"{_quote(value)}."], value
        if isinstance(term, Name) and term.name in self.definitions and term.name not in env:
            return self.steps(self.definitions[term.name], env)
        if isinstance(term, Call):
            _, step = self._phrase(term, env)
            if not term.args:
                return [f"{step}: {_quote(value)}."], value
            before, inner = self.steps(term.args[0], env)
            return before + [f"{step}: {self._outcome(term, inner, value, env)}."], value
        if isinstance(term, Arith) and term.op != "..":
            lines, parts = [], []
            for side in (term.left, term.right):
                side_lines, side_value = self.steps(side, env)
                if not isinstance(side, Literal):
                    lines += [f"For {self.noun(side, env)}:"] + ["  " + line for line in side_lines]
                parts.append(side_value)
            word = {"+": "Add", "-": "Subtract", "*": "Multiply"}[term.op]
            return lines + [f"{word} them: {parts[0]} {term.op} {parts[1]} = {value}."], value
        return [f"Start with {_quote(value)}."], value

    def _outcome(self, call: Call, inner: Any, value: Any, env: dict) -> str:
        """The result of a step, with the arithmetic shown where it is short enough to follow."""
        if type(value) is int and isinstance(inner, Text) and len(inner.letters) <= 12:
            working = _working(call.function, inner, self._settings(call, env)[0])
            if working and working.endswith(f"= {value}"):
                return working
        return _quote(value)

    # ---- claims: what a proposition says
    def claim(self, node: Any, env: dict) -> str:
        if isinstance(node, Compare):
            return f"{self.noun(node.left, env)} {_COMPARE[node.op]} {self.noun(node.right, env)}"
        if isinstance(node, All):
            return "; and ".join(self.claim(part, env) for part in node.parts)
        if isinstance(node, Either):
            return "either " + "; or ".join(self.claim(part, env) for part in node.parts)
        if isinstance(node, Not):
            return f"it is not the case that {self.claim(node.body, env)}"
        if isinstance(node, Quantified):
            inner = self.claim(node.body, {**env})
            where = self.noun(node.domain, env)
            if node.kind == "exists":
                return f"there is some choice of “{node.variable}” among {where} for which {inner}"
            return f"for every “{node.variable}” among {where}, {inner}"
        if isinstance(node, Predicate):
            a, b = (self.noun(arg, env) for arg in node.args)
            return {"permutation": f"{b} is written with exactly the letters of {a}, in another order",
                    "occurs": f"the word {a} is one of the words of {b}",
                    "mishkal": f"{a} and {b} have the same ordinary value and the same number of letters"}[node.name]
        return show(node)

    # ---- proofs: why the claim holds
    def prove(self, claim: Any, proof: Any, env: dict) -> list[str]:
        if isinstance(proof, Cite):
            return [f"This was established earlier, as the theorem “{proof.name}”. It is used here without being "
                    "worked out again."]
        if isinstance(proof, Part):
            return [f"This is part {proof.index} of the theorem “{proof.name}”, established earlier. It is used here "
                    "without being worked out again."]
        if isinstance(proof, Instance):
            return [f"The theorem “{proof.name}”, established earlier, shows this for every case in a list. "
                    f"{_quote(self.value(proof.value, env))} is one of those cases, so it holds here."]
        if isinstance(claim, Predicate):
            return self._predicate(claim, proof, env)
        if isinstance(claim, All):
            proofs = proof.parts if isinstance(proof, Split) else [Decide()] * len(claim.parts)
            lines = [f"This claim has {len(claim.parts)} parts, and all of them must hold."]
            for number, (part, sub) in enumerate(zip(claim.parts, proofs), 1):
                lines += ["", f"Part {number}. {self._sentence(part, env)}"] + ["  " + l for l in self.prove(part, sub, env)]
            return lines
        if isinstance(claim, Either):
            if isinstance(proof, Case):
                index, sub = proof.index, proof.proof
            else:
                index, sub = next(i for i, part in enumerate(claim.parts, 1) if holds(part, env, self.ctx)), Decide()
            part = claim.parts[index - 1]
            return [f"Only one of the {len(claim.parts)} alternatives needs to hold. Alternative {index} does: "
                    f"{self._sentence(part, env)}"] + ["  " + l for l in self.prove(part, sub, env)]
        if isinstance(claim, Quantified) and claim.kind == "exists":
            return self._exists(claim, proof, env)
        if isinstance(claim, Quantified):
            domain = self.value(claim.domain, env)
            size = sum(1 for _ in domain)
            return [f"This is a claim about all {size:,} of {self.noun(claim.domain, env)}. No single example can "
                    f"show it, so the checker went through every one of them, and it holds each time."]
        if isinstance(claim, Not):
            return self._not(claim, env)
        if isinstance(claim, Compare):
            return self._compare(claim, env)
        return ["(See the formal explanation.)"]

    def _sentence(self, claim: Any, env: dict) -> str:
        text = self.claim(claim, env)
        return "The claim is that " + text + "."

    def _side(self, label: str, term: Any, env: dict) -> tuple[list[str], Any]:
        value = self.value(term, env)
        if isinstance(term, (Literal, Pointed, ListOf)) or (isinstance(term, Name) and term.name not in self.definitions):
            return [f"{label} is simply {_quote(value)}."], value
        lines, _ = self.steps(term, env)
        return [f"{label}:"] + [f"  {n}. {line}" for n, line in enumerate(lines, 1)], value

    def _compare(self, claim: Compare, env: dict) -> list[str]:
        left_lines, left = self._side("The left side", claim.left, env)
        right_lines, right = self._side("The right side", claim.right, env)
        if claim.op == "=":
            end = f"Both sides come to {_quote(left)}, so the claim holds."
        elif claim.op == "!=":
            end = f"The two sides differ ({_quote(left)} against {_quote(right)}), so the claim holds."
        else:
            end = f"{_quote(left)} {_COMPARE[claim.op]} {_quote(right)}, so the claim holds."
        return left_lines + right_lines + [end]

    def _exists(self, claim: Quantified, proof: Any, env: dict) -> list[str]:
        domain = self.value(claim.domain, env)
        if isinstance(proof, Witness):
            chosen, sub = self.value(proof.value, env), proof.proof
            lead = f"The proof points to one: “{claim.variable}” = {_quote(chosen)}."
        else:
            chosen = next(v for v in domain if holds(claim.body, {**env, claim.variable: v}, self.ctx))
            sub, lead = Decide(), f"The checker searched and found one: “{claim.variable}” = {_quote(chosen)}."
        inner = {**env, claim.variable: chosen}
        return [lead, f"With that choice, the claim is that {self.claim(claim.body, inner)}."] + \
            ["  " + line for line in self.prove(claim.body, sub, inner)]

    def _not(self, claim: Not, env: dict) -> list[str]:
        body = unfold(claim.body) if isinstance(claim.body, Predicate) else claim.body
        if isinstance(body, Compare):
            left_lines, left = self._side("The left side", body.left, env)
            right_lines, right = self._side("The right side", body.right, env)
            return left_lines + right_lines + [f"The comparison fails ({_quote(left)} against {_quote(right)}), "
                                               "so the denial holds."]
        if isinstance(body, Quantified) and body.kind == "exists":
            size = sum(1 for _ in self.value(body.domain, env))
            return [f"Nothing can be pointed to in order to show an absence, so the checker looked at all {size:,} "
                    "possibilities. None of them fits, so the denial holds."]
        return ["The checker evaluated the inner claim and found it false, so the denial holds."]

    def _predicate(self, claim: Predicate, proof: Any, env: dict) -> list[str]:
        a, b = claim.args
        if claim.name == "permutation":
            source, target = self.value(Call("join", (a,)), env), self.value(Call("join", (b,)), env)
            unfolded = unfold(claim)
            order = (self.value(proof.value, env) if isinstance(proof, Witness) else
                     next(o for o in self.value(unfolded.domain, env)
                          if holds(unfolded.body, {**env, unfolded.variable: o}, self.ctx)))
            from .hebrew import fold
            letters = fold(source.letters)
            taken = ", ".join(letters[n - 1] for n in order)
            how = "The proof gives the order" if isinstance(proof, Witness) else "The checker found an order"
            return [f"{how} in which to take the letters of {_quote(source)}: " + ", ".join(_ordinal(n) for n in order) + ".",
                    f"That gives {taken}, which spells {_quote(target)}. So the claim holds."]
        if claim.name == "occurs":
            word, text = self.value(a, env), self.value(b, env)
            unfolded = unfold(claim)
            place = (self.value(proof.value, env) if isinstance(proof, Witness) else
                     next(n for n, w in enumerate(text.words, 1) if w == word.words[0]))
            where = _locate(b, place) or f"word {place:,} of {self.noun(b, env)}"
            how = "The proof says where" if isinstance(proof, Witness) else "The checker found it"
            return [f"{how}: it is {where}.", f"The word there is {_quote(self.value(Call('word', (b, Literal(place))), env))}, "
                                              "so the claim holds."]
        if claim.name == "mishkal":
            facts = []
            for term in (a, b):
                text = self.value(term, env)
                total = self.value(Call("hechrachi", (term,)), env)
                facts.append(f"{_quote(text)} totals {total} and has {len(text.letters)} letters")
            return [f"{facts[0]}; {facts[1]}.", "The totals match and the lengths match, so the claim holds."]
        return self.prove(unfold(claim), proof, env)


def _working(function: str, text: Text, options: dict) -> str | None:
    """The arithmetic behind a reckoning, borrowed from the exploring tools when they can show it."""
    from .gematria import RECKONINGS
    if function not in RECKONINGS or "names" in options:
        return None
    try:
        return RECKONINGS[function][2](text.words, **options)[1]
    except Exception:
        return None


def _locate(term: Any, place: int) -> str | None:
    """Word number ``place`` of a Torah reference, as verse and word."""
    if not isinstance(term, Reference) or term.pointed:
        return None
    for verse in torah().span(term.ref):
        count = len(verse.words)
        if place <= count:
            return f"word {place} of {verse.ref}"
        place -= count
    return None

# -- what a result rests on, in words -----------------------------------------

_BOOK_ORDER = ["Genesis", "Exodus", "Leviticus", "Numbers", "Deuteronomy"]


def depends_on(assumptions: list) -> list[str]:
    if not assumptions:
        return ["This result depends on nothing beyond the letters themselves and their standard values."]
    lines = ["This result depends on:"]
    names = [a for a in assumptions if a.kind == "letter name"]
    numbers = [a for a in assumptions if a.kind == "number word"]
    books = [a.name for a in assumptions if a.kind == "text"]
    if books:
        edition = next(a.value for a in assumptions if a.kind == "text").split(", sha256")[0]
        which = "the Torah" if len(books) == 5 else " and ".join(sorted(books, key=_BOOK_ORDER.index))
        lines.append(f"  - the text of {which} as it stands in this edition ({edition})")
    for a in assumptions:
        if a.kind == "alphabet":
            lines.append(f"  - the {a.name} table: {a.value}")
        elif a.kind == "vowel set":
            lines.append(f"  - the set of {a.name} vowels: {a.value}")
        elif a.kind == "convention":
            said = {True: "stated in the claim", False: "the usual default, not stated in the claim", None: ""}[a.stated]
            lines.append(f"  - {a.name}: {a.value}" + (f" ({said})" if said else ""))
    if names:
        lines.append("  - these spellings of the letter names: " + ", ".join(f"{a.name} as {a.value}" for a in names))
    if numbers:
        lines.append("  - these spellings of numbers in words: " + ", ".join(f"{a.name} as {a.value}" for a in numbers))
    return lines

# -- the whole story ----------------------------------------------------------

_PROBLEMS = {
    "false": "The claim does not hold.",
    "proof does not fit": "The proof offered is the wrong kind for this claim, so it was not accepted.",
    "not well formed": "The claim could not be evaluated as written.",
}


_NEEDS = {"=": "equal to", "!=": "different from", "<": "less than", "<=": "at most", ">": "greater than",
          ">=": "at least"}


def readable(certificate: Certificate) -> str:
    """A checked theorem in plain English: the claim, the steps, the conclusion, and what it rests on."""
    theorem = certificate.theorem
    if theorem is None:
        return "(This certificate carries no theorem to describe.)"
    narrator = Narrator(certificate.definitions)
    name = "" if certificate.name in ("claim", "found", "link") else f" ({certificate.name})"
    if not certificate.proved:
        try:
            said = narrator._sentence(theorem.statement, {})
        except (KernelError, StopIteration, KeyError):
            said = f"The claim is: {certificate.statement}"
        why = [f"The checker's reason: {certificate.reason}"]
        if certificate.problem == "false" and isinstance(theorem.statement, Compare):
            try:  # show the two sides, so it is plain where they part ways
                left_lines, left = narrator._side("The left side", theorem.statement.left, {})
                right_lines, right = narrator._side("The right side", theorem.statement.right, {})
                why = left_lines + right_lines + [f"So the claim needs {_quote(left)} to be "
                                                  f"{_NEEDS[theorem.statement.op]} {_quote(right)}, and it is not."]
            except (KernelError, KeyError):
                pass
        return "\n".join([f"NOT PROVED{name}", "", said, "", _PROBLEMS.get(certificate.problem, "")] + why)
    try:
        opening = [] if isinstance(theorem.statement, All) else [narrator._sentence(theorem.statement, {}), ""]
        lines = opening + narrator.prove(theorem.statement, theorem.proof, {})
    except (KernelError, StopIteration, KeyError, RecursionError):
        lines = [f"The claim is: {certificate.statement}", "",
                 "(This one could not be put into plain words; see the formal explanation with --explain.)"]
    uses = ([f"This result builds on these earlier theorems: {', '.join(certificate.uses)}.", ""]
            if certificate.uses else [])
    return "\n".join([f"PROVED{name}", ""] + lines + [""] + uses + depends_on(certificate.assumptions))
