"""Independent graph replay from the SDF text. Uses no primary arrival functions."""

import argparse
import re
import subprocess
from collections import defaultdict
from decimal import Decimal
from graphlib import TopologicalSorter

from asic.carrytile.bypass.review import delivered
from manufacturing.records import digest, require

from . import count
from . import protocol as wire

ROOT = count.HOME
SEAL = "5290165451151dafa189ea4fafc5bf1af561cc9ce7075ef47ff45ed0003903ee"


def parse(raw, inventory):
    """Keep each SDF entry as an individual directed edge, including parallel arcs."""
    edges = defaultdict(list)
    inst = None
    counters = [0, 0]
    require(raw.count("(TIMESCALE 1ns)") == raw.count("(DIVIDER .)") == 1, "units")
    for line in raw.splitlines():
        fields = line.strip().split()
        if not fields:
            continue
        if fields[0] == "(INSTANCE":
            inst = fields[1].removesuffix(")")
        if fields[0] not in ("(INTERCONNECT", "(IOPATH"):
            continue
        external = fields[0] == "(INTERCONNECT"
        counters[int(not external)] += 1
        src, dst = fields[1:3]
        if not external:
            if src == "RESET_B":
                require(dst == "Q", "asynchronous output")
                continue
            src, dst = inst + "." + src, inst + "." + dst
        values = re.findall(r"-?\d+\.\d+", line)
        require(len(values) in (3, 6), "delay fields")
        ps = [Decimal(x) * 1000 for x in values]
        require(all(q == int(q) >= 0 for q in ps), "invalid delay")
        edges[dst].append((src, tuple(map(int, ps))))
    require(
        counters == inventory[:2]
        and counters == [raw.count("(INTERCONNECT "), raw.count("(IOPATH ")],
        "partial SDF",
    )
    return edges


def solve(g, registers):
    """One forward pass, with carry, noncarry and uncut reachability kept separately."""
    cut = {"arithmetic_gate.A", "bypass_gate.A"}
    launch = registers["source"] + ".Q"
    ends = [n + ".D" for n in registers["state"][:64]]
    require(len(set(ends)) == 64, "lane endpoints")
    needed = set()
    pending = set(ends) | cut
    while pending:
        pin = pending.pop()
        if pin in needed:
            continue
        needed.add(pin)
        pending.update(p for p, _ in g.get(pin, ()))
    clocks = {n for n in needed if n.endswith(".CLK")}
    frontier = list(clocks)
    while frontier:
        x = frontier.pop()
        if x == "clk":
            continue
        (parent,) = {p for p, _ in g[x]}
        if parent not in clocks:
            clocks.add(parent)
            frontier.append(parent)
    require("clk" in clocks and launch in needed, "no clock or launch")
    arcs = {k: {p for p, _ in g.get(k, ())} for k in needed}
    fast, slow, first, leak = {}, {}, {}, {}
    for v in TopologicalSorter(arcs).static_order():
        leak[v] = False
        if not arcs[v]:
            require(
                re.fullmatch(r"clk|ena|rst_n|ui(?:o)?_in\[[0-7]\]", v),
                "unknown leaf " + v,
            )
            fast[v] = slow[v] = 0
            continue
        all_lows = []
        all_highs = []
        signal = []
        for source, ticks in g[v]:
            data = ticks[:3] if v in clocks else ticks
            lo = max(0, 2 * min(data) - 1)
            hi = 2 * max(data) + 1
            all_lows.append(fast[source] + lo)
            if source in slow:
                all_highs.append(slow[source] + hi)
            if source in first:
                signal.append(first[source] + lo)
            if v not in cut and leak[source]:
                leak[v] = True
        fast[v] = min(all_lows)
        if v == launch:
            first[v] = fast[v]
            leak[v] = True
        else:
            if all_highs:
                slow[v] = max(all_highs)
            if signal:
                first[v] = min(signal)
    require(not any(leak[x] for x in ends), "uncut path from source")
    require(cut.isdisjoint(slow), "noncarry reaches buffered prefix")
    return {v: first[v] for v in cut}, [slow[k] for k in ends]


def files(doc):
    key = doc["pin"]["evidence"]
    listing = subprocess.check_output(
        ["git", "ls-tree", "-r", "--name-only", key], text=True
    )
    by_digest = {v: k for k, v in doc["sdf_sha256"].items()}
    require(len(by_digest) == 3, "distinct delay files")
    seen = set()
    for file in listing.splitlines():
        if not (file.startswith("final/sdf/") and file.endswith(".sdf")):
            continue
        data = subprocess.check_output(["git", "show", key + ":" + file])
        corner = by_digest[digest(data)]
        require(corner not in seen, "duplicate timing file")
        seen.add(corner)
        yield corner, data.decode()
    require(seen == {"ff", "tt", "ss"}, "missing delay file")


def verify():
    from manufacturing.records import formatted

    report = count.decode(ROOT / "edges/order.json.z")
    require(
        digest(formatted(report)) == SEAL
        and report["unit_fs"] == 500
        and report["reserve"] == 500,
        "different order calculation",
    )
    margins = []
    for mode in wire.LAYOUTS:
        doc = delivered(mode)
        for corner, raw in files(doc):
            g = parse(raw, doc["sdf_records"][corner])
            low, late = solve(g, doc["registers"])
            row = report["layouts"][mode]["timing"][corner]
            gap = min(low.values()) - max(late) - 500
            require(
                row["earliest"] == min(low.values())
                and row["latest"] == max(late)
                and late == row["all_D"]
                and gap == row["separation"]
                and row["ordered"] is (gap > 0),
                "forward arrival mismatch",
            )
            for pin, chain in zip(
                ("arithmetic_gate.A", "bypass_gate.A"), row["early_chains"], strict=True
            ):
                require(low[pin] == sum(v for _, v in chain), "earliest chain")
            require(max(late) == sum(v for _, v in row["late_chain"]), "latest chain")
            margins.append(gap)
        print(mode, "three delay graphs agree", flush=True)
    return min(margins) * 500, len(margins) * 64


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.parse_args()
    minimum, total = verify()
    print(total, "data endpoints. Minimum separation", minimum, "fs. SDF model only.")
