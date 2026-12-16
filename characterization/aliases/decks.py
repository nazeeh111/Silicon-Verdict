"""Generate and hash every primary and diagnostic deck before running ngspice."""

import argparse
import json
from functools import lru_cache
from pathlib import Path

from asic.fourway import delivery, independent, support
from characterization import library
from characterization.transient import cone, reduce, simulator
from manufacturing.records import digest, formatted, require

HERE = Path(__file__).resolve().parent
PLAN = HERE / "plan.md"
SCHEDULE = HERE / "schedule.json"
LOCK = "6242fe433740f84212a41939ce8ab3ce17ea7c39fe49689c515e9054c32dc8df"
STAGE = "transient-aliases"
MODES = ("four", "exchange4")
CASES = {"short": (61, 0), "original": (205, 2), "full": (77, 114)}
PERIODS = {"a": 1250, "b": 1532, "c": 1782, "d": 5000}
MASKS = {"idle": 0, "direct": 1, "signed": 2, "binary": 4, "skew": 8}
QUALITY = ("base", "fine")
LENGTHS = {"four": (1789, 14206, 10123), "exchange4": (1796, 14136, 10101)}
LAUNCH = 14500
CORNER = "tt"


def validate():
    book = support.read()
    rows = book["rows"]
    (example,) = (r for r in rows if r["word"] == 61 and r["bit"] == 3)
    matches = [r for r in rows if r["links"] == example["links"]]
    keys = [r["word"] for r in matches]
    largest = min(
        matches,
        key=lambda r: (-(r["states"][1] ^ r["states"][2]).bit_count(), r["word"]),
    )
    require(
        len(matches) == 48 and 717 in keys and largest["word"] == 29261,
        "different equivalence class",
    )
    checks = independent.examine(
        {name: (independent.HERE / name).read_bytes() for name in independent.INPUTS}
    )
    for table in checks["comparisons"].values():
        x = table["width_fs"]
        require(x["word"] == 61 and x["bit"] == 3, "selection")
    q = checks["comparisons"]["signed"]["width_fs"]["diagnostic"]["corners"]["tt"]
    require(
        round(q["center_fs"] / 1000) == PERIODS["c"] == PERIODS["b"] + 250,
        "timing prescription",
    )
    return {
        "protocol": digest(PLAN.read_bytes()),
        "support": support.PIN,
        "class": keys,
        "outcome": digest(formatted(checks)),
        "sites": LENGTHS,
    }


def cases():
    for case in CASES:
        for level in PERIODS:
            yield case, level
    for mask in MASKS:
        yield mask, "d"


def trial(label, level):
    require((label, level) in set(cases()), "not a registered combination")
    a, b = CASES.get(label, CASES["short"])
    mask = MASKS.get(label, 15)
    return a, b, mask, PERIODS[level]


@lru_cache(maxsize=2)
def bank(mode, fetch=False):
    library.verify(fetch)
    ref = delivery.record(mode, fetch)
    core = reduce.Circuit(ref, range(124))
    m = core.stats
    require(
        m["registers"] == list(range(124))
        and len(m["ports"]) == 19
        and (m["cells"], m["transistor_calls"], m["nodes"]) == LENGTHS[mode],
        "different register bank",
    )
    wires, info = core.wires(CORNER)
    observe = {"clk": "v(" + core.bindings["clk"] + ")", "current": "i(Vdd)"}
    for j, cell in sorted(core.state.items()):
        for pin in ["Q", "CLK"] + (["D"] if 48 <= j < 112 and j % 8 == 3 else []):
            observe[f"{j}_{pin}"] = "v(" + core.pin[cell, pin] + ")"
    require(len(observe) == len(set(observe.values())) == 258, "waveform coverage")
    return core.bindings, wires, info, observe


def schedule_name(mode, label, level, quality):
    return f"aliases-{mode}-{label}-{level}-{quality}"


def program(mode, label, level, quality, fetch=False):
    a, b, mask, period = trial(label, level)
    require(mode in MODES and quality in QUALITY, "invalid configuration")
    bindings, wires, info, observe = bank(mode, fetch)
    v, temp = simulator.VIEWS[CORNER]
    signals, stop = cone.table(clock=250, period=period, launch=LAUNCH)
    for k in range(8):
        signals[f"ui_in[{k}]"] = [(0, 0), (3000, b >> k & 1), (7000, a >> k & 1)]
        signals[f"uio_in[{k}]"][-1] = (11000, (32 + mask) >> k & 1)
    require(set(signals) == set(bindings), "missing input")
    lines = "\n".join(
        cone.drive(i, p, n, signals[p], v, 250 if p == "clk" else 50)
        for i, (p, n) in enumerate(bindings.items())
    )
    tol, step = cone.SETTINGS[quality]
    fields = " ".join(observe.values())
    name = schedule_name(mode, label, level, quality)
    text = f"""{name} full feedback registers, directly driven, original SPEF
.lib models/cornerMOSlv.lib mos_{CORNER}
.temp {temp}
.option klu noopiter
.option reltol={tol} abstol=1e-14 vntol=1e-7
{wires}
Vdd rail 0 {v}
{lines}
.control
set wr_singlescale
set numdgt=10
save {fields}
tran {step}p {stop}p 0 {step}p
wrdata raw.dat {fields}
echo SV_TRANSIENT_COMPLETE
quit
.endc
.end
"""
    row = {
        "name": name,
        "mode": mode,
        "label": label,
        "level": level,
        "quality": quality,
        "a": a,
        "preload": b,
        "mask": mask,
        "period_ps": period,
        "end_ps": stop,
        "ramp_ps": 250,
        "corner": CORNER,
        "input": digest(text.encode()),
        "columns": digest(formatted(list(observe))),
        "circuit": digest(formatted(info)),
    }
    return text, list(observe), row


def generate(fetch=False):
    inputs = validate()
    grid = {}
    geometry = {}
    for mode in MODES:
        geometry[mode] = bank(mode, fetch)[2]
        print(
            mode, "modeled transistors", geometry[mode]["transistor_calls"], flush=True
        )
        for case, level in cases():
            for q in QUALITY:
                _, _, r = program(mode, case, level, q, fetch)
                grid[r["name"]] = r
    require(len(grid) == len({r["input"] for r in grid.values()}) == 68, "deck census")
    return {
        "inputs": inputs,
        "raw": geometry,
        "jobs": grid,
        "physical": False,
        "approved": False,
        "schema": "sv-four-bit-1",
    }


def read():
    data = SCHEDULE.read_bytes()
    report = json.loads(data)
    require(
        digest(data) == LOCK
        and report["inputs"]["protocol"] == digest(PLAN.read_bytes())
        and report["inputs"]["support"] == support.PIN
        and report["physical"] is report["approved"] is False,
        "unstamped experiment",
    )
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    args = cli.parse_args()
    out = formatted(generate(args.fetch))
    if args.record:
        require(LOCK is None, "already fixed")
        with SCHEDULE.open("xb") as f:
            f.write(out)
    else:
        read()
    require(SCHEDULE.read_bytes() == out, "deck change")
    print("schedule", digest(out))
