"""Independent checker for six minimum-observation claims.

Run with python3 -IB audit.py next to the four coefficient tables and two
observer files. No project code, optimizer, SPICE library or float arithmetic.
"""

import hashlib
import json
import math
import zlib
from collections import Counter
from fractions import Fraction as F
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAYOUTS = (
    "carrytile-b108",
    "carrytile-b112",
    "carryfliptile-b108",
    "carryfliptile-b112",
)
SCALE = 100000000


def must(test, why):
    if not test:
        raise ValueError(why)


def distinct(pairs):
    values = dict(pairs)
    must(len(values) == len(pairs), "repeated key")
    return values


def read(path):
    blob = path.read_bytes()
    if path.suffix == ".z":
        blob = zlib.decompress(blob)
    return json.loads(blob, object_pairs_hook=distinct), hashlib.sha256(
        blob
    ).hexdigest()


def model(doc):
    must(
        doc["physical"] is doc["integrated"] is doc["approved"] is False
        and doc["decision"] == "HOLD"
        and type(doc["measurements"]) is int
        and doc["measurements"] == 0
        and doc["evidence"] == "isolated_capacitor_model",
        "evidence",
    )


def decode(block):
    keys = block["clocks"]
    must(
        keys == sorted(set(keys)) and len(keys) == len(block["fixed"]),
        "invalid clock labels",
    )
    coeff = {name: {} for name in keys}
    for j, (count, items) in enumerate(block["columns"]):
        must(type(count) is int and count > 0 and items, "multiplicity")
        for i, value in items:
            must(
                type(i) is int and 0 <= i < len(keys) and j not in coeff[keys[i]],
                "incidence",
            )
            coeff[keys[i]][j] = count * F(value)
    offset = sum(map(F, block["fixed"]), F(0))
    unit = math.lcm(
        offset.denominator,
        *(v.denominator for row in coeff.values() for v in row.values()),
    )
    rows = {}
    target = Counter()
    for name, row in coeff.items():
        rows[name] = {j: c.numerator * (unit // c.denominator) for j, c in row.items()}
        target.update(rows[name])
    center = int(offset * unit) + sum(target.values())
    return center, unit, rows, target


def limits(rows, target):
    # Along either ray h>=0, the price is a sum of weighted minima
    # min(h, breakpoint) minus a linear penalty. Fill the penalty from
    # the largest breakpoints. The remaining terms give its peak.
    ids = {name: 1 << i for i, name in enumerate(sorted(rows))}
    owners = Counter()
    for name, row in rows.items():
        for j in row:
            owners[j] += ids[name]
    inventory = {}
    for name, row in rows.items():
        vectors = []
        for j, v in row.items():
            x = target[j]
            vectors.append(
                (abs(F(x, v)), j, abs(v), abs(x), x * v, owners[j] - ids[name])
            )
        inventory[name] = sorted(vectors, reverse=True)

    @lru_cache(maxsize=65536)
    def price(name, touched):
        seq = inventory[name]
        private = sum(x[2] for i, x in enumerate(seq) if not touched >> i & 1)
        best = 0
        for direction in (-1, 1):
            terms = 0
            cost = 0
            for i, (ratio, _, w, b, sign, _) in enumerate(seq):
                if sign * direction <= 0:
                    continue
                amount = 1 if touched >> i & 1 else 2
                extra = min(w * amount, max(0, private - cost))
                if extra:
                    terms += ratio * (w * amount - extra)
                else:
                    terms += b * amount
                cost += w * amount
            best = max(best, terms)
        return best

    def bound(group):
        alive = sum(ids[k] for k in group)
        return {
            k: price(
                k, sum(1 << i for i, r in enumerate(inventory[k]) if r[-1] & alive)
            )
            for k in group
        }

    return bound


def families(prices, k, threshold):
    # Exclude or include each remaining probe. Count pruned subtrees
    # explicitly using binomial coefficients.
    order = tuple(sorted(prices, key=lambda x: (-prices[x], x)))
    prefix = [0]
    for key in order:
        prefix.append(prefix[-1] + prices[key])
    skipped = 0
    leaves = []

    def visit(start, slots, interested, bound):
        nonlocal skipped
        n = len(order) - start
        if slots > n:
            return
        if prefix[start + slots] - prefix[start] <= bound:
            skipped += math.comb(n, slots)
        elif not slots:
            leaves.append(interested)
        else:
            visit(start + 1, slots, interested, bound)
            current = order[start]
            visit(
                start + 1, slots - 1, interested + (current,), bound - prices[current]
            )

    visit(0, k, (), threshold)
    must(skipped + len(leaves) == math.comb(len(order), k), "incomplete traversal")
    return leaves


def check_answer(subset, answer, rows, target, center):
    status, encoded = answer
    must(
        isinstance(encoded, list) and all(type(n) is int for n in encoded),
        "encoded coefficients",
    )
    if status == "yes":
        adjusted = target.copy()
        for j in adjusted:
            adjusted[j] *= SCALE
        for name, mul in zip(subset, encoded, strict=True):
            for j, v in rows[name].items():
                adjusted[j] -= mul * v
        margin = abs(center) * SCALE - sum(map(abs, adjusted.values()))
        must(margin > 0, "insufficient sign margin")
        return margin
    must(status == "no", "missing certificate type")
    counts = Counter(j for name in subset for j in rows[name])
    coords = dict(zip(sorted(counts), encoded, strict=True))
    # Restore a pivot from each equation, independent of its stored value.
    for name in reversed(subset):
        row = rows[name]
        j = min((k for k in row if counts[k] == 1), key=lambda k: (-abs(row[k]), k))
        coords[j] = F(
            -sum(value * coords[k] for k, value in row.items() if k != j), row[j]
        )
    must(
        all(sum(v * coords[k] for k, v in rows[name].items()) == 0 for name in subset),
        "changed observation",
    )
    for j, c in target.items():
        if j not in coords:
            coords[j] = SCALE * ((c > 0) - (c < 0))
    norm = max(map(abs, coords.values()))
    must(
        norm > 0
        and sum(c * coords[j] for j, c in target.items()) >= norm * abs(center),
        "no counterexample",
    )
    return None


def audit(block, claim, ledger):
    center, unit, rows, target = decode(block)
    critical = sum(map(abs, target.values())) - abs(center)
    must(
        center != 0
        and critical >= 0
        and claim["sign"] == ("positive" if center > 0 else "negative"),
        "nominal sign",
    )
    bound = limits(rows, target)
    all_prices = bound(rows)
    used = set()
    success = {}
    size = claim["minimum"]
    must(
        type(size) is int and 1 <= size <= len(rows) and len(claim["search"]) == size,
        "claimed size",
    )
    for k in range(1, size + 1):
        leaves = families(all_prices, k, critical)
        bad = 0
        for chosen in leaves:
            if sum(bound(chosen).values()) <= critical:
                continue
            label = ",".join(chosen)
            used.add(label)
            value = check_answer(chosen, ledger[label], rows, target, center)
            if value is not None:
                must(k == size, "smaller working subset")
                success[chosen] = value
            else:
                bad += 1
        must(
            claim["search"][k - 1]
            == {
                "possible_sets": math.comb(len(rows), k),
                "cost": k,
                "after_price": len(leaves),
                "successes": len(success),
                "counterexamples": bad,
            },
            "enumeration counts",
        )
    must(used == set(ledger) and len(success) > 0, "unused or missing certificates")
    must(claim["unique"] is (len(success) == 1), "uniqueness")
    must(
        claim["appearances"] == dict(Counter(k for subset in success for k in subset)),
        "appearances",
    )
    must(
        claim["mandatory"] == sorted(set.intersection(*map(set, success))),
        "intersection",
    )
    chosen = tuple(claim["example"])
    weights = ledger[",".join(chosen)][1]
    must(claim["scale"] == SCALE and claim["multipliers_scaled"] == weights, "example")
    for label, scale in [
        ("margin_ff_floor", SCALE),
        ("per_reading_ff_floor", sum(map(abs, weights))),
    ]:
        floor = success[chosen] // (unit * scale)
        must(F(claim[label]) * 10**9 == floor, "incorrect margin")
    return size, len(success)


def run():
    doc, _ = read(HERE / "observers.json")
    model(doc)
    proofs, stamp = read(HERE / "witnesses.json.z")
    must(stamp == doc["proof_sha256"], "proof archive")
    checked = set()
    for layout in LAYOUTS:
        data, stamp = read(HERE / (layout + ".json.z"))
        model(data)
        must(data["mode"] == layout and len(data["tree"]) in (44, 56), "model identity")
        for key, block in sorted(data["changes"].items()):
            code = layout + "/" + key
            row = doc["results"][code]
            must(
                stamp == row["source_sha256"]
                and sorted(data["tree"]) == block["clocks"],
                "coefficients",
            )
            must(
                row["markers"] == data["extractions"][key.split("-")[0]]["markers"],
                "layout markers",
            )
            n, count = audit(block, row, proofs[code])
            print(code, n, "observations", count, "minimum sets", flush=True)
            checked.add(code)
    must(
        checked == proofs.keys() == doc["results"].keys() and len(checked) == 6,
        "inventory",
    )
    print(
        "Verified every subset class with integer and rational checks. Model only. HOLD."
    )


if __name__ == "__main__":
    run()
