"""Read a Magic SPICE text as data. Keep exact capacitances and MOS terminals."""

import json
from collections import Counter
from decimal import Decimal
from functools import lru_cache

from asic.accumulator.study import unpack
from asic.recurrence import archives
from manufacturing import dsp_pex
from manufacturing.records import digest, require

from . import graph

PIN = "ca384216c1759c7af5a01936a42cb2eedbbf819604a1d687b4d9c0b249d2381c"
CASES = ("bare", "filler", "drawing")
PREFIX = "audit/pex/dsp/reports/"
FACTORS = {"n": -9, "u": -6, "p": -12, "f": -15, "a": -18}
# All arithmetic uses decimal values. Capacitors in the raw graph use integer
# multiples of 10^-24 F (one billionth of a fF).
PER_FF = 10**9
PARAMS = ("ad", "as", "pd", "ps")


def receipt():
    require(
        digest((dsp_pex.STORE / "dsp-extract.json").read_bytes()) == PIN,
        "changed workflow",
    )
    items, r = archives.read(
        "dsp-extract", ["response.json"], root=dsp_pex.STORE, prefix=PREFIX
    )
    return items["response.json"], r


def exported(fetch=False):
    report, r = receipt()
    files = archives.raw(r, "dsp-extract", fetch)
    for k in CASES:
        body = unpack(json.loads(files[PREFIX + k + ".json"]))
        require(
            digest(body.encode()) == report["records"][k]["text_sha256"],
            "SPICE bytes " + k,
        )
        yield k, body


@lru_cache(100000)
def si(token):
    if token[-1] in FACTORS:
        n = Decimal(token[:-1]).scaleb(FACTORS[token[-1]])
    else:
        n = Decimal(token)
    require(n.is_finite(), "nonfinite value")
    return n


@lru_cache(100000)
def amount(value):
    n = si(value).scaleb(24)
    require(n == n.to_integral(), "unknown precision")
    return int(n)


def ff(x):
    """Display exact F quantities in fF without binary rounding."""
    return format(Decimal(x).scaleb(-9), "f")


class Extracted:
    def __init__(self, text):
        self.edges = Counter()
        self.devices = Counter()
        self.geometry = Counter()
        self.incident = Counter()
        self.caps = Counter()
        self.load = Counter()
        self.annotations = Counter()
        self.signs = Counter()
        self.tags = Counter()
        self.series = Counter()
        for row in text.splitlines():
            if not row or row[0] == "*":
                continue
            fields = row.split()
            marker = fields[0]
            letter = marker[0]
            require(
                letter in ("C", "X") and marker == letter + str(self.series[letter]),
                "element order",
            )
            self.series[letter] += 1
            if letter == "X":
                raw, n, p = graph.device(fields)
                require(
                    n == 1 and set(p) == set(PARAMS) | {"w", "l"},
                    "not a single emitted finger",
                )
                self.edges[graph.edge(*raw)] += 1
                self.devices[raw, tuple(p[k] for k in PARAMS)] += 1
                _, _, _, _, _, d, s = raw
                for key, node in zip(PARAMS, (d, s, d, s), strict=True):
                    self.geometry[key[0], node] += si(p[key])
            else:
                _, x, y, value, *suffix = fields
                require(
                    suffix in ([], [";", "**FLOATING"]),
                    "unhandled capacitor annotation",
                )
                require(x != y, "self-loop on capacitor")
                a, b = sorted((x, y))
                qty = amount(value)
                if suffix:
                    self.annotations["floating"] += 1
                    self.annotations["floating_nonzero"] += int(qty != 0)
                self.signs[
                    "zero" if qty == 0 else "positive" if qty > 0 else "negative"
                ] += 1
                self.caps[a, b, qty] += 1
                self.load[a, b] += qty
                self.incident[a] += qty
                self.incident[b] += qty
        self.nodes = graph.nodes(self.edges)
        self.other = set(self.incident) - self.nodes
        require(
            self.nodes <= self.incident.keys()
            and sum(self.incident.values()) == 2 * sum(self.load.values()),
            "capacitance coverage",
        )

    def summary(self):
        return {
            "fingers": sum(self.edges.values()),
            "unique": len(self.edges),
            "signature": graph.multiset(self.edges),
            "nets": len(self.nodes),
            "capacitor_only": len(self.other),
            "cells_only": sum(n.startswith("sg13cmos5l_fill_") for n in self.other),
            "annotations": dict(self.annotations),
            "signs": dict(self.signs),
            "capacitor_rows": sum(self.caps.values()),
            "endpoint_pairs": len(self.load),
            "total_ff": ff(sum(self.load.values())),
            "geometry_nodes": len(self.geometry),
        }


def changes(a, b):
    require(a.nodes == b.nodes and a.edges == b.edges, "changed circuit")
    deltas = {
        key: b.geometry[key] - a.geometry[key]
        for key in set(a.geometry) | set(b.geometry)
    }
    altered = {t + "-" + k: str(x) for (t, k), x in deltas.items() if x}
    raw = b.devices - a.devices
    before = a.devices - b.devices
    require(
        Counter(x for x, p in raw.elements())
        == Counter(x for x, p in before.elements()),
        "ordered transistor terminals changed",
    )
    output = {}
    for i, k in enumerate(PARAMS):
        initial = Counter((t, p[i]) for t, p in before.elements())
        final = Counter((t, p[i]) for t, p in raw.elements())
        output[k] = sum((initial - final).values())
    overlap = set(a.load) & set(b.load)
    common = sum((a.caps & b.caps).values())
    effects = {k: b.incident[k] - a.incident[k] for k in a.nodes}
    counts = Counter(
        "lower" if x < 0 else "higher" if x > 0 else "same" for x in effects.values()
    )
    return {
        "updated_mos_rows": sum(raw.values()),
        "changed_parameters": output,
        "geometry_changes": len(altered),
        "geometry_by_node_si": altered,
        "overlap": len(overlap),
        "changed_common_value": sum(a.load[k] != b.load[k] for k in overlap),
        "pairs_removed": len(a.load) - len(overlap),
        "pairs_added": len(b.load) - len(overlap),
        "matched_terms": common,
        "removed": sum(a.caps.values()) - common,
        "added": sum(b.caps.values()) - common,
        "incident_nets": dict(counts),
        "total_delta_ff": ff(sum(b.load.values()) - sum(a.load.values())),
    }
