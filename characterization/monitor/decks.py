"""Matched delayed readout of the two original, full one-tile register banks."""

import argparse
import json
from functools import lru_cache

from characterization.aliases import decks as prior
from characterization.transient import cone, simulator
from manufacturing.records import digest, formatted, require

from . import forecast as f

PLAN = f.HERE / "plan.md"
SCHEDULE = f.HERE / "schedule.json"
LOCK = "560f6dd8720d943dc91e78190dde78ef074707e02ef7f37317df6a148a8e666d"
STAGE = "transient-preload"
TRIALS = f.POINTS + f.CONTROLS
LAUNCH = 18500
PRE = (1500, 5500, 9250, 13500)
QUALITY = ("base", "fine")


def signals(a, b, monitor, period):
    require(
        1200 <= period <= 5000
        and all(type(v) is int and 0 <= v <= 255 for v in (a, b, monitor)),
        "input range",
    )
    length = min(1000, period / 2)
    pulses = [(k, 1000) for k in PRE] + [(LAUNCH, length), (LAUNCH + period, length)]
    table = {
        "ena": [(0, 1)],
        "rst_n": [(0, 0), (3000, 1)],
        "clk": [(0, 0)]
        + [
            change
            for start, duration in pulses
            for change in ((start, 1), (start + duration, 0))
        ],
    }
    for name, fields in (
        ("ui_in", (0, b, monitor, a, a)),
        ("uio_in", (0, 31, 19, 48, 47)),
    ):
        for j in range(8):
            table[f"{name}[{j}]"] = [
                (t, val >> j & 1)
                for t, val in zip((0, 3000, 7000, 11000, 15000), fields, strict=True)
            ]
    return table, LAUNCH + period + 3500


def setting(mode, tag, trial):
    require(mode in f.MODES and tag in f.TAGS and trial in TRIALS, "invalid trial")
    q = f.freeze()["assignments"][mode]["probes"][tag]
    return {
        "mode": mode,
        "probe": tag,
        "trial": trial,
        "a": q["a"],
        "b": q["b"],
        "monitor": q["b"] if trial == "sham" else 1,
        "bit": q["bit"],
        "period_ps": q["periods_ps"][trial],
    }


def identifier(mode, tag, trial, q):
    return f"mon-{mode}-{tag}-{trial}-{q}"


def jobs(mode, probe, part):
    require(
        mode in f.MODES and probe in tuple(f.IDS) and part in f.BATCHES,
        "unexpected job",
    )
    tag = f.TAGS[f.IDS.index(probe)]
    return [(mode, tag, key, q) for key in f.BATCHES[part] for q in QUALITY]


def program(mode, tag, trial, q, fetch=False):
    require(q in QUALITY, "unknown resolution")
    data = setting(mode, tag, trial)
    bindings, wires, info, signals_to_record = prior.bank(mode, fetch)
    # The prior bank exposes Q and CLK at all 124 registers and one fixed
    # set of D taps. The score uses only the complete Q and CLK arrays.
    observe = {k: v for k, v in signals_to_record.items() if not k.endswith("_D")}
    require(
        len(observe) == 250 and len(set(observe.values())) == 250,
        "incomplete channel set",
    )
    values, end = signals(data["a"], data["b"], data["monitor"], data["period_ps"])
    require(set(values) == set(bindings), "wrong interface")
    voltage, temp = simulator.VIEWS["tt"]
    commands = "\n".join(
        cone.drive(i, k, node, values[k], voltage, 250 if k == "clk" else 50)
        for i, (k, node) in enumerate(bindings.items())
    )
    tol, step = cone.SETTINGS[q]
    name = identifier(mode, tag, trial, q)
    fields = " ".join(observe.values())
    text = f"""{name} stopped readout of complete feedback bank, unmodified SPEF
.lib models/cornerMOSlv.lib mos_tt
.temp {temp}
.option klu noopiter
.option reltol={tol} abstol=1e-14 vntol=1e-7
{wires}
Vdd rail 0 {voltage}
{commands}
.control
set wr_singlescale
set numdgt=10
save {fields}
tran {step}p {end}p 0 {step}p
wrdata raw.dat {fields}
echo SV_TRANSIENT_COMPLETE
quit
.endc
.end
"""
    columns = list(observe)
    row = {
        **data,
        "quality": q,
        "name": name,
        "end_ps": end,
        "ramp_ps": 250,
        "corner": "tt",
        "input": digest(text.encode()),
        "columns": digest(formatted(columns)),
        "circuit": digest(formatted(info)),
    }
    return text, columns, row


def generate(fetch=False):
    entries = {}
    for mode in f.MODES:
        for probe in f.IDS:
            for part in f.BATCHES:
                for args in jobs(mode, probe, part):
                    _, _, row = program(*args, fetch=fetch)
                    entries[row["name"]] = row
    require(
        len(entries) == len({x["input"] for x in entries.values()}) == 100,
        "registered circuit count",
    )
    return {
        "schema": "sv-monitor-1",
        "approved": False,
        "physical": False,
        "corner": "tt",
        "protocol": digest(PLAN.read_bytes()),
        "forecasts": f.freeze(),
        "jobs": entries,
    }


@lru_cache(maxsize=1)
def read():
    data = SCHEDULE.read_bytes()
    book = json.loads(data)
    require(
        digest(data) == LOCK
        and book["protocol"] == digest(PLAN.read_bytes())
        and f.freeze() == book["forecasts"]
        and book["physical"] is book["approved"] is False
        and len(book["jobs"]) == 100,
        "different forecast or experiment",
    )
    return book


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true")
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--forecast-only", action="store_true")
    a = p.parse_args()
    if a.forecast_only:
        print("Frozen 100 inputs", digest(formatted(read())))
    else:
        data = formatted(generate(a.fetch))
        if a.record:
            require(LOCK is None, "locked study")
            with SCHEDULE.open("xb") as out:
                out.write(data)
        else:
            read()
        require(data == SCHEDULE.read_bytes(), "different generated inputs")
        print("Scheduled", digest(data))
