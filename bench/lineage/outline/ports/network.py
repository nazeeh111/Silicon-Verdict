"""Load the pin experiment and certify energy bounds using integers only."""

import json
import re
import struct
from collections import Counter, deque
from fractions import Fraction
from functools import cache
from pathlib import Path

from asic.accumulator.study import unpack
from manufacturing.records import digest, formatted, require, tree

from .. import audit

HERE = Path(__file__).resolve().parent
SCRATCH = HERE.parents[3] / "build" / "outline-port-solve"
PLAN = "417b1107bdf9a7788cdeda8acdf1feffae27d55511524ca1a12982a28f164789"
REFERENCE = ("VGND", "VPWR")
BUSES = ("ui_in", "uo_out", "uio_in", "uio_out", "uio_oe")
PINS = ("clk", "ena", "rst_n", *(f"{name}[{i}]" for name in BUSES for i in range(8)))
BOUNDARY = (*PINS, *REFERENCE)
TESTS = {k: (k,) for k in PINS}
TESTS["all_ui"] = tuple(f"ui_in[{i}]" for i in range(8))
UNIT = 100_000
Q = 1_000_000_000
DEN = UNIT * Q**2
VIEWS = ("bare", "filler", "drawing")


@cache
def units(token):
    value = audit.amount_ff(token) * UNIT
    require(value.denominator == 1 and value >= 0, "negative or insufficient precision")
    return value.numerator


def source(which="first", fetch=False):
    require(digest((HERE / "plan.md").read_bytes()) == PLAN, "plan changed")
    meta = audit.load(which, False, False)
    _, commit, expected = audit.PINS[which]
    files = tree(commit, fetch)
    require(
        digest(files.pop("manifest.json")) == expected and files.pop("README.md"),
        "archive provenance",
    )
    response = files.pop("audit/response.json")
    require(
        json.loads(response) == meta
        and set(files) == {"audit/" + v + ".json" for v in VIEWS},
        "extract inventory",
    )
    for view in VIEWS:
        payload = files["audit/" + view + ".json"]
        blob = json.loads(payload)
        details = meta["profiles"][view]
        require(blob["sha256"] == details["rows_sha256"], "row commitment")
        yield view, unpack(blob), details


def graph(lines, meta):
    stats = Counter()
    names = set()
    edges = Counter()
    total = 0
    # Retain self and zero terms in the inventory. Their energies are zero.
    for j, row in enumerate(lines):
        items = row.split()
        require(
            len(items) in (4, 6)
            and items[0] == "C" + str(j)
            and items[4:] in ([], [";", "**FLOATING"]),
            "altered row",
        )
        a, b = items[1:3]
        c = units(items[3])
        total += c
        stats["zero"] += int(c == 0)
        stats["positive"] += int(c > 0)
        stats["self"] += int(a == b)
        stats["floating_annotation"] += int(len(items) == 6)
        names.update([a, b])
        if c and a != b:
            edges[min(a, b), max(a, b)] += c
    require(
        len(lines) == meta["capacitors"] == stats["positive"] + stats["zero"]
        and all(stats[k] == meta["signs"][k] for k in ("positive", "zero"))
        and Fraction(total, UNIT) == Fraction(*meta["sum_ff"]),
        "incomplete extraction",
    )
    require(
        set(BOUNDARY) <= names
        and all(
            x.startswith("sg13cmos5l_") or re.fullmatch(r"m[2345]_[0-9]+_[0-9]+#", x)
            for x in names - set(BOUNDARY)
        ),
        "unrecognized or missing terminal",
    )
    return Network(BOUNDARY, names, edges), {
        **stats,
        "rows": len(lines),
        "sum_units": total,
        "source_rows_sha256": meta["rows_sha256"],
        "nodes": len(names),
        "positive_edges": len(edges),
        "source_gds": meta["gds"],
    }


class Network:
    """A resistance analogue with boundary nodes first and no self-couplings."""

    def __init__(self, boundary, names, edges):
        require(
            len(set(boundary)) == len(boundary) > 0 and set(boundary) <= names,
            "fixed boundary",
        )
        self.border = tuple(boundary)
        self.fixed = len(boundary)
        self.names = [*boundary, *sorted(names - set(boundary))]
        self.idx = {name: i for i, name in enumerate(self.names)}
        self.links = []
        self.adj = [[] for _ in names]
        for (a, b), c in sorted(edges.items()):
            require(
                a != b and type(c) is int and c > 0 and (b, a) not in edges,
                "positive symmetric graph",
            )
            i, j = self.idx[a], self.idx[b]
            self.links.append((i, j, c))
            self.adj[i].append((j, c))
            self.adj[j].append((i, c))
        # Multi-source spanning forest. Route imbalance toward the nearest
        # boundary by edge count. Ties use the declared node order.
        roots = range(self.fixed)
        parents = {i: None for i in roots}
        work = deque(roots)
        self.paths = []
        while work:
            j = work.popleft()
            for i, c in sorted(self.adj[j]):
                if i not in parents:
                    parents[i] = j
                    work.append(i)
                    self.paths.append((i, j, c))
        self.active = sorted(set(parents) - set(roots))
        self.isolated = sorted(set(range(len(names))) - set(parents))
        self.hash = digest(formatted({"order": self.names, "edges": self.links}))

    def clamps(self, drive):
        hot = {self.idx[x] for x in drive}
        require(
            0 < len(hot) == len(drive) and max(hot) < self.fixed, "unbound excitation"
        )
        return hot

    def grounded(self, hot):
        counts = dict.fromkeys(("rail", "pin", "internal"), 0)
        for i in hot:
            for j, c in self.adj[i]:
                if j in hot:
                    continue
                group = (
                    "internal"
                    if j >= self.fixed
                    else "rail"
                    if self.names[j] in REFERENCE
                    else "pin"
                )
                counts[group] += c
        return counts

    def certify(self, drive, buf):
        """Upper and lower Dirichlet energy bounds independent of the solver."""
        hot = self.clamps(drive)
        require(len(buf) == 4 * len(self.active), "potential inventory")
        values = struct.unpack("<" + "I" * len(self.active), buf)
        require(all(0 <= u <= Q for u in values), "potential outside unit interval")
        x = [0] * len(self.names)
        for i in hot:
            x[i] = Q
        for i, u in zip(self.active, values, strict=True):
            x[i] = u
        current = [0] * len(x)
        energy = 0
        for i, j, c in self.links:
            delta = x[i] - x[j]
            charge = delta * c
            current[i] += charge
            current[j] -= charge
            energy += charge * delta
        require(
            sum(current) == 0 and sum(i * v for i, v in zip(current, x)) == energy,
            "energy and charge differ",
        )
        # Independent maximum-principle enclosure from the bilinear identity.
        flux = sum(current[i] for i in hot)
        residual = current[self.fixed :]
        lo = Q * (flux + sum(min(0, r) for r in residual))
        hi = Q * (flux + sum(max(0, r) for r in residual))
        # Energy error <= sum of squared tree flow / edge weight. Round each
        # nonnegative term upward in integer units of 1/(UNIT*Q^2) fF.
        price = 0
        for i, j, c in reversed(self.paths):
            flow = current[i]
            current[j] += flow
            current[i] -= flow
            price += (flow**2 + c - 1) // c
        require(
            not any(current[self.fixed :]) and sum(current) == 0, "unrouted imbalance"
        )
        clamped = self.grounded(hot)
        lower = max(0, lo, energy - price)
        upper = min(energy, hi, sum(clamped.values()) * Q**2)
        require(lower <= upper, "nonintersecting bounds")
        return {
            "grounded": clamped,
            "energy": energy,
            "flow_cost_upper": price,
            "flux_bounds": [lo, hi],
            "effective": [lower, upper],
            "potential_sha256": digest(buf),
        }
