"""Acquire the two registered numerical views of one full-bank setting."""

import argparse

from characterization.carrier import console, matrix, startup
from characterization.transient import integrity, journal, simulator
from manufacturing.records import digest, formatted, require

from . import decks as d
from . import readout

LIMIT = 9500


def outcome(data, receipt, entry):
    text = console.replay(receipt)
    state = startup.checked(
        {**matrix.progress(text), "sequence": startup.messages(text)}
    )
    require(
        receipt["input_sha256"] == entry["input"]
        and len(data) == receipt["rows"]
        and digest(formatted(receipt["columns"])) == entry["columns"],
        "different input",
    )
    return {
        "source": entry,
        "rows": len(data),
        "diagnostics": state,
        "waveform_sha256": digest(formatted(receipt)),
        **readout.trace(data, receipt["columns"], entry),
    }


def acquire(mode, label, level, fetch=False):
    book = d.read()
    d.trial(label, level)
    engines = simulator.tools()
    integrity.versions(engines)
    names = [d.schedule_name(mode, label, level, q) for q in d.QUALITY]
    prog = journal.Journal(f"aliases-{mode}-{label}-{level}", names)
    summary = {
        "schema": "sv-conditional-alias-1",
        "schedule": d.LOCK,
        "tools": engines,
        "timeout": LIMIT,
        "extra_models": {
            k: digest((simulator.BIN / (k + ".osdi")).read_bytes())
            for k in ("mosvar", "r3_cmc")
        },
        "console": console.policy(),
        "evidence": "simulated_sequential_closure",
        "mode": mode,
        "case": label,
        "level": level,
        "physical": False,
        "approved": False,
        "results": {},
    }
    for q, name in zip(d.QUALITY, names, strict=True):
        with prog.call(name):
            deck, cols, entry = d.program(mode, label, level, q, fetch)
            require(book["jobs"][name] == entry, "unregistered waveform")
            print("BEGIN", name, entry["input"], flush=True)
            data, receipt = console.simulate(name, deck, cols, timeout=LIMIT)
            with (simulator.OUT / (name + ".json")).open("xb") as f:
                f.write(formatted(receipt))
            summary["results"][q] = res = outcome(data, receipt, entry)
            print(
                "SAMPLES",
                name,
                res["observed"],
                res["veto"],
                res["rail_aJ"],
                flush=True,
            )
            del data, receipt
    summary["decision"] = readout.combine(summary["results"], book["jobs"][names[0]])
    print("OBSERVATION", mode, label, level, summary["decision"], flush=True)
    with (simulator.OUT / "alias-summary.json").open("xb") as f:
        f.write(formatted(summary))
    prog.complete()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=d.MODES)
    p.add_argument("label", choices=tuple(d.CASES) + tuple(d.MASKS))
    p.add_argument("level", choices=d.PERIODS)
    p.add_argument("--fetch", action="store_true")
    a = p.parse_args()
    acquire(a.mode, a.label, a.level, a.fetch)
