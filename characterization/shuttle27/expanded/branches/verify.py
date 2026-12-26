"""Verify the loss limits from the two drawings. Python standard library only."""

import csv
import json
from collections import Counter
from hashlib import sha256
from itertools import combinations, permutations, product
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PREVIOUS = (420, 484, 544, 608, 672, 736, 291, 355)
REF = "9a4b4d81ef510f3d9843a7f4f8c7cf2c114421ae"
PLAN = "442f35b84adc77642839a1af40cd6948db844c829a80cf5e9dc6c7fe9beb106b"
DISPLAY = "705ccaaa74e3274c0c007fbf7cbb209cd9853b788ccc279ede2dc57979e320d7"


def check(ok, label):
    if not ok:
        raise ValueError(label)


def read(name, pin):
    body = (ROOT / name).read_bytes()
    check(sha256(body).hexdigest() == pin, "wrong input: " + name)
    return body.decode("utf-8")


def decode(file, pin):
    positions = {}
    for row in csv.DictReader(read(file, pin).splitlines()):
        x, y, w, h = map(int, row.values())
        side = x > 2700000
        c, dx = divmod(x - 490080 - 86400 * side, 217440)
        band, u = divmod(y - 451140, 396900)
        check(
            not dx and u in (0, 238140) and (w, h) == (202080, 154980), "tile geometry"
        )
        point = (c, 27 - 2 * band - int(u != 0))
        check(point not in positions and side == (c >= 10), "repeated or misplaced")
        positions[point] = None
    # Enumerate logical addresses and translate them back to physical cells.
    for addr in range(1024):
        m, k = divmod(addr, 32)
        if m >= 28 or m in (2, 5, 10, 12) or k >= 20:
            continue
        x = 9 - k // 2 if m % 4 < 2 else 10 + k // 2
        y = 14 + 2 * (m // 4) + k % 2 if m % 2 else 13 - 2 * (m // 4) - k % 2
        if (x, y) in positions:
            check(positions[x, y] is None, "alias")
            positions[x, y] = addr
    check(None not in positions.values() and len(positions) == 178, "unusable")
    return positions


def fits(points, w, h):
    singles = {}
    mirrors = {}
    for (x, y), code in points.items():
        start = y if h == 1 else y - 1 + (y % 2)
        sign = 1 if x < 10 else -1
        rect = {(x + sign * j, start + k) for j in range(w) for k in range(h)}
        if any((c >= 10) != (x >= 10) for c, _ in rect) or not rect <= points.keys():
            continue
        singles[code] = frozenset(points[p] for p in rect)
    for a, cells in singles.items():
        if a // 32 % 4 < 2 and a + 64 in singles:
            mirrors[a] = cells | singles[a + 64]
            check(len(mirrors[a]) == 2 * w * h, "overlap")
    return len(set(singles.values())), mirrors


def dual(mapping, pairs, block):
    # Packing proves survivability. A transversal of equal size proves tightness.
    check(all(a + 64 == b and a in mapping for a, b in pairs), "illegal anchor")
    used = [mapping[a] for a, _ in pairs]
    check(all(not x & y for x, y in combinations(used, 2)), "packing")
    check(
        len(used) == len(block) == len(set(block))
        and set(block) <= set().union(*used)
        and all(z & set(block) for z in mapping.values()),
        "unblocked square or repeated loss",
    )
    return len(block)


def contribution(k, a):
    # 80 bits carry the eight ten-bit codes in role order. The upper
    # digits measure branch, address and individual address-bit changes.
    b = a + 64
    x, y = PREVIOUS[2 * k : 2 * k + 2]
    changes = (a != x) + (b != y)
    flips = sum(
        i != j for i, j in zip(f"{a:010b}{b:010b}", f"{x:010b}{y:010b}", strict=True)
    )
    score = ((a // 32 != x // 32) * 9 + changes) * 81 + flips
    return (score << 80) + (((a << 10) + b) << (20 * (3 - k)))


def unpack(value):
    addresses = [(value >> (10 * k)) & 1023 for k in reversed(range(8))]
    moves, bits = divmod(value >> 80, 81)
    groups, changed = divmod(moves, 9)
    return groups, changed, bits, addresses


def audit(doc):
    read("plan.md", PLAN)
    display = json.loads(read("snapshot.json", DISPLAY))
    check(
        doc["revision"] == REF and doc["plan"] == PLAN and doc["display"] == DISPLAY,
        "identity",
    )
    for source in (display, doc):
        check(
            source["decision"] == "HOLD"
            and all(
                source[k] is False
                for k in ("submitted", "physical", "assigned", "approved")
            ),
            "claims",
        )
    old = decode("../relocation/free.csv", display["previous_free_sha256"])
    active = decode("free.csv", display["free_sha256"])
    check(
        doc["lost"] == sorted(set(old.values()) - set(active.values()))
        and doc["opened"] == sorted(set(active.values()) - set(old.values())),
        "swap",
    )
    counts = {}
    for w, h in ((1, 1), (1, 2), (2, 2)):
        counts[f"{w}x{h}"], stock = fits(active, w, h)
        check(stock == fits(old, w, h)[1], "lost mirrored option")
    check(counts == doc["footprints"], "incorrect counts")
    singles = fits(active, 1, 1)[1]
    large = fits(active, 2, 2)[1]
    branches = sorted({k // 32 for k in singles})
    check(set(map(str, branches)) == set(doc["proofs"]), "omitted branch")
    bounds = {}
    for k in branches:
        proof = doc["proofs"][str(k)]
        bounds[k] = dual(
            {a: v for a, v in large.items() if a // 32 == k},
            proof["disjoint_pairs"],
            proof["remove"],
        )
    joint = [doc["proofs"][str(k)] for k in (9, 21)]
    movable = dual(
        large,
        [pair for x in joint for pair in x["disjoint_pairs"]],
        [site for x in joint for site in x["remove"]],
    )
    check(doc["movable_minimum_loss"] == movable, "unrestricted optimum")
    # Enumerate all surviving square choices. Holding one pair fixed,
    # further losses can spoil at most one disjoint singleton pair apiece.
    for a, area in large.items():
        available = Counter(
            k // 32
            for k, v in singles.items()
            if k // 32 != a // 32 and area.isdisjoint(v)
        )
        check(
            sum(sorted(available.values())[:-2]) >= movable, "unrestricted lower bound"
        )
    baseline = tuple(a // 32 for a in PREVIOUS[::2])
    check(list(PREVIOUS) == doc["previous_addresses"], "previous addresses")
    complete = 0
    hist = Counter()
    scores = []
    costs = [
        {a: contribution(i, a) for a in (large if i == 3 else singles)}
        for i in range(4)
    ]
    for row, keys in zip(doc["assignments"], permutations(branches, 4), strict=True):
        check(row["left"] == list(keys), "branch order")
        best = None
        floor = None
        n = 0
        for a, area in large.items():
            if a // 32 != keys[-1]:
                continue
            options = [
                [
                    costs[i][x]
                    for x, t in singles.items()
                    if x // 32 == b and not area & t
                ]
                for i, b in enumerate(keys[:3])
            ]
            least = min(map(len, options))
            floor = least if floor is None else min(floor, least)
            if least == 0:
                continue
            u, v, w = options
            n += len(u) * len(v) * len(w)
            # All four roles have distinct mux pairs. An option product
            # therefore counts each legal ordered placement exactly once.
            small = min(x + y + z for x, y, z in product(u, v, w))
            value = small + costs[3][a]
            best = value if best is None else min(best, value)
        b = bounds[keys[-1]]
        check(
            n == row["choices"]
            and b == row["blocking_count"]
            and bool(n) == bool(b)
            and floor == row["remaining_min"]
            and (b == 0 or b <= floor),
            "conditional survival",
        )
        if n:
            check(unpack(best)[3] == row["closest"], "suboptimal label edits")
            scores.append((-b, best))
        if keys == baseline:
            check(
                doc["previous_branches"] == row
                and best is not None
                and best >> 80 == 0,
                "prior",
            )
        hist[str(b)] += 1
        complete += n
    a, b = min(scores)
    groups, changes, bits, addresses = unpack(b)
    check(
        doc["maximin"]
        == {
            "blocking_count": -a,
            "moved_pairs": groups,
            "changed_addresses": changes,
            "flipped_address_bits": bits,
            "selected": addresses,
            "left": [x // 32 for x in addresses[::2]],
        },
        "nonoptimal assignment",
    )
    check(dict(hist) == doc["blocking_histogram"], "histogram")
    small = sum(
        len({a // 32 for a in triple}) == 3 for triple in combinations(singles, 3)
    )
    check(
        small == doc["mirrored_counts"]["six_anchors"]
        and complete == 6 * doc["mirrored_counts"]["combined_anchors"],
        "anchor total",
    )
    return complete, addresses


if __name__ == "__main__":
    total, panel = audit(json.loads((ROOT / "result.json").read_bytes()))
    print(total, "ordered placements. Preferred selectors", panel, "HOLD.")
