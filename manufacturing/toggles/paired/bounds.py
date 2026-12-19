"""Paired enclosures for the difference of two printed capacitor quadratics.

A form maps (i,j) for i<=j to the interval coefficient of x_i*x_j, once.
Do all preprocessing over rationals. The screen never solves a coupled block.
"""

from collections import Counter
from fractions import Fraction as Q
from itertools import combinations

from .. import direct
from ..audit import ensure

STEPS = (0, 1, 2, 4)
METHODS = (
    "floor",
    "ceiling",
    *(f"single-{t}" for t in STEPS),
    *(f"paired-{t}" for t in STEPS),
)
ZERO = (0, 0)


def sum_box(a, b):
    return a[0] + b[0], a[1] + b[1]


def mul(x, y):
    candidates = [i * j for i in x for j in y]
    return min(candidates), max(candidates)


def scale(c, x):
    return (c * x[0], c * x[1]) if c >= 0 else (c * x[1], c * x[0])


def refine(x, y):
    lo, hi = max(x[0], y[0]), min(x[1], y[1])
    ensure(lo <= hi, "inconsistent enclosure")
    return lo, hi


def tight(m, n):
    ans = {}
    for key in m.keys() | n.keys():
        v = refine(m.get(key, ZERO), n.get(key, ZERO))
        if v != ZERO:
            ans[key] = v
    return ans


def box(m, i, j, p):
    if p == ZERO:
        return
    k = (i, j) if i <= j else (j, i)
    v = sum_box(m.get(k, ZERO), p)
    if v != ZERO:
        m[k] = v
    else:
        m.pop(k, None)


def point(m, i, j, p):
    box(m, i, j, (p, p))


def merge(dest, src, c=1):
    for (i, j), p in src.items():
        box(dest, i, j, scale(c, p))


def square(m, h, weight):
    """A signed but exactly known square."""
    for i, t in h.items():
        point(m, i, i, t * t * weight)
    for (i, x), (j, y) in combinations(h.items(), 2):
        point(m, i, j, 2 * x * y * weight)


def diff(x, y):
    return {i: z for i in x.keys() | y.keys() if (z := x.get(i, 0) - y.get(i, 0))}


def outward(m, x):
    lo = hi = 0
    for (i, j), p in m.items():
        a, b = scale(x[i] * x[j], p)
        lo += a
        hi += b
    return lo, hi


class Network:
    def __init__(self, p):
        self.labels = p["floating"]
        self.names = sorted(p["sources"])
        n = len(self.labels)
        ensure(len(set(self.labels)) == n == len(p["diagonal"]), "free vertices")
        self.edges = [{} for _ in self.labels]
        self.ports = [{} for _ in self.labels]
        self.ground = {}
        for i, j, c in p["mutual"]:
            ensure(0 <= i < j < n and c > 0 and j not in self.edges[i], "mutual edge")
            self.edges[i][j] = self.edges[j][i] = c
        self.d = [
            w - sum(row.values())
            for w, row in zip(p["diagonal"], self.edges, strict=True)
        ]
        ensure(all(v > 0 for v in self.d), "star with no anchor")
        shunts = []
        for k, name in enumerate(self.names):
            total, neighbors = p["sources"][name]
            point(self.ground, k, k, total)
            shunts.append(total)
            for i, c in neighbors:
                ensure(0 <= i < n and c > 0 and k not in self.ports[i], "bad pin")
                self.ports[i][k] = c
                shunts[k] -= c
        for i, j, w in p["direct"]:
            ensure(
                0 <= i < j < len(self.names) and w > 0 and (i, j) not in self.ground,
                "bad direct edge",
            )
            point(self.ground, i, j, -2 * w)
            shunts[i] -= w
            shunts[j] -= w
        ensure(
            shunts
            and min(shunts) >= 0
            and all(
                sum(pins.values()) <= t
                for pins, t in zip(self.ports, self.d, strict=True)
            ),
            "negative shunt",
        )


def match(a, b):
    ensure(
        a.names == b.names and a.labels == b.labels and a.edges == b.edges,
        "mismatched graphs",
    )


def same(a, b, block):
    return all(a.d[i] == b.d[i] and a.ports[i] == b.ports[i] for i in block)


class Local:
    def __init__(self, p, ids):
        index = {k: i for i, k in enumerate(ids)}
        self.d = [p.d[k] for k in ids]
        self.edges = [{index[j]: w for j, w in p.edges[k].items()} for k in ids]
        self.total = [
            d + sum(e.values()) for d, e in zip(self.d, self.edges, strict=True)
        ]
        self.h = [{j: Q(w, p.d[k]) for j, w in p.ports[k].items()} for k in ids]
        self.relax = {}
        self.f = [{} for _ in ids]
        self.q = {}
        for i, row in enumerate(self.edges):
            square(self.relax, self.h[i], -self.d[i])
            for j, c in row.items():
                if i < j:
                    delta = diff(self.h[i], self.h[j])
                    square(self.q, delta, c)
                    for k, t in delta.items():
                        for r, z in ((i, c * t), (j, -c * t)):
                            self.f[r][k] = self.f[r].get(k, 0) + z
        self.f = [{i: v for i, v in row.items() if v} for row in self.f]
        self.columns = sorted(set().union(*self.f))

    def initial(self):
        w = [{} for _ in self.d]
        for k in self.columns:
            z = [Q(row.get(k, 0), d) for row, d in zip(self.f, self.d, strict=True)]
            h = [row.get(k, 0) for row in self.h]
            bound = (min(z), max(z))
            xmin, xmax = min(h), max(h)
            for i, v in enumerate(h):
                w[i][k] = refine(bound, (v - xmax, v - xmin))
        return w

    def step(self, w):
        update = [{} for _ in self.d]
        for i, adj in enumerate(self.edges):
            for k in self.columns:
                x = self.f[i].get(k, 0)
                y = (x, x)
                for j, c in adj.items():
                    y = sum_box(y, scale(c, w[j][k]))
                update[i][k] = refine(w[i][k], scale(Q(1, self.total[i]), y))
        return update


def product(m, left, right, weight):
    for i, v in left.items():
        for j, w in right.items():
            box(m, i, j, scale(weight * v, w))


def corrections(a, b):
    """Enclose E_B-E_A using first independent, then correlated residuals."""
    x, y = a.initial(), b.initial()
    for t in range(max(STEPS) + 1):
        if t in STEPS:
            separate = {}
            joint = {}
            for i, (fx, fy) in enumerate(zip(a.f, b.f, strict=True)):
                product(separate, fy, y[i], 1)
                product(separate, fx, x[i], -1)
                ds = diff(fy, fx)
                product(joint, ds, x[i], 1)
                product(joint, ds, y[i], 1)
                delta = a.d[i] - b.d[i]
                if delta:
                    for u, p in x[i].items():
                        for v, q in y[i].items():
                            box(joint, u, v, scale(delta, mul(p, q)))
            yield t, separate, joint
        if t < max(STEPS):
            x, y = a.step(x), b.step(y)


def screen(a, b):
    match(a, b)
    lower = a.ground.copy()
    merge(lower, b.ground, -1)
    qa, qb = {}, {}
    extra = {m: {} for m in METHODS[2:]}
    stats = Counter()
    for ids in direct.components(a.edges):
        kind = "coupled" if len(ids) > 1 else "singleton"
        stats[kind] += 1
        if same(a, b, ids):
            stats["same_" + kind] += 1
            continue
        left, right = Local(a, ids), Local(b, ids)
        merge(lower, left.relax)
        merge(lower, right.relax, -1)
        if len(ids) == 1:
            continue
        stats["changed_coupled_vertices"] += len(ids)
        stats["column_entries"] += len(ids) * (len(left.columns) + len(right.columns))
        merge(qa, left.q)
        merge(qb, right.q)
        for t, sep, joint in corrections(left, right):
            merge(extra[f"single-{t}"], sep)
            merge(extra[f"paired-{t}"], joint)
    forms = {"floor": lower.copy(), "ceiling": lower.copy()}
    merge(forms["floor"], qb, -1)
    merge(forms["ceiling"], qa)
    upper = lower.copy()
    merge(upper, qa)
    merge(upper, qb, -1)
    for m, extra_form in extra.items():
        f = upper.copy()
        merge(f, extra_form)
        forms[m] = f
    # Every correction polynomial encloses coefficients of the SAME
    # quadratic, so its coefficients can be intersected before scoring.
    for t in STEPS:
        key = f"paired-{t}"
        forms[key] = tight(forms[f"single-{t}"], forms[key])
    ensure(tuple(forms) == METHODS, "method order")
    return forms, dict(stats)


def exact_delta(a, b):
    """An independent comparator. Compute -B' inv(A) B on changed groups only."""
    match(a, b)
    out = a.ground.copy()
    merge(out, b.ground, -1)
    for group in direct.components(a.edges):
        if same(a, b, group):
            continue
        for p, c in ((a, -1), (b, 1)):
            mat = [
                [
                    p.d[i] + sum(p.edges[i].values())
                    if i == j
                    else -p.edges[i].get(j, 0)
                    for j in group
                ]
                for i in group
            ]
            if len(group) == 1:
                square(out, p.ports[group[0]], Q(c, mat[0][0]))
                continue
            inv = direct.inverse(mat)
            for row, i in enumerate(group):
                for col, j in enumerate(group):
                    w = c * inv[row][col]
                    for r, pr in p.ports[i].items():
                        for s, ps in p.ports[j].items():
                            point(out, r, s, w * pr * ps)
    ensure(all(x == y for x, y in out.values()), "uncertain comparator")
    return out


def check_forms(a, b, methods, exact):
    """Alternative full reductions given as {model:{monomial:coefficient}}."""
    full = diff(a["full"], b["full"])
    ensure(exact == {k: (x, x) for k, x in full.items()}, "different full delta")
    for name in METHODS[2:]:
        ensure(tight(methods[name], exact) == exact, "coefficient escaped " + name)
    # Recover the cancelled part from both lower and upper sides. The two
    # endpoint forms flank the scalar difference, not its cross coefficients.
    for end in METHODS[:2]:
        ensure(all(x == y for x, y in methods[end].values()), "nonpoint endpoint")
    floor = {k: v[0] for k, v in methods["floor"].items()}
    ceiling = {k: v[0] for k, v in methods["ceiling"].items()}
    omitted1 = diff(floor, diff(a["lower"], b["upper"]))
    omitted2 = diff(diff(a["upper"], b["lower"]), ceiling)
    ensure(omitted1 == omitted2, "inconsistent common residual")
