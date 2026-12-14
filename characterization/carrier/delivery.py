"""Preserve short, missing, distorted and apparently usable clock pairs alike."""

import argparse
import time
from concurrent.futures import ThreadPoolExecutor
from itertools import product

from characterization.library import verify
from characterization.transient import simulator as sim
from manufacturing.records import digest, formatted, require

from . import drive, moment
from . import references as ref


def segment(data, index, v, start, end):
    require(start < end and v > 0, "measurement range")
    a = [r for r in data if start <= r[0] * 1e12 <= end]
    require(
        len(a) > 100 and a[0][0] * 1e12 - start <= 7 and end - a[-1][0] * 1e12 <= 7,
        "incomplete window",
    )
    traces = {
        (q, b): sim.crossing(a, index, q * v / 10, b)
        for q in (2, 5, 8)
        for b in (True, False)
    }
    up, down = traces[5, True], traces[5, False]
    levels = [r[index] / v for r in a]
    output = {
        "rises_fs": [round(x * 1000) for x in up],
        "falls_fs": [round(x * 1000) for x in down],
        "extrema_per_mille": [round(1000 * x) for x in (min(levels), max(levels))],
    }
    if not all(-0.1 <= x <= 0.2 for x in (levels[0], levels[-1])):
        return dict(output, status="not_idle")
    if not len(up) == len(down) == 2 or not (up[0] < down[0] < up[1] < down[1]):
        return dict(output, status="missing_or_extra")
    intervals = list(zip(up, down, strict=True))
    highs = [
        max(r[index] / v for r in a if x <= r[0] * 1e12 <= y) for x, y in intervals
    ]
    low = min(r[index] / v for r in a if down[0] <= r[0] * 1e12 <= up[1])
    output.update(
        period_fs=round((up[1] - up[0]) * 1000),
        highs_fs=[round((y - x) * 1000) for x, y in intervals],
        low_fs=round((up[1] - down[0]) * 1000),
        levels_per_mille=[round(x * 1000) for x in (highs[0], low, highs[1])],
    )
    if min(highs) < 0.8 or low > 0.2:
        return dict(output, status="incomplete_swing")
    slew = {}
    for b, name in ((True, "rising"), (False, "falling")):
        begin, finish = (2, 8) if b else (8, 2)
        source, sink = traces[begin, b], traces[finish, b]
        if (
            len(source) != 2
            or len(sink) != 2
            or any(l >= h for l, h in zip(source, sink))
        ):
            return dict(output, status="ambiguous_slew")
        slew[name] = [round(1000 * (y - x)) for x, y in zip(source, sink)]
    return dict(output, status="pair", slew_fs=slew)


def sample(rows, cols, meta):
    v = float(sim.VIEWS[meta["corner"]][0])
    io = float(ref.IO[meta["corner"]])
    stop = meta["limit_ps"]
    require(rows[0][0] == 0 and abs(rows[-1][0] * 1e12 - stop) < 0.01, "short waveform")
    cases = {}
    aliases = meta["columns"]
    idle = {}
    for key, out in aliases.items():
        index = cols.index(out) + 1
        if key.startswith("idle"):
            idle[key] = round(1000 * max(abs(r[index] / v) for r in rows))
            continue
        level = io if key == "pad" else v
        cases[key] = {
            "guard": segment(rows, index, level, 0, 14000),
            "probe": segment(rows, index, level, 14000, stop),
        }
    for k, t in (("guard", drive.GUARD), ("probe", meta["period_ps"])):
        inp = cases["pad"][k]
        require(
            inp["status"] == "pair"
            and abs(inp["period_fs"] - t * 1000) <= 1
            and all(abs(h - min(t / 2, 1000) * 1000) <= 1 for h in inp["highs_fs"]),
            "wrong input pulse",
        )
    require(set(idle) == {"idle_half", "idle_project"}, "monitor coverage")
    good = (
        all(p["guard"]["status"] == "pair" for p in cases.values())
        and max(idle.values()) <= 200
    )
    status = cases["project"]["probe"]["status"] if good else "unqualified_guard"
    return {
        "qualified": good,
        "status": status,
        "peak_idle_per_mille": idle,
        "stages": cases,
    }


def tag(position, revision, view, quality):
    return "-".join(("route", position, revision, view, quality))


def plan(which):
    if which == "pilot":
        return [("low", k, "tt", "base") for k in ref.RELEASES]
    require(which in drive.moment.PREDICT, "unknown condition")
    return [
        (p, k, which, q)
        for p, k, q in product(("low", "high"), ref.RELEASES, drive.SETTINGS)
        if (p, k, which, q) not in plan("pilot")
    ]


def run(which):
    ref.verify(True)
    verify(True)
    drive.surface.verify()
    moment.choices()
    tools = sim.tools()
    extra = {
        k: digest((sim.BIN / (k + ".osdi")).read_bytes()) for k in ("r3_cmc", "mosvar")
    }
    sim.OUT.mkdir(exist_ok=True, parents=True)
    configs = plan(which)
    for q in set(c[-1] for c in configs):
        drive.panel(drive.SETTINGS[q][0])

    def simulate(config):
        stamp = time.monotonic()
        name = tag(*config)
        deck, cols, meta = drive.generate(*config)
        print("Beginning", name, meta["mesh_nodes"], digest(deck.encode()), flush=True)
        data, raw = sim.simulate(name, deck, cols, timeout=3200, io_models=True)
        blob = formatted(
            dict(
                raw,
                network=meta,
                evidence="historical_carrier_simulation",
                physical=False,
                approved=False,
            )
        )
        with (sim.OUT / (name + ".json")).open("xb") as f:
            f.write(blob)
        score = sample(data, cols, meta)
        print(
            name,
            round(time.monotonic() - stamp, 2),
            "seconds",
            score["status"],
            score["stages"]["project"],
            flush=True,
        )
        return name, dict(score, raw_sha256=digest(blob))

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcome = dict(pool.map(simulate, configs))
    study = {
        "schema": "sv-historical-pulse-1",
        "panel": which,
        "evidence": "historical_carrier_simulation",
        "physical": False,
        "approved": False,
        "tools": tools,
        "other": extra,
        "design": drive.LOCATIONS,
        "plan": digest(moment.PLAN.read_bytes()),
        "cases": outcome,
    }
    with (sim.OUT / (which + "-delivery.json")).open("xb") as f:
        f.write(formatted(study))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("panel", choices=["pilot", *moment.PREDICT])
    run(parser.parse_args().panel)
