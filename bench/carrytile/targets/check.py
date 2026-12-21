"""Check every target certificate with the standard library and the published data.

No optimizer, forecasting code, firmware or circuit simulation is imported here.
The second search changes subsets of Q and reconstructs A from a word sum.
"""

import gzip
import json
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOP = 2**32 - 1
PLAN = "cca883489911973f13ca8d727ef16f237798a65e7e9549e69f88d3b734162496"
SOURCE = "851ad80e0b87c9f2c774bd6ef679cb59e3e5e5bc"
BYTE = "74654899cf96f01340c06454dbaa7e419aac8cf63d4c0655ef4986b6a94606a7"
STATIC = "6a7cfc0d88408afd118d7a0121cddd3acad8afbef53fa9a7a71fa9065bb7ca9b"
WORDS = "c8bf50e17958ce31989892226ce203ab05dcc55253e70c5c492dab34ea56d378"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def fingerprint(data):
    return sha256(data).hexdigest()


def read_paths():
    raw = gzip.decompress(
        (HERE.parents[2] / "asic/carrytile/records/common-input.json.gz").read_bytes()
    )
    require(fingerprint(raw) == STATIC, "timing input")
    paths = defaultdict(list)
    doc = json.loads(raw)["results"]
    for scores in doc.values():
        for view in scores.values():
            for row in view["strict"]["classes"]:
                c, n = row[:2]
                paths[c, n].extend([frozenset(x) for x in row[8]])
    require(
        len(paths) == 66 and all(len(v) == 36 for v in paths.values()),
        "class inventory",
    )
    return paths, doc["carrytile"]["tt"]["strict"]["classes"]


def octets(x):
    return x.to_bytes(4, "little")


def bits(x):
    return {i for i in range(32) if x >> i & 1}


def scores(q, total):
    return [
        min(x.bit_count(), 8 - x.bit_count(), (x ^ y).bit_count(), (x ^ z).bit_count())
        for x, y, z in zip(
            octets(q), octets(total), octets((total + 1) & TOP), strict=True
        )
    ]


def validate_example(rule, record, rows):
    targets = {r[1]: r[8] for r in rows if r[0] == 1 and r[1] >= 31}
    require(
        targets == {31: [[30], [31], [29], [31]], 32: [[31], [30], [31], [30]]},
        "paper targets",
    )
    # Work in high bytes of the second Q, fixing the observed low sums.
    witnesses = {}
    counts = Counter()
    for value in range(256):
        second = value << 24
        a = (TOP - second) & 0xFF000000
        first = ((TOP >> 1) - a) & 0xFF000000
        if rule == "strict" and first + a > TOP:
            continue
        if scores(first, TOP >> 1)[3] < 3 or scores(second, TOP)[3] < 4:
            continue
        reads = [
            [int(bool((q ^ ((1 << k) - 1)) & (1 << bit))) for (bit,) in targets[k]]
            for k, q in ((31, first), (32, second))
        ]
        witnesses[a] = reads
        counts[sum(map(sum, reads))] += 1
    best = max(counts)
    top = min(k for k, item in witnesses.items() if sum(map(sum, item)) == best)
    # The low bytes may each use exactly four ones in Q, and A is the inverse.
    valid = [i for i in range(256) if i.bit_count() == 4]
    low = len(valid)
    left = top + int.from_bytes(bytes([min(valid)]) * 3, "little")
    q = [(x - left) & TOP for x in (TOP >> 1, TOP)]
    expect = {
        "a": left,
        "q": q,
        "exposed": best,
        "readings": witnesses[top],
        "optimal": counts[best] * low**3,
        "feasible": sum(counts.values()) * low**3,
        "optimal_byte_counts": [low] * 3 + [counts[best]],
        "feasible_byte_counts": [low] * 3 + [len(witnesses)],
    }
    require(record == expect, "wrong common word, score or multiplicity")


def subsets(mask):
    value = mask
    while True:
        yield value
        if value == 0:
            break
        value = (value - 1) & mask


def candidates(a, q, final, wanted, rule):
    free = a ^ q
    if rule == "modular":
        free |= 1 << 31
    total = (a + q) & TOP
    out = []
    for j, mask in enumerate(octets(free)):
        choices = []
        for portion in subsets(mask):
            r = q ^ (portion << (8 * j))
            b = (total - r) & TOP
            require(
                (r ^ b) == (q ^ a) and (rule == "modular" or r + b == a + q),
                "arithmetic",
            )
            changed = bits(r ^ final) & wanted
            exposed = sum(i // 8 == j for i in changed)
            d = scores(r, total)[j]
            choices.append((exposed, d, octets(b)[j]))
        out.append(choices)
    return out


def audit_choice(sets, minima, recorded, total, propagate):
    # Convolve distributions over all allowed byte combinations. The
    # highest occupied exponent gives the optimal count of exposed bits.
    poly = Counter({0: 1})
    expected = []
    for available, lo in zip(sets, minima, strict=True):
        valid = [s for s in available if s[1] >= lo]
        if not valid:
            require(recorded is None, "infeasible floor claimed")
            return
        expected.append(min(valid, key=lambda s: (-s[0], -s[1], s[2])))
        hist = Counter(x[0] for x in valid)
        result = Counter()
        for old, a in poly.items():
            for v, b in hist.items():
                result[old + v] += a * b
        poly = result
    best = max(poly)
    left = int.from_bytes(bytes(x[2] for x in expected), "little")
    right = (total - left) & TOP
    require(
        left ^ right == propagate
        and recorded
        == {
            "a": left,
            "q": right,
            "exposed": best,
            "distances": scores(right, total),
            "optimal": poly[best],
            "feasible": sum(poly.values()),
        },
        "submask or convolution failed",
    )


def count(agg, methods, values, target, wanted, selections):
    total = (values[0] + values[1]) & TOP
    for name, item in methods.items():
        if item is None:
            agg[name]["impossible"] += 1
            continue
        a, q = item["a"], item["q"]
        require(
            (a + q) & TOP == total and a ^ q == values[0] ^ values[1],
            "wrong input mapping",
        )
        changed = bits(q ^ target)
        row = agg[name]
        row["settings"] += 1
        row["union_bits"] += len(wanted)
        row["exposed_bits"] += len(changed & wanted)
        row["all_union_exposed"] += bool(wanted) and wanted <= changed
        row["word_unchanged"] += not changed
        row[f"byte_distance_{min(scores(q, total))}"] += 1
        for selected in selections:
            present = selected & changed
            row["unavailable_lanes"] += not selected
            row["eligible_lanes"] += bool(selected)
            row["all_lane_bits_exposed"] += bool(selected) and present == selected
            row["at_least_one_lane_bit_exposed"] += bool(present)
            row["selected_occurrences"] += len(selected)
            row["exposed_occurrences"] += len(present)


def validate(data, report):
    require(fingerprint((HERE / "plan.md").read_bytes()) == PLAN, "target registration")
    raw = (HERE.parent / "preload/results.json").read_bytes()
    require(fingerprint(raw) == BYTE, "prior optimization")
    old = json.loads(raw)["rows"]
    classes, primary = read_paths()
    common = {
        "schema": "sv-targets-1",
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "plan": PLAN,
        "revision": SOURCE,
        "paths": STATIC,
        "byte_solutions": BYTE,
    }
    require(
        data == {**common, "examples": data["examples"], "rows": data["rows"]}
        and set(data["examples"]) == {"strict", "modular"}
        and len(data["rows"]) == 198,
        "wrong evidence class or settings",
    )
    totals = defaultdict(Counter)
    losses = {"strict": Counter(), "modular": Counter()}
    for rule, examples in data["examples"].items():
        validate_example(rule, examples, primary)
    for group in range(99):
        record = old[group]
        prior = record["policies"]
        ordinary = prior["original"]
        a, q = ordinary["a"], ordinary["q"]
        lower = scores(prior["coupled"]["q"], (a + q) & TOP)
        for carry in (0, 1):
            key = str(8 * group + 4 * carry + 1)
            case = data["rows"][key]
            final = (a + q + 1 - carry) & TOP
            pair = carry, group % 33
            wanted = set().union(*classes[pair])
            require(
                bits(case["union"]) == wanted and set(case["rules"]) == set(losses),
                "wrong union",
            )
            items = {
                k: prior[k] for k in ("original", "swapped", "alternating", "coupled")
            }
            for rule, budget in losses.items():
                sets = candidates(a, q, final, wanted, rule)
                candidates_by_floor = case["rules"][rule]
                require(
                    set(candidates_by_floor) == {"0", "1", "2", "3", "4", "protected"},
                    "floors",
                )
                for cap, solution in candidates_by_floor.items():
                    floors = lower if cap == "protected" else [int(cap)] * 4
                    audit_choice(sets, floors, solution, (a + q) & TOP, a ^ q)
                    items[rule + "_" + cap] = solution
                cheap, kept = candidates_by_floor["0"], candidates_by_floor["protected"]
                loss = cheap["exposed"] - kept["exposed"]
                budget["sacrificed_bits"] += loss
                budget["protected_loses_bits"] += loss > 0
                budget["priority_lowers_worst_byte"] += min(cheap["distances"]) < min(
                    lower
                )
                budget["priority_lowers_a_byte"] += any(
                    x < y for x, y in zip(cheap["distances"], lower, strict=True)
                )
            item = items["modular_protected"]
            if group in (31, 32) and carry:
                special = data["examples"]["modular"]
                item = {"a": special["a"], "q": special["q"][group - 31]}
            items["applied"] = item
            count(totals, items, (a, q), final, wanted, classes[pair])
    expected = {
        **common,
        "inputs": WORDS,
        "examples": data["examples"],
        "rules": {k: dict(x) for k, x in totals.items()},
        "tradeoffs": {k: dict(x) for k, x in losses.items()},
    }
    require(report == expected, "aggregate or tradeoff disagreement")
    return expected["rules"]["applied"]


def verify():
    data = (HERE / "inputs.json").read_bytes()
    require(fingerprint(data) == WORDS, "changed published selection")
    report = json.loads((HERE / "findings.json").read_bytes())
    return validate(json.loads(data), report)


if __name__ == "__main__":
    print("Checked all target solutions and summaries.", verify())
