"""Exact serialization, diagram transforms, and Knoto-ID invariant evaluation.

The transforms in this module port ``rust/src/lib.rs``'s ``mirror``,
``change_sign``, ``mir_sym``, and ``reverse_direction``.  Polynomial keys are
parsed from Knoto-ID's serialized Laurent sums without evaluating source text.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
import importlib
import re
import sys
from pathlib import Path
from typing import Iterable, TypeAlias


Monomial: TypeAlias = tuple[tuple[str, int], ...]
PolynomialKey: TypeAlias = tuple[tuple[Monomial, int, int], ...]
PolynomialPairKey: TypeAlias = tuple[PolynomialKey, PolynomialKey]

_TERM_SEP = re.compile(r"\s+([+-])\s+")
_VARIABLE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)(?:\^\((-?\d+)\))?$")
_INTEGER = re.compile(r"^-?\d+$")
_RATIONAL = re.compile(r"^\((-?\d+)/([1-9]\d*)\)$")


def parse_polynomial(text: str) -> PolynomialKey:
    """Parse Knoto-ID's signed Laurent serialization to a canonical exact key.

    The key is a sorted tuple of ``(monomial, numerator, denominator)``
    records. A monomial is a sorted tuple of ``(variable, exponent)`` pairs.
    Rational coefficients are retained exactly; no expression evaluation or
    floating-point conversion is used.
    """
    if not isinstance(text, str):
        raise TypeError("polynomial serialization must be text")
    source = text.strip()
    if not source:
        raise ValueError("empty polynomial serialization")
    if source == "0":
        return ()

    # Knoto-ID starts every printed term with a spaced sign.  Strip that first
    # sign explicitly, then split only on spaced signs; a minus in A^(-3) is
    # enclosed in parentheses and therefore cannot become a separator.
    first_sign = 1
    if source.startswith(("+ ", "- ")):
        first_sign = 1 if source[0] == "+" else -1
        source = source[2:].strip()
    pieces = _TERM_SEP.split(source)
    terms: dict[Monomial, Fraction] = {}
    sign = first_sign
    index = 0
    while index < len(pieces):
        if index + 1 < len(pieces) and pieces[index] in ("+", "-"):
            sign = 1 if pieces[index] == "+" else -1
            index += 1
        raw_term = pieces[index].strip()
        index += 1
        if not raw_term:
            raise ValueError(f"empty term in polynomial {text!r}")
        coefficient, monomial = _parse_term(raw_term)
        terms[monomial] = terms.get(monomial, Fraction(0)) + sign * coefficient
        sign = 1

    return tuple(
        (monomial, coefficient.numerator, coefficient.denominator)
        for monomial, coefficient in sorted(terms.items())
        if coefficient
    )


def _parse_term(raw_term: str) -> tuple[Fraction, Monomial]:
    factors = raw_term.split("*")
    coefficient = Fraction(1)
    powers: dict[str, int] = {}
    coefficient_seen = False
    for factor in factors:
        factor = factor.strip()
        if not factor:
            raise ValueError(f"empty factor in term {raw_term!r}")
        if _INTEGER.fullmatch(factor):
            if coefficient_seen:
                raise ValueError(f"multiple numeric factors in term {raw_term!r}")
            coefficient = Fraction(int(factor))
            coefficient_seen = True
            continue
        rational = _RATIONAL.fullmatch(factor)
        if rational:
            if coefficient_seen:
                raise ValueError(f"multiple numeric factors in term {raw_term!r}")
            coefficient = Fraction(int(rational.group(1)), int(rational.group(2)))
            coefficient_seen = True
            continue
        variable = _VARIABLE.fullmatch(factor)
        if not variable:
            raise ValueError(f"unrecognized Laurent factor {factor!r}")
        name = variable.group(1)
        exponent = int(variable.group(2) or "1")
        powers[name] = powers.get(name, 0) + exponent
    monomial = tuple(sorted((name, exponent) for name, exponent in powers.items() if exponent))
    return coefficient, monomial


def polynomial_key_text(key: PolynomialKey) -> str:
    """Stable JSON-friendly text encoding for a canonical polynomial key."""
    return ";".join(
        f"{','.join(f'{name}^{power}' for name, power in monomial) or '1'}={num}/{den}"
        for monomial, num, den in key
    ) or "0"


def canonical_pair(loop_arrow_text: str, dbc_text: str) -> PolynomialPairKey:
    """Return the exact parsed key for a loop-arrow/DBC polynomial pair."""
    return parse_polynomial(loop_arrow_text), parse_polynomial(dbc_text)


@dataclass(frozen=True)
class GaussDiagram:
    """Extended signed Gauss data, with exterior-region arc labels."""

    crossings: tuple[int, ...]
    signs: tuple[int, ...]
    exterior_arcs: tuple[int, ...]

    @classmethod
    def from_fields(cls, gauss_code: str, crossing_signs: str, exterior_arcs: str) -> "GaussDiagram":
        crossings = tuple(int(token) for token in gauss_code.split())
        sign_text = crossing_signs.strip()
        if any(token not in "+-" for token in sign_text):
            raise ValueError("crossing signs may contain only '+' and '-'")
        signs = tuple(1 if token == "+" else -1 for token in sign_text)
        exterior = tuple(int(token) for token in exterior_arcs.split())
        diagram = cls(crossings, signs, exterior)
        diagram.validate()
        return diagram

    def validate(self) -> None:
        if len(self.crossings) % 2:
            raise ValueError("Gauss word must have even length")
        n = len(self.crossings) // 2
        if len(self.signs) != n:
            raise ValueError(f"expected {n} crossing signs, found {len(self.signs)}")
        if any(sign not in (-1, 1) for sign in self.signs):
            raise ValueError("crossing signs must be +1 or -1")
        if n == 0:
            if self.crossings or self.signs:
                raise ValueError("crossing-free diagram has nonempty crossing data")
            if self.exterior_arcs != (0,):
                raise ValueError("crossing-free knotoid must have exterior arc 0")
            return
        labels = [abs(token) for token in self.crossings]
        if set(labels) != set(range(1, n + 1)):
            raise ValueError("crossing labels must be 1..n")
        for label in range(1, n + 1):
            occurrences = [token for token in self.crossings if abs(token) == label]
            if occurrences.count(label) != 1 or occurrences.count(-label) != 1:
                raise ValueError(f"crossing {label} must have one positive and one negative visit")
        if not self.exterior_arcs:
            raise ValueError("exterior arc list cannot be empty")
        if len(set(self.exterior_arcs)) != len(self.exterior_arcs):
            raise ValueError("exterior arc list cannot contain duplicates")
        if any(token == 0 for token in self.crossings):
            raise ValueError("Gauss visits cannot be zero")
        if any(arc < 0 or arc > 2 * n for arc in self.exterior_arcs):
            raise ValueError("exterior arc label outside 0..2n")

    def cache_key(self) -> tuple[tuple[int, ...], tuple[int, ...], tuple[int, ...]]:
        """Diagram identity suitable for suppressing repeated orbit evaluations."""
        return self.crossings, self.signs, self.exterior_arcs

    def format_extended(self) -> str:
        if not self.crossings:
            return "empty_diagram"
        visits = " ".join(str(value) for value in self.crossings)
        signs = "".join("+" if sign > 0 else "-" for sign in self.signs)
        exterior = " ".join(str(value) for value in self.exterior_arcs)
        return f"{visits}\t{signs}\t{exterior}"

    def involution_images(self) -> tuple["SymmetryImage", ...]:
        """Return all labelled images in the lower-reference symmetry group."""
        return involution_images(self)


@dataclass(frozen=True)
class SymmetryImage:
    label: str
    diagram: GaussDiagram


def _change_sign(diagram: GaussDiagram) -> GaussDiagram:
    return GaussDiagram(diagram.crossings, tuple(-sign for sign in diagram.signs), diagram.exterior_arcs)


def _mirror(diagram: GaussDiagram) -> GaussDiagram:
    return GaussDiagram(tuple(-visit for visit in diagram.crossings),
                        tuple(-sign for sign in diagram.signs), diagram.exterior_arcs)


def _mir_sym(diagram: GaussDiagram) -> GaussDiagram:
    return GaussDiagram(tuple(-visit for visit in diagram.crossings), diagram.signs,
                        diagram.exterior_arcs)


def _reverse_direction(diagram: GaussDiagram) -> GaussDiagram:
    if not diagram.crossings:
        return diagram
    reversed_visits = tuple(reversed(diagram.crossings))
    old_signs = diagram.signs
    new_label: dict[int, int] = {}
    new_signs: list[int] = []
    relabelled: list[int] = []
    for visit in reversed_visits:
        old_label = abs(visit)
        if old_label not in new_label:
            new_label[old_label] = len(new_label) + 1
            new_signs.append(old_signs[old_label - 1])
        relabel = new_label[old_label]
        relabelled.append(relabel if visit > 0 else -relabel)
    n = max(diagram.crossings)
    transformed_exterior = tuple(2 * n - arc for arc in reversed(diagram.exterior_arcs))
    return GaussDiagram(tuple(relabelled), tuple(new_signs), transformed_exterior)


def involution_images(diagram: GaussDiagram) -> tuple[SymmetryImage, ...]:
    """Return all eight Rust-contract symmetry images in stable label order."""
    diagram.validate()
    mirrored = _mirror(diagram)
    sign_changed = _change_sign(diagram)
    mirror_sym = _mir_sym(diagram)
    images = (
        SymmetryImage("identity", diagram),
        SymmetryImage("mirror", mirrored),
        SymmetryImage("reverse", _reverse_direction(diagram)),
        SymmetryImage("reverse_mirror", _reverse_direction(mirrored)),
        SymmetryImage("change_sign", sign_changed),
        SymmetryImage("reverse_change_sign", _reverse_direction(sign_changed)),
        SymmetryImage("mir_sym", mirror_sym),
        SymmetryImage("reverse_mir_sym", _reverse_direction(mirror_sym)),
    )
    return images


def load_knotoid(extension_dir: str | Path | None = None):
    """Load the native Knoto-ID binding, optionally from an extension directory."""
    if extension_dir is not None:
        extension_path = str(Path(extension_dir).resolve())
        if extension_path not in sys.path:
            sys.path.insert(0, extension_path)
    try:
        return importlib.import_module("knotoID_cpp")
    except ImportError as exc:
        where = f" in {extension_dir}" if extension_dir is not None else " on sys.path"
        raise RuntimeError(f"cannot import Knoto-ID native extension{where}: {exc}") from exc


def evaluate_pair(
    diagram: GaussDiagram,
    extension_dir: str | Path | None = None,
    timeout: int = 30,
    *,
    kn=None,
) -> tuple[str, str]:
    """Compute both exact normalized polynomials using Knoto-ID frontier APIs."""
    loop_text, dbc_text, dbc_error = evaluate_components(
        diagram, extension_dir, timeout, kn=kn
    )
    if dbc_error is not None or dbc_text is None:
        raise RuntimeError(f"DBC-Jones evaluation failed: {dbc_error}")
    return loop_text, dbc_text


def evaluate_components(
    diagram: GaussDiagram,
    extension_dir: str | Path | None = None,
    timeout: int = 30,
    *,
    kn=None,
) -> tuple[str, str | None, str | None]:
    """Evaluate loop-arrow and DBC separately, retaining a DBC-only failure.

    A loop-arrow failure propagates because it cannot support a wildcard lower
    reference. A DBC failure is returned so the reference builder can use the
    conservative loop-arrow wildcard policy approved for native lift ambiguity.
    Candidate certification should call :func:`evaluate_pair`, which treats
    either component failure as fatal.
    """
    diagram.validate()
    if kn is None:
        kn = load_knotoid(extension_dir)
    if not diagram.crossings:
        line = "empty_diagram"
        gauss: list[int] = []
        signs: list[int] = []
        exterior = list(diagram.exterior_arcs or (0,))
    else:
        line = diagram.format_extended()
        gauss = list(diagram.crossings)
        signs = list(diagram.signs)
        exterior = list(diagram.exterior_arcs)
    planar = kn.PlanarDiagram(True, False)
    planar.load_from_string_extended_gauss_code(line, False)
    loop_engine = kn.PolynomialInvariant(planar, True, True, False)
    loop_engine.set_timeout(timeout)
    loop_text = loop_engine.get_polynomial_recursive("frontier", True).to_string()
    parse_polynomial(loop_text)
    try:
        dbc_text = kn.double_branched_cover_polynomial(
            gauss, signs, exterior, timeout, "frontier"
        ).to_string()
        parse_polynomial(dbc_text)
        return loop_text, dbc_text, None
    except Exception as exc:
        return loop_text, None, f"{type(exc).__name__}: {exc}"


def zero_crossing_pair(extension_dir: str | Path | None = None, *, kn=None) -> tuple[str, str]:
    """Evaluate the crossing-free knotoid through both native invariant APIs.

    Knoto-ID's DBC implementation represents this case as the annular core, so
    it must be evaluated through the explicit ``gauss=[]``, ``outer=[0]``
    branch rather than inferred from the contractible unknot normalization.
    """
    return evaluate_pair(GaussDiagram((), (), (0,)), extension_dir, kn=kn)


def orbit_key_from_pairs(pairs: Iterable[PolynomialPairKey]) -> tuple[PolynomialPairKey, ...]:
    """Canonical sorted set of polynomial-pair keys across image diagrams."""
    return tuple(sorted(set(pairs)))
