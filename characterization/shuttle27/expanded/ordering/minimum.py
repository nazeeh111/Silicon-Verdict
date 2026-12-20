"""Check the lower bound directly from the earlier captured bytes, with no optimizer imports."""

import hashlib
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
PIN = "27fffba16936e2395c5012ecb199374ecce83e2e695a6ea03754ed03d365907e"
ROLES = ("01", "10", "12", "21", "02", "20", "01102332", "10013223")


def need(ok, label):
    if not ok:
        raise ValueError(label)


def support():
    data = (HERE.parent / "writes/records/routed/captures.bin").read_bytes()
    need(hashlib.sha256(data).hexdigest() == PIN, "unexpected fixture")
    # Only the healthy, complete pass. Learn the preloaded bytes, mode,
    # and private command directly from the acquired receiver and scan.
    pos = 8640
    private = []
    spots = []
    for j, order in enumerate(ROLES):
        n = len(order) * 4
        scan = max(n, 16) + 11
        slots = []
        for i in range(48):
            src = data[pos] - 128
            if j == 6:
                private.append(src)
            need(0 <= src < n and data[pos + 1] == 208, "load")
            words = data[pos + 2 : pos + 2 + n]
            after = data[pos + 4 + n : pos + 4 + n + scan]
            mode = after[-6]
            prior = bytearray(words)
            prior[src] = words[(src + 4) % n]
            need(
                prior == prior[:4] * (n // 4) and words[src] != prior[src],
                "cannot recover original broadcast",
            )
            slots.append(
                frozenset(
                    k
                    for k, x in enumerate(prior)
                    if x != words[src]
                    and not (mode >= 128 and mode >> int(order[k // 4]) & 1)
                )
            )
            pos += n + 4 + 2 * scan
        spots.append(tuple(slots))
    need(pos == 8640 + 30720 and len(private) == 48, "pass length")
    return private, spots


def blind(order, spots):
    uncovered = []
    for members, trials in zip(ROLES, spots, strict=True):
        n = 4 * len(members)
        exposed = [set() for _ in range(n)]
        for src, usable in zip(order, trials, strict=True):
            exposed[src % n].update(usable)
        uncovered.append(
            [
                (src, k)
                for src, row in enumerate(exposed)
                for k in range(n)
                if k not in row
            ]
        )
    return uncovered


def check(result):
    base, spots = support()
    need(base == result["initial"]["index"], "initial schedule")
    original = blind(base, spots)
    need(sum(map(len, original)) == 192, "old visibility")
    bad = {k for group in original[6:] for k, _ in group}
    singleton = [i for i, k in enumerate(base) if k in bad and base.count(k) == 1]
    full = [i for i in range(48) if all(len(row[i]) == 32 for row in spots[6:])]
    need(bad.isdisjoint(base[i] for i in full), "double counted position")
    # Every bad command must move off at least one current index.
    # Each deficient singleton must occupy one different full position.
    # Those costs refer to disjoint positions in the original list.
    lower = len(bad) + len(singleton)
    need(
        result["lower_bound"]
        == {
            "deficient_codes": sorted(bad),
            "singleton_trials": singleton,
            "fully_exposing": full,
            "bound": lower,
        },
        "incorrect bound",
    )
    for name in ("solution", "greedy"):
        plan = result[name]
        sequence = plan["index"]
        need(
            len(sequence) == len(base)
            and all(type(k) is int for k in sequence)
            and Counter(sequence) == Counter(base),
            "address frequencies",
        )
        holes = blind(sequence, spots)
        edits = sum(a != b for a, b in zip(sequence, base, strict=True))
        need(edits == plan["edits"] and sum(map(len, holes)) == plan["blind"], "score")
        if name == "solution":
            need(not any(holes) and edits == lower, "unproved minimum")
            moved = {i for i, k in enumerate(base) if sequence[i] != k}
            need(
                bad <= {base[i] for i in moved}
                and len(moved.intersection(full)) >= len(singleton),
                "missing charge",
            )
    return lower


if __name__ == "__main__":
    print(
        "Minimum address changes",
        check(json.loads((HERE / "selection.json").read_bytes())),
    )
    print("Two repeated blocks and six small blocks. Simulated. HOLD")
