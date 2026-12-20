"""Reproduce the stopped register maps, upstream graphs and update tables."""

import argparse
import json
from collections import Counter

from . import archive, check, echo, transition
from .check import HERE, MODES, formatted, need, sha

OUT = HERE / "results"


def characterize(trial, witnesses):
    verified = trial.verify()
    report = trial.report
    gates = report["logic"]
    paths = [
        set().union(*(b["nodes"] for b in r["data"]["bits"])) for r in report["lanes"]
    ]
    fanout = {}
    for group in ("LUT", "CARRY"):
        counts = Counter(
            sum(net in nodes for nodes in paths)
            for net in set.union(*paths)
            if gates[net][0] == group
        )
        fanout[group] = [counts[i] for i in range(1, 9)]
    verified.update(
        clock_inputs=len(trial.inputs),
        arithmetic_storage=len(trial.mapping),
        data=report["data"],
        data_enable_reset=report["data_enable_reset"],
        shared_data=report["shared_data"],
        shared_histogram=fanout,
        echoes=witnesses,
        role_order=["direct", "signed", "binary", "skew"],
        byte_inputs="A + 256 Q, least-significant bit first",
        data_positions=[
            {
                "address": row["address"],
                "role": row["role"],
                **{k: row["data"][k] for k in ("lut", "carry", "positions", "depth")},
            }
            for row in report["lanes"]
        ],
        common_pairs=report["pairs"],
    )
    return verified


def documents():
    check.verify()
    for mode in MODES:
        trial = transition.Trial(mode, archive.read(mode))
        doc = characterize(trial, echo.identify(trial))
        yield mode, doc, trial.report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true")
    p.add_argument("--graph", choices=MODES, help="emit the verified graph as JSON")
    args = p.parse_args()
    verified = list(documents())
    if args.record:
        OUT.mkdir(exist_ok=False)
        for mode, doc, _ in verified:
            with (OUT / (mode + ".json")).open("xb") as f:
                f.write(formatted(doc))
    for mode, doc, report in verified:
        raw = (OUT / (mode + ".json")).read_bytes()
        need(raw == formatted(doc), "changed transition audit")
        if args.graph:
            if args.graph == mode:
                print(json.dumps(report, sort_keys=True))
        else:
            print(mode, doc["byte_updates"], "updates,", doc["shared_data"], sha(raw))
    if not args.graph:
        print("35,651,584 conditional byte updates verified. Digital only. HOLD")


if __name__ == "__main__":
    main()
