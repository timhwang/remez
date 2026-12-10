"""The kernel: the small part of the library that decides what is proved.

    terms.py         the language of claims and proofs, as data
    definitions.py   what each operation is
    checker.py       evaluating claims, checking proofs, recording what they rest on

The kernel depends only on :mod:`remez.hebrew` (the alphabet and letter
values), :mod:`remez.corpus` (the Torah text) and the data tables.  It never
imports the tools, the sessions or the command line, and a test enforces that.
Everything else in the library may be wrong without any false claim being
accepted, because nothing is believed until this package has checked it.
"""
from .checker import (BUDGET, PREDICATES, VERSION, Assumption, Certificate, Context, Proved, Refuted, Step,
                      check_theorem, value_of)
from .definitions import CONSTANTS, DEFINITIONS, KernelError
from .terms import (All, Arith, Call, Case, Cite, Compare, Decide, Either, Instance, ListOf, Literal, Name, Not, Part,
                    Pointed, Predicate, Quantified, Reference, Split, Symbol, Text, Theorem, Vocalized, Witness, show,
                    show_value)

__all__ = ["All", "Arith", "Assumption", "BUDGET", "CONSTANTS", "Call", "Case", "Certificate", "Cite", "Compare", "Context",
           "DEFINITIONS", "Decide", "Instance", "Either", "KernelError", "ListOf", "Literal", "Name", "Not", "PREDICATES", "Part", "Proved",
           "Pointed", "Predicate", "Quantified", "Reference", "Refuted", "Split", "Step", "Symbol", "Text", "Theorem", "VERSION",
           "Vocalized", "Witness", "check_theorem", "show", "show_value", "value_of"]
