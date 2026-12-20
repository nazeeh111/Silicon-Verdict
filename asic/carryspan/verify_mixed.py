"""Independent, standard-library certificate verifier. Run with python3 -IB.

Checks necessity directly from the frozen endpoint directions by trying the
33 first-zero classes under integer addition. Does not import the optimizer.
"""

import json
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "records" / "coverage"
ORIGINAL = "8b9ff1ccc956fb76f1b1311ee71c62b9b78a35fff3700cbf1930534f14e0a569"
POLICY = "9329c0777855424a221e3514a34e82ecaf967caa277f6c2c26aeca7f56325f1c"
MIXED = "170609f069662787099f3a66ec5a1cdfc353d86153287fb8f809a1a1bb2565f5"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def fixed(path, key):
    data = path.read_bytes()
    require(sha256(data).hexdigest() == key, "changed file " + path.name)
    return data


def classes(sample, sign, slots):
    carry = int(sign == "fall")
    result = [set() for _ in range(slots)]
    constraints = [[] for _ in result]
    require(set(sample) == {"ff", "tt", "ss"}, "corner population")
    for corner in sample.values():
        cols = corner["arithmetic"][sign]
        copy = corner["bypass"][sign]
        require(len(cols) == len(copy) == 32 * slots + 16, "wrong width")
        for j in range(32 * slots):
            bit = j % 32
            require(
                j == cols[j]["end"] == copy[j]["end"]
                and int(copy[j]["end_direction"]) == carry,
                "endpoint order",
            )
            hit = set()
            for c in range(33):
                q = (1 << c) - 1
                previous = ((q + carry) >> bit) & 1
                final = ((q + 1 - carry) >> bit) & 1
                if previous != final and previous == int(cols[j]["end_direction"]):
                    hit.add(c)
            require(hit, "unreachable signed requirement")
            if len(hit) == 1:
                result[j // 32].update(hit)
            constraints[j // 32].append(hit)
    for lane, targets in zip(result, constraints, strict=True):
        require(all(lane & v for v in targets), "first-zero representatives incomplete")
    return result


def certify(lanes, record, *, extended=False, enumeration=None):
    require([sorted(s) for s in lanes] == record["lanes"], "lane masks")
    universe = set.union(*lanes)
    size = max(map(len, lanes))
    table = record["frontier"]
    n = len(lanes)
    require(len(table) == size + 1, "missing private budget")
    for p, entry in enumerate(table):
        k = entry["broadcast"]
        selected = set(entry["chosen"])
        prices = entry["prices"]
        unit = entry.get("unit", 2)
        require(
            type(unit) is int and (unit == 2 or (extended and unit == 3)),
            "unknown certificate",
        )
        require(
            k == len(entry["chosen"]) == len(selected) and selected <= universe,
            "invalid words",
        )
        require(
            entry["private"] == p
            and max(len(row - selected) for row in lanes) == p
            and entry["trials"] == k + p,
            "infeasible schedule",
        )
        require(
            len(prices) == n and all(type(w) is int and 0 <= w <= unit for w in prices),
            "invalid prices",
        )
        # Each unbroadcast word must occupy one private slot in every
        # demanding lane. Each broadcast can pay at most one capped charge.
        cap = sum(
            min(unit, sum(prices[i] for i, row in enumerate(lanes) if c in row))
            for c in universe
        )
        if "enumeration" in entry:
            require(
                enumeration is not None
                and unit == 2
                and unit * (k - 2) + p * sum(prices)
                < cap
                <= unit * (k - 1) + p * sum(prices),
                "unapproved or redundant counting argument",
            )
            enumeration(lanes, p, k, entry["enumeration"])
        else:
            require(
                unit * (k - 1) + p * sum(prices) < cap <= unit * k + p * sum(prices),
                "unsupported lower bound",
            )
        require(
            entry["cost"] == k * (28 + 4 * n) + p * (24 + 8 * n), "wrong cycle cost"
        )
        if p:
            require(k < table[p - 1]["broadcast"], "dominated pair")
    require(len(record["optima"]) == 1, "multiple ranges")
    index = record["optima"][0]["index"]
    require(
        record["optima"] == [{"index": index, "min": 0, "max": None}]
        and 0 <= index < len(table),
        "non-global optimum",
    )
    best = table[index]
    # Strictly best intercept and a weakly best slope prove the entire
    # nonnegative overhead axis without extrapolating from a finite grid.
    for j, other in enumerate(table):
        if j != index:
            require(
                best["cost"] < other["cost"] and best["trials"] <= other["trials"],
                "scalar cost",
            )
    pure = 2 * min(table[0]["cost"], table[-1]["cost"])
    require(
        record["pure_cost"] == pure
        and record["mixed_cost"] == 2 * best["cost"]
        and record["trials"] == best["trials"],
        "comparison cost",
    )
    return best


def decode(commands, idx, sign, policy, trial, words, setting):
    r = commands[idx]
    raw = bytes.fromhex(r["command_data"])
    token = idx % 256 ^ 193
    n = len(words)
    base = 128 + 4 * n
    private = policy == "private"
    start = 128 if private else base
    count = 4 * n if private else 4
    require(
        r
        == {
            "index": idx,
            "token": token,
            "launch": sign,
            "trial": trial,
            "policy": policy,
            "setting": setting,
            "command_data": raw.hex(),
        },
        "changed transaction",
    )
    require(
        len(raw) == 2 * (10 + count)
        and list(raw[: count * 2 : 2]) == list(range(start, start + count)),
        "wrong addresses",
    )
    data = raw[1 : 2 * count : 2]
    if not private:
        data *= n
    require(
        [int.from_bytes(data[j : j + 4], "little") for j in range(0, len(data), 4)]
        == words,
        "wrong Q values",
    )
    expected = bytes(v for cmd in range(base + 4, base + 8) for v in (cmd, 0))
    expected += bytes([base + 8, int(sign == "fall"), 192, setting] + [193, token] * 4)
    require(raw[2 * count :] == expected, "control byte")
    return 3 + len(raw) // 2 + 4 * n + 11


def verify_case(layout, original):
    mode, record = layout
    group = original["group"]
    root = (
        ROOT.parent / "carryline" / "records" / "timing"
        if group == "original"
        else (DATA if group == "seven" else ROOT / "records" / "timing")
    )
    sample = {
        corner: json.loads(fixed(root / f"{mode}-{corner}.rpt", h))
        for corner, h in original["timing"].items()
    }
    return verify_sample((mode, record), original, sample)


def verify_sample(layout, original, sample, *, extended=False, enumeration=None):
    _, record = layout
    group = original["group"]
    require(
        record["group"] == group
        and record["electrical_exclusion"] is original["electrical_exclusion"],
        "ineligible assignment",
    )
    n = 4 if group == "span" else 8
    total = idx = points = 0
    commands = record["transactions"]
    for sign in ("fall", "rise"):
        lanes = classes(sample, sign, n)
        analysis = record["analysis"][sign]
        best = certify(lanes, analysis, extended=extended, enumeration=enumeration)
        points += len(analysis["frontier"])
        carry = record["signs"][sign]
        require(
            carry["a"] == 0
            and carry["initial_carry"] == int(sign == "fall")
            and carry["settings"] == [15, 143],
            "initial state",
        )
        seen = [set() for _ in lanes]
        clock = 0
        for policy in ("broadcast", "private"):
            trials = carry[policy]["q"]
            require(len(trials) == best[policy], "trial count")
            for j, words in enumerate(trials):
                require(
                    len(words) == n
                    and all(
                        type(q) is int and 0 <= q < 2**32 and q & (q + 1) == 0
                        for q in words
                    ),
                    "word set",
                )
                if policy == "broadcast":
                    require(
                        len(set(words)) == 1
                        and words[0].bit_count() == best["chosen"][j],
                        "wrong broadcast",
                    )
                for i, q in enumerate(words):
                    seen[i].add(q.bit_count())
                for setting in (15, 143):
                    clock += decode(commands, idx, sign, policy, j, words, setting)
                    idx += 1
        require(
            all(w <= present for w, present in zip(lanes, seen, strict=True))
            and clock == analysis["mixed_cost"],
            "uncovered or changed cost",
        )
        total += clock
    require(len(commands) == idx, "surplus trial")
    return total, idx, points


def check():
    fixed(ROOT / "mix-plan.md", POLICY)
    base = json.loads(fixed(DATA / "trials.json", ORIGINAL))
    plan = json.loads(fixed(DATA / "mixed" / "trial-book.json", MIXED))
    require(
        plan["source"] == ORIGINAL
        and plan["plan"] == POLICY
        and plan["physical"] is plan["approved"] is plan["prospective"] is False
        and set(plan["layouts"]) == set(base["layouts"]),
        "claim or target drift",
    )
    rows = [
        verify_case((key, value), base["layouts"][key])
        for key, value in plan["layouts"].items()
    ]
    costs, n, proofs = map(sum, zip(*rows, strict=True))
    print(
        "Verified",
        proofs,
        "capacity lower bounds,",
        n,
        "transactions and",
        costs,
        "modeled ASIC clocks.",
    )
    return costs, n, proofs


if __name__ == "__main__":
    check()
