"""Third implementation on unseen small menus. No planner internals."""

import argparse
import hashlib
import json
import random
import subprocess
from collections import Counter
from functools import cache
from itertools import combinations
from math import inf
from pathlib import Path

import check

HERE = Path(__file__).resolve().parent
SEED = "66d0ea2544d1e9b4c05b234e9945f34477bd8269"
M = 10**6
HEADER = "left,right,margin_ppm,cost,result\n"


def generate():
    # Stable stream of uniform bounded integers with no numerical libraries.
    rng = random.Random(int(SEED, 16))
    for case in range(96):
        n = 2 + case % 3
        names = ("Mica", "Ochre", "Ash", "Ink")[:n]
        pairs = list(combinations(names, 2))
        if case % 4 == 0 and n > 2:
            pairs.pop(rng.randrange(len(pairs)))
        length = min(7, len(pairs) + rng.randrange(4))
        while len(pairs) < length:
            pairs.append(rng.choice(pairs))
        rng.shuffle(pairs)
        mistakes = 1 if case % 5 == 0 else 0
        lost = 1 if case % 7 in (1, 3) else 0
        available = lost
        rows = []
        for i, pair in enumerate(pairs):
            a, b = pair if rng.getrandbits(1) else pair[::-1]
            value = ""
            if (case % 2 and rng.randrange(3) == 0) or i == 0 and case % 9 == 0:
                value = rng.choice(["left", "right"] + (["lost"] if available else []))
                available -= int(value == "lost")
            margin = rng.choice((0, 1, 100, 1000, 9999, 10000, 12500, 23500))
            rows.append(f"{a},{b},{margin},{rng.randrange(1, 10)},{value}\n")
        yield {
            "csv": HEADER + "".join(rows),
            "limit": rng.choice([0, 1000, 9000, 10000, 20099, 20100, 25000, 50000]),
            "losses": lost,
            "errors": mistakes,
        }


def oracle(instance):
    names = instance["names"]
    rows = instance["rows"]
    t = instance["limit"]
    neutral = "".join(x[4] for x in rows)
    remaining = [k for k, z in enumerate(neutral) if z == "."]
    labels = set(range(len(names)))

    def all_reachable(graph, root):
        # Enumerate all simple paths under the exact multiplicative cap.
        reached = {root}

        def extend(j, seen, num, den):
            for i, margin in graph[j]:
                if i in seen:
                    continue
                high = num * (M + margin)
                if high <= den * (M + t):
                    reached.add(i)
                    extend(i, seen | {i}, high, den * M)

        extend(root, {root}, 1, 1)
        return reached == labels

    @cache
    def win(s):
        candidates = set(labels)
        arcs = [k for k, r in enumerate(s) if r in ("L", "R")]
        for count in range(instance["errors"] + 1):
            for bad in combinations(arcs, count):
                adj = [[] for _ in names]
                for k in arcs:
                    if k not in bad:
                        a, b, r, _, _ = rows[k]
                        u, v = (a, b) if s[k] == "L" else (b, a)
                        adj[u].append((v, r))
                candidates = {u for u in candidates if all_reachable(adj, u)}
                if not candidates:
                    return False
        return bool(candidates)

    def children(s, k):
        for z in "LRX" if s.count("X") < instance["losses"] else "LR":
            yield s[:k] + z + s[k + 1 :]

    @cache
    def adaptive(s):
        if win(s):
            return 0
        values = [
            rows[k][3] + max(adaptive(other) for other in children(s, k))
            for k in remaining
            if s[k] == "."
        ]
        return min(values, default=inf)

    def every(s, collection):
        if not collection:
            return win(s)
        i, *others = collection
        return all(every(child, others) for child in children(s, i))

    static = inf
    for n in range(len(remaining) + 1):
        for subset in combinations(remaining, n):
            cost = sum(rows[i][3] for i in subset)
            if cost < static and every(neutral, subset):
                static = cost
    return tuple(None if e == inf else e for e in (adaptive(neutral), static))


def run_batch(queries):
    raw = "\n".join(json.dumps(q, sort_keys=True) for q in queries) + "\n"
    result = subprocess.run(
        ["node", str(HERE / "batch.cjs")],
        input=raw.encode(),
        capture_output=True,
        timeout=240,
        check=True,
    )
    if result.stderr:
        raise ValueError("unexpected diagnostics")
    out = [
        json.loads(line, object_pairs_hook=check.no_duplicates)
        for line in result.stdout.splitlines()
    ]
    if len(out) != len(queries):
        raise ValueError("unreturned proof")
    return out


def compare():
    totals = Counter()
    signed = []
    costs = Counter()
    menus = list(generate())
    records = run_batch(menus)
    for index, (q, doc) in enumerate(zip(menus, records, strict=True)):
        inp = check.decode(q["csv"], q["limit"], q["errors"], q["losses"])
        if "error" in doc or doc["status"] == "limited":
            raise ValueError((index, doc.get("error", "size limit")))
        check.check(inp, doc)
        a, b = oracle(inp)
        result = doc.get("cost"), doc.get("fixed", {}).get("cost")
        if (a, b) != result:
            raise ValueError(("different optimum", index, a, b, result))
        if a is None and b is not None:
            raise ValueError("nonadaptive feasibility")
        totals[doc["status"]] += 1
        if a is not None:
            costs["adaptive"] += a
            costs["fixed"] += b
            costs["strict_saving"] += int(a < b)
        signed.append(
            [index, q, a, b, hashlib.sha256(check.encode(doc).encode()).hexdigest()]
        )
    return {
        "seed_commit": SEED,
        "cases": len(menus),
        "discrepancies": 0,
        "work_limits": 0,
        "totals": dict(totals),
        "conditional_effort": dict(costs),
        "cases_and_proofs_sha256": hashlib.sha256(
            check.encode(signed).encode()
        ).hexdigest(),
        "source": "generated comparisons",
        "hardware": False,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    target = HERE / "unseen.json"
    raw = (json.dumps(compare(), sort_keys=True, indent=2) + "\n").encode()
    if args.record:
        with target.open("xb") as f:
            f.write(raw)
    check.need(target.read_bytes() == raw, "unfamiliar cases differ")
    print(raw.decode(), end="")
