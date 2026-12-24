"""Check the historical orders and the distinction between a label and a class.

An isolation witness presumes a target class in a known image. It need not
isolate any other class. A diagnostic policy has no such target information.
"""

import argparse
import json
from collections import Counter
from hashlib import sha256

from .lower import columns, need
from .replay import ROOT, histogram, mapping, members, word

OUTPUT = ROOT / "context.json"


def packed(fields):
    by_response = {}
    for i, w in enumerate(fields):
        by_response[w] = by_response.get(w, 0) | (1 << i)
    return [by_response[w] for w in fields]


def isolate(fields, i):
    # Each mask describes the other same-image classes left tied with i.
    # Identical masks are interchangeable. A strict subset dominates a
    # superset for this single-class objective. Try in increasing length.
    tests = {}
    for x, row in fields.items():
        tied = row[i] ^ (1 << i)
        if not tied:
            return [x]
        tests.setdefault(tied, x)
    frontier = {}
    for mask in sorted(tests, key=int.bit_count):
        if all(p & mask != p for p in frontier):
            frontier[mask] = tests[mask]
    pairs = {}
    for m, x in frontier.items():
        for n, y in frontier.items():
            if y > x:
                common = m & n
                if not common:
                    return [x, y]
                pairs.setdefault(common, [x, y])
    for p, prefix in pairs.items():
        for m, x in frontier.items():
            if not p & m:
                return prefix + [x]
    raise ValueError("no triple found")


def cases(rows, reps):
    out = {}
    for mode, data in (("four", rows[:486]), ("exchange4", rows[486:])):
        table = {r: packed([word(row, r) for row in data]) for r in reps}
        examples = [isolate(table, i) for i in range(len(data))]
        # Verify directly on the full inventory, including aliased labels.
        raw = columns(mode)
        valid = {j: v for j, v in enumerate(raw) if j != 42}
        targets = {x for seq in examples for x in seq}
        keys = {x: [word(v, x) for v in data] for x in targets}
        position = {v: j for j, v in enumerate(data)}
        labels = [[] for _ in data]
        for j, v in valid.items():
            labels[position[v]].append(j)
        checks = {}
        for i, seq in enumerate(examples):
            t = tuple(seq)
            need(
                0 < len(seq) <= 3 and len(set(seq)) == len(seq),
                "targeted isolation inputs",
            )
            if t not in checks:
                grouped = {}
                for j, v in valid.items():
                    grouped.setdefault(tuple(word(v, x) for x in seq), []).append(j)
                checks[t] = grouped
            key = tuple(keys[x][i] for x in seq)
            ids = checks[t][key]
            need(
                ids == labels[i],
                "wrong isolated members",
            )
        out[mode] = {
            "class_input_lists": examples,
            "lengths": dict(Counter(str(len(s)) for s in examples)),
        }
    original = columns("four")
    need(original[17] == original[41] and original[0] != original[41], "alias example")
    return out


def prefix(rows, order, weights):
    # One entry per unordered response pair is unnecessary. For each
    # prefix, compute all still-tied classes in both images simultaneously.
    fields = [packed([word(row, x) for row in rows]) for x in order]
    low, all_ids = (1 << 486) - 1, (1 << len(rows)) - 1

    def lengths(skip):
        remaining = [all_ids] * len(rows)
        stopped = [None] * len(rows)
        for t, masks in enumerate(fields, 1):
            if t == skip:
                continue
            for i, mask in enumerate(masks):
                if stopped[i] is None:
                    remaining[i] &= mask
                    g = remaining[i]
                    if (g & low).bit_count() <= 1 and (g >> 486).bit_count() <= 1:
                        stopped[i] = t
            if all(stopped):
                return stopped
        raise ValueError("exhausted historical order")

    clean = lengths(0)
    loss = clean.copy()
    for j in range(1, max(clean) + 1):
        delayed = lengths(j)
        loss = list(map(max, loss, delayed))
    # Recompute from shortened raw byte signatures without any masks.
    for j in range(max(clean) + 1):
        found = [None] * len(rows)
        signatures = [b""] * len(rows)
        for t, x in enumerate(order, 1):
            if t == j:
                continue
            signatures = [
                previous + word(row, x)
                for previous, row in zip(signatures, rows, strict=True)
            ]
            a, b = Counter(signatures[:486]), Counter(signatures[486:])
            for i, s in enumerate(signatures):
                if found[i] is None and a[s] <= 1 and b[s] <= 1:
                    found[i] = t
            if all(found):
                break
        need(found == lengths(j), "historical truncation")

    def report(seq):
        return {
            "classes": histogram(seq),
            "labels": histogram(
                [v for v, w in zip(seq, weights, strict=True) for _ in range(w)]
            ),
            "healthy": [seq[0], seq[486]],
        }

    return {"clean": report(clean), "one_loss": report(loss)}


def review():
    rows, weights = members()
    raw = (ROOT.parent / "order.json").read_bytes()
    need(
        sha256(raw).hexdigest()
        == "60868789a6cfe85591d696e534a81a6f6256883e5da0091a6d8bf602480c2cf4",
        "historical order",
    )
    old = json.loads(raw)
    orders = {}
    for key in ("diagnose", "detect", "repeat"):
        need(len(old[key]) == len(set(old[key])) == 64, "historical input")
        orders[key] = prefix(rows, old[key], weights)
        print(
            key,
            [
                (tag, values["classes"], values["labels"]["sum"], values["healthy"])
                for tag, values in orders[key].items()
            ],
            flush=True,
        )
    original = json.loads((ROOT / "study.json").read_bytes())["methods"]["order"]["all"]
    need(
        orders["diagnose"]["clean"]["classes"] == original["clean"]["classes"],
        "prior clean prefix",
    )
    need(
        orders["diagnose"]["one_loss"]["classes"]["pending_after_1_to_8"][:5]
        == original["one_loss"]["classes"]["pending_after_1_to_8"][:5],
        "prior loss prefix",
    )
    targets = cases(rows, mapping())
    for label, value in targets.items():
        print(label, value["lengths"])
    return {
        "physical": False,
        "decision": "HOLD",
        "isolation": targets,
        "continued_orders": orders,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--record", action="store_true")
    args = ap.parse_args()
    data = (json.dumps(review(), sort_keys=True, indent=2) + "\n").encode("ascii")
    if args.record:
        with OUTPUT.open("xb") as f:
            f.write(data)
    need(OUTPUT.read_bytes() == data, "context report")
