"""Infer a complete label translation without consulting intervention outcomes.

Start with edge-labelled dependency graphs. Each round retains the last
partition and distinguishes neighbours by role and direction. Every fan-in
of a LUT has the same role. Its Boolean function is checked separately.
"""

import argparse
import json
from collections import Counter, defaultdict
from itertools import permutations, product
from pathlib import Path

from ..... import network
from .....check import MODES, formatted, need, sha
from .. import acquire, hosts, model, native, record, synthesis

HERE = Path(__file__).resolve().parent
PLAN = "f9705fccc3a82c53d807b0cafb5759f52f6e2c96472ae16980cb97332cd1a359"


def inputs(mode):
    need(
        sha((HERE.parent / "relabelling-plan.md").read_bytes()) == PLAN,
        "translation plan",
    )
    old = record.read((record.BASE / mode / "experiment.tar.gz").read_bytes())
    blob = (HERE / (mode + ".tar.gz")).read_bytes()
    need(sha(blob) == native.CAPTURES[mode], "unstable native image")
    new = record.read(blob, observations=True)
    hosts.validate(mode, new)
    return old, new


class Graph:
    def __init__(self, mode, files, origin):
        raw = files["post.v"]
        self.net = net = model.Gates(mode, raw, origin=origin)
        self.index = json.loads(files["arithmetic.json"])
        self.labels = json.loads(files["inputs.json"])
        self.panel = acquire.fanout(raw.decode("ascii"), self.index)
        self.incoming = defaultdict(list)
        self.outgoing = defaultdict(list)
        self.keys = {}
        labels = {r["q"]: ("address", r["address"], r["bit"]) for r in self.index}
        labels.update({r["q"]: ("signal", r["signal"]) for r in self.labels})
        for term in sorted(network.INPUTS | {"0", "1"}):
            self.keys[term] = ("input", term)
        for key, g in net.gates.items():
            self.keys[key] = ("lut", g.kind)
            for child in g.inputs:
                self.edge(child, key, "arg")
        for key, reg in net.regs.items():
            self.keys[key] = ("register", reg.clock, reg.value, labels.get(key))
            self.edge(reg.data, key, "D")
            self.edge(reg.reset, key, "SR")
            self.edge(reg.enable, key, "EN")
        for pin in ("TX", "LEDR_N", "LEDG_N"):
            self.keys["out." + pin] = ("output", pin)
            self.edge(pin, "out." + pin, "PAD")
        need(set(self.outgoing) <= self.keys.keys(), "floating wire")

    def edge(self, k, target, role):
        seen = set()
        while k in self.net.alias:
            need(k not in seen, "alias loop")
            seen.add(k)
            k = self.net.alias[k]
        if k in network.ZERO | network.ONE:
            k = str(int(k in network.ONE))
        self.incoming[target].append((role, k))
        self.outgoing[k].append((role, target))

    def refine(self, colors):
        def signature(pairs):
            return tuple(sorted((label, colors[name]) for label, name in pairs))

        return {
            k: (colors[k], signature(self.incoming[k]), signature(self.outgoing[k]))
            for k in self.keys
        }


def split(refs):
    """Assign the same integer to equal signatures across both graphs."""
    keys = {}
    parts = [
        {k: keys.setdefault(signature, len(keys)) for k, signature in items.items()}
        for items in refs
    ]
    counts = Counter(parts[0].values())
    other = Counter(parts[1].values())
    return parts, {
        "blocks": len(keys),
        "left_only": sum((counts - other).values()),
        "right_only": sum((other - counts).values()),
        "ambiguous": sum(n for n in counts.values() if n > 1),
        "max_size": max(counts.values()),
    }


def candidates(graphs):
    partition, step = split([g.keys for g in graphs])
    history = [step]
    while not step["left_only"] and not step["right_only"] and step["ambiguous"]:
        refs = [g.refine(cs) for g, cs in zip(graphs, partition, strict=True)]
        partition, step = split(refs)
        history.append(step)
        if step["blocks"] == history[-2]["blocks"]:
            break
    classes = []
    for colors in partition:
        by_id = defaultdict(list)
        for key, c in colors.items():
            by_id[c].append(key)
        classes.append(by_id)
    return classes, history


def canonical(net, name):
    while name in net.alias:
        name = net.alias[name]
    if name in network.ZERO | network.ONE:
        return str(int(name in network.ONE))
    return name


def bit(node, env):
    if isinstance(node, str):
        return (
            int(node in network.ONE)
            if node in network.ZERO | network.ONE
            else env[node]
        )
    values = [bit(z, env) for z in node[1:]]
    if node[0] == "!":
        return 1 - values[0]
    if node[0] == "?":
        return values[1] if values[0] else values[2]
    need(node[0] in ("|", "&"), "operator")
    return max(values) if node[0] == "|" else min(values)


def feasible(graphs, mapping):
    """Reject a symmetric guess on its first inconsistent edge or truth value."""
    a, b = graphs
    for name, dst in mapping.items():
        old = sorted((role, mapping[key]) for role, key in a.incoming[name])
        if old != sorted(b.incoming[dst]):
            return "connection"
    for name, lut in a.net.gates.items():
        right = b.net.gates[mapping[name]]
        left_pins = {u: mapping[canonical(a.net, u)] for u in lut.inputs}
        right_pins = {u: canonical(b.net, u) for u in right.inputs}
        order = sorted(set(left_pins.values()) - {"0", "1"})
        need(len(order) <= 4, "wide primitive")
        for values in product((0, 1), repeat=len(order)):
            pins = {"0": 0, "1": 1, **dict(zip(order, values, strict=True))}
            if bit(lut.tree, {k: pins[t] for k, t in left_pins.items()}) != bit(
                right.tree, {k: pins[t] for k, t in right_pins.items()}
            ):
                return "function"
    return "equal"


def enumerate_blocks(graphs, old, new):
    forced = {v[0]: new[k][0] for k, v in old.items() if len(v) == 1}
    open_blocks = [(sorted(v), sorted(new[k])) for k, v in old.items() if len(v) > 1]
    need(
        len(open_blocks) <= 8 and all(len(a) <= 3 for a, _ in open_blocks),
        "large residual search",
    )
    found = []
    counts = Counter()
    for option in product(*(permutations(y) for _, y in open_blocks)):
        mapping = dict(forced)
        for (keys, _), vals in zip(open_blocks, option, strict=True):
            mapping.update(zip(keys, vals, strict=True))
        result = feasible(graphs, mapping)
        counts[result] += 1
        if result == "equal":
            found.append(mapping)
    print("exhaustive residual mapping", dict(counts), flush=True)
    need(found, "no complete isomorphism")
    return found, {"tied_blocks": open_blocks, "outcomes": dict(counts)}


def proposal(mode):
    raw = inputs(mode)
    graphs = [
        Graph(mode, f, origin)
        for f, origin in zip(raw, ("macos", "linux"), strict=True)
    ]
    (old, new), history = candidates(graphs)
    print(mode, "last refinement", history[-1], "rounds", len(history) - 1, flush=True)
    need(
        not history[-1]["left_only"] and not history[-1]["right_only"],
        "incompatible partitions",
    )
    options, audit = enumerate_blocks(graphs, old, new)
    match = options[0]
    reference = {e["q"]: j for j, e in enumerate(graphs[1].panel, 1)}
    permutations_found = {
        tuple(reference[m[e["q"]]] for e in graphs[0].panel) for m in options
    }
    need(len(permutations_found) == 1, "ambiguous site translation")
    mapping = [0, *next(iter(permutations_found))]
    return {
        "plan": PLAN,
        "mode": mode,
        "from": "macos",
        "to": "linux",
        "circuit_sha256": [sha(f["post.v"]) for f in raw],
        "rounds": history,
        "search": audit,
        "perm": mapping,
        "mapping": {k: match[k] for k in (*graphs[0].net.regs, *graphs[0].net.gates)},
        "expectation": "all ten fields equal after translation",
        "physical": False,
        "decision": "HOLD",
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    for mode in MODES:
        doc = proposal(mode)
        encoded = formatted(doc)
        name = mode + ".json"
        if args.write:
            synthesis.put(HERE, name, encoded)
        need((HERE / name).read_bytes() == encoded, "changed translation")
        print(mode, sha(encoded), doc["perm"])
