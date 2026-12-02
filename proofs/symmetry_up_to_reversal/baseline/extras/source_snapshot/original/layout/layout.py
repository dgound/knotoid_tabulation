"""MILP based orthogonal layouts for finite knotoid diagrams.

No Sage dependency is used.  The input is the combinatorial diagram model
(``n``, ``code``, ``signs``, ``ends``, ``rotation``, ``vertices`` and
``exterior_index``); see :mod:`model` for its precise convention.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from math import inf, isfinite
from time import monotonic
from typing import Any, Dict, List, Mapping, Sequence, Tuple

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import lil_matrix

Point = Tuple[float, float]


@dataclass
class Layout:
    """An orthogonal drawing with each arc polyline oriented tail to head."""

    polylines: Dict[Any, List[Point]]
    bends: Dict[Any, int]
    metadata: Dict[str, Any] = field(default_factory=dict)
    diagram: Any = None


class LayoutError(ValueError):
    """The combinatorial input has no layout under the selected bounds."""


def _faces(diagram: Any) -> List[List[Tuple[Any, int]]]:
    """Use the model's canonical LEFT boundary walks."""
    return [list(face) for face in diagram.faces]


def _face_corner_sum(diagram: Any, walk: Sequence[Tuple[Any, int]]) -> int:
    total = 0
    for i, (_, s) in enumerate(walk):
        # The walk arrives at end 1-s, then turns to the next outgoing dart.
        vertex = diagram.ends[walk[i][0]][1 - s]
        total += diagram.corner_contribution(vertex)
    return total


def _face_equations(diagram: Any):
    faces = _faces(diagram)
    arcs = list(diagram.ends)
    rows, rhs = [], []
    for fi, walk in enumerate(faces):
        coeff = {a: 0 for a in arcs}
        for a, s in walk:
            coeff[a] += 1 if s == 0 else -1
        target = -4 if fi == diagram.exterior_index else 4
        rhs.append(target - _face_corner_sum(diagram, walk))
        rows.append(coeff)
    return arcs, faces, rows, rhs


def _solve_bends(diagram: Any, time_limit: float, bend_bound: int):
    arcs, faces, coeffs, rhs = _face_equations(diagram)
    # For each arc b=p-q.  Minimizing p+q gives the minimum total bends.
    n = len(arcs)
    c = np.ones(2 * n)
    integ = np.ones(2 * n, dtype=int)
    lo = np.zeros(2 * n)
    hi = np.full(2 * n, bend_bound, dtype=float)
    A = lil_matrix((len(faces), 2 * n), dtype=float)
    for i, row in enumerate(coeffs):
        for j, a in enumerate(arcs):
            A[i, j] = row[a]
            A[i, n + j] = -row[a]
    result = milp(c, integrality=integ, bounds=Bounds(lo, hi),
                  constraints=LinearConstraint(A.tocsr(), rhs, rhs),
                  options={"time_limit": max(.01, time_limit), "presolve": True})
    if result.x is None:
        raise LayoutError(f"bend MILP failed (status {result.status}): {result.message}")
    vals = np.rint(result.x).astype(int)
    bends = {a: int(vals[j] - vals[n + j]) for j, a in enumerate(arcs)}
    for row, target in zip(coeffs, rhs):
        if sum(row[a] * bends[a] for a in arcs) != target:
            raise LayoutError("bend MILP incumbent fails a face equation")
    return bends, result


def _port_directions(diagram: Any, bends: Mapping[Any, int]):
    # Rotation entries are counterclockwise; ray numbers E,N,W,S increase CCW.
    # Crossing ports must be the four compass rays in the stated cyclic order.
    for v, cycle in diagram.rotation.items():
        if isinstance(v, int):
            if len(cycle) != 4:
                raise LayoutError(f"crossing {v!r} must have four incident darts")
    # Set a base ray at one dart and propagate through the graph.  Across arc a,
    # its outward ray at the other end differs by b_a+2 mod 4.
    assigned: Dict[Tuple[Any, int], int] = {}
    constraints = []
    for v, cycle in diagram.rotation.items():
        if isinstance(v, int):
            constraints.extend((cycle[i], cycle[(i + 1) % 4], 1)
                               for i in range(4))
    # Vertex relation is absolute: consecutive CCW ports differ by one.
    adj: Dict[Tuple[Any, int], List[Tuple[Tuple[Any, int], int]]] = {}
    for d1, d2, delta in constraints:
        adj.setdefault(d1, []).append((d2, delta))
        adj.setdefault(d2, []).append((d1, -delta))
    for a in diagram.ends:
        d0, d1 = (a, 0), (a, 1)
        delta = (bends[a] + 2) % 4
        adj.setdefault(d0, []).append((d1, delta))
        adj.setdefault(d1, []).append((d0, -delta))
    for start in adj:
        if start in assigned:
            continue
        assigned[start] = 0
        stack = [start]
        while stack:
            d = stack.pop()
            for other, delta in adj[d]:
                val = (assigned[d] + delta) % 4
                if other in assigned and assigned[other] != val:
                    raise LayoutError("port direction constraints are inconsistent")
                if other not in assigned:
                    assigned[other] = val
                    stack.append(other)
    # Isolated tips have one incident port and participate via their arc.
    for a in diagram.ends:
        for s in (0, 1):
            assigned.setdefault((a, s), 0)
    return assigned


def _chains(diagram: Any, bends: Mapping[Any, int], directions):
    # One coordinate node per bend, indexed locally along a tail-to-head arc.
    chains = {}
    segment_dirs = {}
    for arc, (tail, head) in diagram.ends.items():
        b = bends[arc]
        d = directions[(arc, 0)]
        ds = [d]
        step = 1 if b > 0 else -1
        for k in range(abs(b)):
            ds.append((ds[-1] + step) % 4)
        # Last outward direction at head is opposite the final travel direction.
        if (ds[-1] + 2) % 4 != directions[(arc, 1)]:
            raise LayoutError(f"arc {arc!r} bend count conflicts with endpoint ports")
        nodes = [tail] + [("bend", arc, k) for k in range(abs(b))] + [head]
        chains[arc] = nodes
        segment_dirs[arc] = ds
    return chains, segment_dirs


def _solve_coordinates(chains, segment_dirs, time_limit, coord_bound):
    # Variables x,y for each primal and bend point, then one length per segment,
    # followed by 4 disjunction bits for each pair of nonincident segments.
    allnodes = list(dict.fromkeys(n for ns in chains.values() for n in ns))
    ni = {node: i for i, node in enumerate(allnodes)}
    segments = []
    for arc, ns in chains.items():
        for j, d in enumerate(segment_dirs[arc]):
            segments.append((arc, j, ns[j], ns[j + 1], d))
    # Sharing endpoints means a prescribed graph incidence.  Other segment
    # pairs need a unit separating gap in one coordinate direction.
    pairs = []
    for i, s1 in enumerate(segments):
        for j in range(i + 1, len(segments)):
            s2 = segments[j]
            if {s1[2], s1[3]} & {s2[2], s2[3]}:
                continue
            pairs.append((i, j))
    nxy, nl, nz = 2 * len(allnodes), len(segments), 4 * len(pairs)
    nvar = nxy + nl + nz
    c = np.zeros(nvar)
    c[nxy:nxy + nl] = 1.0
    integrality = np.ones(nvar, dtype=int)
    lb = np.zeros(nvar)
    ub = np.full(nvar, coord_bound, dtype=float)
    ub[nxy + nl:] = 1
    # Give coordinates signed range by shifting all coordinates into [0,B].
    # Fix the first primal vertex at B/2 only to remove translation freedom.
    if allnodes:
        lb[0] = ub[0] = coord_bound // 2
        lb[1] = ub[1] = coord_bound // 2
    rows = []
    lower, upper = [], []
    def add(coef, lo=-inf, hi=inf):
        rows.append(coef)
        lower.append(lo)
        upper.append(hi)
    def varxy(node, axis):
        return 2 * ni[node] + axis
    for k, (_, _, u, v, d) in enumerate(segments):
        xi, yi = varxy(u, 0), varxy(u, 1)
        xj, yj = varxy(v, 0), varxy(v, 1)
        length = nxy + k
        if d % 2 == 0:
            add({yi: 1, yj: -1}, 0, 0)
            sign = 1 if d == 0 else -1
            add({xj: sign, xi: -sign, length: -1}, 0, 0)
        else:
            add({xi: 1, xj: -1}, 0, 0)
            sign = 1 if d == 1 else -1
            add({yj: sign, yi: -sign, length: -1}, 0, 0)
        add({length: 1}, 1, coord_bound)
    M = coord_bound + 1
    for pi, (i, j) in enumerate(pairs):
        a, b = segments[i], segments[j]
        # Every segment has a fixed axis and travel direction, so bbox endpoints
        # are affine expressions in its endpoint coordinates.
        def bbox(seg):
            _, _, u, v, d = seg
            if d % 2 == 0:
                xlo, xhi = (u, v) if d == 0 else (v, u)
                return ((xlo, 0), (xhi, 0), (u, 1), (u, 1))
            ylo, yhi = (u, v) if d == 1 else (v, u)
            return ((u, 0), (u, 0), (ylo, 1), (yhi, 1))
        axl, axh, ayl, ayh = bbox(a)
        bxl, bxh, byl, byh = bbox(b)
        zbase = nxy + nl + 4 * pi
        # relation expression lhs <= 0 when active
        rels = [({varxy(axh[0], axh[1]): 1, varxy(bxl[0], bxl[1]): -1}, -1),
                ({varxy(bxh[0], bxh[1]): 1, varxy(axl[0], axl[1]): -1}, -1),
                ({varxy(ayh[0], ayh[1]): 1, varxy(byl[0], byl[1]): -1}, -1),
                ({varxy(byh[0], byh[1]): 1, varxy(ayl[0], ayl[1]): -1}, -1)]
        zvars = list(range(zbase, zbase + 4))
        for zi, (expr, gap) in zip(zvars, rels):
            # expr <= -1 when z=1; expr <= M when z=0.
            row = dict(expr)
            row[zi] = M
            add(row, -inf, M - 1)
        add({z: 1 for z in zvars}, 1, inf)
    A = lil_matrix((len(rows), nvar), dtype=float)
    for i, row in enumerate(rows):
        for j, val in row.items():
            A[i, j] = val
    result = milp(c, integrality=integrality, bounds=Bounds(lb, ub),
                  constraints=LinearConstraint(A.tocsr(), lower, upper),
                  options={"time_limit": max(.01, time_limit), "presolve": True})
    if result.x is None:
        raise LayoutError(f"coordinate MILP failed (status {result.status}): {result.message}")
    sol = np.rint(result.x).astype(int)
    points = {node: (int(sol[varxy(node, 0)]), int(sol[varxy(node, 1)])) for node in allnodes}
    for _, _, u, v, d in segments:
        du, dv = points[v][0] - points[u][0], points[v][1] - points[u][1]
        if (d == 0 and (du < 1 or dv != 0)) or (d == 1 and (dv < 1 or du != 0)) or \
           (d == 2 and (du > -1 or dv != 0)) or (d == 3 and (dv > -1 or du != 0)):
            raise LayoutError("coordinate MILP incumbent fails a segment constraint")
    return points, result, len(segments), len(pairs)


def validate_layout(diagram: Any, layout: Layout) -> None:
    """Check orthogonality, port rotation, intersections and face orientation."""
    if set(layout.polylines) != set(diagram.ends):
        raise LayoutError("layout must contain exactly one polyline for every diagram arc")
    segments = []
    vertex_points: Dict[Any, Point] = {}
    bend_points: Dict[Tuple[Any, int], Point] = {}
    for arc, pts in layout.polylines.items():
        if len(pts) < 2:
            raise LayoutError(f"arc {arc!r} has fewer than two points")
        if any(len(p) != 2 or not all(isfinite(float(x)) for x in p) for p in pts):
            raise LayoutError(f"arc {arc!r} contains an invalid coordinate")
        tail, head = diagram.ends[arc]
        for vertex, point in ((tail, pts[0]), (head, pts[-1])):
            old = vertex_points.setdefault(vertex, point)
            if old != point:
                raise LayoutError(f"incident arcs disagree at vertex {vertex!r}")
        for k, point in enumerate(pts[1:-1]):
            bend_points[(arc, k)] = point
        turn_signs = []
        for k, (p, q) in enumerate(zip(pts, pts[1:])):
            if p == q or (p[0] != q[0] and p[1] != q[1]):
                raise LayoutError(f"arc {arc!r} contains a zero or non-orthogonal segment")
            start_node = ("vertex", tail) if k == 0 else ("bend", arc, k - 1)
            end_node = ("vertex", head) if k == len(pts) - 2 else ("bend", arc, k)
            segments.append((arc, p, q, start_node, end_node))
            if k:
                prev = pts[k - 1]
                din = (0 if p[0] > prev[0] else 2 if p[0] < prev[0]
                       else 1 if p[1] > prev[1] else 3)
                dout = (0 if q[0] > p[0] else 2 if q[0] < p[0]
                        else 1 if q[1] > p[1] else 3)
                delta = (dout - din) % 4
                if delta not in (1, 3):
                    raise LayoutError(f"arc {arc!r} has a non-right-angle bend")
                turn_signs.append(1 if delta == 1 else -1)
        signed = sum(turn_signs)
        if signed != layout.bends.get(arc) or any(t != (1 if signed > 0 else -1) for t in turn_signs):
            raise LayoutError(f"arc {arc!r} does not realize its recorded signed bend count")
    if len(set(vertex_points.values())) != len(vertex_points):
        raise LayoutError("distinct diagram vertices occupy the same point")
    all_points = list(vertex_points.values()) + list(bend_points.values())
    if len(set(all_points)) != len(all_points):
        raise LayoutError("distinct vertices or bend points occupy the same point")
    for i, (_, p, q, a_node, b_node) in enumerate(segments):
        for _, r, s, c, d in segments[i + 1:]:
            if {a_node, b_node} & {c, d}:
                continue
            # Every nonincident pair must have a full unit of bbox clearance.
            separated = (
                max(p[0], q[0]) + 1 <= min(r[0], s[0]) or
                max(r[0], s[0]) + 1 <= min(p[0], q[0]) or
                max(p[1], q[1]) + 1 <= min(r[1], s[1]) or
                max(r[1], s[1]) + 1 <= min(p[1], q[1])
            )
            if not separated:
                raise LayoutError("nonincident segments lack unit clearance")
    for v, cycle in diagram.rotation.items():
        if not isinstance(v, int):
            continue
        rays = []
        for arc, end in cycle:
            pts = layout.polylines[arc]
            x0, y0 = pts[0 if end == 0 else -1]
            x1, y1 = pts[1 if end == 0 else -2]
            dx, dy = x1 - x0, y1 - y0
            rays.append((0 if dx > 0 else 2 if dx < 0 else 1 if dy > 0 else 3))
        if len(rays) != 4 or any((rays[(i + 1) % 4] - rays[i]) % 4 != 1 for i in range(4)):
            raise LayoutError(f"crossing {v!r} does not have the prescribed CCW port order")
        if (rays[0] - rays[2]) % 4 != 2 or (rays[1] - rays[3]) % 4 != 2:
            raise LayoutError(f"crossing {v!r} opposite ports are not opposite")
    for fi, walk in enumerate(_faces(diagram)):
        polygon = []
        for arc, end in walk:
            pts = layout.polylines[arc]
            polygon.extend(pts if end == 0 else list(reversed(pts)))
        area2 = sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(polygon, polygon[1:] + polygon[:1]))
        if diagram.n == 0 and area2 == 0:
            continue  # The single open interval traversed out and back has zero area.
        if (fi == diagram.exterior_index and area2 >= 0) or (fi != diagram.exterior_index and area2 <= 0):
            raise LayoutError(f"face {fi} has the wrong signed orientation")


def layout_diagram(diagram: Any, *, time_limit: float = 30.0,
                   bend_bound: int | None = None, coord_bound: int | None = None,
                   validate: bool = True) -> Layout:
    """Compute a minimum-bend orthogonal layout in two MILP stages.

    The second stage minimizes length for the bend assignment chosen by the
    first stage; it does not compare all assignments tied for minimum bend
    count. Both stages use finite bounds. ``time_limit`` is per MILP. A
    time-limited feasible incumbent may be returned after feasibility checks;
    ``metadata['optimal']`` is true only when both bounded MILPs prove
    optimality. Runs without an incumbent raise.
    """
    started = monotonic()
    if not isfinite(time_limit) or time_limit <= 0:
        raise ValueError("time_limit must be finite and positive")
    if hasattr(diagram, "check_planar"):
        diagram.check_planar()
    _ = diagram.exterior_index
    m = len(diagram.ends)
    bend_bound = bend_bound if bend_bound is not None else max(4, 2 * (m + 1))
    if not isinstance(bend_bound, int) or bend_bound <= 0:
        raise ValueError("bend_bound must be a positive integer")
    bends, r1 = _solve_bends(diagram, time_limit, bend_bound)
    directions = _port_directions(diagram, bends)
    chains, segment_dirs = _chains(diagram, bends, directions)
    nseg = sum(len(ds) for ds in segment_dirs.values())
    coord_bound = coord_bound if coord_bound is not None else max(20, 10 * (nseg + 1))
    if not isinstance(coord_bound, int) or coord_bound < 2:
        raise ValueError("coord_bound must be an integer of at least 2")
    points, r2, _, pairs = _solve_coordinates(chains, segment_dirs,
                                               time_limit, coord_bound)
    polylines = {arc: [tuple(map(float, points[node])) for node in nodes]
                 for arc, nodes in chains.items()}
    result = Layout(polylines, bends,
                    {"bend_status": int(r1.status), "coordinate_status": int(r2.status),
                     "bend_objective": sum(abs(b) for b in bends.values()),
                     "bend_milp_objective": float(r1.fun),
                     "length_objective": float(r2.fun),
                     "segments": nseg, "separated_segment_pairs": pairs,
                     "elapsed_seconds": monotonic() - started,
                     "optimal": bool(r1.status == 0 and r2.status == 0)}, diagram)
    if validate:
        validate_layout(diagram, result)
    return result


__all__ = ["Layout", "LayoutError", "layout_diagram", "validate_layout"]
