"""Check an optimized sensor choice for a new rational response matrix.

This module never imports the optimizer. A lower certificate protects a
named selection. Zero-score points collectively exclude every improvement.
"""

import json
import re
from dataclasses import dataclass
from fractions import Fraction as F
from functools import lru_cache
from hashlib import sha256

from ..audit import distinct, must

STAMP = {
    "schema": "sv-wire-proof-v1",
    "evidence": "supplied_linear_model",
    "physical": False,
    "integrated": False,
    "approved": False,
    "measurements": 0,
    "decision": "HOLD",
}


def exact(value):
    """Accept decimal or rational text and integers. Never round a binary float."""
    if type(value) is int:
        return F(value)
    must(
        type(value) is str
        and re.fullmatch(
            r"[+-]?(?:[0-9]+/[1-9][0-9]*|(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]{1,3})?)",
            value,
        ),
        "expected an integer or quoted exact number",
    )
    return F(value)


def vector(values, n):
    must(type(values) is list and len(values) == n, "wrong vector length")
    return tuple(map(exact, values))


@dataclass(frozen=True)
class Panel:
    digest: str
    center: F
    target: tuple
    names: tuple
    rows: tuple


def load(raw):
    """Normalize every wire by its positive relative error allowance."""
    doc = json.loads(raw, object_pairs_hook=distinct)
    must(type(doc) is dict and doc.get("schema") == "sv-wire-panel-v1", "panel schema")
    required = {"schema", "center_ff", "target_ff", "rows_ff"}
    must(required <= doc.keys() <= required | {"error_factors"}, "panel fields")
    y = doc["target_ff"]
    must(type(y) is list and len(y) > 0, "target")
    n = len(y)
    data = doc["rows_ff"]
    factors = doc.get("error_factors", {})
    must(
        type(data) is dict
        and data
        and all(k and k.strip() == k and k.isprintable() for k in data),
        "wire names",
    )
    must(
        type(factors) is dict and factors.keys() <= data.keys(), "unknown error factor"
    )
    names = tuple(sorted(data))
    rows = []
    for k in names:
        scale = exact(factors.get(k, 1))
        must(scale > 0, "error factors must be positive")
        rows.append(tuple(v / scale for v in vector(data[k], n)))
    return Panel(
        sha256(raw).hexdigest(),
        exact(doc["center_ff"]),
        vector(y, n),
        names,
        tuple(rows),
    )


def dot(a, b):
    return sum((v * x for v, x in zip(a, b, strict=True)), F(0))


def readings(panel, point):
    must(
        len(point) == len(panel.target) and all(abs(x) <= 1 for x in point),
        "terminal box",
    )
    must(dot(panel.target, point) == panel.center, "point does not reach zero")
    return tuple(abs(dot(r, point)) for r in panel.rows)


def lower(panel, indexes, radius, multipliers):
    must(radius >= 0 and len(multipliers) == len(indexes), "limit or multiplier length")
    if not radius:
        must(not any(multipliers), "zero limit requires zero weights")
        return
    norm = sum(map(abs, multipliers))
    must(norm > 0, "empty multiplier")
    residual = sum(
        abs(
            t
            - sum(
                v * panel.rows[i][j] for i, v in zip(indexes, multipliers, strict=True)
            )
        )
        for j, t in enumerate(panel.target)
    )
    must(residual + radius * norm == abs(panel.center), "invalid protected limit")


def covered(n, budget, quiet):
    """Does every selection of at most 'budget' wires fit in a quiet mask?

    Split on including or excluding one wire. Inclusion discards points
    already ruled out by that wire. This verification does not rely on
    the hit-set search used to select the next candidate.
    """

    @lru_cache(maxsize=65536)
    def visit(pool, left, masks):
        if not masks:
            return False
        if not left or any(q & pool == pool for q in masks):
            return True
        if left >= pool.bit_count():
            return False
        bit = pool & -pool
        rest = pool ^ bit
        keep = tuple(q for q in masks if q & bit)
        return visit(rest, left - 1, keep) and visit(rest, left, masks)

    return visit((1 << n) - 1, budget, tuple(quiet))


def verify(panel, budget, doc):
    """Validate a certificate for these exact panel bytes and this budget."""
    must(
        type(doc) is dict
        and doc.keys()
        == STAMP.keys()
        | {
            "budget",
            "panel_sha256",
            "selection",
            "multipliers",
            "limit_ff",
            "zero_points",
        },
        "proof fields",
    )
    must(
        all(type(doc[k]) is type(v) and doc[k] == v for k, v in STAMP.items()),
        "proof status",
    )
    must(
        type(budget) is int
        and type(doc["budget"]) is int
        and doc["budget"] == budget
        and 0 <= budget <= len(panel.names),
        "wire budget",
    )
    must(doc["panel_sha256"] == panel.digest, "different input bytes")
    names = doc["selection"]
    must(
        type(names) is list
        and all(type(k) is str for k in names)
        and len(names) <= budget
        and names == sorted(set(names))
        and set(names) <= set(panel.names),
        "wire selection",
    )
    indexes = [panel.names.index(k) for k in names]
    weights = vector(doc["multipliers"], len(indexes))
    points = doc["zero_points"]
    must(type(points) is list, "zero point list")
    if doc["limit_ff"] is None:
        must(
            abs(panel.center) > sum(map(abs, panel.target))
            and not points
            and not names,
            "unbounded claim",
        )
        return None
    radius = exact(doc["limit_ff"])
    lower(panel, indexes, radius, weights)
    masks = []
    for values in points:
        ratios = readings(panel, vector(values, len(panel.target)))
        masks.append(sum(1 << i for i, v in enumerate(ratios) if v <= radius))
    must(
        covered(len(panel.rows), budget, masks),
        "some selections lack a zero-score witness",
    )
    return radius
