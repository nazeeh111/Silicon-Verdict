"""Integer response bounds on a shared box of anchored graph weights.

Voltages across all launches are coefficient rows in the terminal Gram norm.
Within a comparison all common perturbations have denominator rad and range
[-1,1] in numerator units. The code never samples a perturbation distribution.
"""

from math import isqrt

from .screen import require

V = 10**12
VV = V * V
K = 40000


def ceiling(n, d):
    return -((-n) // d)


def isqrt_up(n, d):
    x = isqrt(n // d)
    return x + int(x * x * d < n)


def solve(matrix, rhs):
    """Fraction-free elimination over a positive definite integer matrix.

    Return numerator rows sharing the determinant. Certify the full product,
    including any originally zero entries, before using a response.
    """
    n = len(matrix)
    count = len(rhs[0])
    mat = [a + b for a, b in zip(matrix, rhs, strict=True)]
    prev = 1
    for j in range(n):
        pivot = mat[j][j]
        require(pivot > 0, "unanchored component")
        for i in range(j + 1, n):
            col = mat[i][j]
            for k in range(j + 1, n + count):
                val = pivot * mat[i][k] - col * mat[j][k]
                mat[i][k], rem = divmod(val, prev)
                require(rem == 0, "bareiss division")
            mat[i][j] = 0
        prev = pivot
    determinant = prev
    x = [[] for _ in mat]
    for i in range(n - 1, -1, -1):
        for j in range(count):
            val = mat[i][n + j] * determinant - sum(
                mat[i][k] * x[k][j] for k in range(i + 1, n)
            )
            num, rem = divmod(val, mat[i][i])
            require(rem == 0 and num >= 0, "cofactor")
            x[i].append(num)
        require(sum(x[i]) <= determinant, "voltage range")
    for row, b in zip(matrix, rhs, strict=True):
        for j, expected in enumerate(b):
            require(
                sum(v * y[j] for v, y in zip(row, x, strict=True))
                == expected * determinant,
                "stationarity",
            )
    return determinant, x


def gram(v, h, w):
    """Signed inner product. Preserve cross-terms between launches' terminals."""
    return sum(
        a * sum(b * q for b, q in zip(w, row, strict=True) if b and q)
        for a, row in zip(v, h, strict=True)
        if a
    )


class Component:
    def __init__(self, data):
        nodes = data["vertices"]
        pins = data["pins"]
        self.n = len(nodes)
        self.p = len(pins)
        labels = dict(zip(nodes, range(self.n), strict=True))
        labels.update({pin: self.n + i for i, pin in enumerate(pins)})
        labels[-1] = self.n + self.p
        require(len(labels) == self.n + self.p + 1 and self.n, "node ordering")
        self.edges = [(labels[a], labels[b]) for a, b, _, _ in data["branches"]]
        self.coeffs = [(w, e) for _, _, w, e in data["branches"]]
        self.keys = [(a, b) for a, b, _, _ in data["branches"]]
        self.gram = data["gram"]
        self.launch = data["launches"]
        self.cache = {}
        self.null = (0,) * len(self.edges)

    def factors(self, weights):
        n, p = self.n, self.p
        mat = [[0] * n for _ in range(n)]
        b = [[0] * p for _ in range(n)]
        for (i, j), weight in zip(self.edges, weights, strict=True):
            require(weight >= 0, "negative conductance")
            for x, y in ((i, j), (j, i)):
                if x < n:
                    mat[x][x] += weight
                    if y < n:
                        mat[x][y] -= weight
                    elif y < n + p:
                        b[x][y - n] += weight
        den, f = solve(mat, b)
        f.extend([int(i == j) * den for j in range(p)] for i in range(p))
        f.append([0] * p)
        drops = [
            [a - b for a, b in zip(f[i], f[j], strict=True)] for i, j in self.edges
        ]
        return den, drops

    def response(self, rad, point):
        key = tuple(rad + u for u in point)
        if key not in self.cache:
            self.cache[key] = tuple(
                self.factors([v * c[j] for v, c in zip(key, self.coeffs, strict=True)])
                for j in (0, 1)
            )
        return self.cache[key]

    def states(self, rad, diff, point, word, repeats):
        (pw, west), (pe, east) = self.response(rad, point)
        vec = self.launch[str(word)]

        def sq(v):
            base = gram(v, self.gram, v)
            term = sum(x * y for x, y in zip(v, vec, strict=True))
            require(base >= 0, "negative nominal energy")
            return base + repeats * term * term

        values = []
        for w, e, (cw, ce) in zip(west, east, self.coeffs, strict=True):
            a = (K - diff) * ce
            b = (K + diff) * cw
            # Both layouts have the same labels, so alpha is a single vector.
            alpha = [a * pw * x - b * pe * y for x, y in zip(e, w, strict=True)]
            ne, nw = sq(e) * VV, sq(w) * VV
            de, dw = pe * pe, pw * pw
            jm = ne * a // de - ceiling(nw * b, dw)
            jp = ceiling(ne * a, de) - nw * b // dw
            values.append(
                (
                    a,
                    b,
                    jm,
                    jp,
                    isqrt_up(ne, de),
                    isqrt_up(nw, dw),
                    isqrt_up(sq(alpha) * VV, de * dw),
                )
            )
        return values

    def displacements(self, box, weights, forcing):
        """Maximum principle for vector norms, tightened by interval row sums."""
        n = self.n
        diagonal = [0] * n
        anchor = [0] * n
        rhs = [0] * n
        links = [[] for _ in range(n)]
        for (i, j), (lo, hi), w, f in zip(
            self.edges, box, weights, forcing, strict=True
        ):
            require(0 < lo <= hi and min(w, f) >= 0, "wrong displacement bound")
            for x, y in ((i, j), (j, i)):
                if x >= n:
                    continue
                diagonal[x] += lo * w
                rhs[x] += f
                if y < n:
                    links[x].append((y, hi * w))
                else:
                    anchor[x] += lo * w
        require(min(anchor) > 0, "unanchored free variable")
        bound = max(ceiling(s, t) for s, t in zip(rhs, anchor, strict=True))
        upper = [bound] * n
        for _ in range(16):
            inner = []
            for i, edges in enumerate(links):
                u = rhs[i] + sum(high * upper[j] for j, high in edges)
                inner.append(min(upper[i], ceiling(u, diagonal[i])))
            if inner == upper:
                break
            upper = inner
        upper.extend([0] * (self.p + 1))
        return [upper[i] + upper[j] for i, j in self.edges]

    def enclosure(self, rad, diff, word, repeats, box, point):
        """A coupled lower certificate and a feasible upper point on one face."""
        vals = self.states(rad, diff, point, word, repeats)
        span = [max(v - l, h - v) for (l, h), v in zip(box, point, strict=True)]
        require(
            all(l <= v <= h for (l, h), v in zip(box, point, strict=True)),
            "infeasible evaluation",
        )
        limits = [(l + rad, h + rad) for l, h in box]
        forcing = [width * x[0] * x[4] for width, x in zip(span, vals, strict=True)]
        moved = self.displacements(limits, [x[0] for x in vals], forcing)
        relative = [
            width * entry[6] + hi * abs(entry[0] - entry[1]) * delta
            for width, entry, (_, hi), delta in zip(
                span, vals, limits, moved, strict=True
            )
        ]
        diff_bounds = self.displacements(limits, [x[1] for x in vals], relative)
        bound = value = 0
        tightened = []
        direct = []
        for entry, x, y, (lo, hi), v in zip(
            vals, moved, diff_bounds, box, point, strict=True
        ):
            a, b, jm, jp, _, wn, alpha = entry
            contrast = a - b
            # Minimize the two affine pieces at endpoints. The lower
            # function is concave in each common weight.
            cost = min(
                (rad + u) * (jm + min(0, contrast) * x * x) - 2 * abs(u - v) * alpha * x
                for u in (lo, hi)
            )
            bound += cost
            value += (rad + v) * jp
            # Compare derivatives throughout the face, first transporting
            # East's motion and then allowing the West-relative correction.
            radius = 2 * alpha * x + abs(contrast) * x * x + b * y * (2 * (wn + x) + y)
            if jm >= radius:
                hi = lo
            elif jp <= -radius:
                lo = hi
            tightened.append((lo, hi))
            direct.append(lo if jm + jp >= 0 else hi)
        require(bound <= value, "inconsistent opposing witnesses")
        return bound, value, tuple(tightened), tuple(direct)

    def minimize(self, rad, diff, word, k):
        n = len(self.edges)
        root = ((-1, 1),) * n
        point = self.null
        best = worst = arg = 0
        seen = set()
        steps = []
        frozen = 0
        while (root, point) not in seen:
            seen.add((root, point))
            lower, upper, tight, move = self.enclosure(rad, diff, word, k, root, point)
            if not steps or lower > best:
                best = lower
            if not steps or upper < worst:
                worst = upper
                arg = point
            require(best <= worst, "incompatible certificates")
            f = sum(a == b for a, b in tight)
            probe = "".join(".+-"[v] for v in point)
            accepted = "".join(".+-"[a] if a == b else "." for a, b in tight)
            steps.append((probe, accepted))
            if root == tight and (f == n or len(steps) > n + 5):
                break
            root = tight
            point = move
            frozen = f
        return best, worst, arg, frozen, steps

    def nominal(self, word, k):
        """Check the Gram contraction against each retained prior edge row."""
        result = []
        for side, (den, drops) in enumerate(self.response(1, self.null)):
            scores = []
            extra = self.launch[str(word)]
            for c, z in zip(self.coeffs, drops, strict=True):
                raw = (
                    gram(z, self.gram, z)
                    + k * sum(i * j for i, j in zip(z, extra, strict=True)) ** 2
                )
                costs = c[side] * raw * 50000
                scores.append((costs // (den * den), ceiling(costs, den * den)))
            result.append(scores)
        return [[*a, *b] for a, b in zip(*result, strict=True)]
