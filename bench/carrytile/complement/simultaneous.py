"""Find a common input for the two nominated lanes on each branch.

Guided schedules use previously published endpoints. The portable schedule
uses no timing or layout data. All results concern logical visibility.
"""

import csv
import hashlib
import json
import zlib
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

M = (1 << 32) - 1
ROOT = Path(__file__).resolve().parent


def need(ok, why):
    if not ok:
        raise ValueError(why)


def blocks():
    blob = zlib.decompress((ROOT / "records/maxima.csv.z").read_bytes())
    s = json.loads((ROOT / "records/results.json").read_bytes())
    need(hashlib.sha256(blob).hexdigest() == s["maxima_sha256"], "missing table")
    entries = list(csv.DictReader(blob.decode().splitlines()))
    x = defaultdict(dict)
    for v in entries:
        i = 33 * int(v["family"]) + int(v["low_ones"])
        code = (v["group"], v["mode"], v["corner"], i, int(v["initial_carry"]))
        side = int(v["lane"])
        hits = [int(j) for j in v["bits"].split()]
        need(
            side in (0, 1) and side not in x[code] and len(hits) <= 1,
            "no aliasing or ties",
        )
        x[code][side] = hits[0] if hits else None
    need(len(x) == 4752 and len(entries) == 9504, "expected rows")
    out = {}
    for key, lanes in x.items():
        bits = lanes[0], lanes[1]
        need(
            all(j is None or 0 <= j <= min(31, key[3] % 33) for j in bits),
            "inactive bit",
        )
        out[key] = bits
    return out


def obligations(k, comparison):
    """Copy needs equal bits. Addition needs unequal bits only across the stop."""
    needs = set()
    for x, y in comparison:
        if x is None or y is None:
            continue
        if x > y:
            x, y = y, x
        if x != y:
            needs.add((x, y, 0))
            if y == k:
                needs.add((x, y, 1))
    return tuple(sorted(needs))


@lru_cache(None)
def edges(p, carry, floor):
    values = []
    for q in range(256):
        l = (p ^ q) + q + carry[0]
        h = (p ^ q) + q + carry[1]
        if (
            min(
                q.bit_count(),
                8 - q.bit_count(),
                (q ^ (l & 255)).bit_count(),
                (q ^ (h & 255)).bit_count(),
            )
            >= floor
        ):
            values.append((q, (l >> 8, h >> 8)))
    return values


@lru_cache(None)
def project(p, mask, floor):
    """Keep the least word for each pair of carries and targeted bit pattern."""
    states = {((0, 1), 0): 0}
    for shift in (0, 8, 16, 24):
        new = {}
        for (carry, _), old in states.items():
            for q, cn in edges((p >> shift) & 255, carry, floor):
                value = old + (q << shift)
                key = cn, value & mask
                if value < new.get(key, 1 << 32):
                    new[key] = value
        states = new
    return tuple(sorted(states.values()))


def coverage(q, target):
    return sum(
        1 << j for j, (x, y, t) in enumerate(target) if ((q >> x) ^ (q >> y)) & 1 == t
    )


def exact(p, k, pairs, floor):
    """Try increasingly large unions of target masks, to a limit of four."""
    cond = obligations(k, pairs)
    mask = sum(1 << z for z in {pos for x, y, _ in cond for pos in (x, y)})
    full = (1 << len(cond)) - 1
    words = project(p, mask, floor)
    seen = {}
    for q in words:
        hit = coverage(q, cond)
        if hit == full:
            return [q]
        seen.setdefault(hit, q)
    if not seen:
        return None
    front = {0: ()}
    for _ in range(4):
        new = {}
        for prefix, trace in front.items():
            for f, v in seen.items():
                key = prefix | f
                value = (*trace, v)
                if key == full:
                    return list(value)
                if key != prefix and value < new.get(key, (1 << 32,)):
                    new[key] = value
        front = new
    return []


def visible(p, qs, x, y):
    if x is None or y is None:
        return "absent"
    # For changing bits, complementing the preload flips both contrasts.
    # It suffices that one representative has the required bit relation.
    relations = {((q >> x) ^ (q >> y)) & 1 for q in qs}
    low = (p ^ (p + 1)) >> 1
    # The mask of low propagating bits excludes the first stop bit.
    need((1 << max(x, y)) <= min(M, low << 1 | 1), "inactive bit")
    opposite = ((low >> x) ^ (low >> y)) & 1
    return ("sum" if opposite in relations else "no_sum") + (
        "_copy" if 0 in relations else "_no_copy"
    )


def check_word(p, q):
    return min(
        (((q ^ u) >> j) & 255).bit_count()
        for u in (0, M, (p ^ q) + q, (p ^ q) + q + 1)
        for j in range(0, 32, 8)
    )


W3 = (0, 3, 5, 6)
W4 = (0, 1, 6, 10, 13)


def words(columns, n):
    return tuple(
        sum((v >> i & 1) << j for j, v in enumerate(columns)) for i in range(n)
    )


@lru_cache(None)
def choices(h, m, floor):
    # This includes either incoming carry for any byte above the stop.
    p = (h & ~((2 << m) - 1)) | ((1 << m) - 1) if m >= 0 else h
    return frozenset(
        q
        for q in range(256)
        if (m < 0 or not (q >> m & 1))
        and min(q.bit_count(), 8 - q.bit_count()) >= floor
        and min((q ^ ((q + (p ^ q) + t) & 255)).bit_count() for t in (0, 1)) >= floor
    )


@lru_cache(None)
def trial(h, m, codes, n, floor):
    pool = choices(h, m, floor)
    if not pool:
        return None
    order = tuple(range(8)) if m < 0 else (m, *range(m), *range(m + 1, 8))
    masks = [sum(1 << pos for pos in order[: s + 1]) for s in range(8)]
    allowed = [{word & mask for word in pool} for mask in masks]
    picks = [[0] if j == m else [x for x in codes if x != 0 or j > m] for j in order]

    def next_step(qs, d):
        if d == 8:
            return qs
        k = order[d]
        ok = allowed[d]
        for x in picks[d]:
            vs = tuple(q | ((x >> i & 1) << k) for i, q in enumerate(qs))
            if all(z in ok for z in vs):
                done = next_step(vs, d + 1)
                if done:
                    return done
        return None

    return next_step((0,) * n, 0)


def universal(f, k):
    """All changing sum pairs and all 32-bit bypass pairs on each row."""
    h = (0, 170, 255)[f]
    if k == 32:
        return [q * 0x01010101 for q in words((0, 0, 3, 3, 5, 5, 6, 6), 3)]
    b, r = divmod(k, 8)
    for n, codes in [(3, W3), (4, W4)]:
        if b and n == 3:
            continue
        mid = trial(h, r, codes, n, 3)
        top = trial(h, -1, codes, n, 3)
        if not mid or not top:
            continue
        bot = words((1, 1, 6, 6, 10, 10, 13, 13), 4) if b else [0] * n
        return [
            sum(
                (bot[t] if j < b else mid[t] if j == b else top[t]) << (8 * j)
                for j in range(4)
            )
            for t in range(n)
        ]
    raise ValueError("missing universal witness")


def guided(p, k, targets):
    q = exact(p, k, targets, 3)
    need(q, "no solution with four pairs")
    # Strengthen the byte floor only at the same minimum pair count.
    tight = exact(p, k, targets, 4)
    if tight and len(tight) == len(q):
        q = tight
    return q


def assess(data, menus):
    items = {}
    for name, bank in menus.items():
        tally = defaultdict(Counter)
        records = []
        for (g, mode, corner, i, carry), pair in data.items():
            x, y = pair
            q = bank[i]
            p = propagate(i)
            outcome = visible(p, q, x, y)
            tally[g][outcome] += 1
            if outcome not in ("sum_copy", "absent"):
                records.append([g, mode, corner, i, carry, x, y, outcome])
        items[name] = {
            "pair_count": sum(map(len, bank)),
            "transactions_per_layout": 16 * sum(map(len, bank)),
            "distribution": {
                str(size): sum(len(row) == size for row in bank)
                for size in (1, 2, 3, 4)
            },
            "counts": {k: dict(v) for k, v in tally.items()},
            "missing_sha256": hashlib.sha256(encode(sorted(records))).hexdigest(),
            "floor_four_rows": sum(
                min(check_word(propagate(i), q) for q in words) == 4
                for i, words in enumerate(bank)
            ),
        }
    return items


def propagate(i):
    f, k = divmod(i, 33)
    return ((1 << k) - 1) | ((0, 0xAAAAAAAA, M)[f] & ~((2 << k) - 1))


def encode(doc):
    return (json.dumps(doc, sort_keys=True, separators=(",", ":")) + "\n").encode()


def compute():
    data = blocks()
    old = (ROOT / "operands.json").read_bytes()
    need(
        hashlib.sha256(old).hexdigest()
        == "9a03fd8880455e62075629392888bca04a662c7bdab8abe97a7471a7b198c462",
        "earlier stimuli",
    )
    registry = json.loads(old)["rows"]
    menus = {
        "original": [[r["q"]] for r in registry],
        "six": [],
        "eight": [],
        "universal": [],
    }
    for i, item in enumerate(registry):
        p = propagate(i)
        need(p == item["p"], "propagate word")
        for label in ("six", "eight"):
            pairs = [
                pair
                for key, pair in data.items()
                if key[3] == i and (key[0] == "six" or label == "eight")
            ]
            menus[label].append(guided(p, i % 33, pairs))
        menus["universal"].append(universal(*divmod(i, 33)))
        for bank in menus.values():
            need(all(check_word(p, q) >= 3 for q in bank[i]), "low contrast byte")
    summary = assess(data, menus)
    return {
        "schema": "sv-simultaneous-targets-1",
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "posthoc": True,
        "new_gate_simulation": False,
        "old_results": "d90d2f1cdb59d6fb8280000895f49a2ef9de60c6",
        "coverage": summary,
        "representatives": menus,
    }


if __name__ == "__main__":
    table = compute()
    raw = encode(table)
    path = ROOT / "records/simultaneous.json"
    need(path.read_bytes() == raw, "different schedule")
    print(json.dumps(table["coverage"], indent=2))
    print("HOLD. Logical operand design only.", hashlib.sha256(raw).hexdigest())
