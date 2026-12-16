"""Freeze the external commands and complete coupled one-tile circuit inputs."""

import argparse
import json
from fractions import Fraction
from functools import lru_cache
from pathlib import Path

from asic.fourway import delivery
from bench.fourway import catalog
from characterization.aliases import decks as original
from characterization.carrier import joint
from characterization.transient import cone, reduce
from manufacturing.records import digest, formatted, require

BASE = Path(__file__).resolve().parent
PLAN = BASE / "plan.md"
TABLE = BASE / "schedule.json"
LOCK = "0c794d68876c3ee803c6a188528ebd365522b38e047b8336ef61f8aef9e5eb6a"
PROGRAMS = original.MODES
TRIALS = {"original": (205, 2), "draw0": (88, 131)}
POINTS = ("a", "b", "c", "d")
SETTINGS = ("base", "fine")
TARGET = 1532000
STAGE = "transient-transport"
EVIDENCE = "coupled_clock_simulation"
INPUTS = {
    "words/prior.json": "0a4b28e09b92342b6206ee1eabb2411cd0a605b6bfa7106701c832ed88d49345",
    "words/records/result.json": "c88d15bfc464832277798ce9684e33dde72e776f97b9e4fc90d23e8d5b9383aa",
    "aliases/records/index.json": "d5eaab7227460ba3d7a3b7f8d57a9fccb739ec02316c7b5b08de62818432fa33",
}


def source(p):
    body = (BASE.parent / p).read_bytes()
    require(digest(body) == INPUTS[p], "calibration or comparator changed")
    return json.loads(body)


def request(x):
    require(x > 0, "time")
    return (x + 500) // 1000


def policy():
    before = source("words/prior.json")["comparisons"]["tt"]
    q = source("words/records/result.json")["results"]["tt"]["points"]
    direct = source("aliases/records/index.json")
    ref = catalog.read()["vectors"]["draw0"]
    require(
        (ref["a"], ref["b"]) == TRIALS["draw0"]
        and ref["group"] == "reference"
        and TRIALS["original"] == original.CASES["original"],
        "input roster",
    )
    xs = [int(before["old_short_ps"] * 1000), q["a"]["ps"] * 1000, q["b"]["ps"] * 1000]
    ys = [before["coupled"]["probe"]["pin_period_fs"]] + [
        q[k]["measurements"]["probe"]["pin"]["period_fs"] for k in "ab"
    ]
    require(
        xs == [1462500, 1575000, 1700000] and ys[0] < TARGET < ys[1] < ys[2],
        "projection bracket",
    )
    adjustment = TARGET + xs[2] - ys[2]
    estimate = xs[0] + Fraction((TARGET - ys[0]) * (xs[1] - xs[0]), ys[1] - ys[0])
    periods = dict(
        zip(
            POINTS,
            (request(TARGET), request(adjustment), request(estimate), 5000),
            strict=True,
        )
    )
    require(
        list(periods.values()) == [1532, 1567, 1574, 5000]
        and all(
            f"| {k} |" in PLAN.read_text() and f"| {v} |" in PLAN.read_text()
            for k, v in periods.items()
        ),
        "unregistered pulse",
    )
    return {
        "earlier": INPUTS,
        "plan": digest(PLAN.read_bytes()),
        "catalog": catalog.KEY,
        "ideal_fs": TARGET,
        "external_fs": xs,
        "delivered_fs": ys,
        "offset_fs": adjustment,
        "inverse_fs": [estimate.numerator, estimate.denominator],
        "commands_ps": periods,
        "bit": {
            k: [
                v in ("signed", "binary")
                for v in json.loads(
                    (
                        BASE.parents[1]
                        / "asic/fourway/records/launch"
                        / (k + "-report.json")
                    ).read_bytes()
                )["methods"]
            ]
            for k in PROGRAMS
        },
        "direct": {m: direct[m]["original-b"]["observed"]["bytes"] for m in PROGRAMS},
    }


def slug(mode, trial, level, setting):
    require(
        mode in PROGRAMS
        and trial in TRIALS
        and level in POINTS
        and setting in SETTINGS,
        "unknown deck",
    )
    return f"transport-{mode}-{trial}-{level}-{setting}"


@lru_cache(maxsize=4)
def initial(mode, setting, fetch):
    joint.verify(fetch)
    joint.ref.verify(fetch)
    joint.drive.surface.verify()
    core = reduce.Circuit(delivery.record(mode, fetch), range(124))
    counts = core.stats
    require(
        counts["registers"] == list(range(124))
        and len(core.bindings) == 19
        and (counts["cells"], counts["transistor_calls"], counts["nodes"])
        == original.LENGTHS[mode],
        "different bank",
    )
    old, columns, meta = joint.configure(
        core, "tt", "bank", "probe" if setting == "base" else "refined"
    )
    old = joint.restrict_recording(old, columns, meta)
    require(
        meta["join"]["site"] == "stub34"
        and meta["quality"] == setting
        and len(set(columns)) == len(columns),
        "connection",
    )
    return core.bindings, columns, meta, old


def program(mode, trial, level, setting, fetch=False):
    name = slug(mode, trial, level, setting)
    pins, cols, meta, start = initial(mode, setting, fetch)
    description = policy()
    p = description["commands_ps"][level]
    a, b = TRIALS[trial]
    v = joint.sim.VIEWS["tt"][0]
    source_rows = joint.commands()
    changed = {k: list(l) for k, l in source_rows.items()}
    for bit in range(8):
        changed[f"ui_in[{bit}]"] = [(0, 0), (6900, b >> bit & 1), (20300, a >> bit & 1)]
        changed[f"uio_in[{bit}]"][-1] = (33700, 47 >> bit & 1)

    def port(id_, key, net, lines):
        return cone.drive(id_, key, net, lines[key], v, 50)

    def external(period):
        return cone.drive(
            "pad", "pad", "inputpin", joint.source(period), joint.ref.IO["tt"], 150
        )

    step = joint.drive.SETTINGS[setting][2]
    stop = joint.BEGIN + p + 6500

    def transient(limit):
        return f"tran {step}p {limit}p 0 {step}p"

    fragments = {
        external(meta["period_ps"]): external(p),
        transient(meta["limit_ps"]): transient(stop),
    }
    for j, (key, net) in enumerate(pins.items()):
        if key != "clk":
            fragments[port(j, key, net, source_rows)] = port(j, key, net, changed)
    lines = start.splitlines()
    require(
        len(fragments) == 20 and all(lines.count(line) == 1 for line in fragments),
        "driver set",
    )
    updated = [fragments.get(x, x) for x in lines]
    updated[0] = name + " coupled TT0004 stub 34 and one-tile bank"
    updated.insert(1, ".option klu noopiter")
    deck = "\n".join(updated) + "\n"
    network = dict(meta, period_ps=p, limit_ps=stop)
    row = {
        "name": name,
        "mode": mode,
        "trial": trial,
        "level": level,
        "quality": setting,
        "period_ps": p,
        "end_ps": stop,
        "a": a,
        "preload": b,
        "mask": 15,
        "columns": digest(formatted(cols)),
        "network": digest(formatted(network)),
        "input": digest(deck.encode()),
        "initial": digest(start.encode()),
        "changed_drivers": sum(k != v for k, v in fragments.items()) - 1,
    }
    return deck, cols, row


def generate(fetch=False):
    items = {}
    for mode in PROGRAMS:
        for setting in SETTINGS:
            for trial in TRIALS:
                for level in POINTS:
                    *_, row = program(mode, trial, level, setting, fetch)
                    items[row["name"]] = row
            print(mode, setting, len(items), flush=True)
    require(
        len(items) == len({r["input"] for r in items.values()}) == 32, "input overlap"
    )
    return {
        "schema": "sv-transport-1",
        "physical": False,
        "approved": False,
        "evidence": EVIDENCE,
        "forecast": policy(),
        "jobs": items,
    }


def read():
    raw = TABLE.read_bytes()
    result = json.loads(raw)
    require(
        digest(raw) == LOCK and result["forecast"] == policy(), "registration mismatch"
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    print(policy(), flush=True)
    buf = formatted(generate(args.fetch))
    if args.record:
        require(LOCK is None, "registered")
        with TABLE.open("xb") as f:
            f.write(buf)
    require(
        TABLE.read_bytes() == buf and (args.record or digest(buf) == LOCK),
        "different schedule",
    )
    print(digest(buf), flush=True)
