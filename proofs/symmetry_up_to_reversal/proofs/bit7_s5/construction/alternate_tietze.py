"""Deterministic bounded relator-order search for low-rank target inputs."""
from __future__ import annotations
import copy
import random

from tietze import safe_tietze


def candidate_orders(relators, crossing_count):
    base = copy.deepcopy(relators)
    seen, output = set(), []

    def add(name, rows):
        key = tuple(tuple(word) for word in rows)
        if key not in seen:
            seen.add(key)
            output.append((name, copy.deepcopy(rows)))

    add("base", base)
    add("reverse", list(reversed(base)))
    vertices_first = base[crossing_count:] + base[:crossing_count]
    add("vertices_first", vertices_first)
    add("vertices_first_reverse", list(reversed(vertices_first)))
    for name, rows in (("base", base), ("vertices_first", vertices_first)):
        for shift in range(1, len(rows)):
            add(f"{name}_cyclic_{shift}", rows[shift:] + rows[:shift])
    rng = random.Random(20261201 + len(base))
    for index in range(32):
        rows = copy.deepcopy(base)
        rng.shuffle(rows)
        add(f"fixed_shuffle_{index:02d}", rows)
    return output


def choose_low_rank_presentation(presentation, crossing_count):
    """Return the best seeded safe-Tietze order yielding rank at most four."""
    relators = copy.deepcopy(presentation["original_relators"])
    generators = copy.deepcopy(presentation["generator_names"])
    edge_starts = presentation["edge_start_generator_ids"]
    edge_ends = presentation["edge_end_generator_ids"]
    peripherals = {
        "tail": [[edge_starts["zero"]], [edge_starts["minus_tail"]], [edge_starts["plus_tail"]]],
        "head": [[edge_ends["zero"]], [edge_ends["plus_head"]], [edge_ends["minus_head"]]],
    }
    best = None
    tested = []
    for name, ordered in candidate_orders(relators, crossing_count):
        free, reduced, peripheral_after, images, trace = safe_tietze(
            copy.deepcopy(generators), copy.deepcopy(ordered), copy.deepcopy(peripherals))
        length = (sum(map(len, reduced)) + sum(map(len, images.values()))
                  + sum(len(word) for rows in peripheral_after.values() for word in rows))
        score = (len(free), length, name)
        tested.append({"variant": name, "free_rank": len(free),
                       "word_length_score": length, "trace_steps": len(trace)})
        if best is None or score < best["score"]:
            best = {"score": score, "variant": name, "ordered_relators": ordered,
                    "free": free, "reduced": reduced,
                    "peripheral_after": peripheral_after, "images": images, "trace": trace}
        if len(free) <= 4 and name == "base":
            break
    if best is None or len(best["free"]) > 4:
        rank = None if best is None else len(best["free"])
        raise RuntimeError(f"no rank-at-most-four safe-Tietze order found (best rank {rank})")
    alternative = {
        **presentation,
        "reduced_generators": best["free"],
        "reduced_relators": best["reduced"],
        "peripheral_reconstruction_words": best["peripheral_after"],
        "reconstruction_words": {str(g): best["images"][g] for g in generators},
        "tietze_trace": best["trace"],
        "tietze_ordered_relators": best["ordered_relators"],
    }
    return alternative, {"variant": best["variant"], "free_rank": len(best["free"]),
                         "word_length_score": best["score"][1], "candidate_count": len(tested),
                         "tested": tested}
