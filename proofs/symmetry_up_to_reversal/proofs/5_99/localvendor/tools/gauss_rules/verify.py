"""Independent replay checks for bounded extended Gauss-code move traces.

This verifier uses the planar rotation-system model in ``knotoid_plot.model``.
It does not call the Rust move generators: each proposed local move is rebuilt
from a bounded face, and the resulting word, signs, and exterior face are
compared with the recorded next state.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from tools.knotoid_plot.model import Diagram
from tools.lower_crossing.polynomials import GaussDiagram, involution_images


SCHEMA = "gauss-move-trace-v1"
TRANSFORM_NAMES = (
    "identity", "mirror", "reverse", "reverse_mirror", "change_sign",
    "reverse_change_sign", "mir_sym", "reverse_mir_sym",
)


class VerificationError(ValueError):
    """A trace failed an independently reconstructed check."""


@dataclass(frozen=True)
class Rewrite:
    kind: str
    internal_arcs: tuple[int, ...]
    result: Diagram


def _integer_list(value: Any, name: str) -> tuple[int, ...]:
    if not isinstance(value, list) or any(type(item) is not int for item in value):
        raise VerificationError(f"{name} must be an array of integers")
    return tuple(value)


def parse_state(value: Any, name: str = "state") -> Diagram:
    """Parse and validate one ``[visits, signs, exterior_arcs]`` state."""
    if not isinstance(value, list) or len(value) != 3:
        raise VerificationError(f"{name} must be [visits, signs, exterior_arcs]")
    code = _integer_list(value[0], f"{name}.visits")
    signs = _integer_list(value[1], f"{name}.signs")
    exterior = _integer_list(value[2], f"{name}.exterior_arcs")
    try:
        diagram = Diagram(code, signs, exterior)
        diagram.check_planar()
        _ = diagram.exterior_index
    except ValueError as exc:
        raise VerificationError(f"invalid {name}: {exc}") from exc
    next_label = 1
    seen: set[int] = set()
    for visit in diagram.code:
        label = abs(visit)
        if label not in seen:
            if label != next_label:
                raise VerificationError(f"{name} labels do not follow first-appearance order")
            seen.add(label)
            next_label += 1
    return diagram


def state_json(diagram: Diagram) -> list[list[int]]:
    return [list(diagram.code), list(diagram.signs), list(diagram.exterior)]


def _canonicalize(code: tuple[int, ...], signs_by_old_label: Mapping[int, int],
                  exterior: tuple[int, ...]) -> Diagram:
    new_labels: dict[int, int] = {}
    new_signs: list[int] = []
    new_code: list[int] = []
    for visit in code:
        old = abs(visit)
        if old not in new_labels:
            new_labels[old] = len(new_labels) + 1
            new_signs.append(signs_by_old_label[old])
        label = new_labels[old]
        new_code.append(label if visit > 0 else -label)
    return Diagram(tuple(new_code), tuple(new_signs), tuple(sorted(set(exterior))))


def _transport_exterior(source: Diagram, target_code: tuple[int, ...],
                        target_signs: tuple[int, ...], internal_arcs: set[int],
                        arc_map: Mapping[int, int]) -> Diagram | None:
    """Carry exterior arc sides through a local rewrite and select its face."""
    source_face = source.faces[source.exterior_index]
    markers = {
        (arc_map[arc], end)
        for arc, end in source_face
        if arc not in internal_arcs and arc in arc_map
    }
    if not markers:
        return None
    provisional = Diagram(target_code, target_signs, (0,))
    try:
        provisional.check_planar()
    except ValueError:
        return None
    owner: dict[tuple[int, int], int] = {
        dart: face_index
        for face_index, face in enumerate(provisional.faces)
        for dart in face
    }
    if any(marker not in owner for marker in markers):
        return None
    face_indices = {owner[marker] for marker in markers}
    if len(face_indices) != 1:
        return None
    face = provisional.faces[next(iter(face_indices))]
    exterior = tuple(sorted({arc for arc, _ in face}))
    try:
        target = Diagram(target_code, target_signs, exterior)
        _ = target.exterior_index
    except ValueError:
        return None
    return target


def _deleted_state(source: Diagram, deleted_positions: set[int],
                   internal_arcs: set[int]) -> Diagram | None:
    kept_positions = [i for i in range(len(source.code)) if i not in deleted_positions]
    code = tuple(source.code[i] for i in kept_positions)
    old_signs = {label: source.signs[label - 1] for label in range(1, source.n + 1)}
    removed_labels = {abs(source.code[i]) for i in deleted_positions}
    signs = {label: sign for label, sign in old_signs.items() if label not in removed_labels}
    normalized = _canonicalize(code, signs, (0,))
    arc_map = {
        old_arc: sum(1 for pos in kept_positions if pos < old_arc)
        for old_arc in range(2 * source.n + 1)
    }
    return _transport_exterior(source, normalized.code, normalized.signs,
                               internal_arcs, arc_map)


def _visit_polarity(visit: int) -> int:
    return 1 if visit > 0 else -1


def _r1_rewrites(diagram: Diagram) -> list[Rewrite]:
    rewrites: list[Rewrite] = []
    exterior_index = diagram.exterior_index
    for face_index, face in enumerate(diagram.faces):
        if face_index == exterior_index:
            continue
        arcs = tuple(sorted({arc for arc, _ in face}))
        if len(face) != 1 or len(arcs) != 1:
            continue
        arc = arcs[0]
        if not 1 <= arc < 2 * diagram.n:
            continue
        left, right = arc - 1, arc
        if abs(diagram.code[left]) != abs(diagram.code[right]):
            continue
        target = _deleted_state(diagram, {left, right}, {arc})
        if target is not None:
            rewrites.append(Rewrite("remove_r1", arcs, target))
    return rewrites


def _arc_endpoint_positions(arc: int) -> tuple[int, int]:
    return arc - 1, arc


def _r2_rewrites(diagram: Diagram) -> list[Rewrite]:
    rewrites: list[Rewrite] = []
    code = diagram.code
    exterior_index = diagram.exterior_index
    for face_index, face in enumerate(diagram.faces):
        if face_index == exterior_index:
            continue
        arcs = tuple(sorted({arc for arc, _ in face}))
        if len(face) != 2 or len(arcs) != 2:
            continue
        if any(not 1 <= arc < 2 * diagram.n for arc in arcs):
            continue
        endpoint_pairs = [_arc_endpoint_positions(arc) for arc in arcs]
        positions = [position for pair in endpoint_pairs for position in pair]
        if len(set(positions)) != 4:
            continue
        pair_labels: list[frozenset[int]] = []
        pair_types: list[tuple[int, int]] = []
        for left, right in endpoint_pairs:
            labels = (abs(code[left]), abs(code[right]))
            pair_labels.append(frozenset(labels))
            pair_types.append(tuple(sorted((_visit_polarity(code[left]), _visit_polarity(code[right])))))
        if len(pair_labels[0]) != 2 or pair_labels[0] != pair_labels[1]:
            continue
        if set(pair_types) != {(-1, -1), (1, 1)}:
            continue
        first, second = sorted(pair_labels[0])
        if diagram.signs[first - 1] != -diagram.signs[second - 1]:
            continue
        target = _deleted_state(diagram, set(positions), set(arcs))
        if target is not None:
            rewrites.append(Rewrite("remove_r2", arcs, target))
    return rewrites


def _r3_rewrites(diagram: Diagram) -> list[Rewrite]:
    rewrites: list[Rewrite] = []
    exterior_index = diagram.exterior_index
    for face_index, face in enumerate(diagram.faces):
        if face_index == exterior_index:
            continue
        arcs = tuple(sorted({arc for arc, _ in face}))
        if len(face) != 3 or len(arcs) != 3:
            continue
        if any(not 1 <= arc < 2 * diagram.n for arc in arcs):
            continue
        endpoint_pairs = [_arc_endpoint_positions(arc) for arc in arcs]
        positions = [position for pair in endpoint_pairs for position in pair]
        if len(set(positions)) != 6:
            continue
        edges: list[frozenset[int]] = []
        pair_types: list[tuple[int, int]] = []
        for left, right in endpoint_pairs:
            labels = frozenset((abs(diagram.code[left]), abs(diagram.code[right])))
            if len(labels) != 2:
                break
            edges.append(labels)
            pair_types.append(tuple(sorted((_visit_polarity(diagram.code[left]),
                                            _visit_polarity(diagram.code[right])))))
        if len(edges) != 3 or len(set(edges)) != 3:
            continue
        vertices = set().union(*edges)
        if len(vertices) != 3 or any(sum(v in edge for edge in edges) != 2 for v in vertices):
            continue
        if set(pair_types) != {(-1, -1), (1, 1), (-1, 1)}:
            continue
        swapped = list(diagram.code)
        for arc in arcs:
            left, right = _arc_endpoint_positions(arc)
            swapped[left], swapped[right] = swapped[right], swapped[left]
        old_signs = {label: diagram.signs[label - 1] for label in range(1, diagram.n + 1)}
        try:
            normalized = _canonicalize(tuple(swapped), old_signs, (0,))
            identity_map = {arc: arc for arc in range(2 * diagram.n + 1)}
            target = _transport_exterior(diagram, normalized.code, normalized.signs,
                                         set(arcs), identity_map)
        except ValueError:
            continue
        if target is not None:
            rewrites.append(Rewrite("r3", arcs, target))
    return rewrites


def _all_reductions(diagram: Diagram) -> list[Rewrite]:
    return _r1_rewrites(diagram) + _r2_rewrites(diagram) + _r3_rewrites(diagram)


def _same_diagram(left: Diagram, right: Diagram) -> bool:
    return (left.code, left.signs, left.exterior) == (right.code, right.signs, right.exterior)


def _matching_rewrite(rewrites: list[Rewrite], kind: str,
                     expected: Diagram, *,
                     predicate: Any | None = None,
                     no_match_message: str | None = None) -> Rewrite:
    matches = [rewrite for rewrite in rewrites
               if rewrite.kind == kind and _same_diagram(rewrite.result, expected)]
    if predicate is not None:
        matches = [rewrite for rewrite in matches if predicate(rewrite)]
    if not matches:
        raise VerificationError(
            no_match_message or f"expected a geometric {kind} rewrite matching next state"
        )
    return matches[0]


def _compare_gc(left: GaussDiagram, right: GaussDiagram) -> int:
    """Independent port of the recorded lower-crossing total order."""
    left_components = (left.crossings, left.signs, left.exterior_arcs)
    right_components = (right.crossings, right.signs, right.exterior_arcs)
    for a, b in zip(left_components, right_components):
        if len(a) != len(b):
            return 1 if len(a) < len(b) else -1
        for x, y in zip(a, b):
            if abs(x) != abs(y):
                return 1 if abs(x) < abs(y) else -1
            if x != y:
                return 1 if x < y else -1
    return 0


def _to_gauss(diagram: Diagram) -> GaussDiagram:
    return GaussDiagram(diagram.code, diagram.signs, diagram.exterior)


def _verify_target(trace: Mapping[str, Any], source: Diagram,
                   terminal: Diagram) -> dict[str, Any]:
    target = trace.get("target")
    if not isinstance(target, dict):
        raise VerificationError("reduction_found trace needs a target object")
    transform = target.get("transform")
    if not isinstance(transform, str) or transform not in TRANSFORM_NAMES:
        raise VerificationError("target.transform is not a known involution label")
    involution = trace.get("involution")
    crossing_decrease = trace.get("crossing_decrease")
    if type(involution) is not bool or type(crossing_decrease) is not bool:
        raise VerificationError("involution and crossing_decrease must be JSON booleans")
    if not involution and transform != "identity":
        raise VerificationError("nonidentity target requires involution=true")
    candidates = {image.label: image.diagram for image in involution_images(_to_gauss(terminal))}
    if transform not in candidates:
        raise VerificationError("target transformation is unavailable")
    expected = candidates[transform]
    supplied = parse_state(target.get("gcode"), "target.gcode")
    if (supplied.code, supplied.signs, supplied.exterior) != (
        expected.crossings, expected.signs, expected.exterior_arcs
    ):
        raise VerificationError("target.gcode does not equal the named terminal transformation")
    source_gc = _to_gauss(source)
    if crossing_decrease:
        if len(expected.signs) >= len(source.signs):
            raise VerificationError("target does not decrease the source crossing count")
    elif _compare_gc(expected, source_gc) != 1:
        raise VerificationError("target is not smaller than the source in the recorded Gauss order")
    return target


def verify_trace(trace: Mapping[str, Any]) -> dict[str, Any]:
    """Verify one ``gauss-move-trace-v1`` JSON object.

    The recorded local arguments are treated as claims only. Move legality is
    rebuilt from the source rotation system's bounded faces, and every result
    is compared with the next recorded state.
    """
    if not isinstance(trace, Mapping) or trace.get("schema") != SCHEMA:
        raise VerificationError(f"trace schema must be {SCHEMA!r}")
    if trace.get("result") != "reduction_found":
        raise VerificationError("trace did not report reduction_found")
    source = parse_state(trace.get("input"), "input")
    terminal = parse_state(trace.get("terminal"), "terminal")
    steps = trace.get("steps")
    if not isinstance(steps, list):
        raise VerificationError("steps must be an array")
    max_crossings = trace.get("max_crossings")
    if type(max_crossings) is not int or max_crossings < source.n:
        raise VerificationError("max_crossings must be an integer at least the input crossing count")
    nodes = trace.get("nodes")
    if type(nodes) is not int or nodes < 0 or nodes < len(steps):
        raise VerificationError("nodes must be a nonnegative integer covering the recorded path")
    max_nodes = trace.get("max_nodes")
    if type(max_nodes) is not int or max_nodes < nodes:
        raise VerificationError("max_nodes must be an integer at least nodes")
    max_depth = trace.get("max_depth")
    if max_depth is not None and (type(max_depth) is not int or max_depth < len(steps)):
        raise VerificationError("recorded path exceeds max_depth")

    current = source
    for index, step in enumerate(steps, start=1):
        if not isinstance(step, dict):
            raise VerificationError(f"step {index} must be an object")
        before = parse_state(step.get("before"), f"step {index}.before")
        after = parse_state(step.get("after"), f"step {index}.after")
        if not _same_diagram(current, before):
            raise VerificationError(f"step {index} is discontinuous from the preceding state")
        if before.n > max_crossings or after.n > max_crossings:
            raise VerificationError(f"step {index} exceeds max_crossings")
        kind = step.get("kind")
        args = step.get("args")
        if not isinstance(args, dict):
            raise VerificationError(f"step {index}.args must be an object")
        if kind in ("remove_r1", "remove_r2", "r3"):
            predicate = None
            error_message = None
            if kind == "remove_r1" and "label" in args:
                if type(args["label"]) is not int:
                    raise VerificationError(f"step {index} remove_r1 label disagrees with the reconstructed move")
                requested_label = abs(args["label"])
                predicate = lambda rewrite: abs(before.code[rewrite.internal_arcs[0] - 1]) == requested_label
                error_message = f"step {index} remove_r1 label disagrees with the reconstructed move"
            # The label narrows the geometric witnesses when supplied; it never
            # establishes move legality by itself.
            rewrite = _matching_rewrite(_all_reductions(before), kind, after,
                                        predicate=predicate,
                                        no_match_message=error_message)
            current = rewrite.result
        elif kind in ("add_r1", "add_r2"):
            inverse_kind = "remove_r1" if kind == "add_r1" else "remove_r2"
            inverse = _matching_rewrite(_all_reductions(after), inverse_kind, before)
            current = after
            if inverse.result.n >= after.n:
                raise VerificationError(f"step {index} addition has no crossing-increasing inverse")
        else:
            raise VerificationError(f"step {index} has unknown move kind {kind!r}")
        if not _same_diagram(current, after):
            raise VerificationError(f"step {index} replay did not produce its recorded after state")
    if not _same_diagram(current, terminal):
        raise VerificationError("terminal does not equal the final replay state")
    target = _verify_target(trace, source, terminal)
    return {
        "status": "verified",
        "schema": SCHEMA,
        "input_crossings": source.n,
        "terminal_crossings": terminal.n,
        "steps": len(steps),
        "target_transform": target["transform"],
        "target_crossings": len(target["gcode"][1]),
    }


def verify_jsonl(path: str | Path) -> dict[str, Any]:
    """Verify reduction traces in a JSON Lines file, retaining nonproof rows."""
    rows: list[dict[str, Any]] = []
    raw = Path(path).read_bytes()
    for line_number, line in enumerate(raw.decode("utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            trace = json.loads(line)
            if not isinstance(trace, dict) or trace.get("schema") != SCHEMA:
                raise VerificationError(f"line {line_number}: invalid trace schema")
            result_name = trace.get("result")
            if result_name in {"bounded_search_exhausted", "budget_exhausted", "depth_exhausted", "random_budget_exhausted"}:
                rows.append({
                    "line": line_number,
                    "status": "inconclusive",
                    "result": result_name,
                    "reason": "configured finite search did not return a reduction trace",
                })
                continue
            if result_name != "reduction_found":
                raise VerificationError(f"line {line_number}: unknown or nonproof result {result_name!r}")
            result = verify_trace(trace)
            rows.append({"line": line_number, **result})
        except (json.JSONDecodeError, OSError, VerificationError, TypeError, ValueError) as exc:
            rows.append({"line": line_number, "status": "failed", "reason": str(exc)})
    counts = {status: sum(row["status"] == status for row in rows)
              for status in ("verified", "inconclusive", "failed")}
    return {
        "schema": "gauss-move-trace-verification-v1",
        "status": "complete" if counts["failed"] == 0 else "verification_failures",
        "input_path": str(Path(path)),
        "input_sha256": hashlib.sha256(raw).hexdigest(),
        "counts": counts,
        "rows": rows,
        "interpretation": (
            "Verified rows replay a concrete Reidemeister path and validate its final target. "
            "Inconclusive rows mean the configured finite search returned no trace; they do not prove non-equivalence."
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, help="JSON Lines file from gauss_trace")
    parser.add_argument("--output", type=Path, help="optional JSON report path")
    args = parser.parse_args(argv)
    if args.output and args.output.resolve() == args.file.resolve():
        parser.error("--output must not overwrite the input trace file")
    try:
        report = verify_jsonl(args.file)
    except (OSError, UnicodeDecodeError) as exc:
        parser.error(str(exc))
    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
    print(text, end="")
    return 2 if report["counts"]["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
