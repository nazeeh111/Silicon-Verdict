"""Independent verification by strict multiplicative cycles, using squared readings."""

from fractions import Fraction as Q

from .data import digest, raw, require, validate


def attainable(l, u, mask, f, z, strict):
    # Unknown Y_i is the square of the upper reading. For read i its
    # range is [L_i^2, f^2 U_i^2]. Constant vertex = n. Edges encode
    # x_i <= c x_j. Try to defeat all choices for ONE observation.
    n = len(l)

    def consistent(edges):
        # Bellman-Ford over products with strictness as a secondary
        # integer. A negative cycle includes a unit product with a
        # strict step. Initialize from an implicit universal source.
        best = [(Q(1), 0)] * (n + 1)
        for _ in range(n + 1):
            prev = best.copy()
            for i, j, c, s in edges:
                a, b = prev[j]
                best[i] = min(best[i], (a * c, b - int(s)))
            if prev == best:
                return True
        return False

    if z <= 1 and not strict:
        return True
    for first in range(n):
        for second in range(n):
            if first == second:
                continue
            edges = []
            for i in mask:
                edges.extend([(i, n, u[i] * f, False), (n, i, 1 / l[i], False)])
            for i in range(n):
                j = second if i == first else first
                # min(U_i^2,Y_i) > z max(L_j^2,Y_j/f^2)
                edges.append((n, n, u[i] / (z * l[j]), strict))
                if i in mask:
                    edges.append((n, i, 1 / (z * l[j]), strict))
                if j in mask:
                    edges.append((j, n, f * u[i] / z, strict))
                if i in mask and j in mask:
                    edges.append((j, i, f / z, strict))
            if consistent(edges):
                return True
    return False


def verify(p, d, ppm, lost):
    require(
        type(ppm) is int
        and type(lost) is int
        and d["ppm"] == ppm
        and d["lost"] == lost,
        "different reading error or loss budget",
    )
    validate(p)
    n = len(p["names"])
    require(
        p.get("coupling") == "separate" and p.get("ranked", n) == n,
        "need a product of intervals",
    )
    l, u = [
        [
            max(
                Q(
                    a * 10**12
                    + b
                    * (10**6 + sign * p["shared_ppm"])
                    * (10**6 + sign * p["local_ppm"]),
                    10**12,
                )
                ** 2
                for a, b in row
            )
            for row in p["lines"]
        ]
        for sign in (-1, 1)
    ]
    lost = d["lost"]
    require(type(lost) is int and 0 <= lost <= n, "invalid loss count")
    w = d["ppm"]
    require(type(w) is int and 0 <= w <= 10**6, "measurement error")
    f = Q(10**6 + w, 10**6) ** 2
    z = Q(d["square"])
    rounded = d["upper_ppm"]
    require(
        z >= 1
        and type(rounded) is int
        and (999999 + rounded) ** 2 < z * 10**12 <= (1000000 + rounded) ** 2,
        "outward rounding",
    )
    tests = p["tests"]
    ids = d["tests"]
    require(
        type(ids) is list
        and all(type(i) is int and 0 <= i < len(tests) for i in ids)
        and ids == sorted(set(ids)),
        "test list",
    )
    cost = sum(tests[i][-1] for i in ids)
    m = {v for i in ids for v in tests[i][:2]}
    require(
        cost <= p["budget"]
        and raw(d)
        == raw(
            {
                "format": "readings-1",
                "input": digest(p),
                "ppm": w,
                "lost": lost,
                "square": str(z),
                "upper_ppm": rounded,
                "tests": ids,
                "read": sorted(m),
                "cost": cost,
            }
        ),
        "budget or provenance",
    )
    cache = {}

    def defeats(selected, strict):
        for bits in range(1 << n):
            kept = frozenset(i for i in range(n) if bits >> i & 1)
            if not kept <= selected or len(selected - kept) > lost:
                continue
            key = (kept, strict)
            if key not in cache:
                cache[key] = attainable(l, u, kept, f, z, strict)
            if cache[key]:
                return True
        return False

    require(not defeats(m, True), "an observation defeats the bound")
    # Compute the cheapest way to expose each subset by adding any
    # strictly expanding test. Visit larger sets after smaller ones.
    fees = {0: 0}
    for mask in range(1 << n):
        if mask not in fees:
            continue
        for i, j, _, _, _, price in tests:
            t = mask | (1 << i) | (1 << j)
            val = fees[mask] + price
            if val <= p["budget"] and (t not in fees or fees[t] > val):
                fees[t] = val
    for mask, fee in fees.items():
        # At a cheaper price, a STRICTLY worse observation must exist.
        require(
            defeats({i for i in range(n) if mask >> i & 1}, fee < cost),
            "better or cheaper panel exists",
        )
    return cost
