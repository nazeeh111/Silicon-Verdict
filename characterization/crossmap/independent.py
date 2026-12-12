"""Second Boolean implementation. Walk the delivered gate graph backwards.

This does not import the transition tracer, path grouping, case analysis,
Liberty parser or optimizer. Its gate primitives also serve the independent
pre-placement scoreboard. No local PDK or simulator installation is required.
"""

import argparse
import json
import re
import subprocess
from functools import cache
from hashlib import sha256
from itertools import product
from pathlib import Path

from characterization.packed import GATES

HERE = Path(__file__).resolve().parent
TOP = "tt_um_silicon_verdict"
ARMS = {
    "add_draw": (2, 7, 3, 6),
    "add_search": (2, 7, 4, 5),
    "fir_draw": (8, 13, 9, 12),
    "fir_search": (8, 13, 10, 11),
}
IMAGES = {
    "area": "7a80b8555ed184b9f912657d330a437b08e32c8a",
    "delay": "0914afb4f2e59beee52be9eb58fa2cf74f78a243",
}
BITS = 65536
FULL = (1 << BITS) - 1
OPS = GATES | {
    "or4": lambda A, B, C, D: A | B | C | D,
    "buf": lambda A: A,
    "dlygate4sd3": lambda A: A,
    "mux2": lambda A0, A1, S: (~S & A0) | (S & A1),
    "mux4": lambda A0, A1, A2, A3, S0, S1: (
        (~S0 & ~S1 & A0) | (S0 & ~S1 & A1) | (~S0 & S1 & A2) | (S0 & S1 & A3)
    ),
}


def expect(v, msg):
    if not v:
        raise ValueError(msg)


def sha(data):
    return sha256(data).hexdigest()


def mask_hash(m):
    return sha(m.to_bytes(8192, "little"))


def packed(source):
    out = bytearray(8192)
    for i, v in enumerate(source):
        out[i >> 3] |= int(v) << (i % 8)
    return int.from_bytes(out, "little")


class State:
    """Settled values plus lower and upper Boolean bounds during the switch."""

    __slots__ = ("after", "before", "hi", "lo")

    def __init__(self, x, y=None, lo=None, hi=None):
        self.before = x
        self.after = x if y is None else y
        self.lo = (x & self.after) if lo is None else lo
        self.hi = (x | self.after) if hi is None else hi

    def __and__(self, b):
        return State(
            self.before & b.before, self.after & b.after, self.lo & b.lo, self.hi & b.hi
        )

    def __or__(self, b):
        return State(
            self.before | b.before, self.after | b.after, self.lo | b.lo, self.hi | b.hi
        )

    def __invert__(self):
        return State(
            FULL ^ self.before, FULL ^ self.after, FULL ^ self.hi, FULL ^ self.lo
        )

    def __xor__(self, b):
        return (~self & b) | (self & ~b)


@cache
def population(i):
    return State(packed((w >> i) & 1 for w in range(BITS)))


@cache
def reference(weighted, bit):
    def output(w):
        a, b = w & 255, w >> 8
        return ((3 * a + 5 * b if weighted else a + b) >> bit) & 1

    return packed(output(w) for w in range(BITS)), packed(
        output(w ^ 1) for w in range(BITS)
    )


def read_net(mode):
    name = "submission/" + TOP + ".v"
    raw = subprocess.check_output(["git", "show", IMAGES[mode] + ":" + name])
    record = json.loads(
        (HERE.parent / "toggle" / mode / "implementation.json").read_bytes()
    )
    expect(
        sha(raw) == record["netlist"] and record["tree"] == IMAGES[mode],
        "gate identity",
    )
    return raw.decode()


def evaluate(mode, issued, *, controls=False):
    text = read_net(mode)
    drivers = {}
    endpoints = {}
    # Split semicolon-terminated statements and decode named connections.
    cells = 0
    for item in text.split(";"):
        expr = item.strip()
        if not expr.startswith("sg13cmos5l_"):
            continue
        cell, body = expr.split("(", 1)
        prefix, name = cell.split()
        cells += 1
        pairs = [
            v.strip().removeprefix(".").split("(", 1)
            for v in body.rsplit(")", 1)[0].split(",")
            if v.strip()
        ]
        pins = {k: v.rstrip(")").strip().lstrip("\\") for k, v in pairs}
        expect(len(pins) == len(pairs), "duplicate pin")
        if set(pins) <= {"A"}:
            expect(
                "fill" in prefix
                or "decap" in prefix
                or name.startswith("clkload")
                or "antenna" in prefix,
                "unconnected gate",
            )
            continue
        (output,) = set(pins) & {"Q", "X", "Y", "L_HI", "L_LO"}
        source = pins.pop(output)
        expect(source not in drivers, "two drivers")
        kind = re.sub("_[0-9]+$", "", prefix.removeprefix("sg13cmos5l_"))
        drivers[source] = (name, output, kind, pins)
        if output == "Q":
            endpoints[source] = (name, pins["D"])
    expect(
        cells == text.count("sg13cmos5l_") and len(endpoints) == 400, "incomplete graph"
    )

    @cache
    def value(wire):
        if wire == "ui_in[0]":
            return State(0, FULL)
        if re.fullmatch(r"uio_in\[[0-7]\]", wire) or wire in ("ena", "rst_n"):
            return State(FULL)
        _name, out, kind, ins = drivers[wire]
        if out == "Q":
            m = re.fullmatch(r"lane_\d+\.([ab])_[dq]\[([0-7])\]", wire)
            expect(m, "unexpected state input " + wire)
            return population(8 * int(m[1] == "b") + int(m[2]))
        if kind in ("tiehi", "tielo"):
            return State(FULL if kind == "tiehi" else 0)
        ans = OPS[kind](**{p: value(w) for p, w in ins.items()})
        expect(
            ((ans.before ^ ans.after) & ~(ans.lo ^ ans.hi)) == 0, "invalid singleton"
        )
        return ans

    @cache
    def admits(wire):
        if wire == "ui_in[0]":
            return FULL
        s = value(wire)
        change = s.before ^ s.after
        if not change:
            return 0
        result = 0
        sources = drivers[wire][-1]
        for pin, w in sources.items():
            valid = change & admits(w)
            for side, v in sources.items():
                if pin != side:
                    valid &= ~(value(v).lo ^ value(v).hi)
            expect(not result & valid, "ambiguous chain")
            result |= valid
        return result

    allowed = {}
    lanes = (0, 1, 14) if controls else range(2, 14)
    for i, j in product(lanes, range(8)):
        _, wire = endpoints[f"lane_{i}.sampled[{j}]"]
        s = value(wire)
        if controls:
            a = population(j).before
            b = population(j + 8).before
            start = a if i == 0 else a ^ b
            expected = start, start ^ (FULL if j == 0 else 0)
        else:
            expected = reference(i >= 8, j)
        expect((s.before, s.after) == expected, "arithmetic mismatch")
        allowed[i, j] = admits(wire)
    answers = {}
    for code, row in issued.items():
        expect(
            sha((json.dumps(row, sort_keys=True, indent=2) + "\n").encode()) == code,
            "descriptor digest",
        )
        i, j = row["lane"], row["output"]
        flop, wire = endpoints[f"lane_{i}.sampled[{j}]"]
        expect(
            row["capture_d"] == flop + "/D" and row["select_port"] == "ui_in[0]",
            "wrong terminal",
        )
        target = flop + "/D"
        other = {}
        m = FULL
        for position in reversed(range(len(row["path"]))):
            net, polarity, start, end = row["path"][position]
            expect(net == wire and end == target and polarity in (0, 1), "broken chain")
            s = value(wire)
            m &= (s.before ^ s.after) & (s.before if polarity else s.after)
            if wire == "ui_in[0]":
                expect(
                    position == 0 and start == wire and not polarity,
                    "not the declared launch",
                )
                wire = None
                break
            gate, pout, _, inputs = drivers[wire]
            expect(start == gate + "/" + pout, "driver mismatch")
            # Find the pin that precedes this output. Do not choose by net
            # alone, since repeated fanins can share the same wire.
            expect(position > 0, "missing launch")
            previous = row["path"][position - 1][-1]
            instance, pin = previous.split("/")
            expect(instance == gate and pin in inputs, "wrong input pin")
            for q, side in inputs.items():
                if q != pin:
                    loc = gate + "/" + q
                    other[loc] = side
                    v = value(side)
                    m &= v.lo if row["case"][loc] else FULL ^ v.hi
            wire = inputs[pin]
            target = previous
        expect(
            wire is None
            and other == row["side"]
            and other.keys() == row["case"].keys()
            and all(v in (0, 1) for v in row["case"].values()),
            "omitted case constraint",
        )
        expect(m and not m & ~allowed[i, j], "impossible claim")
        answers[code] = m
    print(
        mode,
        cells,
        "cells,",
        len(answers),
        "directed and constrained paths",
        flush=True,
    )
    value.cache_clear()
    admits.cache_clear()
    return allowed, answers


def verify(groups, pins):
    maps = {m: evaluate(m, pins[m]) for m in IMAGES}
    todo = set(product(ARMS, range(8)))
    observed = {k: set() for k in IMAGES}
    hits = 0
    classes = 0
    for group in groups:
        key = group["arm"]
        j = group["bit"]
        todo.remove((key, j))
        old, new = reference(key.startswith("fir"), j)
        active = old ^ new
        expect(group["changed"] == active.bit_count(), "change denominator")
        common = active
        for mode, (eligible, _) in maps.items():
            qualified = FULL
            for i in ARMS[key]:
                qualified &= eligible[i, j]
            expect(group[mode] == qualified.bit_count(), "single-map population")
            common &= qualified
        claimed = 0
        coarse = set()
        for row in group["classes"]:
            subset = FULL
            chains = []
            for mode in IMAGES:
                for lane, code in zip(ARMS[key], row[mode], strict=True):
                    path = pins[mode][code]
                    expect((path["lane"], path["output"]) == (lane, j), "lane mismatch")
                    observed[mode].add(code)
                    subset &= maps[mode][1][code]
                    chains.append(path["path"])
            coarse.add(sha(json.dumps(chains).encode()))
            expect(
                not subset & claimed
                and subset
                and row["words"] == subset.bit_count()
                and row["word"] == (subset & -subset).bit_length() - 1
                and row["sha256"] == mask_hash(subset),
                "bad class",
            )
            claimed |= subset
        expect(
            claimed == common
            and group["joint"] == claimed.bit_count()
            and group["joint_sha256"] == mask_hash(common)
            and len(coarse) == group["before_refinement"],
            "coverage incomplete",
        )
        hits += common.bit_count()
        classes += len(group["classes"])
    expect(
        not todo and all(observed[m] == pins[m].keys() for m in IMAGES),
        "incomplete inventory",
    )
    print(
        "PASS", hits, "eligible comparison-bit-word tuples in", classes, "exact classes"
    )
    return maps


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "folder", type=Path, nargs="?", default=HERE.parents[1] / "build" / "crossmap"
    )
    base = p.parse_args().folder
    source = (
        base / "classes.json"
        if (base / "classes.json").exists()
        else base / "groups.json"
    )
    verify(
        json.loads(source.read_bytes()),
        {m: json.loads((base / (m + "-paths.json")).read_bytes()) for m in IMAGES},
    )
