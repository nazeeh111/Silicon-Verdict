"""Run one declared monitor experiment, with no hardware I/O."""

import argparse

from characterization.carrier import console, matrix, startup
from characterization.transient import integrity, journal, simulator
from manufacturing.records import digest, formatted, require

from . import decks, forecast, readout

LIMIT = 7600
SUMMARY = "monitor-readings.json"


def outcome(data, receipt, entry):
    text = console.replay(receipt)
    state = startup.checked(
        {**matrix.progress(text), "sequence": startup.messages(text)}
    )
    require(
        receipt["input_sha256"] == entry["input"]
        and len(data) == receipt["rows"]
        and digest(formatted(receipt["columns"])) == entry["columns"],
        "wrong waveform",
    )
    return {
        "source": entry,
        "rows": len(data),
        "diagnostics": state,
        "waveform_sha256": digest(formatted(receipt)),
        **readout.read(data, receipt["columns"], entry),
    }


def acquire(mode, index, part, fetch):
    book = decks.read()
    jobs = decks.jobs(mode, index, part)
    tools = simulator.tools()
    integrity.versions(tools)
    track = journal.Journal(
        f"preload-{mode}-{index}-{part}", [decks.identifier(*job) for job in jobs]
    )
    report = {
        "schema": "sv-monitor-readings-1",
        "schedule": decks.LOCK,
        "mode": mode,
        "index": index,
        "batch": part,
        "physical": False,
        "approved": False,
        "evidence": "simulated_sequential_closure",
        "tools": tools,
        "console": console.policy(),
        "timeout": LIMIT,
        "extra_models": {
            k: digest((simulator.BIN / (k + ".osdi")).read_bytes())
            for k in ("mosvar", "r3_cmc")
        },
        "records": {},
        "responses": {},
    }
    for job in jobs:
        name = decks.identifier(*job)
        with track.call(name):
            program, labels, item = decks.program(*job, fetch=fetch)
            require(item == book["jobs"][name], "unregistered circuit")
            print("BEGIN", name, item["input"], flush=True)
            data, receipt = console.simulate(name, program, labels, timeout=LIMIT)
            with (simulator.OUT / (name + ".json")).open("xb") as stream:
                stream.write(formatted(receipt))
            current = outcome(data, receipt, item)
            report["records"][name] = current
            print(
                "WITNESS",
                name,
                len(data),
                current["valid"],
                current["veto"],
                flush=True,
            )
            del data, receipt
    for trial in forecast.BATCHES[part]:
        tag = forecast.TAGS[forecast.IDS.index(index)]
        traces = {
            q: report["records"][decks.identifier(mode, tag, trial, q)]
            for q in decks.QUALITY
        }
        verdict = readout.combine(traces, decks.setting(mode, tag, trial))
        report["responses"][trial] = verdict
        print(
            "PAIR",
            tag,
            trial,
            "valid",
            verdict["valid"],
            "selected",
            [v["bit_pass"] for v in verdict["lanes"]],
            "unresolved",
            verdict["unresolved"],
            flush=True,
        )
    with (simulator.OUT / SUMMARY).open("xb") as stream:
        stream.write(formatted(report))
    track.complete()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=forecast.MODES)
    parser.add_argument("index", choices=tuple(forecast.IDS))
    parser.add_argument("part", choices=tuple(forecast.BATCHES))
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    acquire(args.mode, args.index, args.part, args.fetch)
