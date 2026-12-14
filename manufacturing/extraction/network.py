"""A diagnostic for the published fixtures only. Never a substitute process model."""

import csv
import io
from collections import Counter
from decimal import Decimal, localcontext
from fractions import Fraction as Q
from itertools import combinations

from manufacturing.records import digest, formatted, require

from . import stack
from .probe import HERE

PORTS = ("HIGH", "LOW", "sub")


def pair(a, b):
    require(a != b, "self loop")
    return tuple(sorted((a, b)))


def netlist(row):
    """Match printed SPICE in fF to independently read top-level EXT in aF."""
    source = {}
    nodes = {}
    for s in row["sample"]:
        name, *rest = s.split()
        if name == "node":
            x = rest[0].strip('"')
            require(x not in nodes and x != "sub", "duplicate node")
            nodes[x] = rest
            if Q(rest[2]):
                source[pair(x, "sub")] = Q(rest[2]) / 1000
        elif name == "cap":
            a, b, c = rest
            edge = pair(a.strip('"'), b.strip('"'))
            require(edge not in source, "duplicate EXT pair")
            source[edge] = Q(c) / 1000
        else:
            require(name == "substrate" and rest[0] == '"sub!"', "unexpected EXT row")
    result = {}
    for s in row["detailed"]:
        a, b, c, *trail = s.split()
        e = pair(a, b)
        require(
            c.endswith("f")
            and Q(c[:-1]) > 0
            and e not in result
            and set(e) <= set(nodes) | {"sub"}
            and trail in ([], [";", "**FLOATING"]),
            "SPICE fixture",
        )
        result[e] = Q(c[:-1])
    require(
        set(source) == set(result)
        and all(abs(x - source[e]) <= Q("0.000005") for e, x in result.items()),
        "EXT/SPICE disagreement",
    )
    return result, nodes


def reduce_graph(edges, reverse=False):
    """Eliminate each internal node under zero incremental charge, in exact fF."""
    adj = {}

    def link(a, b, c):
        require(a != b and c > 0, "passive edge")
        for x, y in ((a, b), (b, a)):
            adj.setdefault(x, {})[y] = adj.get(x, {}).get(y, 0) + c

    for (a, b), c in edges.items():
        link(a, b, c)
    require(set(PORTS) <= adj.keys(), "missing terminal")
    history = []
    for island in sorted(set(adj) - set(PORTS), reverse=reverse):
        nb = adj.pop(island)
        total = sum(nb.values())
        require(total > 0, "singular island")
        for n in nb:
            del adj[n][island]
        history.append((island, nb, total))
        for a, b in combinations(nb, 2):
            link(a, b, nb[a] * nb[b] / total)
    require(all(adj[x] for x in PORTS), "isolated terminal")
    reduced = {pair(a, b): adj[a].get(b, Q(0)) for a, b in combinations(PORTS, 2)}
    for live in PORTS:
        v = {n: Q(n == live) for n in PORTS}
        for n, neighbors, total in reversed(history):
            v[n] = sum(c * v[x] for x, c in neighbors.items()) / total
        require(all(0 <= voltage <= 1 for voltage in v.values()), "node potential")
        # Reapply each original edge to the recovered potentials. Check the
        # entire boundary response and every eliminated charge independently.
        q = {n: Q(0) for n in v}
        for (a, b), c in edges.items():
            delta = (v[a] - v[b]) * c
            q[a] += delta
            q[b] -= delta
        for (a, b), c in reduced.items():
            delta = (v[a] - v[b]) * c
            q[a] -= delta
            q[b] += delta
        require(not any(q.values()), "charge residual")
    return reduced


def decimal(value):
    with localcontext() as ctx:
        ctx.prec = 35
        return format(Decimal(value.numerator) / value.denominator, ".9f")


def validate_stack(data):
    require(data == stack.record(data["result"]), "wrong vertical plan")
    entries = data["result"]
    require(
        set(entries) == {f"{n}-{k}" for n in stack.STACKS for k in stack.CASES},
        "missing vertical fixture",
    )
    for n, level in zip(stack.STACKS, (2, 3, 4), strict=True):
        circuits = {}
        for label, count in stack.CASES.items():
            row = entries[f"{n}-{label}"]
            network = row["detailed"]
            ext = row["sample"]
            require(
                row["gds"] == digest(stack.fixture(n, label))
                and row["diagnostic_messages"] == 2
                and row["mos_count"] == 0
                and ext == sorted(ext)
                and network == sorted(network)
                and row["spice_cap_sha256"] == digest(formatted(network))
                and row["extraction_sha256"] == digest(formatted(ext))
                and Counter(x.split()[0] for x in ext) == row["ext_counts"]
                and row["ext_counts"]
                == {
                    "node": count + 2,
                    "cap": 48 if label == "drawing" else 1,
                    "substrate": 1,
                }
                and len(network)
                == row["capacitors"]
                == (66 if label == "drawing" else 3),
                "altered vertical fixture",
            )
            graph, nodes = netlist(row)
            require(
                nodes["LOW"][5] == f"m{level - 1}"
                and nodes["HIGH"][5] == f"m{level + 1}",
                "wrong stack",
            )
            extra = [v for k, v in nodes.items() if k not in PORTS]
            draw = label == "drawing"
            require(
                len(extra) == count
                and all(
                    t[5] == f"m{level}" + ("" if draw else "fill")
                    and (Q(t[2]) > 0 if draw else t[1:3] == ["0", "0"])
                    for t in extra
                ),
                "wrong island type",
            )
            require(
                sorted((int(t[3]), int(t[4])) for t in extra)
                == [
                    (600 + 1200 * j, 20000 if label == "offset" else 0)
                    for j in range(count)
                ],
                "changed island coordinate",
            )
            circuits[label] = graph
        base = circuits["bare"]
        mutual = pair("LOW", "HIGH")
        require(
            base == circuits["offset"]
            and set(base) == {pair(a, b) for a, b in combinations(PORTS, 2)}
            and all(
                g[e] == base[e] for g in circuits.values() for e in base if e != mutual
            ),
            "unexpected offset or substrate term",
        )
        for k in ("one", "filler", "drawing"):
            # One square covers 4% of the 4 x 100 um overlap, sixteen cover 64%.
            expected = base[mutual] * (1 - Q(stack.CASES[k], 25))
            require(
                abs(circuits[k][mutual] - expected) <= Q("0.000005"),
                "direct term inconsistent with uncovered area",
            )
        require(
            circuits["drawing"][mutual] == circuits["filler"][mutual],
            "drawing vs filler",
        )


def table(probe, stacked):
    validate_stack(stacked)
    buf = io.StringIO()
    out = csv.writer(buf, lineterminator="\n")
    out.writerow(
        [
            "geometry",
            "layer",
            "variant",
            "direct_ff",
            "reduced_mutual_ff",
            "low_to_sub_ff",
            "high_to_sub_ff",
        ]
    )
    for kind, sample in (("coplanar", probe), ("vertical", stacked)):
        for key, row in sorted(sample["result"].items()):
            edges, _ = netlist(row)
            direct = edges.get(pair("HIGH", "LOW"), Q(0))
            reduced = reduce_graph(edges)
            require(reduced == reduce_graph(edges, reverse=True), "elimination order")
            mutual = reduced[pair("HIGH", "LOW")]
            require(
                (mutual > direct) == key.endswith("-drawing"), "drawing coupling paths"
            )
            layer, shape = key.split("-")
            label = {"10": "M2", "30": "M3", "50": "M4", "126": "TM1"}[layer]
            out.writerow(
                [
                    kind,
                    label,
                    shape,
                    *map(
                        decimal,
                        (
                            direct,
                            mutual,
                            reduced[pair("LOW", "sub")],
                            reduced[pair("HIGH", "sub")],
                        ),
                    ),
                ]
            )
    return buf.getvalue().encode()


if __name__ == "__main__":
    import argparse

    from .audit import FIXTURES, STACK, fixtures, saved

    p = saved("probe", FIXTURES)
    fixtures(p)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", help="create a fresh CSV at this path")
    path = parser.parse_args().out
    data = table(p, saved("stack", STACK))
    if path:
        with open(path, "xb") as out:
            out.write(data)
    else:
        require(data == (HERE / "networks.csv").read_bytes(), "fixture table drift")
        print("PASS 27 charge checks at all three terminals in both elimination orders")
