"""Conservative first-edge hold checks in half ps. No operating rate is inferred."""

import argparse
import re
import zlib
from decimal import Decimal
from functools import lru_cache
from graphlib import TopologicalSorter

from asic.carrytile.bypass import review
from characterization.library import verify
from manufacturing.records import digest, formatted, require

from . import bounds, count, edges, forward, probes, reload
from . import protocol as wire

HERE = count.HOME
PROTOCOL = "fd953e1759769720a5002a926a87ff6c39737675627d019dd03b1435c1e091c7"
COMMIT = "42d4535f1f51c5e9754f3d2094cebc47aa12dda9"
RESULT = HERE / "edges/hold.json.z"


def requirements(text, names):
    limits = {}
    for cell in text.split("\n (CELL\n")[1:]:
        if "(HOLD " not in cell:
            continue
        name = re.search(r"\(INSTANCE (\w+)\)", cell)[1]
        checks = re.findall(
            r"\(HOLD \((pos|neg)edge D\) \(posedge CLK\) \(([^()]+)\)\)", cell
        )
        require(
            name not in limits and sorted(d for d, _ in checks) == ["neg", "pos"],
            "missing or repeated hold check",
        )
        times = [Decimal(v) * 1000 for _, terms in checks for v in terms.split(":")]
        require(len(times) == 6 and all(int(v) == v for v in times), "hold units")
        limits[name] = max(0, 2 * int(max(times)) + 1)
    require(
        set(limits) == set(names) and text.count("(HOLD ") == 2 * len(names),
        "uncovered registers",
    )
    return limits


def propagate(order, inputs, starts):
    """Track both the earliest time and a source. Missing events are unreachable."""
    when = starts.copy()
    for pin in order:
        if pin in starts:
            continue
        events = [
            (when[p][0] + delay, when[p][1]) for p, delay in inputs[pin] if p in when
        ]
        if events:
            when[pin] = min(events)
    return when


def fixed_point(registers, certify):
    """Allow arbitrary output changes at the local clock until independently safe."""
    safe = set()
    rounds = []
    while True:
        gaps = certify(safe)
        confirmed = {k for k, t in gaps.items() if t is None or t > 0}
        require(safe <= confirmed and set(gaps) == set(registers), "nonmonotone screen")
        added = sorted(confirmed - safe)
        if not added:
            break
        rounds.append(added)
        safe.update(added)
        if len(safe) == len(registers):
            break
    return {
        "safe": len(safe),
        "rounds": rounds,
        "unresolved": sorted(set(registers) - safe),
    }


def corner(doc, net, name, changing):
    text = bounds.sdf(doc, name).decode("ascii")
    g = forward.parse(text, doc["sdf_records"][name])
    launch = {i: v for i, v in net.state.items()}
    require(
        len(launch) == 142 and set(launch.values()) == set(doc["registers"]["state"]),
        "register graph",
    )
    hold = requirements(text, launch.values())

    @lru_cache(None)
    def clock(pin):
        if pin == "clk":
            return 0, 0
        ((src, ticks),) = g[pin]
        low, high = clock(src)
        return low + max(0, 2 * min(ticks[:3]) - 1), high + 2 * max(ticks[:3]) + 1

    start = {}
    end = {}
    for j, instance in launch.items():
        clk = instance + ".CLK"
        minimum, maximum = clock(clk)
        ((p, ticks),) = g[instance + ".Q"]
        require(p == clk, "unrecognized clock pin")
        start[j] = (minimum, minimum + max(0, 2 * min(ticks) - 1))
        end[j] = maximum + hold[instance]

    # Restrict to the transitive data cones. The inputs are quiet on the
    # first launch and reset is inactive. Flip-flop outputs are graph leaves.
    pins = {}
    todo = [n + ".D" for n in launch.values()]
    while todo:
        v = todo.pop()
        if v in pins:
            continue
        if v.endswith(".Q"):
            require(v[:-2] in hold, "unknown register output")
            pins[v] = []
        elif v not in g:
            require(
                re.fullmatch(r"ena|rst_n|ui(?:o)?_in\[[0-7]\]", v), "unknown data leaf"
            )
            pins[v] = []
        else:
            pins[v] = [(p, max(0, 2 * min(times) - 1)) for p, times in g[v]]
            todo.extend(p for p, _ in pins[v])
    order = tuple(
        TopologicalSorter(
            {v: {p for p, _ in inc} for v, inc in pins.items()}
        ).static_order()
    )

    def events(safe, can_move):
        sources = {
            instance + ".Q": (start[j][int(j in safe)], j)
            for j, instance in launch.items()
            if j not in safe or j in can_move
        }
        times = propagate(order, pins, sources)
        return {j: times.get(instance + ".D") for j, instance in launch.items()}

    all_keys = set(launch)
    initial = events(all_keys, all_keys)
    require(all(t is not None for t in initial.values()), "unreached D pin")
    raw = [(t - end[j], j, k) for j, (t, k) in initial.items()]
    rows = [[j, k, v] for v, j, k in sorted(raw)]
    tests = []
    for reserve in (0, 500):

        def limit(safe, reserve=reserve):
            possible = events(safe, changing)
            return {
                j: (None if p is None else p[0] - end[j] - reserve)
                for j, p in possible.items()
            }

        tests.append(
            {
                "reserve": reserve,
                "all_register_margin": min(raw)[0] - reserve,
                "conventional": sum(v > reserve for v, _, _ in raw),
                "inductive": fixed_point(all_keys, limit),
            }
        )
    return {"corner": name, "rows": rows, "screens": tests}


def measure(mode):
    doc = review.delivered(mode)
    raw = edges.record(mode)
    net, program = probes.reconstruct(mode, raw)
    verified = reload.verify(mode, net, raw, program)
    changing = set(verified["switching"])
    for key in bounds.NAMES:
        result = corner(doc, net, key, changing)
        print(
            mode,
            key,
            [
                (
                    s["reserve"],
                    s["all_register_margin"],
                    s["conventional"],
                    s["inductive"]["safe"],
                )
                for s in result["screens"]
            ],
            flush=True,
        )
        verified[key] = result
    return verified


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--record", action="store_true")
    args = p.parse_args()
    verify(args.fetch)
    if args.fetch:
        probes.obtain(wire.LAYOUTS)
    require(
        digest((HERE / "sampling.md").read_bytes()) == PROTOCOL, "sampling protocol"
    )
    study = {
        "freeze": COMMIT,
        "plan": PROTOCOL,
        "schema": "sv-first-launch-sampling-1",
        "evidence": "bounded_SDF_model",
        "physical": False,
        "timing_signoff": False,
        "approved": False,
        "unit_fs": 500,
        "layouts": {m: measure(m) for m in wire.LAYOUTS},
    }
    data = formatted(study)
    if args.record:
        with RESULT.open("xb") as f:
            f.write(zlib.compress(data, 9))
    require(formatted(count.decode(RESULT)) == data, "sampling result changed")
    print(digest(data))


if __name__ == "__main__":
    main()
