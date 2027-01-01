"""Pre-simulation energy forecast for two fixed carry implementations.

The only numerical inputs are two input-capacitance tables and the design brief.
This program never imports the simulator or reads its results.
"""
from fractions import Fraction as Q
from itertools import product, combinations
from collections import Counter
import json
from pathlib import Path

from .inputs import HERE, DEFAULT, check, blob, digest, UPSTREAM

SLOTS = ("000", "001", "010", "011", "100", "101", "110", "111")
SWEEPS = (15, 45, 90, 180, 360, 720)
STYLES = ("sop", "pos")


def workload(parity):
    return tuple(w for w in SLOTS if w.count("1") % 2 == parity)


def history(slot, skew, collapsed=False):
    k, x, y = map(int, slot)
    start = (0, 1, k)
    stop = (1, 0, k)
    if collapsed or skew == 0 or x == y:
        return start, stop, start
    during = (1 - x, 1 - x, k)
    return start, during, stop, start


def state(style, a, b, k):
    g = a & b
    p = a | b
    if style == "sop":
        j = p & k
        out = g | j
    else:
        check(style == "pos", "Unknown style")
        j = g | k
        out = p & j
    check(out == ((a+b+k) >> 1), "Incorrect settled logic")
    return g, p, j, out


def counts(style, slot, skew, collapsed=False):
    values = [state(style, *v) for v in history(slot, skew, collapsed)]
    return tuple(sum(a[i] < b[i] for a, b in zip(values, values[1:])) for i in range(4))


def capacitances(root):
    data = {}
    lock = json.loads((HERE / "inputs.json").read_text())[UPSTREAM[1]]["files"]
    for gate in ("and2", "or2"):
        name = "sky130_fd_sc_hd__" + gate + "_1__tt_025C_1v80.lib.json"
        raw = (root / name).read_bytes()
        check(blob(raw) == lock[f"cells/{gate}/{name}"], "Library identity")
        lib = json.loads(raw, parse_float=Q)
        data[gate] = [lib["pin," + pin]["capacitance"] * 1000 for pin in "AB"]
    return data


def plan(root=DEFAULT):
    check(all(state(s, *abc)[-1] in (0, 1) for s in STYLES
              for abc in product((0, 1), repeat=3)), "Equivalence")
    marginals = {}
    for i, j in combinations(range(3), 2):
        count = [Counter(t[i]+t[j] for t in workload(p)) for p in (0, 1)]
        check(count[0] == count[1] == Counter(["00","01","10","11"]), "Pair counts")
        marginals["kxy"[i]+"kxy"[j]] = dict(sorted(count[0].items()))
    caps = capacitances(root)
    loads = {s: (3+caps["or2"][0], 3+caps["and2"][0],
                 3+caps["or2" if s=="sop" else "and2"][1], Q(8)) for s in STYLES}
    predictions = {}
    for p in (0, 1):
        keys = workload(p)
        rows = {}
        for style in STYLES:
            vectors = [counts(style, k, 1) for k in keys]
            check(all(not any(counts(style, k, 1, True)) for k in keys), "Endpoint score")
            avg = sum(sum(c*r for c,r in zip(loads[style],v)) for v in vectors)*Q(81,100)
            rows[style] = dict(rising=vectors, mean_fJ=str(avg))
        delta = Q(rows["sop"]["mean_fJ"]) - Q(rows["pos"]["mean_fJ"])
        check((1-2*p)*delta > 0, "Proposed mechanism")
        predictions[str(p)] = dict(trials=keys, details=rows, delta_fJ=str(delta),
                                   less="pos" if delta>0 else "sop")
    return dict(schema="sv-carry-prior-1", simulation_only=True, physical=False,
                inputs={name:digest((HERE / name).read_bytes()) for name in
                        ("carry.v", "carry.ys", "proposal.py", "protocol.md", "inputs.json")},
                joint_pair_counts=marginals, gate_loads_fF={s:list(map(str,w)) for s,w in loads.items()},
                skew_ps=SWEEPS, first_test_ps=720, endpoint_both_zero=True, forecasts=predictions)


def main():
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", type=Path, default=DEFAULT)
    p.add_argument("--print", action="store_true", dest="emit")
    args = p.parse_args()
    encoded = json.dumps(plan(args.cache), indent=2, sort_keys=True) + "\n"
    if args.emit:
        print(encoded, end="")
    else:
        check(encoded == (HERE / "forecast.json").read_text(), "Different carry forecast")
        print("Verified carry forecast,", digest(encoded.encode()))


if __name__ == "__main__":
    main()
