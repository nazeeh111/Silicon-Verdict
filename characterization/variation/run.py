"""Run one declared operating point for the process/model comparison."""

import argparse
import time

from characterization.transient.integrity import versions
from manufacturing.records import digest, formatted, require

from . import audit, readout, slices, spice
from . import cohort as c

FILE = "slice-summary.json"


def configuration(mode, level, fetch=False):
    plan = slices.read()
    key = f"{mode}/{level}"
    meta = plan["panels"][key]
    require(
        formatted(meta) == formatted(slices.panel(mode, level, fetch)),
        "different extracted network",
    )
    return meta


def acquire(mode, level, fetch):
    meta = configuration(mode, level, fetch)
    tools = spice.sim.tools()
    versions(tools)
    controls = audit.read()["both"]
    models = spice.chips()
    require(
        tools == controls["tools"] and models == controls["models"],
        "generator support changed",
    )
    folder = spice.sim.OUT
    folder.mkdir(exist_ok=True, parents=True)
    panel = {}
    rows = {}
    started = time.monotonic()
    for card, index, seed, q in c.tags():
        key = slices.identifier(mode, level, card, index, q)
        require(key not in rows, "duplicate call")
        job = meta["jobs"][key]
        deck, labels = slices.circuit(mode, level, card, q, fetch)
        require(
            digest(spice.seeded(deck, seed).encode()) == job["program"]
            and meta["columns"] == labels
            and digest(spice.startup(seed).encode()) == job["init"],
            "unregistered input",
        )
        print("BEGIN", key, job["program"], seed, flush=True)
        values, packet = spice.call(key, seed, deck, labels)
        body = formatted(packet)
        with (folder / (key + ".json")).open("xb") as f:
            f.write(body)
        result = readout.read(values, meta, job, packet)
        rows[key] = {"trace": digest(body), **result}
        panel[card, index, q] = result
        print(
            "SLICE",
            key,
            result["rows"],
            "calibration",
            result["spread_fs"],
            "admitted",
            result["qualified"],
            "elapsed",
            round(time.monotonic() - started, 1),
            flush=True,
        )
    combined = readout.merge(panel)
    findings = {
        "schema": "sv-path-draws-1",
        "schedule": c.PIN,
        "models": models,
        "tools": tools,
        "mode": mode,
        "level": level,
        "terms": rows,
        "draws": combined,
        "evidence": "simulated_path_slices",
        "physical": False,
        "approved": False,
    }
    with (folder / FILE).open("xb") as f:
        f.write(formatted(findings))
    print(
        "TRACE COUNT",
        len(rows),
        "PAIRED DRAWS",
        len(combined),
        "QUALIFIED",
        sum(k["qualified"] for k in combined),
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=c.LAYOUTS)
    parser.add_argument("level", choices=c.LEVELS)
    parser.add_argument("--fetch", action="store_true")
    a = parser.parse_args()
    acquire(a.mode, a.level, a.fetch)
