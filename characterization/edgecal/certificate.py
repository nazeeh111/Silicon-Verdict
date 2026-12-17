"""Independent continuous-phase check. Only the standard library and published records."""

import argparse
import gzip
import json
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from fractions import Fraction as Q
from hashlib import sha256
from itertools import groupby, pairwise, product
from math import ceil, floor
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "records"
RECEIPT = ROOT / "certificate.json"
PIN = "9b39b88b93bd71dc338a3aabdee100a007bfa084cbd312b095e21ee4df7684be"
CHANNELS = ("pad", "clk")
TRAIN = ("d",)
RATES = (16, 32, 64)
DIRECTIONS = ("rise", "fall", "rise", "fall")


def require(ok, why):
    if not ok:
        raise ValueError(why)


def canonical(obj):
    return (json.dumps(obj, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()


def read(path):
    body = path.read_bytes()
    if path.suffix == ".gz":
        body = gzip.decompress(body)
    value = json.loads(body)
    require(body == canonical(value), "noncanonical JSON")
    return value, sha256(body).hexdigest()


def inventory():
    files = {}
    rows = {}
    for m, v, k in product(("four", "exchange4"), ("original", "draw0"), "abcd"):
        path = ROOT / f"{m}-{v}-{k}.json"
        data, files[path.name] = read(path)
        require(
            not data["physical"]
            and not data["approved"]
            and data["level"] == k
            and data["input"] == v
            and data["assignment"] == m,
            "source mismatch",
        )
        for q, ch in product(("base", "fine"), CHANNELS):
            record = data["settings"][q]["channels"][ch]
            if "veto" not in record:
                record["edges"] = [
                    dict(zip(range(19, 82), map(Q, values), strict=True))
                    for values in record["edges_fs"]
                ]
            rows[m, v, k, q, ch] = record
    require(
        len(rows) == 64 and sha256(canonical(files)).hexdigest() == PIN,
        "raw signals changed",
    )
    return rows


def band(edge, code):
    a = edge[code - 1] - edge[50]
    b = edge[code + 2] - edge[50]
    return min(a, b), max(a, b)


def offsets(rows):
    saved, pin = read(ROOT / "calibration.json")
    result = {}
    for ch in CHANNELS:
        result[ch] = {}
        for direction in ("rise", "fall"):
            rowset = [
                s["edges"][i]
                for (*_, level, q, channel), s in rows.items()
                for i in range(4)
                if channel == ch and level in TRAIN and DIRECTIONS[i] == direction
            ]
            require(len(rowset) == 16, "training split")
            lookup = {}
            for j in range(20, 80):
                values = [band(row, j) for row in rowset]
                lookup[j] = (
                    floor(min(a for a, b in values)) - 2000,
                    ceil(max(b for a, b in values)) + 2000,
                )
                require(
                    list(lookup[j]) == saved["offsets_fs"][ch][direction][str(j)],
                    "offset discrepancy",
                )
            result[ch][direction] = lookup
    return result, pin


def slack(edges, lookup):
    extra = 0
    for i, row in enumerate(edges):
        for j in range(20, 80):
            lo, hi = band(row, j)
            x, y = lookup[DIRECTIONS[i]][j]
            extra = max(extra, ceil(x + 2000 - lo), ceil(hi - (y - 2000)))
    return extra


def topology(edges, h):
    # Exactly [21,79) forces a central label. Each ambiguous half-open
    # band can have at most one sample at any phase if its width is <= h.
    return all(
        abs(e[79] - e[21]) >= h and abs(e[21] - e[19]) <= h and abs(e[81] - e[79]) <= h
        for e in edges
    )


def continuous(edges, table, h):
    """Partition only by mandatory-label membership on the two rising edges."""
    events = defaultdict(list)
    for i, edge in enumerate(edges[::2]):
        for j in range(21, 79):
            a, b = edge[j], edge[j + 1]
            # Any whole-lattice origin suffices, even outside the recorded span.
            for n in range(a // h, b // h + 1):
                x, y = max(0, a - n * h), min(h, b - n * h)
                if x >= y:
                    continue
                possible = [table[k] for k in range(j - 1, j + 2)]
                lo = n * h - max(v for u, v in possible)
                hi = n * h - min(u for u, v in possible)
                events[x].append((i, n, lo, hi, 1))
                events[y].append((i, n, lo, hi, -1))
    require(min(events) == 0 and max(events) == h, "lattice range")
    active = [{}, {}]
    values = []
    for t, batch in sorted(events.items()):
        for i, n, a, b, sign in sorted(batch, key=lambda r: r[-1]):
            slots = active[i]
            if sign == -1:
                require(slots.pop(n) == (a, b), "unmatched support interval")
            else:
                require(n not in slots, "duplicate sample")
                slots[n] = (a, b)
        if t == h:
            require(not any(active), "unclosed sweep")
            break
        first, second = active
        require(first and second, "uncovered phase")
        low = (
            max(x for x, y in second.values())
            - min(y for x, y in first.values())
            - 2000
        )
        high = (
            min(y for x, y in second.values())
            - max(x for x, y in first.values())
            + 2000
        )
        require(low <= edges[2][50] - edges[0][50] <= high, "nonconservative sweep")
        values.append((low, high))
    return [min(x for x, y in values), max(y for x, y in values)], len(values)


def possible(t, edges):
    """Check a reported bin at an actual sample time, including ties."""
    if t < edges[0][19] or t > edges[3][19]:
        return (19, 19)
    for i, row in enumerate(edges):
        if min(row[19], row[81]) <= t <= max(row[19], row[81]):
            times = tuple(row.values())
            voltage = (
                81 - bisect_left(times[::-1], t)
                if i % 2
                else 18 + bisect_right(times, t)
            )
            return max(19, voltage - 1), min(80, voltage + 1)
    if edges[1][19] < t < edges[2][19]:
        return (19, 19)
    return (80, 80)


def check_extreme(item, lookup, h, point, side, target):
    shift = Q(point["phase_fs"])
    first = Q(item["start_fs"]) + shift
    bins = point["bins"]
    require(
        0 <= shift < h and len(bins) == 1 + (Q(item["stop_fs"]) - first) // h,
        "inconsistent record length",
    )
    for i, value in enumerate(bins):
        a, b = possible(first + i * h, item["edges"])
        require(type(value) is int and a <= value <= b, "infeasible voltage label")
    groups = [
        (k, list(g))
        for k, g in groupby(enumerate(bins), lambda v: v[1] if v[1] in (19, 80) else 0)
    ]
    require([k for k, g in groups] == [19, 0, 80, 0, 19, 0, 80, 0, 19], "edge count")
    anchors = []
    for k, (_, samples) in enumerate(groups[1::2]):
        table = lookup[DIRECTIONS[k]]
        a = max(i * h - table[j][1] for i, j in samples)
        b = min(i * h - table[j][0] for i, j in samples)
        require(a <= item["edges"][k][50] - first <= b, "incorrect crossing enclosure")
        anchors.append([a, b])
    require(anchors == point["crossings_fs"], "edge replay")
    a, _, c, _ = anchors
    result = [c[0] - a[1] - 2000, c[1] - a[0] + 2000]
    require(
        point["period_fs"] == result and result[side] == target, "unattained endpoint"
    )


def verify_case(item, lookup, rate, published):
    if "veto" in item:
        require(published["status"] == "shape", "missing shape veto")
        return 0
    h = 1000000 // rate
    e = item["edges"]
    margin = slack(e, lookup)
    require(published["needed_fs"] == margin, "wrong needed margin")
    if margin > 2000:
        require(published["status"] == "outside_calibration", "unsupported calibration")
        return 0
    first, last = Q(item["start_fs"]), Q(item["stop_fs"])
    plateaus = [
        e[0][19] - first,
        e[1][81] - e[0][81],
        e[2][19] - e[1][19],
        e[3][81] - e[2][81],
        last - e[3][19],
    ]
    if min(plateaus) <= h:
        require(published["status"] == "plateau_too_short", "plateau veto")
        return 0
    if not topology(e, h):
        require(published["status"] == "unresolved", "topology veto")
        return 0
    width = max(b - a for values in lookup.values() for a, b in values.values())
    require(
        all(b[50] - a[50] > 2 * width for a, b in pairwise(e)),
        "insufficient edge separation for independent proof",
    )
    pair, segments = continuous(e, lookup["rise"], h)
    radius = max(abs(item["target_fs"] - x) for x in pair)
    require(
        published["period_fs"] == pair
        and published["max_error_fs"] == radius
        and published["status"] == ("pass" if radius <= 25000 else "wide"),
        "bound mismatch",
    )
    for i, value in enumerate(pair):
        check_extreme(item, lookup, h, published["extremes"][i], i, value)
    return segments


def certify():
    rows = inventory()
    tables, pin = offsets(rows)
    results, digest = read(ROOT / "study.json.gz")
    require(
        results["input"] == PIN
        and results["calibration"] == pin
        and not results["physical"]
        and not results["approved"]
        and not results["reader_qualified"],
        "study identity",
    )
    checks = {}
    counts = Counter()
    for (m, v, k, q, ch), row in rows.items():
        if k == "d":
            continue
        for rate in RATES:
            key = f"{m}/{v}/{k}/{q}/{ch}/{rate}"
            data = results["details"][key]
            checks[key] = verify_case(row, tables[ch], rate, data)
            counts[data["status"]] += 1
    require(
        len(checks) == 144 and checks.keys() == results["details"].keys(),
        "test coverage",
    )
    return {
        "physical": False,
        "approved": False,
        "schema": "sv-guard-audit-1",
        "study": digest,
        "total": len(checks),
        "counts": dict(counts),
        "extremal_label_sequences": 2 * sum(v > 0 for v in checks.values()),
        "rise_phase_intervals": sum(checks.values()),
        "intervals_by_case": checks,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    result = certify()
    raw = canonical(result)
    if args.record:
        with RECEIPT.open("xb") as file:
            file.write(raw)
    require(RECEIPT.read_bytes() == raw, "second reader changed")
    print({k: v for k, v in result.items() if k != "intervals_by_case"})
