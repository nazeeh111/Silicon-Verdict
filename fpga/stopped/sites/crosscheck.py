"""Audit raw readouts, all separation claims and the lower bound with no local imports.

This verifier works with byte arrays. It never reads decoded gate equations.
A hash does not certify an equivalence class. Each identical trace shares
the same column indices, and every column is compared in full.
"""

import hashlib
import json
import sys
import zlib
from array import array
from collections import Counter
from functools import lru_cache
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "inversions"
CONFIGS = ("four", "exchange4")
N = 65536
HEALTHY = bytes((21 * (i & 255) + 25 * (i >> 8)) & 255 for i in range(N))
DIRECT = bytes(range(256)) * 256
INVERSE = DIRECT.translate(bytes(reversed(range(256))))
PERSIST = bytes(i >> 8 for i in range(N))
ONES = int.from_bytes(b"\x01" * N, "little")
PROOF = ((7, 39, 64), (1, 2, 32), (0, 1, 32))


def require(ok, what):
    if not ok:
        raise ValueError(what)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(root):
    data = (root / "columns.bin.gz").read_bytes()
    index = json.loads((root / "index.json").read_bytes())
    require(
        index["compressed"] == sha(data)
        and index["physical"] is False
        and index["approved"] is False
        and index["decision"] == "HOLD",
        "wrong receipt",
    )
    decoder = zlib.decompressobj(31)
    raw = decoder.decompress(data, 44 * N + 1)
    require(
        decoder.eof
        and len(raw) == 44 * N
        and not decoder.unused_data
        and not decoder.unconsumed_tail,
        "invalid data size",
    )
    cols = [raw[i : i + N] for i in range(0, 44 * N, N)]
    require(
        len(set(cols)) == 44 and [sha(col) for col in cols] == index["column_hashes"],
        "columns changed",
    )
    return cols, index["table"]


def mask(left, right):
    return int.from_bytes(
        bytes(a != b for a, b in zip(left, right, strict=True)), "little"
    )


def begin(flags):
    return ((flags & -flags).bit_length() - 1) // 8


def record_at(data, k):
    return data[10 * k : 10 * k + 10]


def example(flags, data):
    if not flags:
        return None
    i = begin(flags)
    row = record_at(data, i)
    return {
        "index": i,
        "a": i & 255,
        "q": i >> 8,
        "correct": HEALTHY[i],
        "observed": list(row[:8]),
        "echo": list(row[8:]),
    }


def verify_measures(rows, cols, results, diff):
    wrong = [mask(col, HEALTHY) for col in cols]
    di = cols.index(DIRECT)
    inv = cols.index(INVERSE)
    require(len(rows) == len(results) == 43, "scenario count")
    for j, (ids, item) in enumerate(zip(rows, results, strict=True)):
        require(
            len(ids) == 10 and all(type(i) is int and 0 <= i < 44 for i in ids),
            "column labels",
        )
        data = bytearray(N * 10)
        for k, idx in enumerate(ids):
            data[k::10] = cols[idx]
        require(item["index"] == j and sha(data) == item["sha256"], "changed response")
        # Each byte of the sum is 0..8. Carries across inputs cannot occur.
        count = sum(wrong[i] for i in ids[:8]).to_bytes(N, "little")
        require(
            [count.count(v) for v in range(9)] == item["wrong_lanes"], "lane histogram"
        )
        common = wrong[ids[0]]
        for i in ids[1:8]:
            common &= ~diff(ids[0], i)
        flagged1 = common & diff(ids[8], di)
        flagged2 = common & diff(ids[9], inv)
        escape = common & ~(flagged1 | flagged2)
        for key, bits in (
            ("unanimous", common),
            ("direct", flagged1),
            ("inverse", flagged2),
            ("either", flagged1 | flagged2),
            ("neither", escape),
        ):
            require(bits.bit_count() == item[key], "wrong echo counts")
        require(
            item["first_escape"] == example(escape, data)
            and item["first_unanimous"] == example(common, data),
            "wrong example",
        )
        if common:
            require(
                all(cols[k] == PERSIST for k in ids), "unexplained unanimous response"
            )
        if j == 0:
            require(count.count(0) == N and ids[8:] == [di, inv], "bad null")
        if j == 42:
            require(
                count.count(1) == N and all(cols[k] == HEALTHY for k in ids[1:8]),
                "failed isolated control",
            )
        if item["first_wrong"] is None:
            require(count.count(0) == N, "hidden failure")
        else:
            p = next(i for i, v in enumerate(count) if v)
            require(
                item["first_wrong"] == example(1 << (p * 8), data),
                "wrong first failure",
            )


def coverage(left, right, diff):
    flags = 0
    for a, b in zip(left[:8], right[:8], strict=True):
        flags |= diff(a, b)
        if flags == ONES:
            break
    return flags


def lower(rows, diff):
    occupied = 0
    residues = []
    for i, j, period in PROOF:
        flags = coverage(rows[i], rows[j], diff)
        require(flags and not flags & occupied, "lower-bound sets intersect")
        raw = flags.to_bytes(N, "little")
        require(raw[:period] * (N // period) == raw, "unexpected residue pattern")
        r = [a for a in range(period) if raw[a]]
        residues.append(
            {
                "cases": [i, j],
                "period": period,
                "residues": r,
                "count": flags.bit_count(),
            }
        )
        occupied |= flags
    return residues


def compare_greedy(pairs, goal):
    """Count pair separations with a 16-bit sum per input. Ties use the lowest index."""
    steps = []
    remaining = dict(pairs)
    while remaining:
        scores = 0
        for bits, wt in remaining.items():
            widened = bytearray(2 * N)
            widened[::2] = bits.to_bytes(N, "little")
            scores += int.from_bytes(widened, "little") * wt
        values = array("H", scores.to_bytes(2 * N, "little"))
        if sys.byteorder == "big":
            values.byteswap()
        best = values.index(max(values))
        remaining = {k: n for k, n in remaining.items() if not (k >> (8 * best)) & 1}
        steps.append({"input": best, "remaining_pairs": sum(remaining.values())})
    require(
        steps == goal["greedy"] and 1 + max(begin(k) for k in pairs) == goal["prefix"],
        "incorrect baseline",
    )


def verify(root=ROOT):
    columns, table = load(root)
    choice = json.loads((root / "selection.json").read_bytes())
    preds = json.loads((root.parent / "wire-targets.json").read_bytes())
    require(preds["inputs"] == [6, 19, 30, 47], "different wire challenges")

    @lru_cache(None)
    def diff(i, j):
        return 0 if i == j else mask(columns[i], columns[j])

    tests = {"detect": Counter(), "diagnose": Counter()}
    for mode in CONFIGS:
        rows = table[mode]
        results = json.loads((root / (mode + ".json")).read_bytes())
        verify_measures(rows, columns, results["cases"], diff)
        groups = {}
        for index, row in enumerate(rows):
            expected = [
                bytes(columns[c][p] for c in row).hex() for p in preds["inputs"]
            ]
            require(
                expected == preds["predictions"][mode]["results"][index],
                "frozen predictions",
            )
            if index < 42:
                groups.setdefault(tuple(row[:8]), []).append(index)
        classes = list(groups.values())
        require(choice["classes"][mode] == classes, "false tie or false distinction")
        for left, right in combinations(classes, 2):
            flags = coverage(rows[left[0]], rows[right[0]], diff)
            require(flags, "empty separation")
            tests["diagnose"][flags] += 1
            if 0 in left:
                tests["detect"][flags] += 1
        print(mode, len(classes), "classes verified", flush=True)

    certificate = lower(table["four"], diff)
    for label, counts in tests.items():
        goal = choice["objectives"][label]
        chosen = goal["inputs"]
        bound = 1 if label == "detect" else len(certificate)
        require(
            len(chosen) == goal["minimum"] == bound
            and len(set(chosen)) == bound
            and all(type(x) is int and 0 <= x < N for x in chosen),
            "wrong cost",
        )
        require(
            goal["pairs"] == sum(counts.values())
            and len(counts) == goal["distinct_requirements"],
            "wrong pair count",
        )
        trial = sum(1 << (8 * i) for i in chosen)
        every = ONES
        for requirement in counts:
            require(trial & requirement, "missed discrimination")
            every &= requirement
        require(
            every.bit_count() == goal["single_input_choices"], "wrong singleton count"
        )
        compare_greedy(counts, goal)
    for item in choice["examples"]:
        index = item["index"]
        require((index & 255, index >> 8) == (item["a"], item["q"]), "wrong sample")
        for mode in CONFIGS:
            require(
                item["observed"][mode]
                == [
                    bytes(columns[j][index] for j in ids[:8]).hex()
                    for ids in table[mode][:-1]
                ],
                "wrong output",
            )
    return certificate


if __name__ == "__main__":
    print(verify())
    print(
        "Verified minimum 1 for detection and 3 for distinction from stored simulations. HOLD"
    )
