"""Compile the extrema and verify every stopped scan with an independent parser."""

import argparse
import json
from pathlib import Path

from .. import oracle, program
from . import certificate as c


def compile_at(word, k):
    order, counts = c.materialize(word, k)
    commands, replies, report = program.transcript(order, counts)
    labels = oracle.run(commands, order, replies)
    c.check(all(report[key] == v for key, v in labels.items()), "other reader")
    c.check(
        counts["stopped_bytes"] == 64 * (c.N + k) + 32
        and counts["cyclic_edges"] + 4 + counts["stopped_bytes"] == len(commands) // 4,
        "counts",
    )
    return (
        commands,
        replies,
        {
            **report,
            "extra_word": word,
            "extra": k,
            "precommit": c.ISSUE,
            "scope": "passive preflight only",
        },
    )


def extremes():
    # Rebuild all prices and connections before selecting examples.
    report = c.calculate()
    c.check(
        (c.HERE / "summary.json").read_bytes() == c.parent.package(report),
        "summary drift",
    )
    results = {}
    for name, record in report["extremes"].items():
        word, k = record["repeated_word"], record["extra"]
        key = f"{word}+{k}"
        if key not in results:
            _, _, item = compile_at(word, k)
            c.check(
                item["edges"] == record["separated_edges"] + 4,
                "incorrect exposure count",
            )
            results[key] = {**item, "criteria": []}
        results[key]["criteria"].append(name)
        print(
            key, name, results[key]["records"], results[key]["read_bytes"], flush=True
        )
    return results


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--word", type=int, choices=c.WORDS)
    p.add_argument("--extra", type=int)
    p.add_argument("--emit", type=Path)
    p.add_argument("--record", action="store_true")
    a = p.parse_args()
    if a.word is not None:
        if a.extra is None or a.record:
            p.error("provide --word and --extra without --record")
        cmd, reply, report = compile_at(a.word, a.extra)
        if a.emit:
            a.emit.mkdir(parents=True, exist_ok=False)
            (a.emit / "commands.bin").write_bytes(cmd)
            (a.emit / "expected.bin").write_bytes(reply)
            (a.emit / "manifest.json").write_bytes(c.parent.package(report))
        print(json.dumps(report, indent=2, sort_keys=True))
        return
    if a.emit or a.extra is not None:
        p.error("--word and --extra required for custom input")
    data = c.parent.package(extremes())
    target = c.HERE / "streams.json"
    if a.record and not target.exists():
        with target.open("xb") as f:
            f.write(data)
    c.check(target.read_bytes() == data, "changed stream")
    print("Both extrema verified. No device tested. HOLD")


if __name__ == "__main__":
    main()
