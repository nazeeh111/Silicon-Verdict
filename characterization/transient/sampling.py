"""Sensitivity of every retained state to the requested observation instant."""

import argparse
import json
import math
from bisect import bisect_left
from itertools import pairwise

from asic.recurrence import archives
from manufacturing.records import digest, formatted, require

from . import cone, integrity, simulator

HOME = integrity.HOME
PROTOCOL = integrity.protocol("sampling")
PINS = {
    "tt-capture": "3f46af03d165cbd93069062e541fdede0091d8c12c84be2d76567c9d487c50be",
    "ss-capture": "c8ffeea0ca03efcea10b977d5d8650fbdb005c907cf3c343850f298a65191022",
    "ff-capture": "4bcc3aee8ca2484dca9f89a0c1094037361cfede98eecd2b69f5773dde6e1049",
    "ss": "c2d02ea2b0ab8711aef6ffc717c2ed86329dda701056c41ccacd44991f8e0911",
    "tt": "f54d55762e843bfde8774cbfb86f4291b88685a7b2ff2fcb79768b04cedb3cb0",
    "ff": "e04ce2204b847d3e88d131724627cb4e2b294a6593c265b32f1315ebe3618938",
}


def decode(x):
    if -0.1 <= x <= 0.2:
        return 0
    if 0.8 <= x <= 1.1:
        return 1
    return None


def bracket(t, a, times, data, column, v):
    """Return both enclosing observations and the interpolated value."""
    i = bisect_left(times, t)
    require(0 <= i < len(times), "uncovered right sample")
    j = i if times[i] == t else i - 1
    require(j >= 0, "uncovered left sample")
    u, w = times[j], times[i]
    left, right = data[j][column] / v, data[i][column] / v
    require(u <= t <= w and w - u <= 20, "observation not bracketed")
    target = left if i == j else left + (t - u) * (right - left) / (w - u)
    categories = list(map(decode, (left, target, right)))
    margin = (
        min(
            (min(z + 0.1, 0.2 - z) if a == 0 else min(z - 0.8, 1.1 - z))
            for z in (left, target, right)
        )
        if a in (0, 1)
        else None
    )
    return (w - u, margin, categories, [left, target, right], [u, w])


def rising(data, times, j, rail):
    """Linear interpolation in ps, computed here without the original sampler."""
    dates = []
    for k, (a, b) in enumerate(pairwise(data)):
        if a[j] < 0.5 * rail <= b[j]:
            lo, hi = times[k], times[k + 1]
            dt = (hi - lo) / (b[j] - a[j])
            dates.append(hi - dt * (b[j] - 0.5 * rail))
    return dates


def verify(data, columns, meta, state, *, joint=False):
    rail = float(simulator.VIEWS[meta["corner"]][0])
    times = [a[0] * 1e12 for a in data]
    pos = {k: j + 1 for j, k in enumerate(columns)}
    clocks = state["nets" if joint else "clock"]
    events = rising(data, times, pos["clk"], rail)
    require(
        [round(1000 * d) for d in events] == clocks["clk"]["rises_fs"],
        "clock crossings",
    )
    if joint:
        active = state["coverage"]
        if active:
            a, b = state["terminal"]["rises_fs"]
            require([a, b] == clocks["clk"]["rises_fs"][-2:], "source alignment")
            t0, t1 = a / 1000, b / 1000
    else:
        active = True
        t0 = meta.get("first_ps", cone.FIRST)
        t1 = t0 + meta["period_ps"]
    changed = []
    checked = skipped = interpolated = neighbors = 0
    widest = 0
    room = []
    require(set(map(int, state["states"])) == set(meta["registers"]), "register census")
    for bit in meta["registers"]:
        key = str(bit)
        local = rising(data, times, pos[key + "_CLK"], rail)
        record = clocks[key if joint else key + "_CLK"]
        require(
            [round(x * 1000) for x in local] == record["rises_fs"],
            "local clock crossings",
        )
        when = [None] * 4
        if active:
            first = None
            if record["ordered"]:
                first = (round(local[4] * 1000) / 1000 if joint else local[4]) - 100
            when = [t0 - 400, first, t1 + 2700, t1 + 3300]
        for kind, (at, logged) in enumerate(
            zip(when, state["states"][key], strict=True)
        ):
            if at is None:
                require(logged is None, "unexpected level without requested time")
                skipped += 1
                continue
            width, margin, readings, values, bounds = bracket(
                at, logged, times, data, pos[key + "_Q"], rail
            )
            checked += 1
            widest = max(widest, width)
            if margin is not None:
                room.append(margin)
            interpolated += int(readings[1] != logged)
            neighbors += int(readings[0] != logged or readings[2] != logged)
            if readings != [logged] * 3:
                changed.append(
                    {
                        "bit": bit,
                        "checkpoint": kind,
                        "time_fs": round(at * 1000),
                        "bounds_fs": [round(x * 1000) for x in bounds],
                        "original": logged,
                        "samples_ppm": [round(x * 1e6) for x in values],
                        "left_center_right": readings,
                    }
                )
    return {
        "checked": checked,
        "unavailable": skipped,
        "changed": changed,
        "max_span_fs": round(widest * 1000),
        "min_room_ppm": math.floor(min(room) * 1e6) if room else None,
        "interpolation_changes": interpolated,
        "neighbor_changes": neighbors,
        "stable": not (skipped or changed),
    }


def combine(panel):
    def total(key):
        return sum(r[key] for r in panel.values())

    room = [r["min_room_ppm"] for r in panel.values() if r["min_room_ppm"] is not None]
    return {
        "trials": len(panel),
        "checked": total("checked"),
        "unavailable": total("unavailable"),
        "interpolation_changes": total("interpolation_changes"),
        "neighbor_changes": total("neighbor_changes"),
        "max_span_fs": max(r["max_span_fs"] for r in panel.values()),
        "min_room_ppm": min(room, default=None),
        "blocked": [
            k for k in sorted(panel) if panel[k]["qualified"] and not panel[k]["stable"]
        ],
    }


def replay(folder, raw=False, fetch=False, create=False):
    corner = folder[:2]
    stage = "transient-capture" if folder.endswith("-capture") else "transient-sweep"
    root = HOME / folder
    name = corner + "-boundaries.json"
    check, receipt = archives.read(stage, [name], root=root, prefix=integrity.PREFIX)
    scores = check[name]
    files = integrity.bind(receipt)
    require(
        scores["physical"] is scores["approved"] is False
        and scores["corner"] == corner
        and scores["evidence"] == "reduced_circuit_simulation",
        "different survey",
    )
    path = root / "sampling.json"
    if raw:
        data = archives.raw(receipt, stage, fetch)
        trials = {}
        for k, row in scores["observations"].items():
            fn = corner + "-" + k + ".json"
            case = json.loads(data[integrity.PREFIX + fn])
            rows = integrity.traces(case)
            trial = verify(rows, case["columns"], case["network"], row)
            trials[k] = {**trial, "qualified": row["qualified"], "source": files[fn]}
        result = {
            "schema": "sv-grid-check-1",
            "physical": False,
            "approved": False,
            "protocol": PROTOCOL,
            "scores": files[name],
            "trials": trials,
            "summary": combine(trials),
        }
        if create and not path.exists():
            with path.open("xb") as f:
                f.write(formatted(result))
        require(formatted(result) == path.read_bytes(), "changed grid check")
    require(
        digest(path.read_bytes()) == PINS.get(folder)
        or (create and raw and folder not in PINS),
        "sampling manifest",
    )
    record = json.loads(path.read_bytes())
    report = record["trials"]
    require(
        record["physical"] is record["approved"] is False
        and record["protocol"] == PROTOCOL
        and record["scores"] == files[name]
        and report.keys() == scores["observations"].keys()
        and record["summary"] == combine(report),
        "grid provenance",
    )
    for k, trial in report.items():
        require(
            trial["source"] == files[corner + "-" + k + ".json"]
            and trial["qualified"] is scores["observations"][k]["qualified"]
            and trial["checked"] + trial["unavailable"] == 144
            and trial["stable"] is (not (trial["changed"] or trial["unavailable"])),
            "checkpoint coverage",
        )
    return record


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("groups", nargs="*")
    p.add_argument("--raw", action="store_true")
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--create", action="store_true")
    a = p.parse_args()
    entries = a.groups or list(PINS)
    require(
        entries
        and set(entries) <= {c + x for c in simulator.VIEWS for x in ("", "-capture")},
        "unknown or absent group",
    )
    for item in entries:
        r = replay(item, a.raw or a.fetch or a.create, a.fetch, a.create)
        print(
            item,
            digest((HOME / item / "sampling.json").read_bytes()),
            r["summary"],
            flush=True,
        )
