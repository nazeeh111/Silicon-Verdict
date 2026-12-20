"""Linear-space independent verifier for the complete mixed preload tour.

The reader uses integer arithmetic and the three pairs of broadcast equalities.
No C++ solver, graph optimizer or certificate of matching maximality is needed.
"""

import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
STUDY = "537c22b0ba2601f314fdf054d88b85361dda827d"
PLAN = "3ec9e049f5d75ca484f2f54f5d851373b4e69df397f559e0eb5bc2003396b29c"
WITNESS = "9275402b0588eff4e6fbda53779d61f4ffd8f45536188335ec4c736ac543b8e1"
CUTS = "3c973495593c0b81cee3aa8e5755eec1615ac5cb8bfd0ebe8f8ac6200ed0e1e9"
N = 65536
FIXED = {"approved": False, "physical": False, "decision": "HOLD"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def pinned(filename, key):
    blob = filename.read_bytes()
    require(digest(blob) == key, "changed " + filename.name)
    return blob


def encode(order):
    return b"".join(w.to_bytes(2, "little") for w in order)


def post(w, base=256):
    b, a = divmod(w, base)
    high, low = divmod(((b * a) ^ 53257) % (base * base), base)
    return low, high, (45 * b + 37 * a) % base


def score(out, j, base=256):
    u, v, z = out
    b, a = divmod(j, base)
    return int(u == a) + int(v == b) + int(z == b)


def constraints(out, base=256):
    """Every target matching a pair of bytes, deduplicated at a triple."""
    a, b, f = out
    marks = {a + b * base, a + f * base}
    if b == f:
        marks.update(range(b * base, (b + 1) * base))
    return marks


def total_edges(writes, launches):
    return {
        "launches": launches,
        "data_writes": writes,
        "cyclic_edges": writes + 3 * launches,
        "startup_edges": 4,
        "stopped_bytes": launches * 64 + 32,
        "closing_reads": 32,
    }


def check(blob):
    require(len(blob) == 3 * N, "unexpected witness size")
    follow = []
    left = []
    right = []
    for a, b, v in zip(blob[::3], blob[1::3], blob[2::3], strict=True):
        require(v < 12 and v % 4 < 3, "invalid integer price")
        follow.append(256 * b + a)
        left.append(v % 4)
        right.append(v // 4)
    seen = bytearray(N)
    i = 0
    order = []
    savings = Counter()
    changed = [0, 0, 0]
    for _ in range(N):
        require(not seen[i], "early cycle")
        order.append(i)
        seen[i] = 1
        i = follow[i]
    require(i == 0 and all(seen), "unclosed path")
    rows = triples = matched = 0
    for i, j in enumerate(follow):
        outcome = post(i)
        for k in constraints(outcome):
            if k == i:
                continue
            excess = score(outcome, k) - 1
            require(0 < excess <= left[i] + right[k], "uncovered excess edge")
            rows += 1
            triples += int(excess == 2)
        b, a = divmod(j, 256)
        writes = 0
        for pos, (existing, wanted) in enumerate(zip(outcome, (a, b, b), strict=True)):
            if existing != wanted:
                changed[pos] += 1
                writes += 1
        require(3 - writes == score(outcome, j), "write count")
        savings[3 - writes] += 1
        matched += int(outcome[1] == outcome[2])
    bound = 2 * N - sum(left) - sum(right)
    require(bound == sum(changed), "tour and bound do not meet")
    require(bound == sum((3 - j) * n for j, n in savings.items()), "margins")
    data = total_edges(bound, N)
    data.update(
        {
            "source_prices": sum(left),
            "target_prices": sum(right),
            "distinct_excess_edges": rows,
            "triple_edges": triples,
            "equal_high_and_filter": matched,
            "broadcasts_by_command": {
                "40": changed[0],
                "41": changed[1],
                "50": changed[2],
            },
            "data_write_histogram": [savings[3 - k] for k in range(4)],
            "order_sha256": digest(encode(order)),
            "lower_bound": bound,
            "gap": 0,
            "forecast": {
                "mean_at_most_0_70": 10 * bound <= 7 * N,
                "save_40_percent": 5 * data["cyclic_edges"] <= 3 * 6 * N,
                "exact_proof": True,
            },
        }
    )
    return order, data


def groups(base):
    blob = pinned(ROOT / "manufacturing/toggles/mixture/thresholds.csv", CUTS)
    rows = []
    for record in csv.DictReader(blob.decode("ascii").splitlines()):
        require(record["physical"] == "False", "physical scope")
        k = int(record["first_possible"])
        repeat = int(record["word"]) if record["word"] else None
        item = {
            "assignment": record["assignment"],
            "shared_ppm": int(record["common_ppm"]),
            "separate_ppm": int(record["separate_ppm"]),
            "repeated_word": repeat,
        }
        if k == 0:
            require(
                repeat is None and record["stable_through"] == "",
                "invalid immediate case",
            )
            unit = 0
        else:
            require(
                repeat is not None
                and 0 <= repeat < N
                and int(record["stable_through"]) == k - 1,
                "invalid positive budget",
            )
            unit = 3 - score(post(repeat), repeat)

        def cost(n, unit=unit):
            return {"extra": n, **total_edges(base + n * unit, N + n)}

        item.update(
            {
                "writes_per_repeat": unit if k else None,
                "last_guarantee": cost(k - 1) if k else None,
                "first_possible": cost(k),
            }
        )
        rows.append(item)
    require(
        len(rows) == 30 and sum(r["last_guarantee"] is None for r in rows) == 11,
        "missing comparison",
    )
    return rows


def audit():
    pinned(HERE / "plan.md", PLAN)
    order, answer = check(pinned(HERE / "cycle.bin", WITNESS))
    return order, {
        **FIXED,
        "protocol": STUDY,
        "proof_sha256": WITNESS,
        "thresholds_sha256": CUTS,
        "uniform": answer,
        "contiguous": groups(answer["data_writes"]),
    }


def package(result):
    return (
        json.dumps(result, sort_keys=True, indent=2, allow_nan=False) + "\n"
    ).encode("ascii")


if __name__ == "__main__":
    _, doc = audit()
    require(
        (HERE / "costs.json").read_bytes() == package(doc), "inconsistent publication"
    )
    print(json.dumps(doc["uniform"], sort_keys=True), "HOLD")
