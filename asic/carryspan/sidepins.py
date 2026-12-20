"""Replay masked arcs with concrete operands and interval-valued logic.

Independent of the decision diagram, witness finder and symbolic stability
recurrence. Reads the same mapped circuit, Liberty functions and OpenSTA paths.
Each bit in a Python integer represents one operand pair, not a net width.
"""

import argparse
import ast
import json
import re
from collections import Counter
from functools import lru_cache
from itertools import product

from asic.carryline import delivery as original
from asic.carryline import repaired
from asic.carryline import timing as wide
from characterization.exercise.model import expression
from characterization.library import verify
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, formatted, require

from . import assay, delivery, masking, path, sidecheck, stage, timing

EDGES = {"r": 0, "^": 0, "rise": 0, "f": 1, "v": 1, "fall": 1}


def operands(reports):
    # In addition to every example, include the panel and a known witness
    # for each signed endpoint of each order, for two choices of the shared A.
    pairs = {
        tuple(item["new"]["operands"])
        for doc in reports
        for s in doc["signs"].values()
        for item in s["details"]
    }
    pairs.update(stage.stimuli())
    for bit, top, a in product(range(32), (0, 1), (0, 0xA5CC12D9)):
        pairs.add((a, a ^ ((1 << bit) - 1) ^ (top << bit)))
    return sorted(pairs)


class Simulation:
    def __init__(self, pairs):
        self.pairs = pairs
        self.index = {pair: j for j, pair in enumerate(pairs)}
        self.full = (1 << len(pairs)) - 1
        self.inputs = [
            [self.pack((row[k] >> j) & 1 for row in pairs) for j in range(32)]
            for k in (0, 1)
        ]

    def pack(self, values):
        return sum(bit << i for i, bit in enumerate(values))

    def fixed(self, bit):
        return (bit * self.full,) * 4

    def evaluate(self, node, inputs):
        # Packed sets [lo, hi] over the Boolean lattice. Include both rail
        # transitions and ignore correlations between separate occurrences.
        if isinstance(node, ast.Name):
            return inputs[node.id]
        if isinstance(node, ast.Constant) and node.value in (0, 1):
            return self.fixed(node.value)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Invert):
            a, b, lo, hi = self.evaluate(node.operand, inputs)
            return tuple(self.full ^ v for v in (a, b, hi, lo))
        require(isinstance(node, ast.BinOp), "cell expression")
        x = self.evaluate(node.left, inputs)
        y = self.evaluate(node.right, inputs)
        if isinstance(node.op, ast.BitAnd):
            return tuple(u & v for u, v in zip(x, y, strict=True))
        if isinstance(node.op, ast.BitOr):
            return tuple(u | v for u, v in zip(x, y, strict=True))
        require(isinstance(node.op, ast.BitXor), "unhandled gate")
        lo = (x[2] & ~y[3]) | (y[2] & ~x[3])
        hi = (x[3] & ~y[2]) | (y[3] & ~x[2])
        return (x[0] ^ y[0], x[1] ^ y[1], lo, hi)

    def solve(self, graph, width, sign, view, *, bank=None):
        carry = sidecheck.SIGNS[sign]
        copy = view == "bypass"
        if bank is None:
            stored = self.inputs[1] * (width // 32)
        else:
            require(
                len(bank) == len(self.pairs)
                and all(len(words) * 32 == width for words in bank),
                "private lane assignment",
            )
            stored = [
                self.pack((words[j // 32] >> (j % 32)) & 1 for words in bank)
                for j in range(width)
            ]

        @lru_cache(None)
        def wire(w):
            ident = graph.drivers.get(w)
            if ident is None:
                if w in {"ena", "rst_n"}:
                    return self.fixed(1)
                name = re.fullmatch(r"(ui|uio)_in\[([0-7])\]", w)
                require(name is not None, "external word")
                data = 0xC1 if name[1] == "uio" else 0xAD
                return self.fixed((data >> int(name[2])) & 1)
            kind, out, ports = graph.cells[ident]
            if out == "Q":
                j = graph.registers[ident][0]
                if j == 288:
                    return (self.full * carry, self.full * (1 - carry), 0, self.full)
                if 0 <= j < width:
                    return (stored[j],) * 4
                if 256 <= j < 288:
                    return (self.inputs[0][j - 256],) * 4
                if 290 <= j < 298:
                    return self.fixed(((0x8F if copy else 0x0F) >> (j - 290)) & 1)
                if 298 <= j < 314:
                    return self.fixed(0)
                require(330 <= j < 334, "unhandled state")
                return self.fixed(int(j == 331))
            args = {k: wire(t) for k, t in ports.items() if k != out}
            result = self.evaluate(expression(kind, out), args)
            u, v, lo, hi = result
            require(
                not ((lo & ~u) | (lo & ~v) | (u & ~hi) | (v & ~hi)), "invalid enclosure"
            )
            return result

        # Check every settled result against plain integer arithmetic before
        # interpreting a single internal gate, including all other lanes.
        expected = {}
        for j in range(width):
            pin = graph.cells[graph.state[j]][2]["D"]
            bit = j % 32
            key = bit if bank is None else j
            if key not in expected:
                expected[key] = tuple(
                    self.pack(
                        level
                        if copy
                        else (
                            (a + (q if bank is None else bank[i][j // 32]) + level)
                            >> bit
                        )
                        & 1
                        for i, (a, q) in enumerate(self.pairs)
                    )
                    for level in (carry, 1 - carry)
                )
            require(wire(pin)[:2] == expected[key], "incorrect settled output")
        return wire


def verify_route(graph, read, sim, path_row, entry, sign, requested):
    steps = path_row["source_path"]
    j = entry["end"]
    require(
        len(steps) >= 4
        and len(steps) % 2 == 0
        and steps[0]["pin"] == graph.state[288] + "/Q"
        and steps[-1]["pin"] == graph.state[j] + "/D"
        and entry["path"] == digest(formatted([p["pin"] for p in steps])),
        "different path",
    )
    expected = EDGES[sign]
    certified = sim.full
    open_sides = []
    for pos in range(0, len(steps), 2):
        u, v = steps[pos : pos + 2]
        ident, on = v["pin"].split("/")
        kind, out, ports = graph.cells[ident]
        name = ports[on]
        driver = graph.drivers[name]
        require(
            u["pin"] == driver + "/" + graph.cells[driver][1]
            and EDGES[u["sv_transition"]] == expected == EDGES[v["sv_transition"]],
            "pin adjacency",
        )
        a, b, _, _ = read(name)
        directed = (a & ~b) if expected else (b & ~a)
        require(requested & ~directed == 0, "arithmetic witness does not reach pin")
        if pos + 2 == len(steps):
            break
        invert = steps[pos + 2]
        require(invert["pin"] == ident + "/" + out, "wrong output pin")
        next_level = EDGES[invert["sv_transition"]]
        for port, w in ports.items():
            if port in (on, out):
                continue
            _, _, lo, hi = read(w)
            unknown = hi ^ lo
            certified &= ~unknown
            if requested & unknown:
                sides = {
                    k: read(wire) for k, wire in ports.items() if k not in (on, out)
                }
                require(set(sides) == {"A1", "A2"} and on == "B1", "unexpected gate")
                # Both endpoint values on each changing side must be masked.
                # A21 needs a held zero. O21 needs a held one.
                for k, values in sides.items():
                    changed = values[2] ^ values[3]
                    other = sides["A1" if k == "A2" else "A2"]
                    blocks = other[2] if "_o21ai_" in kind else sim.full ^ other[3]
                    require(not (changed & requested & ~blocks), "unblocked side input")
                open_sides.append((ident, on, kind, expected, next_level, sides))
        expected = next_level
    require(expected == int(entry["end_direction"]), "wrong end transition")
    return requested & certified, open_sides


def explain(arcs, index):
    actual = []
    for name, pin, kind, before, after, others in arcs:
        side = {}
        for k, (_, _, lo, hi) in others.items():
            side[k] = None if ((lo ^ hi) >> index) & 1 else (lo >> index) & 1
        if None in side.values():
            actual.append(
                {
                    "instance": name,
                    "on_pin": pin,
                    "kind": kind,
                    "input_initial": before,
                    "output_initial": after,
                    "side": side,
                    "compatible_rejects": 0,
                }
            )
    return actual


def replay(graph, sim, width, bank, report, raw, timed, cache):
    result = Counter()
    groups = timing if width == 128 else wide
    for sign, obs in report["signs"].items():
        carry = EDGES[sign]
        details = {(e["index"], e["view"]): e["new"] for e in obs["details"]}
        paired = [sim.full] * width
        for iv, view in enumerate(sidecheck.VIEWS):
            if (sign, view) not in cache:
                cache[sign, view] = sim.solve(graph, width, sign, view)
            read = cache[sign, view]
            for key, indices in groups.groups()[:-1]:
                src = raw["views"][view]["files"][f"{key}_{sign}.json"]
                rows = groups.rows(groups.unpack(src), bank)
                require(set(rows) == set(indices), "missing lane")
                for j in indices:
                    _, period, path_row = rows[j]
                    entry = timed[view][sign][j]
                    require(
                        entry["end"] == j and entry["period_fs"] == period,
                        "duration or order",
                    )
                    start = int(entry["end_direction"])
                    mask = sidecheck.endpoint_mask(j % 32, carry, start)
                    legal = (
                        sim.full
                        if iv
                        else sim.pack(
                            int(((a ^ q) % (2 << (j % 32))) == mask)
                            for a, q in sim.pairs
                        )
                    )
                    require(legal > 0, "no checked operands")
                    strict, arcs = verify_route(
                        graph, read, sim, path_row, entry, sign, legal
                    )
                    paired[j] &= strict
                    d, s, _ = map(int, obs["rows"][j][iv])
                    require(
                        (not s) == (not strict) and (s == d) == (strict == legal),
                        "held inputs",
                    )
                    if (j, view) in details:
                        given = details.pop((j, view))
                        example = sim.index[tuple(given["operands"])]
                        require(
                            ((legal & ~strict) >> example) & 1
                            and explain(arcs, example) == given["arcs"],
                            "reported witness does not match routed cell",
                        )
                        result["examples"] += 1
                    else:
                        require(legal == strict and not arcs, "unexpected mask")
                    result["paths"] += 1
                    result["positive_inputs"] += legal.bit_count()
        require(not details, "unprocessed detail")
        for j, mask in enumerate(paired):
            require(
                bool(mask) == bool(int(obs["rows"][j][2][1])), "paired strict support"
            )
        result["pairs"] += width
    return result


def run(fetch=False, one=False):
    docs = sidecheck.records(raw=True, fetch=fetch)
    sidecheck.audit(docs)
    verify(fetch)
    tally = Counter()
    for group in ("span", "space", "original"):
        data = masking.inputs(group, fetch)
        for mode in masking.GROUPS[group]:
            if group == "span":
                bank, net, *_ = delivery.read(mode, fetch)
            elif group == "original":
                bank, net, *_ = original.read(mode, fetch)
            else:
                bank, net, *_ = repaired.read(group, mode, fetch)
            width = len(bank["methods"]) * 32
            graph = path.Network(net, width)
            reports = [docs[f"{mode}-{c}-cofactors.json"] for c in CORNERS]
            sim = Simulation(operands(reports))
            cache = {}
            for report in reports:
                c = report["corner"]
                meta, _, timed = sidecheck.frame(group, mode, c)
                raw = data[assay.PREFIX + f"{mode}-{c}.json"]
                require(
                    meta["gate_sha256"] == digest(net) and meta["data"] == digest(raw),
                    "net or paths",
                )
                summary = replay(
                    graph,
                    sim,
                    width,
                    bank["registers"],
                    report,
                    json.loads(raw),
                    timed,
                    cache,
                )
                tally.update(summary)
                print(mode, c, len(sim.pairs), "operands", dict(summary), flush=True)
                if one:
                    return
            for f in cache.values():
                f.cache_clear()
    require(
        tally["examples"] == 5327
        and tally["pairs"] == 7680
        and tally["paths"] == 15360,
        "incomplete",
    )
    print("Independent concrete gate replay", dict(tally))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--one", action="store_true")
    run(**vars(cli.parse_args()))
