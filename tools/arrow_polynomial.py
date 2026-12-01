"""Exact parsing and mirror normalization of Knoto-ID arrow polynomials."""
from __future__ import annotations

from fractions import Fraction
import re

TERM_SEP = re.compile(r"\s+([+-])\s+")


def parse_polynomial(text: str):
    """Return sorted (monomial, numerator, denominator) exact terms.

    Knoto-ID prints arrow variables as L1, L2, ...; keys preserve those exact
    names and write them as L1^1, L2^1, ... alongside A exponents.
    """
    source = text.strip()
    if source == "0":
        return ()
    if not source:
        raise ValueError("empty polynomial serialization")
    sign = 1
    if source.startswith(("+ ", "- ")):
        sign = 1 if source[0] == "+" else -1
        source = source[2:].strip()
    pieces = TERM_SEP.split(source)
    terms = {}
    i = 0
    while i < len(pieces):
        if pieces[i] in ("+", "-"):
            sign = 1 if pieces[i] == "+" else -1
            i += 1
        raw = pieces[i].strip()
        i += 1
        if not raw:
            raise ValueError(f"empty term in {text!r}")
        coeff = Fraction(1)
        powers = {}
        for factor in raw.split("*"):
            factor = factor.strip()
            if factor.isdigit():
                coeff *= int(factor)
            elif factor == "A":
                powers["A"] = powers.get("A", 0) + 1
            elif factor.startswith("A^"):
                exponent = factor[2:]
                if exponent.startswith("(") and exponent.endswith(")"):
                    exponent = exponent[1:-1]
                powers["A"] = powers.get("A", 0) + int(exponent)
            elif re.fullmatch(r"L\d+", factor):
                name = factor
                powers[name] = powers.get(name, 0) + 1
            else:
                raise ValueError(f"unrecognized Laurent factor {factor!r}")
        monomial = tuple(sorted((name, exp) for name, exp in powers.items() if exp))
        terms[monomial] = terms.get(monomial, Fraction(0)) + sign * coeff
        sign = 1
    return tuple((mono, c.numerator, c.denominator)
                 for mono, c in sorted(terms.items()) if c)


def mirror_key(poly):
    """Mirror changes A to A^-1 and fixes the printed L_i arrow variables."""
    return tuple(sorted((tuple(sorted((name, -exp if name == "A" else exp)
                                      for name, exp in mono)),
                         numerator, denominator)
                        for mono, numerator, denominator in poly))


def polynomial_key_text(poly) -> str:
    return ";".join(
        f"{','.join(f'{name}^{exp}' for name, exp in mono) or '1'}={num}/{den}"
        for mono, num, den in poly
    ) or "0"


def orbit_key(text: str):
    polynomial = parse_polynomial(text)
    return min(polynomial, mirror_key(polynomial))

