"""One shared output inversion on a single, all-enabled arithmetic update."""

import argparse
import json
from collections import Counter
from pathlib import Path

from . import archive, audit, echo, sequential
from . import transition as t
from .check import HERE, MODES, formatted, need, sha

PLANS = {
    "shared-plan.md": "a36368befda289d1164d9a797fa0851042722526e1fa9045ee4076b0a913e410",
    "echo-plan.md": "24e2deaf6e53d4199f772222e683c7de8ce424ced9d845fb4fa167db27506bd3",
}
SPREAD = tuple(bytes((b >> j) & 1 for j in range(8)) for b in range(256))


def packed(planes):
    """Transpose 80 parallel Boolean tables into input-major rows of ten bytes."""
    need(len(planes) == 80, "response width")
    blob = bytearray(10 * t.COUNT)
    for k in range(10):
        value = 0
        for j, bits in enumerate(planes[8 * k : 8 * k + 8]):
            octets = b"".join(map(SPREAD.__getitem__, bits.to_bytes(t.UNIT, "little")))
            value |= int.from_bytes(octets, "little") << j
        blob[k::10] = value.to_bytes(t.COUNT, "little")
    return bytes(blob)


def panel(trial):
    owners = {}
    for row in trial.report["lanes"]:
        for bit in row["data"]["bits"]:
            for gate in bit["nodes"]:
                owners.setdefault(gate, set()).add(row["address"])
    targets = sorted(
        (k for k, g in owners.items() if len(g) >= 2),
        key=lambda k: trial.report["logic"][k],
    )
    need(
        Counter(trial.net.gates[k].kind for k in targets) == {"LUT": 34, "CARRY": 7},
        "population",
    )
    local = trial.net.regs[trial.regs[0]].data
    need(owners[local] == {6}, "negative control")
    return [
        {"q": q, "location": trial.report["logic"][q], "addresses": sorted(owners[q])}
        for q in [*targets, local]
    ]


def error(left, right):
    diff = 0
    for a, b in zip(left, right, strict=True):
        diff |= a ^ b
    return diff


def witness(inputs, packed_bytes):
    if not inputs:
        return None
    i = (inputs & -inputs).bit_length() - 1
    a = i & 255
    q = i >> 8
    words = packed_bytes[10 * i : 10 * i + 10]
    return {
        "index": i,
        "a": a,
        "q": q,
        "correct": (21 * a + 25 * q) % 256,
        "observed": list(words[:8]),
        "echo": list(words[8:]),
    }


def measures(reference, outputs, blob):
    bins = [t.FULL] + [0] * 8
    dissent = 0
    for k in range(8):
        lane = outputs[8 * k : 8 * k + 8]
        fail = error(lane, reference)
        dissent |= error(lane, outputs[:8])
        bins = [
            (v & (t.FULL ^ fail)) | ((bins[j - 1] & fail) if j else 0)
            for j, v in enumerate(bins)
        ]
    need(sum(b.bit_count() for b in bins) == t.COUNT, "input count")
    unanimous = bins[8] & (dissent ^ t.FULL)
    direct = error(outputs[64:72], t.A)
    reverse = error(outputs[72:80], tuple(t.FULL ^ z for z in t.A))
    caught = unanimous & (direct | reverse)
    escapes = unanimous ^ caught
    return {
        "wrong_lanes": [b.bit_count() for b in bins],
        "unanimous": unanimous.bit_count(),
        "direct": (unanimous & direct).bit_count(),
        "inverse": (unanimous & reverse).bit_count(),
        "either": caught.bit_count(),
        "neither": escapes.bit_count(),
        "first_wrong": witness(t.FULL ^ bins[0], blob),
        "first_unanimous": witness(unanimous, blob),
        "first_escape": witness(escapes, blob),
        "sha256": sha(blob),
    }


def challenge(mode):
    for name, pin in PLANS.items():
        need(sha((HERE / name).read_bytes()) == pin, "changed intervention question")
    trial = t.Trial(mode, archive.read(mode))
    labels = echo.identify(trial)
    baseline = audit.characterize(trial, labels)
    need(
        (audit.OUT / (mode + ".json")).read_bytes() == formatted(baseline),
        "transition prerequisite",
    )
    state = echo.assignments(trial, labels)
    targets = panel(trial)
    need(
        formatted(targets) == sequential.bundle(mode)["sites.json"],
        "independent site selection",
    )
    golden = t.arithmetic()
    for index, target in enumerate([None, *targets]):
        data = trial.updates(47, state, None if target is None else target["q"])
        if index == 0:
            need(
                data == golden * 8 + t.A + tuple(x ^ t.FULL for x in t.A),
                "bad reference",
            )
        if index == 42:
            need(
                data[0] == golden[0] ^ t.FULL and data[1:64] == (golden * 8)[1:],
                "isolated data signal",
            )
        blob = packed(data)
        stats = measures(golden, data, blob)
        yield {"index": index, "target": target, **stats}, blob


def total(entries):
    need(
        len(entries) == 43 and [r["index"] for r in entries] == list(range(43)),
        "incomplete results",
    )
    selected = entries[1:-1]
    return {
        "tested": len(selected) * t.COUNT,
        "wrong_lanes": [sum(r["wrong_lanes"][i] for r in selected) for i in range(9)],
        **{
            k: sum(r[k] for r in selected)
            for k in ("unanimous", "direct", "inverse", "either", "neither")
        },
        "never_wrong": sum(r["wrong_lanes"][0] == t.COUNT for r in selected),
        "always_wrong": sum(r["wrong_lanes"][0] == 0 for r in selected),
        "sometimes_wrong": sum(0 < r["wrong_lanes"][0] < t.COUNT for r in selected),
        "can_be_unanimous": sum(r["unanimous"] > 0 for r in selected),
        "can_escape": sum(r["neither"] > 0 for r in selected),
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=MODES)
    cli.add_argument(
        "--compare", type=Path, help="raw responses from the independent Verilator test"
    )
    cli.add_argument(
        "--dump",
        type=Path,
        help="write all digital predictions in an empty new directory",
    )
    args = cli.parse_args()
    case = args.mode
    if args.dump:
        args.dump.mkdir(parents=True, exist_ok=False)
    other = sequential.responses(case, args.compare) if args.compare else None
    summaries = []
    for row, blob in challenge(case):
        j = row["index"]
        if other:
            need(next(other) == blob, f"Verilator mismatch {case}/{j}")
        if args.dump:
            (args.dump / f"responses-{j}.bin").write_bytes(blob)
        summaries.append(row)
        print(case, j, row["unanimous"], row["neither"], row["sha256"], flush=True)
    combined = total(summaries)
    if other:
        need(next(other, None) is None, "extra cases")
    if args.dump:
        (args.dump / "results.json").write_bytes(
            formatted({"mode": case, "cases": summaries, "totals": combined})
        )
    print(case, json.dumps(combined, sort_keys=True), "HOLD")


if __name__ == "__main__":
    main()
