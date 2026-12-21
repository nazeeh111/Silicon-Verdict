"""Read every returned frame using only the byte specification and fixed CSV.

Run this file directly with python3 -I. It shares no packet, CRC, controller
or measurement code with the experiment. State is continuous inside a run.
"""

import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parent
CSV = "0d51514389870c0e2b0591008e01eef75f3cd6a8965bc8a0d91ba521aae19831"
SIZES = {"four": (54, 1578), "exchange4": (48, 2206)}
ARMS = ("both", "neither", "left", "right")
STATUSES = ("control_reject", "arithmetic_mismatch", "clean")


def need(condition, label):
    if not condition:
        raise ValueError(label)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def population(mode):
    raw = (BASE / "wire-inputs.csv").read_bytes()
    need(digest(raw) == CSV, "schedule")
    tests = [
        r for r in csv.DictReader(raw.decode("ascii").splitlines()) if r["mode"] == mode
    ]
    need(
        mode in SIZES and (int(tests[-1]["run"]), len(tests)) == SIZES[mode],
        "run inventory",
    )
    return tests


def protected(frame):
    r = 0
    for b in frame:
        r ^= b
        for _ in range(8):
            r = 2 * r ^ (263 if r > 127 else 0)
    return not r


def counter(i):
    # The eight-bit ring propagates ones, then zeros. The tag repeats
    # after every process reset, while the phase wraps every 16 edges.
    return ((1 << (i % 8)) - 1) ^ (255 if i % 16 >= 8 else 0)


def word(a, q):
    value = (21 * a + 25 * q) % 256
    return bytes(
        [
            a,
            a ^ q,
            ((2 * q) & 255) + (q < 128),
            (q >> 1) + 128 * (1 - (q & 1)),
            255 - q,
            255 - a,
            *([value] * 8),
            a ^ q,
            161,
        ]
    )


def inspect(mode, row, chunk):
    need(len(chunk) == 296, "serial transaction")
    tag, a, q = map(int, [row["tag"], row["a"], row["q"]])
    gold = word(a, q)
    start = 4 * tag
    # The high activity mark toggles on each edge. Reset clears the age
    # but not this mark or the phase. Numbers here are before each edge.
    stamps = (0 if not tag else 7, 128, 1, 131, 7)
    instructions = (
        (0, 0, bytes(15) + b"\xa0"),
        (31, q, bytes([q] * 15 + [168])),
        (48, 0, bytes([q] * 15 + [160])),
        (47, a, None),
    )
    value = None
    for i, (op, operand, expected) in enumerate(instructions):
        for seal in (0, 1):
            off = 74 * i + 37 * seal
            tx = chunk[off : off + 8]
            rx = chunk[off + 8 : off + 37]
            need(protected(tx) and protected(rx), "frame CRC")
            need(
                tx[:7]
                == bytes(
                    (182 + seal, 196 + (mode == "exchange4"), tag, op, operand, 1, 211)
                ),
                "command",
            )
            witness = bytes(
                [
                    counter(start + i),
                    counter(start + i + seal),
                    stamps[i],
                    stamps[i + seal],
                    81 if seal else (160 if tag == i == 0 else 161),
                ]
            )
            need(rx[:12] == bytes([107]) + tx[:6] + witness, "witness or echo")
            values = rx[12:28]
            if not seal:
                need(values == bytes(16), "nonzero arm acknowledgement")
            elif expected is not None:
                need(values == expected, "bad intermediate load")
            else:
                value = values
    changes = [j for j, (x, y) in enumerate(zip(gold, value, strict=True)) if x != y]
    guard = any(j < 6 or j >= 14 for j in changes)
    unanimous = len(set(value[6:14])) == 1
    unanimous_wrong = unanimous and value[6] != gold[6]
    matches = value[6:14] + value[0:1] + value[5:6] == bytes.fromhex(row["bytes"])
    return {
        "arm": row["arm"],
        "run": int(row["run"]),
        "tag": tag,
        "a": a,
        "q": q,
        "pair": [int(row["left"]), int(row["right"])],
        "predicted": row["bytes"],
        "observed": value.hex(),
        "changes": changes,
        "status": "control_reject"
        if guard
        else ("arithmetic_mismatch" if changes else "clean"),
        "unanimous_wrong": unanimous_wrong,
        "agreement_rule_miss": unanimous_wrong and not guard,
        "ten_match": matches,
        "reject_preflight": bool(changes),
    }


def summarize(rows):
    pop = Counter(r["status"] for r in rows)
    return {
        "n": len(rows),
        "pairs": len({tuple(r["pair"]) for r in rows}),
        "inputs": len({(r["a"], r["q"]) for r in rows}),
        "status": {k: pop[k] for k in STATUSES},
        **{
            k: sum(r[k] for r in rows)
            for k in (
                "unanimous_wrong",
                "agreement_rule_miss",
                "ten_match",
                "reject_preflight",
            )
        },
    }


def score(mode, raw):
    schedule = population(mode)
    need(len(raw) == 296 * len(schedule), "byte count")
    seen = tag = 0
    results = []
    for i, row in enumerate(schedule):
        run = int(row["run"])
        if run != seen:
            need(run == seen + 1, "process sequence")
            seen = run
            tag = 0
        need(tag == int(row["tag"]) < 128, "request tag")
        tag += 1
        results.append(inspect(mode, row, raw[296 * i : 296 * (i + 1)]))
    challenges = [r for r in results if r["arm"] == "both"]
    cases = {}
    for r in challenges:
        cases.setdefault(tuple(r["pair"]), []).append(r)
    counts = Counter((r["a"], r["q"]) for r in challenges if r["agreement_rule_miss"])
    first = next((r for r in challenges if r["agreement_rule_miss"]), None)
    mismatches = [r for r in results if not r["ten_match"]]
    return {
        "mode": mode,
        "selection": CSV,
        "runs": seen,
        "wire": digest(raw),
        "bytes": len(raw),
        "transactions": len(results),
        "frames": 8 * len(results),
        "arms": {
            arm: summarize([r for r in results if r["arm"] == arm]) for arm in ARMS
        },
        "per_pair": [
            {"pair": list(pair), **summarize(rr)} for pair, rr in cases.items()
        ],
        "misses_per_input": [
            [x, y, n]
            for (x, y), n in sorted(
                counts.items(), key=lambda z: z[0][0] + 256 * z[0][1]
            )
        ],
        "first_miss": first,
        "first_different": mismatches[0] if mismatches else None,
        "different_predictions": len(mismatches),
        "status_digest": digest(
            json.dumps(results, sort_keys=True, separators=(",", ":")).encode("ascii")
        ),
        "physical": False,
        "approved": False,
        "decision": "HOLD",
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=SIZES)
    cli.add_argument("path", type=Path)
    cli.add_argument("--report", type=Path)
    opts = cli.parse_args()
    result = score(opts.mode, opts.path.read_bytes())
    if opts.report:
        need(
            opts.report.read_bytes()
            == (json.dumps(result, indent=2, sort_keys=True) + "\n").encode("ascii"),
            "inconsistent report",
        )
    print(
        json.dumps(
            {
                k: result[k]
                for k in ["mode", "arms", "different_predictions", "wire", "physical"]
            },
            sort_keys=True,
        )
    )
