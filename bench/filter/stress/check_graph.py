"""Independent setup-graph replay with scalar longest paths.

The delay file reader below uses one record per emitted line. It neither
calls the main SDF parser nor constructs or prunes any path envelopes.
"""

import argparse
import hashlib
import itertools
import json
import zlib
from collections import Counter
from fractions import Fraction as F
from graphlib import TopologicalSorter
from pathlib import Path

BASE = Path(__file__).resolve().parent
START = ""
END = "@"
BOUNDS = {
    "panel": (
        216,
        "af5d0c21714ea2981e34718b7fe38663aeea5ff3eeecc930f570da8bc11bd3a3",
        "770e7325de446fae99b3a5cd01f81d989fe0b74a9555dd70a45a5ef4ca3c1b4f",
    ),
    "smoothing": (
        72,
        "ff88ed3de30b3d7ccaed8123600bd40131e26ee51ef98c8af4bbc315e076db58",
        "c364da42c33c008553a1bb21b883c6358f4dba50ac6c6819f053dbf81608feb8",
    ),
    "rtl": (
        27,
        "b7bbc44c474d5afe54698ff57ae8783ae4cd9a69a8ba1b44cff63e5ddb98d4ba",
        "1ab02682c953a8283c6865fa1810861ce50d52f88bd41a8effddb7be213ef718",
    ),
}


def insist(ok, reason):
    if not ok:
        raise ValueError(reason)


def read(name, expected=None):
    raw = (BASE / name).read_bytes()
    if name.endswith(".z"):
        z = zlib.decompressobj()
        raw = z.decompress(raw, 60_000_000)
        insist(z.eof and not z.unused_data, "compressed payload")
    if expected:
        insist(hashlib.sha256(raw).hexdigest() == expected, "unexpected archive")
    return json.loads(raw)


def ps(triple):
    a, b, c = triple.split(":")
    insist(a == b == c and a.isdigit(), "delay")
    return int(a)


def unpack(body, layout):
    """Return a directed setup graph in traversal order and counts of unused inputs."""
    insist("(TIMESCALE 1ps)" in body and "(DIVIDER /)" in body, "format")
    wires = {}
    comb = {}
    setup = {}
    instances = set()
    current = None
    for line in body.splitlines():
        row = line.strip()
        if row.startswith("(INSTANCE "):
            current = row[10:-1].replace("\\", "")
            insist(current not in instances, "repeated instance")
            instances.add(current)
        elif row.startswith(("(INTERCONNECT ", "(IOPATH ", "(SETUPHOLD ")):
            terms = row.replace("\\", "").replace("(", " ").replace(")", " ").split()
            if terms[0] == "SETUPHOLD":
                _, edge, pin, sense, clock, dt, hold = terms
                insist(sense == "posedge" and clock == "CLK" and ps(hold) == 0, "clock")
                ident = current + "/" + pin, edge
                insist(ident not in setup, "repeated capture")
                setup[ident] = ps(dt)
            else:
                tag, a, b, left, right = terms
                insist(ps(left) == ps(right), "edge dependence")
                if tag == "INTERCONNECT":
                    insist(not current and b not in wires, "driver")
                    wires[b] = (a, ps(left))
                else:
                    key = current, a, b
                    insist(key not in comb, "duplicate")
                    comb[key] = ps(left)
    insist(instances == {*layout, ""}, "instance set")
    drivers = {}
    loads = {}
    arcs = set()
    ends = set()
    idle = Counter()
    clocks = set()
    for name, (kind, _, lut, ports) in layout.items():
        for port, net in ports.items():
            key = name + "/" + port
            if port in ("O", "COUT", "D_IN_0", "GLOBAL_BUFFER_OUTPUT"):
                insist(net not in drivers, "repeated net")
                drivers[net] = key
            elif port != "PACKAGE_PIN":
                loads[key] = net
        if kind == "SB_IO":
            continue
        if kind == "SB_GB":
            arcs.add((name, "USER_SIGNAL_TO_GLOBAL_BUFFER", "GLOBAL_BUFFER_OUTPUT"))
            continue
        insist(kind == "ICESTORM_LC", "model")
        ff = "CLK" in ports
        if ff:
            clocks.add(ports["CLK"])
            arcs.add((name, "CLK", "O"))
        for port in set(ports) - {"O", "COUT", "CLK"}:
            used = False
            if port in ("I1", "I2", "CIN") and "COUT" in ports:
                arcs.add((name, port, "COUT"))
                used = True
            if ff and port != "CIN":
                ends.add(name + "/" + port)
                used = True
            elif port.startswith("I") and "O" in ports:
                i = 1 << int(port[1:])
                # Compare alternating blocks of output bits.
                low = sum(((1 << i) - 1) << j for j in range(0, 16, 2 * i))
                if (lut ^ (lut >> i)) & low:
                    arcs.add((name, port, "O"))
                    used = True
            if not used:
                idle[port] += 1
    insist(len(clocks) == 1 and next(iter(clocks)) in drivers, "single clock")
    insist(arcs == set(comb), "logic connectivity")
    insist(
        {(key, s) for key in ends for s in ("posedge", "negedge")} == set(setup),
        "setup coverage",
    )
    insist(
        {p: drivers[net] for p, net in loads.items()}
        == {p: v[0] for p, v in wires.items()},
        "wire set",
    )
    edges = {}

    def push(src, dst, a, b):
        insist(src not in edges.setdefault(dst, {}), "duplicate edge")
        edges[dst][src] = (a, b)

    for (cell, p, q), delay in comb.items():
        if q != "GLOBAL_BUFFER_OUTPUT":
            push(START if p == "CLK" else cell + "/" + p, cell + "/" + q, delay, 0)
    for p in ends:
        insist(setup[p, "posedge"] == setup[p, "negedge"], "asymmetric setup")
        push(p, END, setup[p, "posedge"], 0)
    for port, (source, wire) in wires.items():
        if port.rsplit("/", 1)[-1] not in (
            "CLK",
            "USER_SIGNAL_TO_GLOBAL_BUFFER",
            "D_OUT_0",
        ):
            push(source, port, 0, wire)
    live = {START}
    order = []
    for node in TopologicalSorter(edges).static_order():
        links = [(p, *cost) for p, cost in edges.get(node, {}).items() if p in live]
        if links:
            live.add(node)
            order.append((node, links))
    insist(END in live, "no clocked path")
    return order, dict(idle)


def scalar(order, t):
    # t = wire scale / (1 + wire scale). Thus t=1 is the infinite limit.
    wire = t.numerator
    fixed = t.denominator - wire
    distance = {START: 0}
    for node, links in order:
        distance[node] = max(distance[p] + fixed * a + wire * b for p, a, b in links)
    return distance[END]


def certify(order, lines):
    insist(
        len(lines) > 0
        and all(
            type(a) is int and type(b) is int and a > 0 and b >= 0 for a, b in lines
        ),
        "segments",
    )
    boundaries = [F(0)]
    for (a, b), (c, d) in itertools.pairwise(lines):
        insist(a > c and b < d, "line order")
        t = F(a - c, a - c + d - b)
        insist(boundaries[-1] < t < 1, "bad breakpoint")
        boundaries.append(t)
    boundaries.append(F(1))
    total = 0
    for (a, b), left, right in zip(lines, boundaries[:-1], boundaries[1:], strict=True):
        # Convexity proves every line segment from both endpoints and
        # one interior equality. No finite grid over the scale is assumed.
        for t in (left, (left + right) / 2, right):
            expect = (t.denominator - t.numerator) * a + t.numerator * b
            insist(scalar(order, t) == expect, "envelope disagrees with longest path")
            total += 1
    return total


def printed(text):
    doc = json.loads(text, parse_float=F)
    (clock,) = doc["fmax"]
    (path,) = [
        r for r in doc["critical_paths"] if r["from"] == r["to"] == "posedge " + clock
    ]
    fixed = wire = 0
    for v in path["path"]:
        amount = round(v["delay"] * 1000)
        if v["type"] == "routing":
            wire += amount
        else:
            fixed += amount
    insist(
        abs(fixed + wire - F(10**6) / doc["fmax"][clock]["achieved"]) < 1,
        "clock period",
    )
    return [fixed, wire]


def inputs():
    for group, names in [
        ("smoothing", ("selective", "deferred")),
        ("panel", ("train", "held")),
    ]:
        for src in names:
            for ident, obj in read("../" + src + ".json.z").items():
                task, name, seed = ident.rsplit("-", 2)
                yield (
                    group,
                    task,
                    name,
                    seed,
                    obj["text"],
                    src == "selective" if group == "smoothing" else None,
                )
    for src in ("choices", "audit"):
        for task, info in read("../rtl/" + src + ".json.z").items():
            for rec in info["reports"]:
                obj = rec["answer"]
                yield (
                    "rtl",
                    task,
                    obj["design"],
                    str(obj["seed"]),
                    obj["text"],
                    src == "choices",
                )


def main():
    docs = read("paths.json")
    expected = {
        g + "-" + p + "-" + n + "-" + s: (text, first)
        for g, p, n, s, text, first in inputs()
    }
    seen = set()
    for group, (count, sha, sha2) in BOUNDS.items():
        times = read(group + ".json.z", sha)
        place = read(group + "-pins.json.z", sha2)
        calls = paths = 0
        for task, menu in docs[group].items():
            for design, row in menu.items():
                for seed, record in row.items():
                    key = f"{group}-{task}-{design}-{seed}"
                    insist(key not in seen, "repeated report")
                    seen.add(key)
                    source, flag = expected[key]
                    insist(record["initial"] is flag, "stage mislabeled")
                    insist(
                        hashlib.sha256(source.encode()).hexdigest()
                        == times[key]["text_sha256"],
                        "report hash",
                    )
                    order, idle = unpack(times[key]["sdf"], place[key]["cells"])
                    insist(idle == record["idle"], "inactive inputs")
                    need = printed(source)
                    insist(
                        record["nominal"] == need
                        and scalar(order, F(1, 2)) == sum(need),
                        "printed path",
                    )
                    calls += certify(order, record["segments"])
                    paths += 1
        insist(paths == count == len(times) == len(place), "group count")
        print(group, paths, "routes", calls, "independent scalar checks", flush=True)
    insist(seen == set(expected) and set(docs) == set(BOUNDS), "missing reports")


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    main()
