"""Combine the recorded strict pair with six grid-preserving reflections."""

import argparse
import json
from pathlib import Path
from types import SimpleNamespace

from manufacturing.density import combine, place, stream, strips
from manufacturing.records import digest, formatted, require

from . import bounds, scans, strict

MODES = ("carryjoint60", "carryflipjoint60")
PLAN = "984cce5df8313dc533687f0d9513a6e3627501fd54625c8ab3eb2b47865314c4"


def flip(rect, w, h, axes):
    x, y, u, v = rect
    if axes & 1:
        x, u = w - u, w - x
    if axes & 2:
        y, v = h - v, h - y
    return (x, y, u, v)


def oriented(rect, w, h, axes):
    """Clip only the sub-grid exterior, beyond every permissible 425 nm halo."""
    require(axes in (1, 2, 3), "reflection")
    W, H = w - w % 25, h - h % 25
    cells = [
        flip((x, y, min(u, W), min(v, H)), W, H, axes)
        for x, y, u, v in rect
        if x < W and y < H
    ]
    return W, H, cells


def select(mode, raw, exe):
    strict.eligible(mode)
    require(
        mode in MODES and digest((bounds.BASE / "reflections.md").read_bytes()) == PLAN,
        "controlled repair",
    )
    baseline = json.loads(bounds.drawing_file(mode).read_bytes())[mode]
    metal = list(strips.strips(sorted(stream.boxes(raw))))
    require(
        digest(raw) == baseline["gds"]
        and digest(formatted(metal)) == baseline["union"],
        "geometry",
    )
    w, h = bounds.size(mode)
    area = combine.measure(metal)
    box = SimpleNamespace(right=w, top=h)
    scans0 = [place.trial(exe, box, metal, area, "strict", axis) for axis in (0, 1)]
    first = [r[0] for r in scans0]
    best = combine.merge(scans0[0][1], scans0[1][1], square_gap=600)
    strict.verify(best, metal, w, h)
    merged = area + combine.measure(best)
    history = []
    for sides in (1, 2, 3):
        W, H, projected = oriented(metal, w, h, sides)
        domain = SimpleNamespace(right=W, top=H)
        for axis in (0, 1):
            _, candidate = place.trial(
                exe, domain, projected, combine.measure(projected), "strict", axis
            )
            incoming = [flip(r, W, H, sides) for r in candidate]
            strict.verify(incoming, metal, w, h)
            offer = combine.merge(best, incoming, square_gap=600)
            before = area + combine.measure(best)
            if combine.measure(offer) > combine.measure(best):
                best = offer
            after = area + combine.measure(best)
            new = area + combine.measure(incoming)
            require(after >= max(before, new), "area loss")
            history.append([sides, axis, new, after])
            print(
                mode,
                sides,
                axis,
                "coverage",
                round(100 * after / (w * h), 7),
                flush=True,
            )
    strict.verify(best, metal, w, h)
    selected = sorted(place.balance(best, (w * h * 37 + 99) // 100 - area))
    total = area + combine.measure(selected)
    require(total * 100 <= w * h * 60, "density")
    return selected, {
        "policy": "strict",
        "axis": "reflections",
        "count": len(selected),
        "grid_nm": 25,
        "unthinned_nm2": {"strict": first},
        "initial_merge_nm2": merged,
        "trace": history,
        "merged_nm2": history[-1][-1],
        "total_nm2": total,
        "plan": PLAN,
        "rectangles_sha256": digest(formatted(selected)),
    }


def geometry(mode, report, groups, raw):
    strict.geometry(mode, report, groups, raw, reflections=True)
    require(mode in MODES, "layout")
    previous = scans.ROOT / mode
    blob = (previous / "density.json").read_bytes()
    meta = (previous / "manifest.json").read_bytes()
    require(
        digest(meta) == scans.PINS[mode]["manifest_sha256"]
        and json.loads(meta)["files"]["audit/density.json"] == digest(blob),
        "missing previous comparison",
    )
    facts = report["copy"]["layers"]["M2"]
    prior = json.loads(blob)["copy"]["layers"]["M2"]
    require(
        facts["plan"] == PLAN == digest((bounds.BASE / "reflections.md").read_bytes())
        and prior["merged_nm2"] == facts["initial_merge_nm2"]
        and len(facts["trace"]) == 6,
        "trace",
    )
    last = facts["initial_merge_nm2"]
    for i, (sides, axis, new, value) in enumerate(facts["trace"]):
        require(
            (sides, axis) == (1 + i // 2, i % 2)
            and value >= max(new, last)
            and value <= report["bounds"]["strict"]["upper_nm2"],
            "invalid prefix",
        )
        last = value
    require(last == facts["merged_nm2"], "terminal area")


if __name__ == "__main__":
    from . import diagnostic

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=MODES)
    parser.add_argument("--pdk", type=Path, required=True)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    diagnostic.build(args.mode, args.pdk.resolve(), args.fetch, reflections=True)
