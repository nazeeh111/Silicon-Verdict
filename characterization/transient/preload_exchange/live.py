"""Execute one placement and model view, retaining raw traces before reduction."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor

from characterization.library import verify
from manufacturing.records import digest, formatted, require

from .. import simulator as sim
from . import circuit, metric


def key(mode, corner, k, variant, grid):
    return f"operands-{mode}-{corner}-{k}-{variant}-{grid}"


def tasks():
    return [
        (k, variant, quality)
        for k in (31, 32)
        for quality in circuit.SOLVERS
        for variant in circuit.VARIANTS
    ]


def store(name, record):
    with (sim.OUT / (name + ".json")).open("xb") as f:
        f.write(formatted(record))


def setup(mode, corner, fetch):
    verify(fetch)
    cut = circuit.Cut(mode, circuit.files(mode, fetch))
    cases = {entry: circuit.configure(cut, corner, *entry) for entry in tasks()}
    for deck, columns, meta in cases.values():
        require(
            columns == metric.columns() and len(deck) > 100000, "incomplete netlist"
        )
        require(
            meta["schematic"]["counts"]["omitted_pin"] >= 6, "missing receiver loads"
        )
    return cases


def simulate(mode, corner, entry, prepared):
    name = key(mode, corner, *entry)
    k, _variant, quality = entry
    deck, columns, meta = prepared
    print("Begin", name, digest(deck.encode()), flush=True)
    folder = sim.BASE / "jobs" / name
    require(not folder.exists(), "fresh job required")
    try:
        data, raw = sim.simulate(name, deck, columns, timeout=3900)
        require(
            raw["input_sha256"] == digest(deck.encode()) and raw["columns"] == columns,
            "different solver request",
        )
        store(
            name,
            {
                "schema": "sv-preload-transient-1",
                "physical": False,
                "approved": False,
                "decision": "HOLD",
                "settings": meta,
                "observation": raw,
                "log_sha256": digest((folder / "log").read_bytes()),
            },
        )
        summary = metric.reduce_trace(data, corner, k, quality)
        store(name + "-timing", summary)
    except Exception as error:
        # The standard solver adapter keeps job files locally. Preserve available
        # solver output in the report even on an incomplete or rejected trace.
        diagnostics = {
            filename: sim.pack((folder / filename).read_text(errors="replace"))
            for filename in ("log", "raw.dat")
            if (folder / filename).is_file()
        }
        store(
            name + "-failure",
            {
                "physical": False,
                "approved": False,
                "decision": "HOLD",
                "name": name,
                "error": type(error).__name__,
                "settings": meta,
                "input_sha256": digest(deck.encode()),
                "diagnostics": diagnostics,
            },
        )
        print("Rejected", name, type(error).__name__, str(error)[:360], flush=True)
        raise
    print(
        "Read",
        name,
        summary["rows"],
        "points",
        [r["last_delay_fs"] for r in summary["endpoints"].values()],
        flush=True,
    )
    return summary


def execute(mode, corner, fetch):
    tools = sim.tools()
    require(
        (sim.OUT / "pilot.json").is_file(),
        "complete the independent solver pilot first",
    )
    jobs = setup(mode, corner, fetch)
    name = "operands-" + mode + "-" + corner
    store(
        name + "-request",
        {
            "schema": "sv-preload-solver-1",
            "physical": False,
            "approved": False,
            "decision": "HOLD",
            "registration": circuit.REGISTRATION,
            "plan": circuit.PLAN,
            "mode": mode,
            "corner": corner,
            "cases": tasks(),
            "tools": tools,
            "pilot": digest((sim.OUT / "pilot.json").read_bytes()),
            "decks": {
                key(mode, corner, *entry): digest(d.encode())
                for entry, (d, _, _) in jobs.items()
            },
        },
    )
    # A successful coarse pair must precede the other requests. Stop early on
    # a broken boundary or convergence issue shared by both word choices.
    views = {}
    pairs = tasks()
    with ThreadPoolExecutor(max_workers=2) as pool:
        for start in range(0, 8, 2):
            batch = pairs[start : start + 2]
            futures = {
                e: pool.submit(simulate, mode, corner, e, jobs[e]) for e in batch
            }
            for e, task in futures.items():
                views[e] = task.result()
    report = metric.compare(mode, corner, views)
    store(name + "-comparison", report)
    for row in report["rows"]:
        print(
            row["ones"],
            json.dumps(row["direct_minus_neural"], sort_keys=True),
            [row["lanes"][str(j)]["classification"] for j in row["selected"].values()],
            flush=True,
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=circuit.MODES)
    cli.add_argument("corner", choices=circuit.PERIOD)
    cli.add_argument("--fetch", action="store_true")
    options = cli.parse_args()
    execute(options.mode, options.corner, options.fetch)
