"""Bracket single-terminal capacitance without floating-point arithmetic.

Capacitances are in integer multiples of 1e-24 F. A voltage of Q denotes 1.
Every other transistor-connected node is clamped at zero.
"""

from collections import Counter, defaultdict
from heapq import heapify, heappop, heappush

from manufacturing.records import require

Q = 10**12
TOL = 10**4
LIMIT = 200


def project(terminals, conductors, edges):
    """Keep the entire floating submatrix and every selected source column."""
    require(set(terminals.values()) <= set(conductors), "unidentified driven node")
    names = sorted({n for pair in edges for n in pair if n not in conductors})
    floating = dict(zip(names, range(len(names)), strict=True))
    diag = [0] * len(names)
    mutual = []
    clamp = Counter()
    driven = defaultdict(list)
    keep = set(terminals.values())
    for (a, b), w in edges.items():
        require(a < b and type(w) is int and w >= 0, "non-passive or unordered edge")
        if not w:
            continue
        for x, y in ((a, b), (b, a)):
            if x in floating:
                diag[floating[x]] += w
            elif x in keep:
                clamp[x] += w
                if y in floating:
                    driven[x].append([floating[y], w])
        if a in floating and b in floating:
            mutual.append([floating[a], floating[b], w])
    return {
        "floating": names,
        "diagonal": diag,
        "mutual": sorted(mutual),
        "sources": {
            name: [clamp[node], sorted(driven[node])]
            for name, node in sorted(terminals.items())
        },
    }


def ceil(value, scale):
    return -(-value // scale)


class Passive:
    def __init__(self, model):
        self.model = model
        self.d = model["diagonal"]
        self.adj = [{} for _ in self.d]
        labels = model["floating"]
        require(
            len(self.d) == len(labels) == len(set(labels))
            and labels == sorted(labels)
            and all(type(n) is int and n >= 0 for n in self.d),
            "floating inventory",
        )
        for j, k, w in model["mutual"]:
            require(
                0 <= j < k < len(labels)
                and k not in self.adj[j]
                and type(w) is int
                and w > 0,
                "bad mutual",
            )
            self.adj[j][k] = w
            self.adj[k][j] = w
        sums = [sum(row.values()) for row in self.adj]
        for total, links in model["sources"].values():
            require(
                type(total) is int
                and total >= sum(b for _, b in links)
                and len(dict(links)) == len(links),
                "bad source",
            )
            for j, b in links:
                require(
                    type(j) is int
                    and 0 <= j < len(labels)
                    and type(b) is int
                    and b > 0,
                    "invalid incidence",
                )
                sums[j] += b
        require(
            all(a <= b for a, b in zip(sums, self.d, strict=True)),
            "non-passive boundary",
        )

        self.components = {}
        self.sizes = {}
        for j in range(len(self.d)):
            if j not in self.components:
                island = self.closure([j])
                self.sizes[j] = len(island)
                self.components.update(dict.fromkeys(island, j))

    def closure(self, b):
        todo = list(b)
        active = set(todo)
        while todo:
            v = todo.pop()
            for k in self.adj[v]:
                if k not in active:
                    active.add(k)
                    todo.append(k)
        return sorted(active)

    def enclosure(self, total, cut, b, x):
        """Minimize the affine supporting plane over the unit voltage box."""
        scale = Q * Q
        energy = total * scale
        debit = 0
        for j, v in x.items():
            require(0 <= v <= Q, "voltage range")
            source = b.get(j, 0) * Q
            r = self.d[j] * v - sum(w * x[k] for k, w in self.adj[j].items()) - source
            energy += v * (r - source)
            debit += 2 * max(v * r, (v - Q) * r)
        lo = max(cut, (energy - debit) // scale)
        hi = min(total, ceil(energy, scale))
        require(cut <= lo <= hi <= total, "inconsistent enclosure")
        return lo, hi

    def check_flux(self, total, b, x, lo, hi):
        """Second identity, using the charge seen at the driven terminal.

        Start with injected charge b*Q. Each relaxation has nonnegative
        remaining charge f=b*Q-Mx. By symmetry b'(v-x/Q)=v'f/Q, where 0<=v<=1
        solves Mv=b. This bounds source charge independently of the tangent.
        """
        remaining = Counter({j: w * Q for j, w in b.items()})
        for k, val in x.items():
            remaining[k] -= self.d[k] * val
            for u, w in self.adj[k].items():
                remaining[u] += w * val
        require(all(n >= 0 for n in remaining.values()), "charge residual")
        line = total * Q - sum(w * x[k] for k, w in b.items())
        lower = (line - sum(remaining.values())) // Q
        upper = ceil(line, Q)
        require(lo <= upper and hi >= lower, "charge and energy disagree")
        return [max(0, lower), upper]

    def solve(self, name):
        """Compute the same integer sweeps while visiting only changing nodes."""
        total, neighbors = self.model["sources"][name]
        b = dict(neighbors)
        cut = total - sum(b.values())
        x = dict.fromkeys(b, 0)
        remaining = {j: w * Q for j, w in b.items()}
        lo, hi = cut, total
        sweeps = 0
        ss = Q * Q
        while sweeps < LIMIT and hi - lo > TOL:
            # An index enters the heap once when its next update is nonzero.
            # An already visited neighbor waits until the next sweep.
            heap = [j for j, v in remaining.items() if v >= self.d[j]]
            heapify(heap)
            while heap:
                j = heappop(heap)
                step, remaining[j] = divmod(remaining[j], self.d[j])
                x[j] = x.get(j, 0) + step
                require(0 < x[j] <= Q and step > 0, "voltage range")
                for k, c in self.adj[j].items():
                    prev = remaining.get(k, 0)
                    remaining[k] = prev + step * c
                    if k > j and prev < self.d[k] <= remaining[k]:
                        heappush(heap, k)
            # r = b Q - Mx is nonnegative. The energy is total Q² - b' x Q - r' x.
            rx = sum(v * remaining[j] for j, v in x.items())
            energy = total * ss - Q * sum(w * x[j] for j, w in neighbors) - rx
            debit = 2 * (sum(remaining.values()) * Q - rx)
            hi = min(hi, ceil(energy, ss))
            lo = max(lo, (energy - debit) // ss)
            require(lo <= hi, "empty interval")
            sweeps += 1
        return {
            "cut": cut,
            "grounded": total,
            "floating": [lo, hi],
            "flux": self.check_flux(total, b, x, lo, hi),
            "active": sum(self.sizes[c] for c in {self.components[j] for j in b}),
            "sweeps": sweeps,
            "wide": hi - lo > TOL,
        }

    def dense(self, name):
        total, neighbors = self.model["sources"][name]
        b = dict(neighbors)
        cut = total - sum(b.values())
        active = self.closure(b)
        x = dict.fromkeys(active, 0)
        lo, hi = cut, total
        sweeps = 0
        while sweeps < LIMIT and hi - lo > TOL:
            for j in active:
                net = b.get(j, 0) * Q + sum(w * x[k] for k, w in self.adj[j].items())
                v = net // self.d[j]
                require(v >= x[j], "iteration lost monotonicity")
                x[j] = v
            lower, upper = self.enclosure(total, cut, b, x)
            lo, hi = max(lo, lower), min(hi, upper)
            require(lo <= hi, "empty intersection")
            sweeps += 1
        return {
            "cut": cut,
            "grounded": total,
            "floating": [lo, hi],
            "flux": self.check_flux(total, b, x, lo, hi),
            "active": len(active),
            "sweeps": sweeps,
            "wide": hi - lo > TOL,
        }
