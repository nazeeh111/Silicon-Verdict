"""Check when two scheduled trials could share one ideal, reset-isolated run.

The original observations stay distinct. No physical repeats are merged.
"""

import argparse
import contextlib
import csv
import hashlib
import json
import sys
import zlib
from collections import defaultdict
from pathlib import Path

from . import verify_simultaneous as claim
from .check_event import procedures

ROOT = Path(__file__).resolve().parent / "records"
SHARE = {"six": 182, "eight": 182, "universal": 356}
GROUPS = {0x7FFFFFFF: [31, 64, 97], 0xFFFFFFFF: [32, 65, 98], 0xBFFFFFFF: [63, 96]}


def need(valid, label):
    if not valid:
        raise ValueError(label)


def classes():
    buckets = defaultdict(list)
    for i in range(99):
        family, k = divmod(i, 33)
        p = (2**k - 1) | ((0, 0xAAAAAAAA, 0xFFFFFFFF)[family] & ~(2 ** (k + 1) - 1))
        buckets[p].append(i)
    need(
        len(buckets) == 94
        and {k: v for k, v in buckets.items() if len(v) > 1} == GROUPS,
        "row partition",
    )
    return buckets


def targets():
    raw = zlib.decompress((ROOT / "maxima.csv.z").read_bytes())
    need(hashlib.sha256(raw).hexdigest() == claim.COMPARISONS, "timing record")
    blocks = defaultdict(dict)
    for v in csv.DictReader(raw.decode().splitlines()):
        row = int(v["family"]) * 33 + int(v["low_ones"])
        key = tuple(v[k] for k in ("group", "mode", "corner", "initial_carry", "lane"))
        need(key not in blocks[row], "duplicate lane")
        blocks[row][key] = v["bits"], v["strict_max_fs"]
    for indices in GROUPS.values():
        need(
            all(
                len(blocks[q]) == 96 and blocks[q] == blocks[indices[0]]
                for q in indices
            ),
            "different nominations",
        )


def assignment(words, commands, banks):
    emitted = []
    seen = {}
    for arm in (0, 1):
        for row, values in enumerate(words):
            for pair in range(len(values)):
                for control in range(8):
                    i = len(emitted)
                    code = commands[i]
                    if code not in seen:
                        seen[code] = len(seen), i
                    shared, first = seen[code]
                    need(
                        first % 8 == control and banks[first] == banks[i],
                        "reply or control changed",
                    )
                    emitted.append((i, shared, first, row, pair, arm, control, code))
    need(
        len(emitted) == len(commands) == len(banks) and len(seen) % 16 == 0,
        "incomplete pairs",
    )
    return emitted, len(seen) // 16


def compare(blob, width, count, matches):
    # A column contains exactly one byte per group of eight controls.
    step = count // 8
    need(count % 8 == 0 and len(blob) == width * step, "dimensions")
    for later, first in matches:
        need(first < later and later % 8 == first % 8 == 0, "trial order")
        need(blob[later // 8 :: step] == blob[first // 8 :: step], "pin difference")
    return 8 * width * len(matches)


def audit():
    doc = json.loads((ROOT / "simultaneous.json").read_bytes())
    claim.verify(doc)
    groups = classes()
    targets()
    commands, banks, _ = procedures(doc)
    offset = 0
    matches = []
    outputs = {}
    totals = {}
    for name in ("original", *SHARE):
        bank = doc["representatives"][name]
        size = 16 * sum(map(len, bank))
        end = offset + size
        rows, n = assignment(bank, commands[offset:end], banks[offset:end])
        if name == "original":
            need(n == 99, "earlier inputs changed")
        else:
            # (A, Q) determines its own P. Each class needs at least
            # the largest proved minimum among its constituent rows.
            bound = sum(
                max(len(bank[j]) for j in indices) for indices in groups.values()
            )
            need(n == bound == SHARE[name], "minimum not attained")
            for i, _, first, *rest in rows[::8]:
                if first != i:
                    need(
                        all(rows[i + j][2] == first + j for j in range(8)),
                        "split control block",
                    )
                    matches.append((offset + i, offset + first))
            outputs[name] = rows
            totals[name] = {"pairs": n, "transactions": 16 * n, "saved": size - 16 * n}
        offset = end
    need(
        offset == len(commands) == 13648 and len(matches) == 68, "cross-schedule index"
    )
    specs = json.loads((ROOT / "simultaneous/pins.json").read_bytes())
    need(len(specs) == 8, "layout count")
    checks = 0
    for key, spec in specs.items():
        path = ROOT / "simultaneous" / (key.replace("/", "-") + ".z")
        raw = zlib.decompress(path.read_bytes())
        need(hashlib.sha256(raw).hexdigest() == spec["sha256"], "pin identity")
        checks += compare(raw, spec["width"], offset, matches)
    return totals, outputs, checks


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--csv", choices=SHARE, help="print the original to shared transaction map"
    )
    args = cli.parse_args()
    with contextlib.redirect_stdout(sys.stderr):
        totals, results, checks = audit()
    if args.csv:
        writer = csv.writer(sys.stdout, lineterminator="\n")
        writer.writerow(
            (
                "transaction",
                "shared_id",
                "first_transaction",
                "row",
                "pair",
                "arm",
                "control",
                "loads_hex",
            )
        )
        writer.writerows(results[args.csv])
    else:
        print(
            json.dumps(
                {
                    "physical": False,
                    "decision": "HOLD",
                    "historical_schedule_changed": False,
                    "conditional_minima": totals,
                    "compared_pin_bits": checks,
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
