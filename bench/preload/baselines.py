"""Generate comparison tours without using any optimizer price or adjacency."""

import argparse
import random
from collections import Counter

from . import verify as v

NS = 256**2


def outputs(i):
    p = ((i & 255) * (i >> 8)) ^ 0xD009
    return p & 255, p >> 8, (37 * i + 45 * (i >> 8)) & 255


def first(mask):
    return (mask & -mask).bit_length() - 1


def greedy():
    columns = [sum(1 << (k + 256 * t) for t in range(256)) for k in range(256)]
    rows = [((1 << 256) - 1) << (k * 256) for k in range(256)]
    remaining = (1 << NS) - 2
    word = 0
    path = [0]
    while remaining:
        lo, hi, f = outputs(word)
        x, y, z = columns[lo], rows[hi], rows[f]
        targets = (
            x & y & z & remaining
            or ((x & y) | (x & z) | (y & z)) & remaining
            or (x | y | z) & remaining
            or remaining
        )
        word = first(targets)
        path.append(word)
        remaining ^= 1 << word
    return path


def filter_cycle():
    """The states are edges of a complete directed graph on B -> F."""
    # An Eulerian traversal uses every state once. Follow the prescribed
    # invertible mapping first, splicing cycles at common filter outputs.
    following = [(w >> 8) + 256 * outputs(w)[2] for w in range(NS)]
    v.require(len(set(following)) == NS, "singular filter")
    parent = list(range(NS))

    def find(i):
        while i != parent[i]:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def join(i, j):
        a, b = find(i), find(j)
        if a == b:
            return False
        parent[b] = a
        return True

    cycles = NS - sum(join(i, j) for i, j in enumerate(following))
    place = {}
    joins = 0
    for i in range(NS):
        k = following[i] >> 8
        j = place.setdefault(k, i)
        if join(i, j):
            following[i], following[j] = following[j], following[i]
            joins += 1
    v.require(cycles == joins + 1, "unmerged filter cycles")
    path = [0]
    for _ in range(1, NS):
        path.append(following[path[-1]])
    v.require(following[path[-1]] == 0, "filter closure")
    return path, cycles


def price(path):
    v.require(
        len(path) == len(set(path)) == NS
        and min(path) == path[0] == 0
        and max(path) == NS - 1,
        "not a tour",
    )
    hist = Counter()
    changes = [0, 0, 0]
    for i, j in zip(path, path[1:] + path[:1], strict=True):
        target = j & 255, j >> 8, j >> 8
        cost = 0
        for k, (a, b) in enumerate(zip(outputs(i), target, strict=True)):
            changes[k] += int(a != b)
            cost += int(a != b)
        hist[cost] += 1
    return {
        **v.total_edges(sum(changes), NS),
        "data_write_histogram": [hist[j] for j in range(4)],
        "order_sha256": v.digest(v.encode(path)),
        "by_byte": changes,
    }


def document():
    path, proof = v.audit()
    numeric = list(range(NS))
    shuffled = numeric[1:]
    random.Random(53257).shuffle(shuffled)
    via, cycles = filter_cycle()
    records = {
        "full": {
            **v.total_edges(3 * NS, NS),
            "order_sha256": v.digest(v.encode(numeric)),
            "data_write_histogram": [0, 0, 0, NS],
            "by_byte": [NS] * 3,
        },
        "binary": price(numeric),
        "gray": price([i ^ (i >> 1) for i in numeric]),
        "shuffled": price([0] + shuffled),
        "greedy": price(greedy()),
        "filter": price(via),
        "optimum": price(path),
    }
    for key, value in records["optimum"].items():
        if key == "by_byte":
            v.require(
                value == list(proof["uniform"]["broadcasts_by_command"].values()),
                "command counts",
            )
        else:
            v.require(value == proof["uniform"][key], "independent price")
    v.require(records["filter"]["by_byte"][2] == 0, "filter output lost")
    return {**v.FIXED, "initial_filter_cycles": cycles, "controls": records}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    results = document()
    for name, item in (("costs", v.audit()[1]), ("baselines", results)):
        path = v.HERE / (name + ".json")
        output = v.package(item)
        if args.record and not path.exists():
            with path.open("xb") as f:
                f.write(output)
        v.require(path.read_bytes() == output, "changed " + name)
    for key, row in results["controls"].items():
        print(key, row["data_writes"], row["cyclic_edges"], row["data_write_histogram"])
    print("HOLD. Simulation only.")


if __name__ == "__main__":
    main()
