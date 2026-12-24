"""Exact first-deviation cost of a common three-operand slow prefix.

A screen is reset between trials. Until the first arithmetic mismatch,
each lane starts the next edge at the common healthy value. All modeled
inputs and controls must satisfy that boundary at every arithmetic edge.
No failed hardware check can be ignored. This is an offline design study.
"""

import argparse
import json
from collections import Counter, defaultdict
from functools import cache
from itertools import permutations, product
from pathlib import Path

from .....check import formatted, need, sha
from .. import fixed, sequence, synthesis
from . import panel

HERE = Path(__file__).resolve().parent
DEMANDS = ((2, 0, 138), (0, 0, 218), (0, 0, 1))
UNITS = ("classes", "labels")
X = range(65536)


def advance(x):
    # Repeat the same A. Only the prior arithmetic byte advances.
    return x % 256 + 256 * ((21 * (x % 256) + 25 * (x // 256)) % 256)


def masks():
    rows = []
    items = defaultdict(lambda: [0, 0])
    labels = []
    nonzero = bytes([0] + [1] * 255)
    for i, (path, n, _) in enumerate(fixed.FOLDERS):
        data = fixed.data(i)
        rows.append(data)
        source = json.loads((path / "index.json").read_bytes())
        weights = Counter(
            tuple(row[2:10])
            for k, row in enumerate(source["rows"])
            if i >= 2 or k != 42
        )
        need(len(weights) == n == len(data), "columns and labels")
        labels.append(list(weights.values()))
        gold = data[0][0]
        need(
            all(col == gold for col in data[0])
            and all(gold[x] == advance(x) // 256 for x in X),
            "reference arithmetic",
        )
        value = int.from_bytes(gold, "little")

        # One bit per input, in the low bit of each of 65,536 bytes.
        @cache
        def different(col, value=value):
            bits = int.from_bytes(col, "little") ^ value
            return int.from_bytes(
                bits.to_bytes(65536, "little").translate(nonzero), "little"
            )

        for row, multiple in zip(data, weights.values(), strict=True):
            bad = 0
            for col in row:
                bad |= different(col)
            profile = items[bad.to_bytes(65536, "little")]
            profile[0] += 1
            profile[1] += multiple
    need([sum(w) for w in labels] == [862, 862, 742, 704], "population")
    # The three specific full-domain witnesses certify one required
    # operand in each group, regardless of the starting Q or edge count.
    groups = fixed.requirements(rows, DEMANDS)
    need(
        all(groups)
        and not any(
            a & b
            for a, b in zip(groups, [groups[1], groups[2], groups[0]], strict=True)
        ),
        "lower packing",
    )
    return rows, labels, groups, items


def questions(profiles, groups):
    bits = [int.from_bytes(bytes(row), "little") for row in zip(*profiles, strict=True)]
    options = []
    for x in X:
        y = advance(x)
        b = bits[x] | bits[y]
        options.append((bits[x], b, b | bits[advance(y)]))
    # Replace a question only by one in the same mandatory set, and
    # only if it detects a superset at each of the three prefixes.
    records = []
    remaining = []
    for group in groups:
        choices = {}
        for x, d in enumerate(options):
            if (group >> (x % 128)) & 1:
                choices.setdefault(d, x)
        ranked = sorted(choices, key=lambda d: -sum(x.bit_count() for x in d))
        keep = []
        for u, v, w in ranked:
            if not any(u & ~a == 0 and v & ~b == 0 and w & ~c == 0 for a, b, c in keep):
                keep.append((u, v, w))
        kept = sorted(choices[r] for r in keep)
        remaining.append(kept)
        records.append(
            {
                "residues": [j for j in range(128) if group >> j & 1],
                "addresses": group.bit_count() * 512,
                "distinct": len(choices),
                "undominated": len(keep),
            }
        )
    return options, remaining, records


def costs(profiles, all_bits):
    # Weighted counts for both denominators from one shared state.
    def planes(k):
        weights = [pair[k] for pair in profiles.values()]
        return [
            sum(1 << (8 * i) for i, w in enumerate(weights) if (w >> j) & 1)
            for j in range(max(weights).bit_length())
        ]

    c, l = map(planes, (0, 1))

    @cache
    def cost(mask):
        failed = all_bits ^ mask
        return (
            sum((failed & row).bit_count() << j for j, row in enumerate(c)),
            sum((failed & row).bit_count() << j for j, row in enumerate(l)),
        )

    return cost


def search(options, groups, profiles):
    # A clean history fixes the entire order. For an order x,y,z, its
    # total cost is the sum of survivors before each of the nine probes.
    all_bits = sum(1 << (8 * i) for i in range(len(profiles)))
    active = all_bits ^ 1
    need(next(iter(profiles)) == bytes(65536), "healthy class order")
    cost = costs(profiles, all_bits)

    @cache
    def term(done, x):
        a, b, c = options[x]
        s, t = cost(done)
        u, v = cost(done | a)
        y, z = cost(done | b)
        return (s + u + y, t + v + z, done | c)

    best = [None, None]
    n = 0
    for block in product(*groups):
        if options[block[0]][2] | options[block[1]][2] | options[block[2]][2] != active:
            continue
        n += 1
        for x, y, z in permutations(block):
            a, b, seen = term(0, x)
            c, d, seen = term(seen, y)
            e, f, seen = term(seen, z)
            need(seen == active, "incomplete")
            each = (a + c + e, b + d + f)
            for k in (0, 1):
                order = (each[k], each[1 - k], x, y, z)
                if best[k] is None or order < best[k]:
                    best[k] = order
    need(n, "no cover")
    return n, best


def readings(data, weights, order):
    fields = Counter()
    labels = Counter()
    for image, qty in zip(data, weights, strict=True):
        for j, (row, m) in enumerate(zip(image, qty, strict=True)):
            n = 0
            fail = False
            for x in order:
                for _ in range(3):
                    n += 1
                    # This is evaluated on the healthy prefix only.
                    after = advance(x)
                    if any(col[x] != after // 256 for col in row):
                        fail = True
                        break
                    x = after
                if fail:
                    break
            key = str(n) if fail else ("accepted" if not j else "missed")
            fields[key] += 1
            labels[key] += m

    def total(counts):
        return {
            "at_first": dict(counts),
            "cost": sum(
                (int(k) if k.isdigit() else 3 * len(order)) * n
                for k, n in counts.items()
            ),
            "population": sum(counts.values()),
        }

    return {"order": list(order), "classes": total(fields), "labels": total(labels)}


def solve():
    need(sha((HERE / "plan.md").read_bytes()) == panel.PLAN, "plan")
    rows, labels, groups, profiles = masks()
    orders, kept, stats = questions(profiles, groups)
    print(
        "Compressed",
        len(profiles),
        "profiles,",
        len(set(orders)),
        "queries,",
        list(map(len, kept)),
        "undominated",
        flush=True,
    )
    feasible, best = search(orders, kept, profiles)
    result = {}
    for k, unit in enumerate(UNITS):
        primary, secondary, *schedule = best[k]
        doc = readings(rows, labels, schedule)
        need(
            doc[unit]["cost"] == primary
            and doc[UNITS[1 - k]]["cost"] == secondary
            and all(doc[p]["at_first"].get("missed", 0) == 0 for p in UNITS),
            "search disagreement",
        )
        result[unit] = doc
        print(unit, schedule, doc["classes"]["cost"], doc["labels"]["cost"], flush=True)
    return {
        "plan": panel.REV,
        "protocol": panel.PLAN,
        "profile_count": len(profiles),
        "question_count": len(set(orders)),
        "packing": [list(d) for d in DEMANDS],
        "reduction": stats,
        "feasible_undominated_sets": feasible,
        "minimum_operand_pairs": 3,
        "steps_per_operand": 3,
        "optima": result,
        "comparisons": {
            key: readings(rows, labels, order)
            for key, order in (
                ("nested", sequence.INPUTS[:3]),
                ("prior_healthy", (79, 83, 94)),
                ("four_prefix", panel.STEPS[:4]),
                ("with_fifth", panel.STEPS),
            )
        },
        "physical": False,
        "approved": False,
        "decision": "HOLD",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    opts = parser.parse_args()
    raw = formatted(solve())
    if opts.record:
        synthesis.put(HERE, "costs.json", raw)
    need(raw == (HERE / "costs.json").read_bytes(), "different optima")
    print("First-deviation costs", sha(raw), "digital only")
