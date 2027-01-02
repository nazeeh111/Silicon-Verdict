"""Cheap transfer estimate, before any layout-informed transfer transients.

The fixture uses ideal voltage sources, lumped capacitors, nominal compact
models, schematic junction defaults and one numerical configuration only.
It cannot load any layout or use any transfer reference simulation.
"""

import argparse
import json
from itertools import product
from pathlib import Path

from ..inputs import check, digest, inputs
from ..models import library
from ..spice import integral, run_card, solve, trace, verify_meter

GAPS = (720, 180, 90)
SCHEDULE = ((1000, 1000),) + tuple(
    (1000 + x * g, 1000 + y * g) for g in GAPS for x, y in ((0, 1), (1, 0), (1, 1))
)
TYPES = {"and2_1", "or2_1", "a21o_1", "and3_1", "maj3_1"}
STYLES = ("sum", "product", "majority")
MASKS = ("00", "01", "10", "11")


def render(lib, a, b):
    lines = [
        "Partial product, schematic preview",
        lib,
        "vzero zero 0 0",
        "vone one 0 1.8",
        f"va a 0 pwl(0 0 {a}p 0 {a + 80}p 1.8 4000p 1.8 4080p 0)",
        f"vb b 0 pwl(0 1.8 {b}p 1.8 {b + 80}p 0 4000p 0 4080p 1.8)",
    ]
    sigs = ["v(a)", "v(b)"]
    lanes = {}
    for st, uv in product(STYLES, MASKS):
        group = st + uv
        rail = "sup" + group
        lines.append(f"v{group} {rail} 0 1.8")
        nodes = {
            "a": "a",
            "b": "b",
            "u": ("zero", "one")[int(uv[0])],
            "v": ("zero", "one")[int(uv[1])],
        }
        if st == "majority":
            cells = [("w", "and2", "uv"), ("y", "maj3", "abw")]
        else:
            cells = [("p", "or2", "ab"), ("g", "and2", "ab")]
            if st == "sum":
                cells += [("j", "and3", "puv"), ("y", "or2", "gj")]
            else:
                cells += [("j", "a21o", "uvg"), ("y", "and2", "pj")]
        for name, gate, pins in cells:
            t = group + name
            s = " ".join(nodes[w] for w in pins)
            lines.append(f"x{t} {s} 0 0 {rail} {rail} {t} sky130_fd_sc_hd__{gate}_1")
            lines.append(f"c{t} {t} 0 " + ("8f" if name == "y" else "3f"))
            nodes[name] = t
        lanes[group] = (st, uv)
        sigs.extend([f"i(v{group})", f"v({group}y)"])
    lines.append(run_card("fine", sigs, lanes))
    return "\n".join(lines), sigs, lanes


def execute(deck, signals, lanes):
    log, raw, version = solve(deck)
    d, h = trace(raw, signals, log)
    t = d["time"]
    check(t[-1] > 5.99e-9, "Incomplete preview")
    samples = {}
    for tag, (style, uv) in lanes.items():
        target = 1.8 * int(uv == "11")
        y = d[f"v({tag}y)"]
        for a, b in ((0.5, 0.9), (3.5, 3.95), (5.5, 5.9)):
            check(
                max(abs(target - w) for u, w in zip(t, y) if a <= u * 1e9 <= b) < 0.006,
                "Wrong preview output",
            )
        e = -1.8e15 * integral(t, d[f"i(v{tag})"], 0.5e-9, 5.9e-9)
        check(e > 0, "Invalid energy")
        alternate = verify_meter(log, tag, e, 1.8, tolerance=0.002)
        samples[tag] = [round(e * 1000, 5), round(alternate * 1000, 5)]
    return {
        "energy_aJ": samples,
        "steps": len(t),
        "ngspice": version,
        "deck_sha256": digest(deck.encode()),
        "data_sha256": h,
    }


def run(out, quick=False):
    check(out.parent.exists(), "Specify an existing parent")
    out.mkdir(exist_ok=True)
    lib = library(inputs(), TYPES)
    for a, b in SCHEDULE[:1] if quick else SCHEDULE:
        path = out / f"preview-{a}-{b}.json"
        deck, sigs, lanes = render(lib, a, b)
        if path.exists():
            r = json.loads(path.read_bytes())
            check(
                r["deck_sha256"] == digest(deck.encode())
                and set(r["energy_aJ"]) == set(lanes),
                "Stale preview",
            )
            print("Verified prior deck", path.name, flush=True)
            continue
        result = execute(deck, sigs, lanes)
        with path.open("x") as fp:
            json.dump(result, fp, sort_keys=True, indent=2, allow_nan=False)
            fp.write("\n")
        print(path.name, result["steps"], flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out", type=Path)
    ap.add_argument("--quick", action="store_true")
    opts = ap.parse_args()
    run(opts.out, opts.quick)
