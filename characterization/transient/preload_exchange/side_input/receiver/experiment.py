"""Construct isolated NOR experiments from the two input waveforms at its receiver."""

import argparse
import json
from decimal import Decimal as D
from itertools import pairwise
from pathlib import Path

from asic.recurrence import archives
from characterization.library import verify
from manufacturing.records import digest, formatted, require

from .... import integrity, simulator
from ... import evidence, followup
from .. import conditioned as lib
from .. import forecast

HOME = Path(__file__).resolve().parent
PLAN = "b57af1ca8c4163b68fe5e00cad6266b82dbb9c3d5790a979947a4a733ba1a50c"
REGISTERED = "0efec30b2a6754616594bee776c5c0c01648b8ad"
STAGE = "transient-operand-receiver"
SETTINGS = {"one": ("1", "1.25e-5"), "half": ("0.5", "3.125e-6")}
SHAPES = ("00", "01", "10", "11", "r0", "r1")
ORIGIN = 1500000
STOP = 3200000
OUT = HOME / "inputs.json"


def crossing(points, level, rise):
    events = []
    for (u, a), (v, b) in pairwise(points):
        if (a < level <= b) or (a > level >= b):
            events.append((u + (v - u) * (level - a) / (b - a), a < b))
    require(
        len(events) == 1 and events[0][1] is rise, "ambiguous or incorrect crossing"
    )
    return events[0][0]


def falling(points, volts):
    left, middle, right = [crossing(points, volts * i / 10, False) for i in (8, 5, 2)]
    require(left < middle < right, "incorrect thresholds")
    return middle, right - left


def extract(group, files, ledger):
    control = forecast.entries(group)
    observations = ledger["observations"]
    history = {}
    for tag, row in control.items():
        if row["grid"] != "fine":
            continue
        header = integrity.PREFIX + tag
        settings = json.loads(files[header + ".json"])["settings"]
        packed = json.loads(files[header + "-solver.json"])["taps"]
        text = simulator.unpack(packed)
        before = observations[tag]["internal"]
        require(
            settings["case"] == row and digest(text.encode()) == before["probe_sha256"],
            "wrong receiver source",
        )
        pos = settings["taps"].index("nor_B") + 1
        path = [
            (D(v[0]) * 10**15, D(v[pos])) for v in map(str.split, text.splitlines())
        ]
        mid, slew = falling(path, D(simulator.VIEWS[row["corner"]][0]))
        require(round(mid) == before["edges"]["nor_B"][-1][0], "midpoint")
        surface = [(time - mid, y) for time, y in path if abs(time - mid) <= 500000]
        require(
            len(surface) >= 495
            and all(0 < b[0] - a[0] <= 2001 for a, b in pairwise(surface)),
            "short donor interval",
        )
        history[row["class"], row["level"]] = (surface, slew, before["probe_sha256"])
    require(len(history) == 4, "expected four donors")
    return history


def drive(pair, kind, v):
    require(kind in SHAPES, "unknown intervention")
    donor, width = kind
    slew = pair[int(width)][1]
    if donor == "r":
        half = slew * D(5) / 6
        stamps = [(D(ORIGIN) - half, v), (D(ORIGIN) + half, D(0))]
    else:
        points, old, _ = pair[int(donor)]
        stamps = [(D(ORIGIN) + t * slew / old, y) for t, y in points]
    quant = D("0.001")
    stamps = [(t.quantize(quant), y) for t, y in stamps]
    require(
        stamps[0][0] >= 500000
        and stamps[-1][0] <= STOP - 500000
        and all(t < u for (t, _), (u, _) in pairwise(stamps)),
        "insufficient hold time",
    )
    samples = [(D(0), stamps[0][1]), *stamps, (D(STOP), stamps[-1][1])]
    center, observed = falling(samples, v)
    require(
        abs(observed - slew) <= D(".002") and abs(center - ORIGIN) <= D(".001"),
        "waveform transformation",
    )
    return samples


def build(tag, corner, c, points, cell, grid):
    slew, tolerance = SETTINGS[grid]
    voltage, temp = simulator.VIEWS[corner]
    # Explicit continuation lines avoid truncation of long PWL statements.
    sources = "\n".join(f"+ {time / 1000:f}p {y:f}" for time, y in points)
    return f"""Silicon Verdict isolated receiver {tag}
.lib models/cornerMOSlv.lib mos_{corner}
.temp {temp}
.option reltol={tolerance} abstol=1e-14 vntol=1e-7
{cell}
Vdd rail 0 {voltage}
Vb signal 0 PWL(
{sources}
+ )
Xr out 0 signal rail 0 sg13cmos5l_nor2_1
Cout out 0 {c}p
.control
set wr_singlescale
set numdgt=12
tran {slew}p 3200p 0 {slew}p
wrdata raw.dat v(signal) v(out)
echo SV_TRANSIENT_COMPLETE
quit
.endc
.end
"""


def source(group, fetch=False):
    require(digest((HOME / "plan.md").read_bytes()) == PLAN, "different registration")
    ledger = followup.read(group)
    files = archives.raw(ledger["receipt"], followup.stage(group), fetch)
    history = extract(group, files, ledger)
    cell = simulator.selected_library({lib.NEXT})
    require(
        cell.splitlines()[0] == ".subckt sg13cmos5l_nor2_1 Y A B VDD VSS",
        "receiver model",
    )
    corner = forecast.JOBS[group]
    bound = forecast.load()["predictions"][corner]["lookup"]
    v = D(simulator.VIEWS[corner][0])
    load = D(bound["load_pf"]["D"]["total"])
    require(
        digest(lib.rc.library(corner).read_bytes()) == bound["liberty"], "timing view"
    )
    table = lib.arc(corner, lib.NEXT, "B", None, "cell_rise")
    summary = {}
    jobs = {}
    for name in sorted({k for k, _ in history}):
        pair = [history[name, i] for i in (0, 1)]
        at = [lib.interpolate(*table, s / D(10**6), load) for _, s, _ in pair]
        short = group + "-" + name
        summary[short] = {
            "group": group,
            "class": name,
            "view": corner,
            "load_pf": str(load),
            "source": digest(formatted(ledger)),
            "printed": [h for _, _, h in pair],
            "slews_fs": [str(s.quantize(D(".001"))) for _, s, _ in pair],
            "conditional_fs": None
            if None in at
            else str(((at[0] - at[1]) * 10**6).quantize(D(".001"))),
        }
        for kind in SHAPES:
            samples = drive(pair, kind, v)
            for grid in SETTINGS:
                tag = f"shape-{short}-{kind}-{grid}"
                body = build(tag, corner, load, samples, cell, grid)
                jobs[tag] = body, (short, kind, grid), samples
    require(len(jobs) == 24 and len(summary) == 2, "incomplete receiver block")
    return jobs, summary


def prepare(fetch=False, groups=tuple(forecast.JOBS)):
    verify(fetch)
    jobs = {}
    cases = {}
    for group in groups:
        new, rows = source(group, fetch)
        jobs.update(new)
        cases.update(rows)
    hashes = {tag: digest(item[0].encode()) for tag, item in jobs.items()}
    require(
        len(jobs) == 24 * len(groups) and len(cases) == 2 * len(groups),
        "different receiver panel",
    )
    request = {
        "schema": "sv-wave-shape-1",
        **evidence.FLAGS,
        "plan": PLAN,
        "revision": REGISTERED,
        "pilot": integrity.PILOT,
        "tools": {k: integrity.VERSIONS[k] for k in integrity.CODE},
        "cases": cases,
        "decks": hashes,
    }
    return jobs, request


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    args = cli.parse_args()
    cases, doc = prepare(args.fetch)
    if args.record:
        with OUT.open("xb") as fp:
            fp.write(formatted(doc))
    require(formatted(doc) == OUT.read_bytes(), "reconstruction mismatch")
    for k, case in doc["cases"].items():
        print(k, case["slews_fs"], case["conditional_fs"])
    print(len(cases), digest(formatted(doc)))
