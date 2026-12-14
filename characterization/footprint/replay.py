"""Replay every sealed select trial separately, including a wrong internal pin."""

import argparse
import json
import shutil
from pathlib import Path

from characterization.paired.replay import interpret, run_sta, simulate
from manufacturing.records import digest, formatted, require
from .study import BLOCKS, DEST, HERE, PLANES, freeze, inputs

PIN = "d6e4f653b2c548a201a615ebc0f5254bc3e92cbdfb1229067ab65a805437f2c1"


def choices():
    raw = (HERE / "choices.json").read_bytes()
    require(digest(raw) == PIN, "selection changed")
    return json.loads(raw)["entries"]


def trial(key, row):
    # Mutate the actual capture D, not a shared input or unrelated control.
    return {"comparisons": {key: row}}, row["selected"]["paths"][0]["capture_d"]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sta", type=Path, required=True)
    p.add_argument("--out", type=Path, default=DEST)
    p.add_argument("--fetch", action="store_true")
    opts = p.parse_args()
    entries = choices()
    require(digest(freeze(opts.fetch)) == PIN, "search drift")
    results = {}
    root = opts.out
    output = root / "records"
    output.mkdir(parents=True, exist_ok=False)
    for name in BLOCKS:
        files = inputs(name)
        for mode in PLANES:
            data = entries[mode][name]
            work = root / mode
            gates = {}
            for k, row in data["comparisons"].items():
                if row["selected"] is None:
                    continue
                subset, pin = trial(k, row)
                gates[k] = simulate(
                    "lead", subset, files[1], work / "gates" / name / k, false_pin=pin
                )
                print(name, mode, k, gates[k], flush=True)
            paths = run_sta(opts.sta.resolve(), "lead", name, data, files, work)
            if paths:
                shutil.move(
                    work / "records" / "lead" / name, output / (mode + "-" + name)
                )
            contrasts = {
                k: interpret(data, row, k, paths)
                for k, row in data["comparisons"].items()
            }
            results[mode + "-" + name] = dict(
                gates=gates, paths=paths, contrasts=contrasts
            )
            print(name, mode, contrasts, flush=True)
    raw = formatted(
        dict(selection=PIN, results=results, physical=False, authorization=False)
    )
    (output / "replay.json").write_bytes(raw)
    print("Archive", digest(raw))


if __name__ == "__main__":
    main()
