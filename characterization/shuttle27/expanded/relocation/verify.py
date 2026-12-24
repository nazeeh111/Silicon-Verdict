"""Read the raw coordinate list and verify loss certificates without importing the placer.

This reader works in reflected row and column pairs. Each set element on the
left denotes two sites, one per half. Either physical deletion spoils that pair.
"""

import csv
import json
from collections import Counter
from hashlib import sha256
from itertools import combinations
from pathlib import Path

BASE = Path(__file__).resolve().parent
FREE = "dd1d792a326695fb345a881dfd09103c60548f6c6263c89cdaa3dfb040ddbc16"
REPORT = "387af07ca57242a8636da878dc688cccd264becdfb65d0bd48af5adfc26cd3d8"
SHAPES = {"1x1": (1, 1), "1x2": (1, 2), "2x2": (2, 2)}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def points():
    text = (BASE / "free.csv").read_bytes()
    require(sha256(text).hexdigest() == FREE, "coordinate digest")
    sites = set()
    for r in csv.DictReader(text.decode("ascii").splitlines()):
        x, y, w, h = map(int, r.values())
        right = x >= 2700000
        column, dx = divmod(x - 490080 - right * 86400, 217440)
        group, dy = divmod(y - 451140, 396900)
        require(
            dx == 0 and dy in (0, 238140) and (w, h) == (202080, 154980),
            "off-grid coordinates",
        )
        p = column, 27 - 2 * group - int(bool(dy))
        require(
            0 <= column < 20 and 0 <= p[1] < 28 and p[0] // 10 == int(right), "off grid"
        )
        sites.add(p)
    require(len(sites) == 178, "wrong population")
    return sites


def placements(sites):
    # Invert the address mapping from the mux and its 20 local blocks.
    logical = {}
    for mux in range(28):
        if mux in (2, 5, 10, 12):
            continue
        band, side = divmod(mux, 4)
        for slot in range(20):
            x = 10 + slot // 2 if side >= 2 else 9 - slot // 2
            y = 14 + 2 * band + slot % 2 if side % 2 else 13 - 2 * band - slot % 2
            logical[x, y] = 32 * mux + slot
    require(len(logical) == 480 and sites <= logical.keys(), "inaccessible site")
    tables = {key: {} for key in SHAPES}
    for x, y in sites:
        if x >= 10 or (19 - x, y) not in sites:
            continue
        for key, (w, h) in SHAPES.items():
            if x + w > 10:
                continue
            # A vertical pair in grid coordinates occupies rows 1+2j and 2+2j.
            start = y if h == 1 else 2 * ((y - 1) // 2) + 1
            rect = frozenset(
                (c, r)
                for i in range(w)
                for c in (x + i, 19 - x - i)
                for r in range(start, start + h)
            )
            if rect <= sites:
                a, b = logical[x, y], logical[19 - x, y]
                require(a + 64 == b, "mirror address")
                tables[key][a] = rect
    return tables


def selected(rows, sites):
    require(
        all(
            isinstance(r, list) and len(r) == 2 and all(type(v) is int for v in r)
            for r in rows
        ),
        "malformed loss",
    )
    result = set(map(tuple, rows))
    require(result <= sites and len(result) == len(rows), "unknown or repeated site")
    return result


def bucket_map(singles, occupied=frozenset(), omit=-1):
    return Counter(
        addr // 32
        for addr, rect in singles.items()
        if addr // 32 != omit and not rect & occupied
    )


def lower_bound(slots):
    """To have no triple, leave at most two branch pairs. Deletions cannot overlap."""
    return sum(slots.values()) - sum(v for _, v in slots.most_common(2))


def verify(doc):
    sites = points()
    tables = placements(sites)
    require(
        doc["free"] == FREE
        and doc["decision"] == "HOLD"
        and all(
            doc[k] is False for k in ("physical", "assigned", "submitted", "approved")
        ),
        "wrong claim",
    )
    for key, available in tables.items():
        boxes = set(available.values())
        cert = doc["bounds"][key]
        loss = selected(cert["blocking"], sites)
        packing = [
            frozenset(selected(sites_list, sites)) for sites_list in cert["disjoint"]
        ]
        require(len(loss) == cert["minimum_loss"] == len(packing) > 0, "dual size")
        require(
            all(rect in boxes for rect in packing)
            and all(not (a & b) for a, b in combinations(packing, 2)),
            "not disjoint legal pairs",
        )
        require(all(loss & rect for rect in boxes), "surviving placement")
        require(
            len(available) == doc["counts"][key]["mirrored_anchors"]
            and len(boxes) == doc["counts"][key]["mirrored_pairs"],
            "mirror count",
        )
    singles, squares = tables["1x1"], tables["2x2"]
    six = doc["bounds"]["six"]
    occupied = selected(six["blocking"], sites)
    caps = bucket_map(singles)
    require(
        len(occupied) == lower_bound(caps) == six["minimum_loss"]
        and len(bucket_map(singles, occupied)) < 3
        and {str(k): v for k, v in caps.items()} == six["capacity"],
        "six-block bound",
    )
    mixed = doc["bounds"]["eight"]
    loss = selected(mixed["blocking"], sites)
    limit = doc["bounds"]["2x2"]["minimum_loss"]
    require(
        limit == mixed["minimum_loss"] == len(loss)
        and all(loss & x for x in squares.values()),
        "mixed blocking",
    )
    # For each possible surviving square assignment, deletion of its own
    # eight sites is excluded. Other disjoint singleton pairs cost one each.
    cuts = Counter()
    for addr, rect in squares.items():
        residual = bucket_map(singles, rect, addr // 32)
        needed = lower_bound(residual)
        require(needed >= limit, "mixed packing not justified")
        cuts[str(needed)] += 1
    require(dict(cuts) == mixed["square_conditional_losses"], "mixed costs")
    # A literal count of occupancy and mux collisions.
    triples = combined = 0
    for a, b, c in combinations(singles, 3):
        branches = {a // 32, b // 32, c // 32}
        if len(branches) != 3:
            continue
        triples += 1
        used = singles[a] | singles[b] | singles[c]
        combined += sum(
            addr // 32 not in branches and used.isdisjoint(rect)
            for addr, rect in squares.items()
        )
    require(
        triples == doc["mirrors"]["six_anchors"]
        and combined == doc["mirrors"]["combined_anchors"],
        "configurations",
    )
    addresses = doc["panel"]
    require(
        len(addresses) == 8 and len({a // 32 for a in addresses}) == 8, "reused mux"
    )
    used = set()
    for i in range(0, 8, 2):
        a, b = addresses[i : i + 2]
        require(a + 64 == b, "non-reflected witness")
        rect = (singles if i < 6 else squares)[a]
        require(not used & rect, "collision")
        used.update(rect)
    require(len(used) == 14 and 417 not in singles, "original placement not blocked")
    return {k: doc["bounds"][k]["minimum_loss"] for k in (*SHAPES, "six", "eight")}


if __name__ == "__main__":
    report = (BASE / "certificate.json").read_bytes()
    require(sha256(report).hexdigest() == REPORT, "certificate digest")
    print(verify(json.loads(report)))
