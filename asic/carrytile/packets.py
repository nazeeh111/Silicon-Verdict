"""Minimize full reloads on a two-lane instrument, before consulting gate-level support."""

import argparse
import json

from asic.carryspan import cover
from manufacturing.records import digest, formatted, require

from . import audit, stage

PLAN = "1592c482aaf9360454c13d6cf72f063e15668633ada175ef9e52795d2a41d4e0"
REGISTRATION = "2c2d5c72d79cccad37e6e9d3a94ea965b7598c55"
STORE = audit.ROOT / "packets"
A = 0x35AC9E71
MASK = (1 << 32) - 1
POLICIES = ("broadcast", "private", "ordered", "assignment")
REPLIES = (*range(8), *range(16, 27))
FIXED = 3 + 4 + 1 + 2 + 4 + len(REPLIES)
LOCK = "973a72a73016806381326d9736cc002d75075b61ad004381e8db52fe5c4b7f91"


def assign(costs):
    """Shortest augmenting path assignment, returning integer dual potentials."""
    n = len(costs)
    require(
        n > 0
        and all(
            len(row) == n and all(type(x) is int and x >= 0 for x in row)
            for row in costs
        ),
        "bad costs",
    )
    # Index zero is the temporary unmatched root, never an actual lane word.
    u, v, match, prev = ([0] * (n + 1) for _ in range(4))
    for i in range(1, n + 1):
        match[0] = i
        dist = [1 + sum(max(row) for row in costs)] * (n + 1)
        used = set()
        j = 0
        while match[j]:
            used.add(j)
            r = match[j]
            for c in range(1, n + 1):
                if c in used:
                    continue
                gap = costs[r - 1][c - 1] - u[r] - v[c]
                if gap < dist[c]:
                    dist[c], prev[c] = gap, j
            delta, nxt = min((dist[c], c) for c in range(1, n + 1) if c not in used)
            for c in range(n + 1):
                if c in used:
                    u[match[c]] += delta
                    v[c] -= delta
                else:
                    dist[c] -= delta
            j = nxt
        while j:
            c = prev[j]
            match[j] = match[c]
            j = c
    order = [None] * n
    for j, i in enumerate(match[1:]):
        order[i - 1] = j
    return {"right": order, "u": u[1:], "v": v[1:]}


def compatible_bytes(one, two):
    n, m = one
    k, w = two
    overlap = (1 << min(n, k)) - 1
    delta = (m ^ w) & overlap
    common = m | w
    masks = [v | (common & ~((1 << width) - 1)) for width, v in (one, two)]
    require(masks[0] ^ masks[1] == delta, "incorrect completion")
    return sum(bool(delta & (255 << j)) for j in range(0, 32, 8)), [
        A ^ y for y in masks
    ]


def labels(sample, sign):
    cases = cover.plan(sample, 2, sign)
    left, right = cases["private"]["disjoint"]
    count = max(len(left), len(right))
    x = left + [(0, 0)] * (count - len(left))
    y = right + [(0, 0)] * (count - len(right))
    costs = [[compatible_bytes(a, b)[0] for b in y] for a in x]
    certificate = assign(costs)
    sequence = {
        "classes": cases["classes"],
        "initial_carry": cover.SIGNS[sign],
        "a": A,
        "lanes": [left, right],
        "assignment_certificate": certificate,
    }
    for choice in POLICIES[:2]:
        sequence[choice] = {"q": [[A ^ u, A ^ v] for u, v in cases[choice]["q"]]}
    for name, order in (
        ("ordered", range(count)),
        ("assignment", certificate["right"]),
    ):
        sequence[name] = {
            "q": [compatible_bytes(x[i], y[j])[1] for i, j in enumerate(order)]
        }
    return sequence


def transaction(words, policy, sign, bypass, index):
    """Generate every pin input explicitly. Read bytes are sampled before advancing."""
    initial = cover.SIGNS[sign]
    token = 0xC1 ^ (index % 256)
    setting = 0x8F if bypass else 0x0F
    writes = [(0x94 + k, b) for k, b in enumerate(A.to_bytes(4, "little"))]
    left, right = (q.to_bytes(4, "little") for q in words)
    for i, (a, b) in enumerate(zip(left, right, strict=True)):
        if a == b and policy != "private":
            writes.append((0x90 + i, a))
        else:
            writes.extend(((0x80 + i, a), (0x84 + i, b)))
    writes.append((0x98, initial))
    writes.extend([(0xC0, setting)] * 2 + [(0xC1, token)] * 4)
    cmd = bytes(v for pair in writes for v in pair)
    return {
        "index": index,
        "sign": sign,
        "bypass": bypass,
        "bytes": cmd.hex(),
        "edges": 3 + len(writes) + len(REPLIES),
    }


def make(mode, sample):
    signs = {s: labels(sample, s) for s in ("rise", "fall")}
    operations = []
    for s, case in signs.items():
        for policy in POLICIES:
            entries = []
            for j, words in enumerate(case[policy]["q"]):
                for bypass in (False, True):
                    op = transaction(words, policy, s, bypass, len(operations))
                    entries.append(op["index"])
                    operations.append({**op, "policy": policy, "word": j})
            case[policy]["transactions"] = entries
            case[policy]["edges"] = sum(operations[k]["edges"] for k in entries)
    return {
        "schema": "sv-tile-command-1",
        "approved": False,
        "physical": False,
        "mode": mode,
        "plan": PLAN,
        "registration": REGISTRATION,
        "timing": {k: digest(formatted(v)) for k, v in sample.items()},
        "read": REPLIES,
        "signs": signs,
        "transactions": operations,
    }


def load(mode):
    lock = (STORE / "selection.json").read_bytes()
    require(digest(lock) == LOCK, "unfrozen selection")
    meta = json.loads(lock)
    data = (STORE / (mode + ".json")).read_bytes()
    require(
        mode in stage.MODES and meta["descriptions"][mode] == digest(data),
        "different transaction order",
    )
    return json.loads(data)


def run(record=False):
    from . import packet_check

    require(digest((stage.HERE / "packet-plan.md").read_bytes()) == PLAN, "study drift")
    rows = {}
    bymode = {}
    if record:
        require(
            LOCK == "pending" and not (STORE / "selection.json").exists(),
            "existing selection",
        )
    for pair in audit.PAIRS:
        tables, _ = audit.summaries(pair)
        for mode, sample in tables.items():
            b = formatted(make(mode, sample))
            totals = packet_check.verify(json.loads(b), sample)
            bymode[mode] = b
            rows[mode] = totals
            print(mode, totals, flush=True)
    totals = {k: sum(r[k] for m in rows.values() for r in m.values()) for k in POLICIES}
    totals["best_baseline"] = sum(
        min(r[k] for k in POLICIES[:-1]) for m in rows.values() for r in m.values()
    )
    out = {
        "schema": "sv-tile-packet-lock-1",
        "plan": PLAN,
        "registration": REGISTRATION,
        "approved": False,
        "physical": False,
        "decision": "HOLD",
        "descriptions": {m: digest(v) for m, v in bymode.items()},
        "groups": rows,
        "totals": totals,
    }
    raw = formatted(out)
    if record:
        STORE.mkdir(exist_ok=True, parents=True)
        for mode, b in bymode.items():
            target = STORE / (mode + ".json")
            if target.exists():
                require(target.read_bytes() == b, "partial record mismatch")
            else:
                with target.open("xb") as f:
                    f.write(b)
        with (STORE / "selection.json").open("xb") as f:
            f.write(raw)
    else:
        require(
            LOCK == digest(raw) and raw == (STORE / "selection.json").read_bytes(),
            "wrong plan",
        )
        for m, b in bymode.items():
            require(formatted(load(m)) == b, "changed commands")
    print("Frozen", digest(raw), totals)
    return out


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    run(cli.parse_args().record)
