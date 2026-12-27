"""Replay the complementary schedules through the two existing software oracles.

The default action checks stream digests. Optional outputs describe test
intent only. No device commands are sent and no files are created.
"""

import argparse
import csv
import hashlib
import io
import json
import sys
from pathlib import Path
from typing import NamedTuple

from bench.carrytile.targets import observe
from firmware.tile_capture import banks, inspect
from manufacturing.records import require

from . import simultaneous as search
from . import vectors

ROOT = Path(__file__).resolve().parent / "records"
SCHEDULE = "7d2eb549e11da6216a0a50a33f3158a8286deaaae57c9c7f0ff0e182ef765219"
LABELS = ("original", "six", "eight", "universal")


class Case(NamedTuple):
    trial: int
    pair: int
    arm: int
    command: tuple
    expected: bytes

    def message(self):
        return "".join(v.encode() for v in self.command).encode("ascii")


def load():
    raw = (ROOT / "simultaneous.json").read_bytes()
    require(hashlib.sha256(raw).hexdigest() == SCHEDULE, "operand schedules")
    return json.loads(raw)


def cases(menu):
    # Preserve the archived order for the one-pair reference bank.
    for arm in range(2):
        for index, words in enumerate(menu):
            for number, q in enumerate(words):
                a = search.propagate(index) ^ q
                data = {"rows": {index: {"a": a, "q": q}}}
                for trial in range(8 * index, 8 * index + 8):
                    program = vectors.program(data, trial, bool(arm))
                    pre, post, four = vectors.oracle(trial, program)
                    flip = arm * search.M
                    require(
                        (pre, post, four) == observe.truth(trial, a ^ flip, q ^ flip),
                        "byte oracle disagreement",
                    )
                    raw = vectors.scans(pre) + vectors.scans(post)
                    require(banks(raw) == (pre, post), "scan order")
                    yield Case(trial, number, arm, program, raw)


def first_hit(trials, x, y):
    if x is None or y is None:
        return "absent"
    for n, raw in trials:
        # Addresses 0..3 and 4..7 are the two lanes, little-endian.
        exposed = True
        for lane, bit in enumerate((x, y)):
            j = 4 * lane + bit // 8
            if not ((raw[j] ^ raw[54 + j]) >> (bit % 8) & 1):
                exposed = False
        if exposed:
            return n
    return "miss"


def build(label, document, example=None):
    bank = document["representatives"][label]
    summary = document["coverage"][label]
    ops = hashlib.sha256()
    data = hashlib.sha256()
    active = {}
    count = 0
    chosen = None
    for n, c in enumerate(cases(bank)):
        ops.update(c.message())
        data.update(c.expected)
        count += 1
        if c.trial % 2:
            active.setdefault(c.trial, []).append((n, c.expected))
        if n == example:
            before, after = banks(c.expected)
            chosen = {
                "transaction": n,
                "trial": c.trial,
                "pair": c.pair,
                "arm": c.arm,
                "predicted_before": inspect(before),
                "predicted_after": inspect(after),
                "program": c.message().decode().splitlines(),
                "physical": False,
                "approved": False,
                "decision": "HOLD",
            }
    require(
        count == summary["transactions_per_layout"] and len(active) == 396,
        "transaction census",
    )
    require(example is None or chosen, "no such transaction")
    output = io.StringIO()
    out = csv.writer(output, lineterminator="\n")
    out.writerow(
        [
            "group",
            "mode",
            "corner",
            "row",
            "initial_carry",
            "lane_0_bit",
            "lane_1_bit",
            "sum_transaction",
            "copy_transaction",
        ]
    )
    count_both = {"six": 0, "transfer": 0}
    missing = {"six": 0, "transfer": 0}
    for key, (x, y) in sorted(search.blocks().items()):
        group, _, _, index, carry = key
        start = index * 8 + 4 * carry
        a, b = (first_hit(active[start + j], x, y) for j in (1, 3))
        if a == "absent":
            missing[group] += 1
        elif type(a) is int and type(b) is int:
            count_both[group] += 1
        out.writerow([*key, x, y, a, b])
    for group, total in count_both.items():
        require(
            total == summary["counts"][group]["sum_copy"]
            and missing[group] == summary["counts"][group]["absent"],
            "read-port contrast",
        )
    raw = output.getvalue().encode("ascii")
    return (
        {
            "transactions": count,
            "pulses": 16 * count,
            "predicted_read_bytes": 108 * count,
            "both": count_both,
            "unavailable": missing,
            "steps_sha256": ops.hexdigest(),
            "expected_sha256": data.hexdigest(),
            "witness_csv_sha256": hashlib.sha256(raw).hexdigest(),
        },
        raw,
        chosen,
    )


def run():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--menu", choices=LABELS)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--transaction", type=int)
    group.add_argument(
        "--csv",
        action="store_true",
        help="print the first same-trial witnesses to standard output",
    )
    args = p.parse_args()
    if (args.transaction is not None or args.csv) and args.menu is None:
        p.error("select one --menu")
    doc = load()
    frozen = json.loads((ROOT / "simultaneous_bus.json").read_bytes())
    results = {}
    for name in (args.menu,) if args.menu else LABELS:
        s, csv_data, view = build(name, doc, args.transaction)
        require(s == frozen[name], "changed stream")
        results[name] = s
    if args.csv:
        sys.stdout.buffer.write(csv_data)
    elif args.transaction is not None:
        print(json.dumps(view, indent=2))
    else:
        print(
            json.dumps(
                {
                    "predicted_only": True,
                    "physical": False,
                    "decision": "HOLD",
                    "approved": False,
                    "menus": results,
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    run()
