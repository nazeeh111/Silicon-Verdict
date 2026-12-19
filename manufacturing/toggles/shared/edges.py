"""Matched edges and exact, nominal voltage-drop polynomials."""

import itertools
import json
import math
import struct
from collections import Counter
from pathlib import Path

from .. import direct
from ..paired import bounds as b
from ..shift.recount import SIDES, require, sha

HERE = Path(__file__).resolve().parent
SHIFT = HERE.parent / "shift"
REV = "7f9c132751e972d8dc242534197c00a62b1f95ff"
PLAN = "486944dc8ee63b3a8fe923842bfe0c138cdb0f3d2e7544572ad0fe5424f3a1f2"
MODES = ("mixed", "swapped")
UNIT = 10000
STEP = UNIT * 10**9
TERM = struct.Struct("<HH6q")
OUT = struct.Struct("<8q")


def pair(mode):
    require(
        mode in MODES and sha((HERE / "plan.md").read_bytes()) == PLAN, "study identity"
    )
    from ..shift import receipt

    base = receipt.model(mode)
    graphs = [base["cases"][name]["model"] for name in SIDES]
    net = [b.Network(item) for item in graphs]
    b.match(*net)
    return base, graphs, net


def fixed_edges(graph):
    """Drive indexes 0..p-1, ground -1, floating vertices numbered from p."""
    names = sorted(graph["sources"])
    result = {}
    ground = [
        graph["sources"][tag][0] - sum(w for _, w in graph["sources"][tag][1])
        for tag in names
    ]
    for i, j, w in graph["direct"]:
        require(0 <= i < j < len(ground) and (i, j) not in result, "direct endpoints")
        result[i, j] = w
        ground[i] -= w
        ground[j] -= w
    require(min(ground) >= 0, "negative source shunt")
    result.update({(-1, i): v for i, v in enumerate(ground) if v})
    return result


def branches(net, group):
    """Projected edges involving a free vertex on this component."""
    first = len(net.names)
    edges = {}
    for i in group:
        g = net.d[i] - sum(net.ports[i].values())
        require(g >= 0, "negative free shunt")
        if g:
            edges[-1, first + i] = g
        for k, v in net.ports[i].items():
            edges[k, first + i] = v
        for j, w in net.edges[i].items():
            if i < j:
                edges[first + i, first + j] = w
    return edges


def lift(net, ids):
    """Solve one coefficient column per source with nonzero connection."""
    diagonal = [net.d[i] + sum(net.edges[i].values()) for i in ids]
    mat = [
        [diagonal[k] if i == j else -net.edges[i].get(j, 0) for j in ids]
        for k, i in enumerate(ids)
    ]
    inverse = direct.inverse(mat)
    h = {}
    for k, i in enumerate(ids):
        row = Counter()
        for weight, j in zip(inverse[k], ids, strict=True):
            for pin, v in net.ports[j].items():
                row[pin] += weight * v
        require(
            all(v >= 0 for v in row.values()) and sum(row.values()) <= 1,
            "invalid potential basis",
        )
        h[i + len(net.names)] = {k: v for k, v in row.items() if v}
    return h


def square(edge, weight, basis):
    if not weight:
        return {}

    def port(j):
        if j == -1:
            return {}
        return basis.get(j, {j: 1})

    u, v = map(port, edge)
    terms = {k: u.get(k, 0) - v.get(k, 0) for k in u.keys() | v.keys()}
    return {
        (i, j): weight * terms[i] * terms[j] * (1 if i == j else 2)
        for i, j in itertools.combinations_with_replacement(sorted(terms), 2)
        if terms[i] and terms[j]
    }


def generate(graphs, net):
    b.match(*net)
    first, second = map(fixed_edges, graphs)
    fixed = set(first) | set(second)
    result = {}
    for k in sorted(fixed):
        difference = first.get(k, 0) - second.get(k, 0)
        if difference:
            result[k] = square(k, difference, {}), {}, {}
    stats = Counter(fixed_keys=len(fixed), changed_fixed=len(result))
    for ids in direct.components(net[0].edges):
        stats["components"] += 1
        if b.same(*net, ids):
            stats["cancelled_components"] += 1
            continue
        stats["changed_vertices"] += len(ids)
        a, z = (branches(n, ids) for n in net)
        ah, zh = (lift(n, ids) for n in net)
        for k in sorted(set(a) | set(z)):
            require(k not in result, "duplicate free edge")
            left = square(k, a.get(k, 0), ah)
            right = square(k, z.get(k, 0), zh)
            delta = left.copy()
            for t, v in right.items():
                delta[t] = delta.get(t, 0) - v
            result[k] = ({t: v for t, v in delta.items() if v}, left, right)
            stats["free_keys"] += 1
            stats["present_once"] += int(k not in a or k not in z)
    total = Counter()
    for row in result.values():
        total.update(row[0])
    reference = b.exact_delta(*net)
    require(
        {k: (val, val) for k, val in total.items() if val} == reference,
        "nonconserving gradient",
    )
    stats["nonzero_total_terms"] = len(reference)
    return result, dict(stats)


def pack(terms, stats, signal):
    from .. import workload

    labels = sorted(terms)
    require(len(labels) <= 100000 and 1 <= len(signal) <= 8192, "packing dimensions")
    buf = bytearray(struct.pack("<II", len(signal), len(labels)))
    buf.extend(workload.stimulus(signal))
    budget = [0, 0, 0]
    count = 0
    for label in labels:
        maps = terms[label]
        keys = sorted(set().union(*maps))
        buf.extend(struct.pack("<I", len(keys)))
        for i, j in keys:
            require(0 <= i <= j < len(signal), "wrong source")
            row = []
            for k, values in enumerate(maps):
                v = values.get((i, j), 0) * UNIT
                lo, hi = math.floor(v), math.ceil(v)
                row.extend((lo, hi))
                budget[k] += max(abs(lo), abs(hi))
                require(budget[k] < 2**63, "coefficient overflow")
            buf.extend(TERM.pack(i, j, *row))
            count += 1
    return {
        "graph": stats,
        "keys": len(labels),
        "coefficients": count,
        "norms": budget,
        "input": sha(buf),
        "endpoints": sha(json.dumps(labels, separators=(",", ":")).encode()),
        "units_per_fF": STEP,
    }, bytes(buf)
