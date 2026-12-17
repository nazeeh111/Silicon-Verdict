"""Matched logic controls before introducing process variability in a comparison."""

import argparse
import json
from math import isfinite

from characterization.transient import simulator as sim
from characterization.transient.integrity import versions
from manufacturing.records import digest, formatted, require

from . import spice

SEEDS = (1013, 6719, 8273, 1013)
STAGE = "transient-draws"
INITIAL = "draw-audit.json"
CORE = "sg13cmos5l_inv_1"
N = 4
SECTIONS = 5


def deck(mode):
    drivers = [
        "SV repeated inverter control",
        ".lib models/cornerMOSlv.lib " + spice.CORNERS[mode],
        ".temp 25",
        ".option reltol=2e-5 abstol=1e-14 vntol=1e-7",
        spice.library([CORE], mode),
        "Vdd rail 0 1.2",
        "Vcommon stimulus 0 PULSE(0 1.2 400p 50p 50p 1000p 5000p)",
    ]
    outputs = ["stimulus"]
    for j in range(N):
        prior = "stimulus"
        for k in range(SECTIONS):
            node = f"q{j}_{k}"
            drivers.extend(
                [f"X{j}_{k} {node} {prior} rail 0 {CORE}", f"C{j}_{k} {node} 0 3f"]
            )
            prior = node
        outputs.append(prior)
    columns = " ".join(f"v({z})" for z in outputs)
    drivers.extend(
        [
            ".control",
            "echo SV_RNG $rndseed",
            "set wr_singlescale",
            "set numdgt=13",
            "tran 1p 2550p 0 1p",
            "wrdata raw.dat " + columns,
            "echo SV_TRANSIENT_COMPLETE",
            "quit",
            ".endc",
            ".end",
        ]
    )
    return "\n".join(drivers) + "\n", outputs


def edges(values, j, up):
    crossings = sim.crossing(values, j, 0.6, up)
    require(len(crossings) == 1, "extra or absent crossing")
    return crossings[0]


def score(data):
    require(
        all(len(row) == N + 2 and all(map(isfinite, row)) for row in data)
        and data[0][0] == 0
        and abs(data[-1][0] * 1e12 - 2550) < 0.01,
        "coverage",
    )
    start = edges(data, 1, True)
    fall = edges(data, 1, False)
    require(abs(start - 425) < 0.01 and abs(fall - 1475) < 0.01, "time units")
    middle = min(data, key=lambda row: abs(row[0] * 1e12 - 1350))
    require(
        abs(middle[0] * 1e12 - 1350) <= 1
        and data[0][1] < 0.12
        and middle[1] > 1.08
        and data[-1][1] < 0.12,
        "stimulus states",
    )
    times = []
    for j in range(2, N + 2):
        require(
            data[0][j] > 1.08 and middle[j] < 0.12 and data[-1][j] > 1.08, "inversion"
        )
        lo = edges(data, j, False)
        hi = edges(data, j, True)
        require(start < lo < 1350 and fall < hi < 2500, "arrival time")
        times.append([round((lo - start) * 1000), round((hi - fall) * 1000)])
    return times


def classify(panel):
    require(set(panel) == set(spice.CORNERS), "missing card")
    modes = {}
    for name, trials in panel.items():
        require(
            len(trials) == 4 and [v["seed"] for v in trials] == list(SEEDS), "seed list"
        )
        require(
            trials[0]["wave_hash"] == trials[-1]["wave_hash"]
            and trials[0]["delays_fs"] == trials[-1]["delays_fs"],
            "non-reproducible repeated draw",
        )
        tables = [t["delays_fs"] for t in trials[:-1]]
        distinct = len({tuple(tuple(pair) for pair in t) for t in tables})
        spread = [[max(col) - min(col) for col in zip(*t, strict=True)] for t in tables]
        identical = all(max(s) <= 1 for s in spread)
        different = all(max(s) > 1 for s in spread)
        expected = {
            "nominal": identical and distinct == 1,
            "global": identical and distinct == 3,
            "default": identical and distinct == 1,
            "local": different and distinct == 3,
        }
        modes[name] = {
            "conditions_met": expected[name],
            "unique_vectors": distinct,
            "spreads_fs": spread,
            "observations": trials,
        }
    return modes


def run():
    meta = sim.tools()
    versions(meta)
    report = {
        "schema": "sv-variation-control-1",
        "evidence": "transistor_simulation",
        "physical": False,
        "approved": False,
        "models": spice.chips(),
        "tools": meta,
        "plan": digest((spice.HERE / "control.md").read_bytes()),
        "runs": {},
    }
    out = sim.OUT
    out.mkdir(exist_ok=True, parents=True)
    groups = {}
    for variant in spice.CORNERS:
        program, columns = deck(variant)
        results = []
        for rep, seed in enumerate(SEEDS):
            name = f"twins-{variant}-{rep}"
            print("BEGIN", name, seed, flush=True)
            values, packet = spice.call(name, seed, program, columns)
            raw = formatted(packet)
            with (out / (name + ".json")).open("xb") as f:
                f.write(raw)
            delays = score(values)
            entry = {
                "run": name,
                "seed": seed,
                "delays_fs": delays,
                "wave_hash": digest(sim.unpack(packet["wave"]).encode()),
                "trace": digest(raw),
            }
            results.append(entry)
            print("DELAYS", name, delays, flush=True)
        groups[variant] = results
    report["runs"] = classify(groups)
    with (out / INITIAL).open("xb") as f:
        f.write(formatted(report))
    print(
        "EFFECTS",
        json.dumps({k: v["conditions_met"] for k, v in report["runs"].items()}),
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--acquire", action="store_true")
    opts = cli.parse_args()
    if opts.acquire:
        run()
    else:
        for k in spice.CORNERS:
            command, _ = deck(k)
            print(k, digest(command.encode()))
