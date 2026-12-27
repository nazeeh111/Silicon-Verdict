"""Check minimum fixed-selector budgets with integer addition and no optimizer.

Run directly with python3 -IB. Positions are ordered by physical lane.
No CAD installation or project Python imports are needed.
"""

import csv
import hashlib
import itertools
import json
import zlib
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2] / "bench/carrytile/complement/records"
IDENTITY = "fd88c1a941ac4e05805320cb18b5b28707937f7e096f36199dc77daf34dc3234"
MASK = 2**32 - 1


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def table():
    raw = zlib.decompress((ROOT / "maxima.csv.z").read_bytes())
    check(hashlib.sha256(raw).hexdigest() == IDENTITY, "table")
    by_pair = defaultdict(dict)
    for r in csv.DictReader(raw.decode().splitlines()):
        row = 33 * int(r["family"]) + int(r["low_ones"])
        key = (row, int(r["initial_carry"]), r["corner"], r["group"], r["mode"])
        side = int(r["lane"])
        check(side not in by_pair[key], "duplicate endpoint")
        by_pair[key][side] = int(r["bits"]) if r["bits"] else None
    check(len(by_pair) == 4752, "count")
    out = defaultdict(list)
    for (i, c, _, _, _), d in by_pair.items():
        if d[0] is not None and d[1] is not None:
            out[i].append((c, d[0], d[1]))
    check(sum(map(len, out.values())) == 4536, "eligibility")
    return out


def mask(i):
    family, k = divmod(i, 33)
    return sum(
        1 << bit
        for bit in range(32)
        if bit < k or bit > k and (family == 2 or (family == 1 and bit % 2 == 1))
    )


def cost(i, select):
    """Lower bound for the all-position row, independent of the chosen words."""
    k = i % 33
    if select == 0:
        return 1
    mixed = select in (1, 2)
    if k < 8:
        # Is any single byte possible? Both carry values arrive, the sum
        # and both constant bypasses must be at least distance three.
        p = mask(i) & 255
        for q in range(256):
            results = (0, 255, (q + (q ^ p)) % 256, (q + (q ^ p) + 1) % 256)
            if min((q ^ b).bit_count() for b in results) < 3:
                continue
            low = {q >> x & 1 for x in range(k)}
            if len(low) == 1 and (not mixed or (q >> k & 1) not in low):
                return 1
    # For k>=8 a complete low byte cannot be constant. For the all-below
    # setting, a 2-bit column family with no complementary columns is
    # contained in one edge of the square. One coordinate would already
    # be constant across all low positions. Two cannot improve on one.
    return 2 if mixed else 3


def trials(i, units):
    p = mask(i)
    options = defaultdict(list)
    members = set()
    for select, word in units:
        check(
            type(select) is int
            and 0 <= select <= 3
            and type(word) is int
            and 0 <= word <= MASK,
            "unit",
        )
        for q in (word, MASK - word):
            check((select, q) not in members, "duplicate unit")
            members.add((select, q))
            a = p ^ q
            s = ((a + q) & MASK, (a + q + 1) & MASK)
            for value in (0, MASK, *s):
                check(
                    min(b.bit_count() for b in (q ^ value).to_bytes(4, "little")) >= 3,
                    "thin byte",
                )
            options[select].append((q, s))
    return options


def verify(doc):
    check(
        doc["schema"] == "sv-lane-bypass-cover-1"
        and doc["forecast"] == "a634d0c73821696c139d335c5834aff2f6689edc"
        and doc["inputs"] == IDENTITY
        and doc["physical"] is doc["approved"] is False
        and doc["decision"] == "HOLD"
        and doc["evidence"] == "integer_visibility_only",
        "scope",
    )
    chosen = table()
    result = {}
    for name in ("fitted", "portable"):
        rows = doc[name]
        check(len(rows) == 99, "missing row")
        summary = Counter()
        for i, units in enumerate(rows):
            opts = trials(i, units)
            k = i % 33
            tests = (
                chosen[i]
                if name == "fitted"
                else itertools.product(
                    (0, 1), range(min(k + 1, 32)), range(min(k + 1, 32))
                )
            )
            required = set()
            for c, x, y in tests:
                check(0 <= max(x, y) <= min(k, 31), "target")
                # Derive the unique inversion choice from the actual sums for
                # the two active positions, without using the row selector rule.
                sample = mask(i)
                after = (sample + 1 - c) & MASK
                setting = sum(
                    (((after >> j) & 1) ^ (1 - c)) << lane
                    for lane, j in enumerate((x, y))
                )
                required.add(setting)
                for q, s in opts[setting]:
                    if all(
                        (s[t] >> j & 1) == (t ^ (setting >> lane & 1))
                        and (s[t] >> j & 1) == ((q >> j & 1) ^ (c != t))
                        for lane, j in enumerate((x, y))
                        for t in (0, 1)
                    ):
                        break
                else:
                    raise ValueError(f"missing {name} witness row {i} at {c, x, y}")
                summary["ordered_checks"] += 1
            # A row without a nomination is still an instrument control.
            lower = {sel: 1 if name == "fitted" else cost(i, sel) for sel in required}
            if not lower:
                check(len(units) == 1, "unused label cost")
                summary["empty_rows"] += 1
            else:
                check(Counter(s for s, _ in units) == lower, "nonminimal allocation")
            summary["units"] += len(units)
            summary["commands"] += 16 * len(units)
        result[name] = dict(summary)
    return result


if __name__ == "__main__":
    record = json.loads((HERE / "records/schedules.json").read_bytes())
    print(json.dumps(verify(record), sort_keys=True, indent=2))
