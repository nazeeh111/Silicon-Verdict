"""Acquire one predeclared pair of settings and preserve each raw waveform."""

import argparse

from characterization.carrier import console
from characterization.transient import integrity, journal, simulator
from manufacturing.records import digest, formatted, require

from . import decks as d
from . import readout as r

LIMIT = 9500
FILE = "transport-summary.json"


def header(mode, trial, level, engines, models):
    return {
        "schema": "sv-load-transfer-1",
        "schedule": d.LOCK,
        "tools": engines,
        "timeout": LIMIT,
        "extra_models": models,
        "console": console.policy(),
        "evidence": d.EVIDENCE,
        "mode": mode,
        "trial": trial,
        "level": level,
        "physical": False,
        "approved": False,
    }


def acquire(mode, trial, level, fetch=False):
    table = d.read()["jobs"]
    engines = simulator.tools()
    integrity.versions(engines)
    models = {
        k: digest((simulator.BIN / (k + ".osdi")).read_bytes())
        for k in ("mosvar", "r3_cmc")
    }
    names = [d.slug(mode, trial, level, k) for k in d.SETTINGS]
    progress = journal.Journal(f"transport-{mode}-{trial}-{level}", names)
    result = {}
    for setting, name in zip(d.SETTINGS, names, strict=True):
        with progress.call(name):
            body, cols, row = d.program(mode, trial, level, setting, fetch)
            require(table[name] == row, "unregistered solve")
            print("SOLVE", name, row["input"], flush=True)
            data, raw = console.simulate(name, body, cols, timeout=LIMIT)
            with (simulator.OUT / (name + ".json")).open("xb") as fh:
                fh.write(formatted(raw))
            result[setting] = v = r.outcome(data, raw, row)
            print("OBSERVED", name, v["veto"], v["observed"], v["terminal"], flush=True)
            del data, raw
    decision = r.combine(result, table[names[0]])
    report = header(mode, trial, level, engines, models)
    report.update(results=result, decision=decision)
    with (simulator.OUT / FILE).open("xb") as fh:
        fh.write(formatted(report))
    progress.complete()
    print("DECISION", mode, trial, level, decision, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k, v in (("mode", d.PROGRAMS), ("trial", d.TRIALS), ("level", d.POINTS)):
        p.add_argument(k, choices=v)
    p.add_argument("--fetch", action="store_true")
    a = p.parse_args()
    acquire(a.mode, a.trial, a.level, a.fetch)
