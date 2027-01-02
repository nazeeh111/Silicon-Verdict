"""Reopen an archived circuit exactly and retain a bounded display approximation.

No energy is computed from reduced points. Time is in fs relative to the first
edge. Voltages are in microvolts at the distant P, J and Y pins, SOP before POS.
"""

import argparse
import itertools
import json
from pathlib import Path

from . import challenge, electrical, spice
from .inputs import check, digest, inputs
from .models import library
from .results import label, read, write_new

VIEWS = [("carry", gap) for gap in (180, 720, 90, 360, 45, 15)] + [
    ("light", 180),
    ("heavy", 180),
    ("junctions", 720),
    ("junctions", 180),
]
TOL = 500  # microvolts at every original time point before time rounding


def simplify(values, error=TOL):
    chosen = {0, len(values) - 1}
    queue = [(0, len(values) - 1)]
    while queue:
        a, b = queue.pop()
        t, u = values[a][0], values[b][0]
        if b == a + 1:
            continue
        residual = 0
        split = None
        for k in range(a + 1, b):
            w = values[k][0]
            r = max(
                abs(
                    (values[k][j] - values[a][j]) * (u - t)
                    - (values[b][j] - values[a][j]) * (w - t)
                )
                for j in range(1, len(values[k]))
            )
            if r > residual:
                split = k
                residual = r
        if residual > error * (u - t):
            chosen.add(split)
            queue.extend([(a, split), (split, b)])
    return [values[i] for i in sorted(chosen)]


def verify(all_rows, reduced):
    left = 0
    largest = 0.0
    for row in all_rows:
        while reduced[left + 1][0] < row[0]:
            left += 1
        a, b = reduced[left : left + 2]
        check(a[0] <= row[0] <= b[0] and a[0] != b[0], "Display bracket")
        for u, v, z in zip(a[1:], b[1:], row[1:], strict=True):
            residual = abs((z - u) * (b[0] - a[0]) - (v - u) * (row[0] - a[0]))
            check(residual <= TOL * (b[0] - a[0]), "Waveform decimation error")
            largest = max(largest, residual / (b[0] - a[0]))
    return round(largest, 4)


def expose(view, gap, files):
    a, b = 1000 + gap, 1000
    saved = read(view)[label("fine", a, b)]
    if view == "carry":
        lib = library(files, {"and2_1", "or2_1"})
        deck, signals, _ = electrical.netlist(a, b, "fine", lib)
    else:
        lib = challenge.setup(files, view)
        deck, signals, _ = challenge.circuit(a, b, "fine", lib, view)
    check(digest(deck.encode()) == saved["deck_sha256"], "Changed tracing fixture")
    log, raw, engine = spice.solve(deck)
    trace, sha = spice.trace(raw, signals, log)
    check(
        engine == saved["ngspice"] and sha == saved["data_sha256"],
        "Different simulation grid",
    )
    keys = [f"v(n{tag}1{port})" for port in "pjy" for tag in ("sop", "pos")]
    all_rows = [
        [round(t * 1e15) - 1_000_000, *[round(trace[s][i] * 1e6) for s in keys]]
        for i, t in enumerate(trace["time"])
        if 900e-12 <= t <= 3.5e-9
    ]
    check(
        all(a[0] < b[0] for a, b in itertools.pairwise(all_rows)),
        "Display time collision",
    )
    small = simplify(all_rows)
    largest = verify(all_rows, small)
    return {
        "view": view,
        "gap_ps": gap,
        "source": sha,
        "tag": "110",
        "columns": keys,
        "samples": len(all_rows),
        "max_error_uV": largest,
        "display": small,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dest", type=Path)
    args = p.parse_args()
    args.dest.mkdir(exist_ok=True, parents=True)
    files = inputs()
    for view, gap in VIEWS:
        path = args.dest / f"{view}-{gap}.json"
        if path.exists():
            old = json.loads(path.read_bytes())
            saved = read(view)[label("fine", 1000 + gap, 1000)]
            check(
                old["source"] == saved["data_sha256"]
                and old["gap_ps"] == gap
                and old["view"] == view,
                "Old display",
            )
            continue
        result = expose(view, gap, files)
        write_new(
            path, json.dumps(result, sort_keys=True, separators=(",", ":")) + "\n"
        )
        print(path.name, len(result["display"]), result["max_error_uV"], flush=True)


if __name__ == "__main__":
    main()
