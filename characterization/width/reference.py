"""Test the width reader on the previously published common waveform."""

import argparse
import json

from asic.recurrence import archives
from characterization.transient import integrity
from characterization.transient import simulator as sim
from characterization.words import verify
from manufacturing.records import digest, formatted, require

from . import inputs as i
from . import measure


def compare(row, label, mode, replay=None):
    source = row["source"]
    p = source["ps"]
    spec = {**source, "high_fs": int(i.high("half", p) * 1000)}
    require(source["name"] == label and source["mode"] == mode, "control name")
    data = row["checkpoints"]
    if replay:
        deck, cols, meta, item = i.origin.program("tt", "b", mode, replay["fetch"])
        trace = replay["trace"]
        require(
            source == item
            and trace["columns"] == cols
            and digest(deck.encode()) == source["input"]
            and digest(formatted(trace)) == row["raw_sha256"]
            and i.line(i.wave("fixed", 1700)) in deck.splitlines(),
            "different bridge source",
        )
        parsed = sim.parse(sim.unpack(trace["trace"]), cols)
        calculated = measure.score(parsed, trace, meta, spec)
        require(
            calculated["checkpoints"]
            == {k: v for k, v in data.items() if k != "integral_aj"},
            "altered waveform reduction",
        )
        for key in (
            "sensitivity",
            "diagnostics",
            "grid_policy",
            "raw_sha256",
            "bytes",
            "rows",
            "clock_errors",
        ):
            require(calculated[key] == row[key], "different " + key)
        del parsed
    actual = measure.decision(data, spec)
    require(
        all(row["decision"][k] == v for k, v in actual.items()), "decision mismatch"
    )


def check(raw=False, fetch=False):
    for key in "abc":
        directory = verify.STORE / "tt" / key
        report = json.loads((directory / verify.REPORT).read_bytes())
        receipt = json.loads((directory / (i.origin.STUDY + ".json")).read_bytes())
        material = None
        if key == "b" and (raw or fetch):
            material = archives.raw(receipt, i.origin.STUDY, fetch)
        for mode in i.MODES:
            label = i.origin.name("tt", key, mode)
            reuse = None
            if material is not None:
                reuse = {
                    "trace": json.loads(material[integrity.PREFIX + label + ".json"]),
                    "fetch": fetch,
                }
            compare(report["outcomes"][mode], label, mode, reuse)
            print(label, "waveform" if reuse else "checkpoint", "matched", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", action="store_true")
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    check(args.raw, args.fetch)
