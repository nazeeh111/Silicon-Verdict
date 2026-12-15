"""Rebuild the previous full-bank deck, vary only pulse timing, and log two solver runs."""

import argparse
from functools import lru_cache
from math import ceil

from characterization.carrier import (
    composite,
    console,
    joint,
    matrix,
    recording,
    startup,
)
from characterization.transient import integrity, journal, sampling
from characterization.transient import simulator as sim
from manufacturing.records import digest, formatted, require

from . import prior

BASE = prior.HERE
PLAN = "a5fd0dbf31fd6c765e4ee3c7f0348904359bd6cafd79863b368a5a7ca0d8b3d7"
KNOWN = "0a4b28e09b92342b6206ee1eabb2411cd0a605b6bfa7106701c832ed88d49345"
STUDY = "transient-words"
MODES = ("probe", "refined")
CASES = "abcdefg"
LEVELS = {
    "tt": [1575, 1700, 1825, 1975, 2150, 2400, 2800],
    "ff": [1040, 1120, 1205, 1305, 1420, 1585, 1850],
    "ss": [2505, 2705, 2900, 3140, 3420, 3815, 4450],
}
TABLE = BASE / "schedule.json"
LOCK = "fa6be81cf9d482da4d8ae2010c6d6e7c35b200b224a97b3eb8629a1742e0b692"
EVIDENCE = "simulated_full_bank"
TIMEOUT = 9600


def prior_controls():
    require(
        digest((BASE / "plan.md").read_bytes()) == PLAN
        and digest(prior.CONTROL.read_bytes()) == KNOWN,
        "unknown registration",
    )
    data = prior.locked()
    for i, key in enumerate(CASES):
        require(
            f"| {key} | {LEVELS['tt'][i]} | {LEVELS['ff'][i]} | {LEVELS['ss'][i]} |"
            in (BASE / "plan.md").read_text(),
            "wrong grid",
        )
    return data


def name(corner, key, mode):
    require(
        corner in LEVELS and key in tuple(CASES) and mode in MODES, "unregistered case"
    )
    return f"word-{corner}-{key}-{mode}"


@lru_cache(maxsize=1)
def bank(fetch):
    joint.verify(fetch)
    joint.ref.verify(fetch)
    joint.drive.surface.verify()
    return joint.circuit(joint.cone.evidence.record("two", fetch), "bank")


@lru_cache(maxsize=6)
def reference(corner, mode, fetch):
    """Require the exact registered deck, recording mask and startup of the old trial."""
    tag = joint.tag(corner, "bank", mode)
    old = recording.table()[tag]
    deck, cols, meta = joint.configure(bank(fetch), corner, "bank", mode)
    require(digest(deck.encode()) == old["original_sha256"], "old input")
    active = startup.change(tag, joint.restrict_recording(deck, cols, meta))
    return active, cols, meta


def program(corner, key, mode, fetch=False):
    label = name(corner, key, mode)
    active, cols, meta = reference(corner, mode, fetch)
    value = LEVELS[corner][CASES.index(key)]

    def line(period):
        return joint.cone.drive(
            "pad", "pad", "inputpin", joint.source(period), joint.ref.IO[corner], 150
        )

    new_stop = ceil(joint.BEGIN + value + 6500)
    step = joint.drive.SETTINGS[meta["quality"]][2]

    def stop(t):
        return f"tran {step}p {t}p 0 {step}p"

    deck = active
    for a, b in (
        (line(meta["period_ps"]), line(value)),
        (stop(meta["limit_ps"]), stop(new_stop)),
    ):
        require(
            a != b and deck.count("\n" + a + "\n") == 1 and "\n" + b + "\n" not in deck,
            "pulse edit",
        )
        deck = deck.replace("\n" + a + "\n", "\n" + b + "\n")
    changes = [
        x for x, y in zip(deck.splitlines(), active.splitlines(), strict=True) if x != y
    ]
    require(changes == [line(value), stop(new_stop)], "unexpected change to circuit")
    network = dict(meta, period_ps=value, limit_ps=new_stop)
    row = {
        "name": label,
        "base": digest(active.encode()),
        "input": digest(deck.encode()),
        "net": digest(formatted(network)),
        "columns": digest(formatted(cols)),
        "ps": value,
        "mode": mode,
        "corner": corner,
        "key": key,
        "prior": PLAN,
    }
    return deck, cols, network, row


def schedule(fetch=False):
    prior_controls()
    return [program(c, k, m, fetch)[3] for c in LEVELS for k in CASES for m in MODES]


def locked():
    import json

    raw = TABLE.read_bytes()
    require(digest(raw) == LOCK, "different scheduled circuits")
    book = json.loads(raw)
    require(
        len({q["input"] for q in book}) == len(book) == 42
        and [name(c, k, m) for c in LEVELS for k in CASES for m in MODES]
        == [q["name"] for q in book],
        "duplicate or absent point",
    )
    return {q["name"]: q for q in book}


def diagnostics(raw):
    text = console.replay(raw)
    return startup.checked(
        {**matrix.progress(text), "sequence": startup.messages(text)}
    )


def score(data, raw, meta, row):
    require(
        raw["input_sha256"] == row["input"]
        and digest(formatted(raw["columns"])) == row["columns"]
        and raw["rows"] == len(data)
        and raw.get("solver_messages", []) in ([], integrity.STEPS),
        "changed pulse source, timing signals or DC strategy",
    )
    result = joint.score(data, raw["columns"], meta)
    samples = result["checkpoints"]
    check_grid = sampling.verify(data, raw["columns"], meta, samples, joint=True)
    return {
        **result,
        "source": row,
        "rows": len(data),
        "diagnostics": diagnostics(raw),
        "sensitivity": check_grid,
        "grid_policy": sampling.PROTOCOL,
        "clock_errors": composite.correlate(samples),
        "bytes": prior.words(samples["states"]),
        "raw_sha256": digest(formatted(raw)),
    }


def header(corner, key, tools, models):
    return {
        "schema": "sv-word-bank-1",
        "plan": PLAN,
        "schedule": LOCK,
        "known": KNOWN,
        "corner": corner,
        "key": key,
        "evidence": EVIDENCE,
        "physical": False,
        "approved": False,
        "tools": tools,
        "models": models,
        "timeout_seconds": TIMEOUT,
        "startup": startup.PIN,
        "console": console.policy(),
    }


def run(corner, key, fetch=False):
    prior_controls()
    book = locked()
    jobs = [name(corner, key, m) for m in MODES]
    progress = journal.Journal(f"word-{corner}-{key}", jobs)
    models = {
        k: digest((sim.BIN / (k + ".osdi")).read_bytes()) for k in ("r3_cmc", "mosvar")
    }
    report = header(corner, key, sim.tools(), models)
    report["outcomes"] = {}
    for m, label in zip(MODES, jobs, strict=True):
        with progress.call(label):
            deck, cols, meta, row = program(corner, key, m, fetch)
            require(row == book[label], "deck mismatch")
            print("BEGIN", label, row["input"], row["ps"], flush=True)
            data, raw = console.simulate(label, deck, cols, timeout=TIMEOUT)
            with (sim.OUT / (label + ".json")).open("xb") as f:
                f.write(formatted(raw))
            result = score(data, raw, meta, row)
            print("END", label, result["bytes"], result["decision"], flush=True)
            report["outcomes"][m] = result
            del data, raw
    with (sim.OUT / "word-summary.json").open("xb") as f:
        f.write(formatted(report))
    progress.complete()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("corner", nargs="?", choices=LEVELS)
    cli.add_argument("key", nargs="?", choices=list(CASES))
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--record", action="store_true")
    a = cli.parse_args()
    if a.corner and a.key and not a.record:
        run(a.corner, a.key, a.fetch)
    else:
        require(a.corner is None and a.key is None, "expected corner and case together")
        data = formatted(schedule(a.fetch))
        if a.record:
            require(LOCK is None, "already locked")
            with TABLE.open("xb") as f:
                f.write(data)
        require(
            TABLE.read_bytes() == data and (a.record or digest(data) == LOCK),
            "different schedule",
        )
        print("SCHEDULE", digest(data), 42)
