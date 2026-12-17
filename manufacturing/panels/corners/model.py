"""Construct the frozen local search inputs and regenerate the three diagnostic streams."""

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

from characterization.shuttle27 import process
from manufacturing import fourway
from manufacturing.density import combine as c
from manufacturing.density import place, stream
from manufacturing.devices.sources import GDS
from manufacturing.extraction import macro
from manufacturing.panels import diagnostic
from manufacturing.panels.perimeter import propose as p
from manufacturing.records import digest, formatted, require

from . import tiny

HERE = Path(__file__).resolve().parent
RECORDS = HERE / "records"
SCHEDULE = ((40, 160), (25, 265), (17, 103))
RIM = (23, 167)
W, H = 202080, 154980
AREA = W * H
GOAL = AREA * 35 // 100
NAMES = ("four", "exchange4")
START = {"four": 10865027925, "exchange4": 10995368750}
SOURCES = {"four": 5026017600, "exchange4": 5074340475}


@dataclass
class Design:
    name: str
    hdr: dict
    files: dict
    previous: dict
    layers: dict
    metal: list
    drawn: int
    start: list
    wide: list


def base(mode):
    require(mode in NAMES, "assignment")
    first, files, streams, previous = process.inputs(mode)
    details = json.loads(fourway.payload(mode)["diagnostic/density.json"])
    item = details["copy"]
    raw = files[GDS]
    require(raw == streams["bare"] and digest(raw) == item["original"], "bare stream")
    layers = diagnostic.recover(raw, streams["filler"], item)
    metal = sorted(stream.boxes(raw))
    wide = []
    if mode == "four":
        sweep = json.loads((p.HERE / "records/sweeps.json").read_bytes())
        wide = list(map(tuple, sweep["210"]["rectangles"]))
        tight = list(map(tuple, sweep["420"]["rectangles"]))
        p.verify(wide, metal, 210)
        p.verify(tight, metal, 420)
        start = c.merge(p.clip(wide, 420), tight)
    else:
        start = sorted(map(tuple, layers["M2"]))
    drawn = details["original"]["metals_nm2"]["M2"]
    p.verify(start, metal, 420)
    require(
        drawn == SOURCES[mode]
        and drawn + c.measure(start) == START[mode]
        and (W, H, GOAL) == (p.W, p.H, p.TARGET),
        "different input",
    )
    return Design(mode, first, files, previous, layers, metal, drawn, start, wide)


def text(boxes):
    return "".join(" ".join(map(str, r)) + "\n" for r in boxes)


def read_boxes(raw):
    boxes = [tuple(map(int, row.split())) for row in raw.splitlines()]
    require(
        text(boxes) == raw
        and boxes == sorted(boxes)
        and all(len(r) == 4 for r in boxes),
        "layout encoding",
    )
    return boxes


def read_trace(output):
    rows = []
    edits = {}
    for line in output.splitlines():
        fields = line.split()
        if fields[0] == "Pass" and len(fields) == 10:
            rows.append(list(map(int, fields[1:])))
        else:
            kind, value = fields
            require(
                kind not in edits
                and kind in {f"{a}->{b}" for a in range(1, 5) for b in range(1, 5)}
                and int(value) > 0,
                "update counts",
            )
            edits[kind] = int(value)
    require(len(rows) == 4, "missing pass")
    return rows, edits


def ingest(layout, before, after, log, resolution, edge):
    p.verify(after, layout.metal, edge)
    rows, counts = read_trace(log)
    step, pad = resolution
    running = layout.drawn + c.measure(before)
    visited = work = edits = 0
    n = len(before)
    for i, line in enumerate(rows):
        order, pitch, grid, reverse, trials, cells, changes, size, total = line
        require(
            order == (2, 3, 4, 1)[i]
            and (pitch, grid) == (pad, step)
            and reverse == order % 2,
            "unregistered neighborhood",
        )
        require(
            0 <= changes - edits <= trials - visited
            and work <= cells
            and size > 0
            and (
                total > running if changes > edits else total == running and size == n
            ),
            "invalid monotone history",
        )
        running, visited, work, edits, n = total, trials, cells, changes, size
    require(
        sum(counts.values()) == edits
        and n == len(after)
        and running == layout.drawn + c.measure(after)
        and len(before) + sum((int(t[-1]) - int(t[0])) * v for t, v in counts.items())
        == n,
        "edits and area do not balance",
    )
    return {
        "input": digest(text(before).encode()),
        "output": digest(text(after).encode()),
        "area_nm2": running,
        "passes": rows,
        "changes": counts,
        "edge_nm": edge,
    }


def run(exe, layout, before, resolution, rim=None):
    edge = 420 if rim is None else rim
    require(edge in p.EDGES, "margin")
    p.verify(before, layout.metal, edge)
    args = [str(exe), *map(str, resolution)]
    if rim is not None:
        args.append(str(rim // 5))
    block = (
        f"{W} {H} {len(layout.metal)} {len(before)} {layout.drawn}\n"
        + text(layout.metal)
        + text(before)
    )
    child = subprocess.run(
        args, input=block, text=True, capture_output=True, timeout=2700, check=True
    )
    after = read_boxes(child.stdout)
    trace = ingest(layout, before, after, child.stderr, resolution, edge)
    print(layout.name, edge, resolution, trace["passes"][-1][-3:], flush=True)
    return after, trace


def expand(r, edge):
    a, b, u, v = r
    if a == 420:
        a = max(edge, u - 5000)
    if b == 420:
        b = max(edge, v - 5000)
    if W - u == 420:
        u = min(W - edge, a + 5000)
    if H - v == 420:
        v = min(H - edge, b + 5000)
    return a, b, u, v


def mix(layout, full, edge):
    require(layout.name == "four" and edge in p.EDGES, "primary margin")
    left = p.clip(layout.wide, edge)
    right = sorted(expand(r, edge) for r in full)
    joined = c.merge(left, right)
    return left, right, joined


def table(layout, full):
    rows = []
    passing = []
    last = AREA
    for e in p.EDGES:
        left, right, selected = mix(layout, full, e)
        amount = layout.drawn + c.measure(selected)
        require(
            amount <= last
            and amount >= layout.drawn + max(c.measure(left), c.measure(right)),
            "envelope",
        )
        last = amount
        rows.append(
            {
                "edge_nm": e,
                "amount_nm2": amount,
                "first_nm2": layout.drawn + c.measure(left),
                "second_nm2": layout.drawn + c.measure(right),
                "count": len(selected),
                "placement": digest(text(selected).encode()),
            }
        )
        if amount >= GOAL:
            passing.append(e)
    require(passing and len(passing) < len(rows), "missing crossover")
    return rows, passing[-1]


def streams(layout, boxes, edge):
    p.verify(boxes, layout.metal, edge)
    raw = layout.files[GDS]
    layers = {**layout.layers, "M2": [list(r) for r in boxes]}
    encoded, stamp = place.insert(raw, layers)
    meta = {
        "original": digest(raw),
        "diagnostic": digest(encoded),
        "insert": stamp,
        "layers": {
            k: {"count": len(v), "rectangles_sha256": digest(formatted(sorted(v)))}
            for k, v in layers.items()
        },
    }
    require(
        diagnostic.recover(raw, encoded, meta) == layers, "GDS insertion round trip"
    )
    controls = macro.controls(meta, raw, encoded)
    header = {
        **layout.hdr,
        "schema": "sv-conditional-corners-v1",
        "geometry": meta,
        "edge_nm": edge,
        "M2_nm2": layout.drawn + c.measure(boxes),
        "streams": {k: digest(v) for k, v in controls.items()},
        "source_plan": layout.hdr["plan"],
        "plan": digest((HERE / "plan.md").read_bytes()),
        "solver": digest(tiny.SOURCE.read_bytes()),
    }
    return header, controls


def aggregate(a, b):
    values = {}
    for name, boxes in zip(NAMES, (a, b), strict=True):
        values[name] = SOURCES[name] + c.measure(boxes)
    budget = sum(values.values()) - 2 * GOAL
    weights = sorted((c.area(t) for t in a + b), reverse=True)
    remove = [budget]
    for x in weights:
        if remove[-1] < 0:
            break
        remove.append(remove[-1] - x)
    slack = budget * 100 // 35
    return {
        "tile_nm2": AREA,
        "per_tile_lower_nm2": GOAL,
        "M2_nm2": values,
        "aggregate_surplus_nm2": budget,
        "worst_deletion_surplus_nm2": remove,
        "extra_empty_nm2": slack,
        "side_gap_nm": slack // H,
        "stack_gap_nm": slack // W,
        "integrated": False,
        "approved": False,
        "decision": "HOLD",
    }
