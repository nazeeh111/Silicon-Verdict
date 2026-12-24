"""Compile clean choices and eligible arithmetic histories before synthesis transfer."""

import argparse
import json
from hashlib import sha256

from . import controller as c
from .study import baseline

NAMES = ("joint", "healthy", "greedy")
OUTPUT = c.HERE / "probes.json"


def graph(lib, name):
    nodes = []
    leaves = set()

    def step(state, spent):
        if c.ready(state):
            c.need(not leaves.intersection(state), "repeated leaf")
            leaves.update(state)
            return list(state)
        x = lib.greedy(state, spent) if name == "greedy" else lib.policies[name][state]
        c.need(x not in spent and len(spent) < 5, "invalid probe")
        i = len(nodes)
        edges = {}
        nodes.append({"x": x, "next": edges})
        for word, child in sorted(lib.answers(state, x).items()):
            edges[word.hex()] = step(child, spent + [x])
        return i

    c.need(step(c.initial(name), []) == 0 and len(leaves) == 912, "class coverage")
    return nodes


def freeze():
    baseline()
    lib = c.Library()
    graphs = {name: graph(lib, name) for name in NAMES}
    doc = {
        "basis": c.CHOICES,
        "digital_only": True,
        "fixed": c.FIXED,
        "graphs": graphs,
        "primary": "joint",
    }
    return (json.dumps(doc, separators=(",", ":"), sort_keys=True) + "\n").encode(
        "ascii"
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--record", action="store_true", help="initial export only")
    args = ap.parse_args()
    raw = freeze()
    if args.record:
        with OUTPUT.open("xb") as fp:
            fp.write(raw)
    c.need(OUTPUT.read_bytes() == raw, "changed policy")
    print("Frozen transfer graphs", len(raw), sha256(raw).hexdigest())


if __name__ == "__main__":
    main()
