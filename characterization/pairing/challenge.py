"""One-at-a-time diagnostics. Same input slots, meters and rail limits as the first test."""

import argparse
import json
from pathlib import Path

from .electrical import RUNS, netlist, read
from .geometry import layout_library, layouts
from .inputs import DEFAULT, check, digest, inputs
from .models import library

VIEWS = {"light": (1, (180,)), "heavy": (32, (180,)), "junctions": (8, (720, 180))}


def setup(files, view):
    if view == "junctions":
        return layout_library(
            files, {n: s for n, s in layouts().items() if n in {"and2_1", "or2_1"}}
        )
    return library(files, {"and2_1", "or2_1"})


def circuit(a, b, method, devices, view):
    before, signals, meters = netlist(a, b, method, devices)
    c = VIEWS[view][0]
    check(before.count(" 0 8f\n") == 4, "Output load inventory")
    deck = before.replace(" 0 8f\n", f" 0 {c}f\n")
    return deck, signals, meters


def schedule(view):
    return [(a, b) for a, b in RUNS if max(a, b) - 1000 in (0, *VIEWS[view][1])]


def run(root, method, views):
    files = inputs(DEFAULT)
    for view in views:
        lib = setup(files, view)
        root.mkdir(exist_ok=True, parents=True)
        for a, b in schedule(view):
            deck, sigs, meters = circuit(a, b, method, lib, view)
            out = root / f"{view}-{method}-{a}-{b}.json"
            if out.exists():
                prior = json.loads(out.read_bytes())
                check(
                    (prior["method"], prior["A_ps"], prior["B_ps"]) == (method, a, b)
                    and prior["deck_sha256"] == digest(deck.encode()),
                    "Different previous run",
                )
                print("Already recorded", out.name, flush=True)
                continue
            result = read(method, a, b, deck, sigs, meters)
            with out.open("x") as fp:
                json.dump(result, fp, indent=2, sort_keys=True, allow_nan=False)
                fp.write("\n")
            print(out.name, result["points"], flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    p.add_argument("--method", choices=["resolved", "fine"], required=True)
    p.add_argument("--view", choices=list(VIEWS))
    args = p.parse_args()
    run(args.output, args.method, [args.view] if args.view else VIEWS)
