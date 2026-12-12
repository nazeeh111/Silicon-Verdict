"""Independent graph-based estimate for the pinned SG13G2 NLDM views only.

Cell/rise and cell/fall delays are in ns. Capacitances in pF. A pin's
extreme arrival carries the slew from the same arc. No statistical claim.
"""

from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from math import isclose, isfinite
import re

from library import LIB, LEF

REG = "sg13g2_dfrbpq_1"
EDGES = ("rise", "fall")
CLOCK_SLEW = 0.1
UNCERTAINTY = 0.1


def blocks(s, name, indent):
    # Deliberately only the regular indentation of this pinned library.
    pattern = rf"^ {{{indent}}}{name} \(([^)]*)\) \{{\n(.*?)^ {{{indent}}}\}}"
    yield from re.findall(pattern, s, re.M | re.S)


def prop(data, name, default=None):
    item = re.search(rf"^ +{name} : (.*?);", data, re.M)
    return item[1].strip('"') if item else default


def axis(values, query):
    if not isfinite(query):
        raise ValueError("nonfinite query")
    idx = min(max(0, bisect_right(values, query) - 1), len(values) - 2)
    frac = (query - values[idx]) / (values[idx + 1] - values[idx])
    return idx, min(1, max(0, frac)), not (0 <= frac <= 1)


@dataclass(frozen=True)
class Table:
    x: tuple
    y: tuple
    z: tuple

    def __post_init__(self):
        if (
            len(self.x) < 2
            or len(self.y) < 2
            or len(self.x) * len(self.y) != len(self.z)
            or any(a >= b for v in (self.x, self.y) for a, b in zip(v, v[1:]))
            or not all(map(isfinite, self.x + self.y + self.z))
        ):
            raise ValueError("malformed table")

    def value(self, x, y):
        i, f, c1 = axis(self.x, x)
        j, g, c2 = axis(self.y, y)
        k = len(self.y)
        n = k * i + j
        a = self.z
        return (
            (1 - f) * ((1 - g) * a[n] + g * a[n + 1])
            + f * ((1 - g) * a[n + k] + g * a[n + k + 1])
        ), int(c1 or c2)


def table(s):
    def vector(what):
        body = re.search(rf"{what} \((.*?)\);", s, re.S)[1]
        return tuple(map(float, re.findall(r"-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?", body)))

    return Table(vector("index_1"), vector("index_2"), vector("values"))


@lru_cache(None)
def shapes():
    lef = LEF.read_text()
    return {
        n: (float(w), float(h))
        for n, w, h in re.findall(
            r"^MACRO (\w+)\n(?:(?!^END ).)*?^  SIZE ([\d.]+) BY ([\d.]+) ;",
            lef,
            re.S | re.M,
        )
    }


@lru_cache(None)
def cells(corner):
    data = LIB[corner].read_text()
    for term in [
        'time_unit : "1ns";',
        "capacitive_load_unit (1,pf);",
        "variable_1 : constrained_pin_transition;",
        "variable_2 : related_pin_transition;",
        "variable_1 : input_net_transition;",
        "variable_2 : total_output_net_capacitance;",
    ]:
        if term not in data:
            raise ValueError("unexpected library format")
    return dict(blocks(data, "cell", 2))


@lru_cache(None)
def view(corner, kind):
    block = cells(corner)[kind]
    area = float(prop(block, "area"))
    w, h = shapes()[kind]
    # Pin discrepancies instead of silently trusting the smaller estimate.
    known = {
        "sg13g2_a22oi_1": (10.8486, 10.8864),
        "sg13g2_sdfrbpq_2": (72.576, 65.3184),
    }
    if not isclose(w * h, area, abs_tol=1e-5) and known.get(kind) != (
        area,
        round(w * h, 5),
    ):
        raise ValueError(f"LEF/Liberty area disagreement in {kind}: {w * h} vs {area}")
    cap = {}
    arcs = defaultdict(list)
    for pin, body in blocks(block, "pin", 4):
        if prop(body, "direction") == "input":
            cap[pin] = float(prop(body, "capacitance"))
        for _, arc in blocks(body, "timing", 6):
            arc_type = prop(arc, "timing_type", "combinational")
            if arc_type not in (
                "combinational",
                "rising_edge",
                "setup_rising",
                "hold_rising",
            ):
                continue
            src = prop(arc, "related_pin")
            t = {}
            for name in (
                "cell_rise",
                "cell_fall",
                "rise_transition",
                "fall_transition",
                "rise_constraint",
                "fall_constraint",
            ):
                for _, part in blocks(arc, name, 8):
                    t[name] = table(part)
            arcs[src, pin, arc_type].append((prop(arc, "timing_sense", "non_unate"), t))
    if not arcs:
        raise ValueError(kind)
    return area, cap, dict(arcs)


def design(dut):
    sources = {
        net: f"{name}[{i}]"
        for name in ("a", "b")
        for i, net in enumerate(dut["ports"][name]["bits"])
    }
    sinks = dut["ports"]["y"]["bits"]
    if len(sources) != 16 or len(sinks) != 8:
        raise ValueError("interface")
    seen = set(sources)
    todo = []
    for name, c in dut["cells"].items():
        if any(
            len(v) != 1 or not isinstance(v[0], int) for v in c["connections"].values()
        ):
            raise ValueError("vector or constant pin")
        wires = {p: v[0] for p, v in c["connections"].items()}
        (out,) = [p for p in wires if c["port_directions"][p] == "output"]
        y = wires.pop(out)
        todo.append((name, c["type"], out, y, wires))
    gates = []
    while todo:
        before = len(todo)
        pending = []
        for rec in todo:
            _, _, _, y, inputs = rec
            if not set(inputs.values()) <= seen:
                pending.append(rec)
                continue
            if y in seen:
                raise ValueError("second driver")
            seen.add(y)
            gates.append(rec)
        if len(pending) == before:
            raise ValueError("cycle or missing driver")
        todo = pending
    if not set(sinks) <= seen:
        raise ValueError("undriven output")
    return sources, sinks, gates


def evaluate(net, corner, add_ff=0.0, wire_pf=None, transport=None):
    """Optional transport gives RC sink delay, launch and capture clocks in ns."""
    transport = transport or {}
    clock_at = transport.get("launch", {})
    capture_at = transport.get("capture", {})
    delays = transport.get("pins", {})
    sources, sinks, gates = net
    _, ffcap, ffarcs = view(corner, REG)
    load = defaultdict(float)
    for y in sinks:
        load[y] += ffcap["D"]
    physical = area = 0.0
    for _, kind, _, _, wires in gates:
        a, caps, _ = view(corner, kind)
        area += a
        w, h = shapes()[kind]
        physical += w * h
        if set(wires) != set(caps):
            raise ValueError("missing arc input " + kind)
        for pin, src in wires.items():
            load[src] += caps[pin]
    for k in load:
        load[k] += add_ff / 1000 + (wire_pf or {}).get(k, 0)
    if set(load) != set(sources) | {r[3] for r in gates}:
        raise ValueError("floating gate")
    clamped = queries = 0

    def lookup(tab, x, y):
        nonlocal clamped, queries
        value, clip = tab.value(x, y)
        clamped += clip
        queries += 1
        return value

    def stage(latest):
        pick = max if latest else min
        arrivals = {}

        def propagate(parent, out, edge, t, step):
            prior, transition, path = parent
            start = clamped
            delay = lookup(t["cell_" + edge], transition, load[out])
            slew = lookup(t[edge + "_transition"], transition, load[out])
            return (
                prior + delay,
                slew,
                path + ((step, edge, round(delay * 1000, 3), clamped - start),),
            )

        for key, name in sources.items():
            for edge in EDGES:
                arcs = ffarcs["CLK", "Q", "rising_edge"]
                arrivals[key, edge] = pick(
                    propagate(
                        (*clock_at.get(key, (0.0, CLOCK_SLEW)), ()), key, edge, t, name
                    )
                    for _, t in arcs
                )
        for name, kind, out, y, wires in gates:
            _, _, arcs = view(corner, kind)
            for edge in EDGES:
                options = []
                for p, src in wires.items():
                    for sense, t in arcs[p, out, "combinational"]:
                        if sense not in (
                            "non_unate",
                            "positive_unate",
                            "negative_unate",
                        ):
                            raise ValueError(sense)
                        for prev in EDGES:
                            if sense != "non_unate" and (sense == "positive_unate") != (
                                edge == prev
                            ):
                                continue
                            parent = arrivals[src, prev]
                            if transport:
                                parent = (
                                    parent[0] + delays[name, p],
                                    parent[1],
                                    parent[2],
                                )
                            options.append(
                                propagate(parent, y, edge, t, f"{kind}:{p}:{y}")
                            )
                arrivals[y, edge] = pick(options)
        candidates = []
        check = "setup_rising" if latest else "hold_rising"
        for i, y in enumerate(sinks):
            for edge in EDGES:
                arrival, slew, path = arrivals[y, edge]
                ck, cs, capture_delay = capture_at.get(i, (0.0, CLOCK_SLEW, 0.0))
                arrival += capture_delay - ck
                for _, t in ffarcs["CLK", "D", check]:
                    start = clamped
                    delta = lookup(t[edge + "_constraint"], slew, cs)
                    required = (
                        arrival + delta + UNCERTAINTY
                        if latest
                        else arrival - delta - UNCERTAINTY
                    )
                    candidates.append((required, i, delta, path, clamped - start))
        value, i, delta, path, cc = pick(candidates)
        return round(1000 * value, 3), dict(
            endpoint=i,
            path_clips=cc + sum(r[3] for r in path),
            constraint_ps=round(1000 * delta, 3),
            arcs=path,
        )

    period, late = stage(True)
    hold, early = stage(False)
    return dict(
        area_um2=round(physical, 5),
        liberty_area_um2=round(area, 5),
        required_ps=period,
        hold_margin_ps=hold,
        clipped=clamped,
        lookups=queries,
        peak_load_ff=round(1000 * max(load.values()), 4),
        setup=late,
        hold=early,
    )
