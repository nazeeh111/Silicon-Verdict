"""Policy verifier. Uses strict counterexample feasibility, no optimizer imports."""

from fractions import Fraction as F
from itertools import combinations, pairwise

from .data import digest, require, validate


def spec(p):
    n = len(p["names"])
    b = F(p["shared_ppm"], 10**6)
    r = F(p["local_ppm"], 10**6)
    mode = p.get("coupling", "shared")
    return n, p.get("ranked", n), 1 - b, 1 + b, 1 - r, 1 + r, mode


def assertion(p, idx, answer):
    i, j, a, b, w, _ = p["tests"][idx]
    if answer:
        i, j = j, i
        a, b = b, a
    return i, j, F(a, b) * (1 + F(w, 10**6)), False


def costs(p, idx, z):
    return max(a + b * z for a, b in p["lines"][idx])


def world(p, s, x, v):
    n, k, left, right, down, up, mode = spec(p)
    require(left <= x <= right and len(v) == n, "world dimensions or common scale")
    different = 0
    for i, y in enumerate(v):
        require(
            costs(p, i, left * down) <= y <= costs(p, i, right * up),
            "cost outside marginal range",
        )
        if not costs(p, i, x * down) <= y <= costs(p, i, x * up):
            different += 1
    require(
        different <= {"shared": 0, "one-free": 1, "separate": n}[mode],
        "world violates sharing",
    )
    for idx, bit in s:
        i, j, r, _ = assertion(p, idx, bit)
        require(v[i] <= r * v[j], "world disagrees with observation")
    return min(v[:k])


def paths(n, edges):
    # Shortest multiplicative paths from each source, prioritizing
    # strict inequality at equal values. Check cycles by closing a path.
    all_links = []
    for start in range(n):
        best = {start: (F(1), False)}
        for _ in range(n):
            prev = best.copy()
            for i, j, scale, strict in edges:
                if i not in prev:
                    continue
                price, tight = prev[i]
                trial = price * scale, strict or tight
                if (
                    j not in best
                    or trial[0] < best[j][0]
                    or (trial[0] == best[j][0] and trial[1])
                ):
                    best[j] = trial
            if best[start] != (1, False):
                return None
            if best == prev:
                break
        all_links.extend((start, j, c, t) for j, (c, t) in best.items())
    return all_links


def stripes(p):
    n, _, l, h, a, b, mode = spec(p)
    cases = (
        [set()]
        if mode == "shared"
        else [set(range(n))]
        if mode == "separate"
        else [{i} for i in range(n)]
    )
    for free in cases:
        cuts = {l, h}
        for i, lines in enumerate(p["lines"]):
            if i in free:
                continue
            for (c, d), (e, f) in combinations(lines, 2):
                for m in (a, b):
                    if d != f and m:
                        q = F(e - c, d - f) / m
                        if l < q < h:
                            cuts.add(q)
        for start, end in pairwise(sorted(cuts)) if l < h else [(l, h)]:
            groups = []
            for factor, outside in ((a, l), (b, h)):

                def point(x, m=factor, t=outside, escape=free):
                    return [
                        costs(p, i, (t if i in escape else x) * m) for i in range(n)
                    ]

                groups.append((point(start), point(end)))
            yield groups


def exists(n, edges, cells):
    links = paths(n, edges)
    if links is None:
        return False
    for (aa, ab), (ba, bb) in cells:
        # The affine interpolation parameter y runs from 0 to 1.
        # Intersect every reachable lower <= upper, respecting open faces.
        low, high = F(0), F(1)
        left_open = right_open = False
        for i, j, f, strict in links:
            x, y = aa[i] - f * ba[j], ab[i] - f * bb[j]
            if x == y:
                if x > 0 or (not x and strict):
                    break
            elif x < y:
                t = x / (x - y)
                if t < high:
                    high, right_open = t, strict
                elif t == high:
                    right_open |= strict
            else:
                t = x / (x - y)
                if t > low:
                    low, left_open = t, strict
                elif t == low:
                    left_open |= strict
            if low > high or (low == high and (left_open or right_open)):
                break
        else:
            return True
    return False


def ratio(s):
    require(type(s) is str and str(F(s)) == s, "use reduced fractions")
    return F(s)


def verify(p, doc):
    validate(p)
    require(
        type(doc) is dict
        and set(doc) == {"input", "ratio", "format", "strategy", "adversary"}
        and doc["format"] in ("duel-1", "panel-1")
        and doc["input"] == digest(p),
        "different model",
    )
    price = ratio(doc["ratio"])
    require(price >= 1, "bad guarantee")
    n, k, *_ = spec(p)
    cells = list(stripes(p))
    tests = p["tests"]

    panel = doc["format"] == "panel-1"
    lists = set()

    def upper(node, history, left):
        edges = [assertion(p, i, b) for i, b in history]
        if node is None:
            require(not exists(n, edges, cells), "omitted reachable outcome")
            return 0
        require(type(node) is dict, "branch")
        if set(node) == {"choose"}:
            lists.add(tuple(i for i, b in history))
            i = node["choose"]
            require(type(i) is int and 0 <= i < k, "invalid recommendation")
            require(exists(n, edges, cells), "unreachable recommendation")
            for j in range(k):
                if j == i:
                    continue
                require(
                    not exists(n, edges + [(j, i, 1 / price, True)], cells),
                    "strict counterexample exists",
                )
            return 0
        require(
            set(node) == {"test", "branches"}
            and type(node["branches"]) is list
            and len(node["branches"]) == 2,
            "two outcomes required",
        )
        u = node["test"]
        require(
            type(u) is int and 0 <= u < len(tests) and u not in dict(history),
            "duplicate or invalid action",
        )
        fee = tests[u][5]
        require(left >= fee, "over budget")
        return fee + max(
            upper(child, [*history, (u, b)], left - fee)
            for b, child in enumerate(node["branches"])
        )

    require(doc["strategy"] is not None, "missing policy")
    cost = upper(doc["strategy"], [], p["budget"])
    proof = doc["adversary"]
    require(type(proof) is dict, "missing adversary")
    seen = set()

    def lower(history, left):
        tag = ",".join(f"{i}.{b}" for i, b in sorted(history))
        if tag in seen:
            return
        seen.add(tag)
        record = proof[tag]
        require(type(record) is dict, "node type")
        actions = {
            str(i)
            for i, t in enumerate(tests)
            if t[5] <= left and i not in dict(history)
        }
        if actions:
            require(
                set(record) == {"reply"}
                and type(record["reply"]) is dict
                and set(record["reply"]) == actions,
                "missing alternative action",
            )
            for a, b in record["reply"].items():
                require(type(b) is int and b in (0, 1), "bad symbol")
                lower([*history, (int(a), b)], left - tests[int(a)][5])
        else:
            require(
                set(record) == {"worlds"}
                and type(record["worlds"]) is list
                and len(record["worlds"]) == k,
                "need a world for each choice",
            )
            for i, item in enumerate(record["worlds"]):
                require(
                    type(item) is list and len(item) == 2 and type(item[1]) is list,
                    "world format",
                )
                v = list(map(ratio, item[1]))
                require(
                    v[i] >= price * world(p, history, ratio(item[0]), v),
                    "lower witness too weak",
                )

    if panel:
        require(len(lists) == 1, "panel changed after an answer")
        if price > 1:
            # Enumerate all maximal affordable subsets by a binary include/skip recursion.
            def panels(u, ids, left):
                if u < len(tests):
                    panels(u + 1, ids, left)
                    fee = tests[u][5]
                    if fee <= left:
                        panels(u + 1, ids + [u], left - fee)
                    return
                if any(t[5] <= left and j not in ids for j, t in enumerate(tests)):
                    return
                tag = ",".join(map(str, ids))
                seen.add(tag)
                doc0 = proof[tag]
                require(
                    type(doc0) is dict and set(doc0) == {"answers", "worlds"},
                    "panel record",
                )
                bits = doc0["answers"]
                require(
                    type(bits) is list
                    and len(bits) == len(ids)
                    and all(type(b) is int and b in (0, 1) for b in bits),
                    "panel history",
                )
                observations = list(zip(ids, bits, strict=True))
                witnesses = doc0["worlds"]
                require(type(witnesses) is list and len(witnesses) == k, "panel worlds")
                for i, w in enumerate(witnesses):
                    require(
                        type(w) is list and len(w) == 2 and type(w[1]) is list,
                        "panel world",
                    )
                    v = list(map(ratio, w[1]))
                    require(
                        v[i] >= price * world(p, observations, ratio(w[0]), v),
                        "fixed witness too weak",
                    )

            panels(0, [], p["budget"])
    elif price > 1:
        lower([], p["budget"])
    require(seen == set(proof), "unreachable defense")
    return cost
