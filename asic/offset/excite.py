"""Exhaustive logic support of the frozen paths, plus delay-file tap intervals."""

import argparse
import json
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

from asic.recurrence import archives
from characterization.exercise.model import BITS, FULL, Signal, expression, logic
from characterization.exercise.polarity import SENSE
from characterization.library import verify
from characterization.paired.search import DelayTables
from manufacturing.comparison import CORNERS
from manufacturing.records import formatted

from . import assess, census, delivery, proof, stage, timing
from .stage import digest, require

FORECAST = "a6b6a745120fbe6390f1bcc8b935726503fec5ca"
QUESTION = "43fb104d98a2f38f3c98daf17d3bf01988ec847cc2481154f79fca77925f9ece"
DIRECTION = {"rise": 0, "fall": 1}
COUNTS = {
    "offset": (4212, 7050),
    "offsetwide": (4225, 7064),
    "offsetswapwide": (4242, 6733),
}
OUT = stage.ROOT / "build/offset-reports"


@lru_cache(None)
def expected_planes():
    planes = [bytearray(8192) for _ in range(8)]
    for index in range(65536):
        a, q = index % 256, index // 256
        word = (21 * a + 25 * q) % 256
        for bit, row in enumerate(planes):
            row[index // 8] |= ((word >> bit) & 1) << (index % 8)
    return tuple(int.from_bytes(row, "little") for row in planes)


def leaf(index, copy):
    if index < 64:
        return BITS[8 + index % 8]
    if 80 <= index < 88:
        return BITS[index - 80]
    if 64 <= index < 80 or 96 <= index < 104 or 120 <= index < 124:
        return FULL if index in (96, 97, 98, 99, 121) or (copy and index == 103) else 0
    raise ValueError(f"unexpected register {index}")


class Network:
    def __init__(self, net):
        text = net.decode()
        self.cells, self.drivers = census.circuit(text)
        self.registers = proof.state_map(text)
        self.state = {i: k for k, (i, _) in self.registers.items()}
        self.kind = {
            n: k
            for k, n in re.findall(
                r"^ (sg13cmos5l_\w+)\s+(\w+)\s*\(", text, re.MULTILINE
            )
        }
        self.out = {n: p for n, (_, p, _) in self.cells.items()}
        for name, kind in self.kind.items():
            if re.fullmatch("clkload[0-9]+", name):
                require(kind.startswith("sg13cmos5l_inv_"), "unrecognized clock stub")
                self.out[name] = "Y"
        self.pins = {n: p for n, (_, _, p) in self.cells.items()}

    def source(self, n, p):
        wire = self.pins[n][p]
        if wire not in self.drivers:
            return wire
        cell = self.drivers[wire]
        return cell + "." + self.out[cell]

    def evaluate(self, copy):
        """Pairs of packed word truth tables under a settled sample command."""
        values = {}

        def visit(w):
            if w in values:
                return values[w]
            cell = self.drivers.get(w)
            if cell is None or self.out[cell] == "Q":
                if cell is None:
                    if w in {"rst_n", "ena"}:
                        bits = FULL
                    else:
                        m = re.fullmatch(r"(ui|uio)_in\[([0-7])\]", w)
                        require(m, "unknown port " + w)
                        word = 0xAD if m[1] == "ui" else 0x20
                        bits = FULL if word & (1 << int(m[2])) else 0
                else:
                    bits = leaf(self.registers[cell][0], copy)
                delta = FULL if cell == self.state[80] else 0
                before = Signal(bits, FULL ^ delta)
                after = Signal(bits ^ delta, FULL)
            else:
                out = self.out[cell]
                inputs = {p: visit(v) for p, v in self.pins[cell].items() if p != out}
                func = expression(self.kind[cell], out)
                before, after = (
                    logic(
                        func,
                        {
                            k: Signal(v[j], FULL if j else v[2])
                            for k, v in inputs.items()
                        },
                    )
                    for j in (0, 1)
                )
            require(
                not ((before.value ^ after.value) & before.stable),
                "invalid stability bit",
            )
            values[w] = (before.value, after.value, before.stable)
            return values[w]

        for end in range(80):
            wire = self.pins[self.state[end]]["D"]
            before, after, _ = visit(wire)
            expected = BITS[0] if end >= 64 or copy else expected_planes()[end % 8]
            require(
                before == expected
                and after
                == (((expected & BITS[0]) >> 1) | ((expected & (FULL ^ BITS[0])) << 1)),
                f"wrong settled endpoint {end}",
            )
        return values

    def trace(self, row, index, sign, signals):
        start = self.state[80] + "/Q"
        finish = self.state[index] + "/D"
        path = row["source_path"]
        require(
            len(path) % 2 == 0
            and path[0]["pin"] == row["startpoint"] == start
            and path[-1]["pin"] == row["endpoint"] == finish
            and DIRECTION[sign] == int(SENSE[path[0]["sv_transition"]]),
            "path identity",
        )
        switch = stable = FULL
        hops = []
        first = None
        for j in range(0, len(path), 2):
            send, receive = path[j : j + 2]
            driver = send["pin"]
            node, pin = receive["pin"].split("/")
            edge = int(SENSE[send["sv_transition"]])
            require(
                driver == self.source(node, pin).replace(".", "/")
                and edge == int(SENSE[receive["sv_transition"]]),
                "disconnected arc or inconsistent edge",
            )
            wire = self.pins[node][pin]
            old, new, _ = signals[wire]
            changed = old ^ new
            switch &= changed & (old if edge else new)
            if j + 2 < len(path):
                out = path[j + 2]
                require(out["pin"] == node + "/" + self.out[node], "gate connectivity")
                hops.append((node, pin, edge, int(SENSE[out["sv_transition"]])))
                for other, side in self.pins[node].items():
                    if other != pin and other != self.out[node]:
                        stable &= signals[side][2]
            else:
                first = changed & (BITS[0] if sign == "fall" else FULL ^ BITS[0])
        require(first is not None and not (switch & ~first), "non-switch accepted")
        return first, switch, switch & stable, hops


class Timing(DelayTables):
    def __init__(self, net, raw, mode):
        wires, arcs = COUNTS[mode]
        self.read_tables(raw.decode(), net, (wires, arcs, 248, 248))

    def contributions(self, net, end, hops):
        """One variable per physical timing entry, including wire polarity."""
        parts = Counter()
        ranges = {}

        def add(key, limits, scale=1):
            require(ranges.setdefault(key, limits) == limits, "changed interval")
            parts[key] += scale

        def arc(n, p, d, scale=1):
            add(("arc", n, p, d), self.arcs[n, p, d], scale)

        def wire(n, p, d, scale=1):
            add(("net", n, p, d), self.interconnect(n, p, d), scale)

        launch, capture = net.state[80], net.state[end]
        arc(launch, "CLK", hops[0][2])
        for n, p, r, f in hops:
            wire(n, p, r)
            arc(n, p, f)
        last = hops[-1][3]
        wire(capture, "D", last)
        add(("setup", capture, last), self.setup[capture, last])
        add(("uncertainty",), (250, 250))
        for reg, factor in ((launch, 1), (capture, -1)):
            current, p = reg, "CLK"
            seen = set()
            while True:
                require(current not in seen, "clock cycle")
                seen.add(current)
                wire(current, p, 0, factor)
                d = net.source(current, p)
                if d == "clk":
                    break
                current, out = d.split(".")
                require(
                    out == "X" and net.kind[current].startswith("sg13cmos5l_buf_"),
                    "clock tree",
                )
                p = "A"
                arc(current, p, 0, factor)
        return {k: (v, ranges[k]) for k, v in parts.items() if v}


def interval(*terms):
    """Bound a signed sum after collecting coefficients on shared arcs."""
    co = Counter()
    table = {}
    for sign, variables in terms:
        for name, (count, limits) in variables.items():
            require(table.setdefault(name, limits) == limits, "timing entry drift")
            co[name] += sign * count
    lo = hi = 0
    for key, m in co.items():
        a, b = table[key]
        lo += m * (a if m >= 0 else b)
        hi += m * (b if m >= 0 else a)
    require(lo <= hi, "interval order")
    return [lo, hi]


def order(bounds):
    return 1 if bounds[0] > 0 else -1 if bounds[1] < 0 else 0


def compare_taps(levels, terms):
    bound = [interval((1, t)) for t in terms]
    rows = []
    for idx in range(15):
        x, y = bound[idx : idx + 2]
        delta = levels[idx + 1] - levels[idx]
        external = [y[0] - x[1], y[1] - x[0]]
        paired = interval((-1, terms[idx]), (1, terms[idx + 1]))
        require(
            external[0] <= paired[0] <= paired[1] <= external[1], "non-nested contrast"
        )
        rows.append(
            {
                "prior_stage": 110 + idx,
                "static_delta_fs": delta,
                "separate_ps": external,
                "common_ps": paired,
            }
        )
    return {"absolute_ps": bound, "adjacent": rows}


@lru_cache(None)
def words_for(edge):
    return [(a | DIRECTION[edge]) + (q << 8) for a, q in stage.trials()]


def mask_stats(bits, edge):
    words = words_for(edge)
    return {
        "count": bits.bit_count(),
        "reference": sum((bits >> v) & 1 for v in words[1:]),
        "example": (bits >> words[0]) & 1,
        "first": (bits & -bits).bit_length() - 1 if bits else None,
        "sha256": digest(bits.to_bytes(8192, "little")),
    }


def combine(lines, sign):
    out = {}
    for name, indices in lines.items():
        require(len(indices) > 0, "missing contrast")
        picks = {}
        for j, label in enumerate(("endpoint", "settled", "robust")):
            overlap = FULL
            for row in indices:
                overlap &= row[j]
            picks[label] = mask_stats(overlap, sign)
        out[name] = picks
    return out


def model(mode, corner, doc, net, traces, sdf, sources):
    payload = {
        k: {name: timing.unpack(value) for name, value in view["files"].items()}
        for k, view in traces["views"].items()
    }
    computed = timing.summarize(payload, doc)
    original = assess.PANEL / f"{mode}-{corner}.rpt"
    require(formatted(computed) == original.read_bytes(), "changed STA summary")
    table = Timing(net, sdf, mode)
    out = {}
    for view in timing.OBSERVATIONS:
        signals = sources[view]
        for sign in DIRECTION:
            name = view + "-" + sign
            report = payload[view]
            details = computed[view][sign]
            targets = {}
            lines = []
            tap_terms = []
            for bank, expected in (("lanes", range(64)), ("taps", range(64, 80))):
                values = timing.rows(
                    report[bank + "_" + sign + ".json"], doc["registers"]
                )
                require(set(values) == set(expected), "path coverage")
                for key in expected:
                    seq = values[key][2]
                    basic, settled, robust, hops = net.trace(seq, key, sign, signals)
                    require(
                        basic and robust <= settled and not robust & ~settled,
                        "invalid path support",
                    )
                    targets[key] = (basic, settled, robust)
                    line = {
                        "end": key,
                        "fs": details[key]["period_fs"],
                        **combine({"mask": [targets[key]]}, sign)["mask"],
                    }
                    lines.append(line)
                    if key >= 64:
                        require(
                            robust.bit_count() == 32768,
                            "reference is not single-switch",
                        )
                        tap_terms.append(table.contributions(net, key, hops))
            subsets = {"bit7": list(range(7, 64, 8))}
            for method in stage.METHODS:
                keys = [j for j in range(64) if doc["methods"][j // 8] == method]
                high = max(lines[j]["fs"] for j in keys)
                subsets[method] = [j for j in keys if lines[j]["fs"] == high]
            subsets["together"] = [j for k in stage.METHODS for j in subsets[k]]
            combined = combine(
                {k: [targets[t] for t in ids] for k, ids in subsets.items()}, sign
            )
            out[name] = {
                "rows": lines,
                "selected": subsets,
                "joint": combined,
                "taps": compare_taps([row["fs"] for row in lines[64:]], tap_terms),
            }
            print(
                mode,
                corner,
                name,
                "unsupported",
                sum(x["robust"]["count"] == 0 for x in lines[:64]),
                "all bit 7",
                combined["bit7"]["robust"]["count"],
                "tied maxima",
                combined["together"]["robust"]["count"],
                "112 to 113",
                out[name]["taps"]["adjacent"][2],
                flush=True,
            )
    require(
        all(
            out["filter-" + s]["taps"] == out["bypass-" + s]["taps"] for s in DIRECTION
        ),
        "different tap paths under bypass",
    )
    return {
        "schema": "sv-offset-excitation-1",
        "layout": mode,
        "corner": corner,
        "physical": False,
        "approved": False,
        "forecast": FORECAST,
        "pin": QUESTION,
        "report_sha256": digest(original.read_bytes()),
        "sdf_sha256": digest(sdf),
        "conditions": out,
    }


def evaluate(fetch=False, example=False):
    require(
        digest((stage.HERE / "excitation.md").read_bytes()) == QUESTION,
        "changed question",
    )
    verify(fetch)
    receipt = json.loads((assess.PANEL / (assess.JOB + ".json")).read_bytes())
    require(
        receipt["pin"]["commit"] == assess.ARCHIVE
        and receipt["pin"]["run"] == assess.RUN,
        "timing provenance",
    )
    raw = archives.raw(receipt, assess.JOB, fetch)
    for mode in ["offsetwide"] if example else delivery.RUNS:
        doc, verilog, _, _, delays = delivery.read(mode, fetch)
        graph = Network(verilog)
        signals = {v: graph.evaluate(v == "bypass") for v in timing.OBSERVATIONS}
        for corner in ["tt"] if example else CORNERS:
            stem = f"{mode}-{corner}"
            data = json.loads(raw[assess.PREFIX + stem + ".json"])
            yield stem, model(mode, corner, doc, graph, data, delays[corner], signals)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--example", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--out", type=Path, default=OUT)
    opts = cli.parse_args()
    opts.out.mkdir(exist_ok=False, parents=True)
    try:
        for stem, result in evaluate(opts.fetch, opts.example):
            with (opts.out / (stem + "-support.json")).open("xb") as f:
                f.write(formatted(result))
    except Exception as exc:
        print("::error title=Transition screen::" + " ".join(str(exc).split())[-530:])
        raise
