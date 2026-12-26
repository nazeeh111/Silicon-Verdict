"""Offline replay of the three-operand digital gate, including every early stop."""

import argparse
import json
from collections import Counter
from pathlib import Path

from ......check import formatted, need, sha
from ....live import packet
from . import drive, readback

RECORDS = drive.HERE / "returns"
FORECAST = "dfae065b367eb56321132297054f6375ea84573e859fb9ef34e3b6729b6b5cad"
RUN = 51903324083
VERSION = "369004522262fc5bde427cc7c78060e87430680d"
JOBS = {
    "original": (
        160471644571,
        "a173d9fbfcab403cee14f72ff7d6d273b7075fa9d04d725e08823cd4ff3af234",
    ),
    "exchanged": (
        160471644858,
        "43c0afb48444e22d472eda23b8a631b8958cfad1c6342174769d4e82ef3ecf1a",
    ),
    "remap": (
        160471644850,
        "34a6e6e4684c413ac6ef9719e26b83a7fb447609583ac7f4360b5c8b0ae22d90",
    ),
    "remap_exchange": (
        160471644871,
        "1e05e2c2ce069a664abc4115848261c6f8175fbcc97cf85cd0aa0975643e7f2a",
    ),
}


def observation(name, folder=RECORDS):
    data = (folder / (name + ".xz")).read_bytes()
    need(sha(data) == JOBS[name][1], "record identity: " + name)
    return packet.decode(data)


def classify(wire, paths):
    """A second stop comparison, directly against the healthy capture."""
    _, i, j, n, end, _, _ = map(int, paths.splitlines()[0].split(b","))
    need(i == j == 0 and n == 9 and end == 9 * 296, "missing control")
    first = 0
    counts = Counter()
    signals = []
    for line in paths.splitlines():
        k, a, b, n, stop, _, code = map(int, line.split(b","))
        need(
            code == 0 and stop == first + 296 * n and 1 <= n <= 9 and stop <= len(wire),
            "path boundary",
        )
        # Before the final trial, all command bytes and all replies must
        # agree exactly with that image's healthy simulator process.
        sample = wire[first:stop]
        ref = wire[: 296 * n]
        need(sample[:-17] == ref[:-17], "continued after an earlier difference")
        changed = [
            n
            for n, (x, y) in enumerate(zip(ref[-17:-1], sample[-17:-1], strict=True))
            if x != y
        ]
        logic = any(6 <= k <= 13 for k in changed)
        veto = any(k < 6 or k > 13 for k in changed)
        if not changed:
            need(n == 9, "stopped on a clean response")
        category = ("pass", "arithmetic", "control", "both")[int(logic) + 2 * int(veto)]
        counts[category] += 1
        counts["transactions"] += n
        if changed:
            counts["stopped_at_" + str(n)] += 1
        if category == "control":
            signals.append(
                {
                    "label": k,
                    "selectors": [a, b],
                    "trial": n,
                    "differences": [
                        [x, ref[-17 + x], sample[-17 + x]] for x in changed
                    ],
                }
            )
        first = stop
    need(first == len(wire), "unused bytes")
    return counts, signals


def replay(folder=RECORDS):
    costs = (drive.HERE.parent / "costs.json").read_bytes()
    need(sha(costs) == FORECAST, "arithmetic prediction")
    target = json.loads(costs)["optima"]["labels"]
    need(target["order"] == list(drive.INPUTS), "operand list")
    reports = []
    counts = Counter()
    classes = 0
    total_bytes = 0
    for name in drive.IMAGES:
        record = observation(name, folder)
        summary = readback.replay(name, record)
        meta, raw, _, table = record
        direct, signals = classify(raw, table)
        got = Counter(summary["counts"])
        for k in (
            "transactions",
            "pass",
            "arithmetic",
            "control",
            "both",
            *("stopped_at_" + str(z) for z in range(1, 10)),
        ):
            need(direct[k] == got[k], "firmware vs healthy recording: " + k)
        summary["auxiliary_only"] = signals
        summary["job"], summary["xz_sha256"] = JOBS[name]
        summary["bytes"] = len(raw)
        reports.append(summary)
        counts.update(got)
        classes += summary["classes"]
        total_bytes += len(raw)
        print(
            name,
            meta["labels"],
            "paths",
            len(raw),
            "bytes",
            summary["path_summary"],
            flush=True,
        )
    expected = target["labels"]
    need(
        counts["paths"] == expected["population"] == 3170 and classes == 1762,
        "denominator",
    )
    need(counts["transactions"] * 296 == total_bytes, "total bytes")
    return {
        "issue_after_first_rejection": False,
        "plan": drive.PLAN,
        "freeze": drive.REV,
        "simulation_revision": VERSION,
        "run": RUN,
        "images": reports,
        "labels": counts["paths"],
        "image_classes": classes,
        "expected_if_arithmetic_only": expected,
        "actual_counts": dict(counts),
        "arithmetic_minus_firmware_transactions": expected["cost"]
        - counts["transactions"],
        "simulated_bytes": total_bytes,
        "physical": False,
        "board": False,
        "approved": False,
        "decision": "HOLD",
    }


def export(folder):
    # Validate every archive before creating any user output.
    report = verify()
    folder.mkdir(exist_ok=False, parents=True)
    for name in drive.IMAGES:
        dest = folder / name
        dest.mkdir()
        meta, wire, log, stops = observation(name)
        for file, data in (
            ("receipt.json", formatted(meta)),
            ("pins.bin", wire),
            ("sim.log", log),
            ("paths.csv", stops),
        ):
            with (dest / file).open("xb") as out:
                out.write(data)
            need((dest / file).read_bytes() == data, "export differs")
    with (folder / "summary.json").open("xb") as out:
        out.write(formatted(report))
    return report


def verify():
    report = replay()
    need(
        formatted(report) == (RECORDS / "summary.json").read_bytes(),
        "different slow-screen result",
    )
    return report


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--export", type=Path)
    args = ap.parse_args()
    result = export(args.export) if args.export else verify()
    print(result["actual_counts"])
    print(
        result["simulated_bytes"], "simulated wire bytes. No board or ASIC data. HOLD."
    )
