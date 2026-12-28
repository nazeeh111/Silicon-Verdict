"""Exact support of both output directions using the actual routed standard-cell pins."""

import json
from collections import Counter
from decimal import Decimal
from itertools import pairwise
from typing import NamedTuple

from asic.carryline import symbolic as sy
from asic.carryspan import masking, path
from asic.carryspan.sidepins import EDGES
from characterization.library import LIB
from characterization.toggle.run import library
from manufacturing.records import digest, formatted, require

from . import design
from . import direction_stats as stats
from . import directional as d
from .pin_sample import Packed

PROTOCOL = "d29bca193a086432cfb59ff7be8281481db4e5c8"
PLAN = "62edbdff6b83aadc397d121ec8f8ca6c2ae4aa740e0240f36807f3b3951d663f"
HOME = d.HOME / "logic"
LEVELS = ("endpoint", "pins", "cofactor", "stable")


class Slot(NamedTuple):
    fs: int
    bit: int
    initial: int
    support: tuple


def libraries(cache=None):
    require(
        digest((design.HERE / "pin-support.md").read_bytes()) == PLAN,
        "modified pin plan",
    )
    d.libraries(cache)
    for t in d.CORNERS:
        # The parent Boolean interpreter uses the older cell prefix. Only
        # this exact verified namespace substitution is permitted.
        src = library(t).read_bytes()
        require(digest(src) == d.lib_hash(t), "Liberty identity")
        translated = src.replace(b"sg13cmos5l", b"sg13g2")
        dest = LIB[t]
        if cache is not None:
            design.write(dest.parent, {dest.name: translated})
        require(translated == dest.read_bytes(), "unexpected Boolean library")


def class_roots(space):
    """The 33 mutually exclusive trailing propagate counts."""
    prefix = 1
    for k, (a, q) in enumerate(zip(space.a, space.b, strict=True)):
        p = space.gate("^", a, q)
        region = space.both(prefix, space.neg(p))
        require(space.count(region) == 1 << (63 - k), "propagate class")
        yield region
        prefix = space.both(prefix, p)
    require(prefix == space.complement, "final class")
    yield prefix


def endpoint(space, c, bit, initial):
    propagate = [space.gate("^", space.a[i], space.b[i]) for i in range(bit + 1)]
    term = propagate[-1] if initial != c else space.neg(propagate[-1])
    return space.both(*propagate[:-1], term)


def stage(space, net, signals, row, j, c, initial):
    require(
        EDGES[row["source_path"][-1]["sv_transition"]] == initial, "endpoint polarity"
    )
    trace, hops = net.trace(space, row, j, d.SIGNS[c], signals)
    compatible, details = masking.certificate(space, net, signals, trace, hops)
    bit = j % 32
    last = net.pins[net.state[j]]["D"]
    before, after, _ = signals[last]
    target = space.both(trace[0], before if initial else after)
    require(
        target == endpoint(space, c, bit, initial)
        and space.count(target) == 1 << (63 - bit),
        "arithmetic endpoint polarity",
    )
    roots = (target, trace[1], compatible, trace[2])
    require(
        all(space.both(x, y) == y for x, y in pairwise(roots)),
        "support nesting",
    )
    return roots, details


def graph(mode):
    doc, raw, _, _ = d.package(mode)
    net = path.Network(raw, 64)
    mapping = [net.state[path.canonical(i, 64)] for i in range(142)]
    require(mapping == doc["registers"]["state"], "netlist register map")
    return doc, net


def timing_rows(doc, corner, c, streams):
    """Bind to the raw pin lists and to the previously reviewed numerical table."""
    launch = d.SIGNS[c]
    expected = stats.sources()[0]
    register = {name + "/D": j for j, name in enumerate(doc["registers"]["state"][:64])}
    seen = set()
    for lane in (0, 1):
        for initial, end in enumerate(d.SIGNS):
            group = json.loads(
                streams[f"lane_{lane}_{launch}_{end}.json"], parse_float=Decimal
            )["checks"]
            for r in group:
                j = register[r["endpoint"]]
                b = j % 32
                index = lane, b, initial
                require(
                    j // 32 == lane and index not in seen, "wrong lane or duplicate bit"
                )
                seen.add(index)
                fs, sha = expected[doc["mode"], corner, c, lane, b, initial]
                route = [
                    (p["pin"], EDGES[p["sv_transition"]]) for p in r["source_path"]
                ]
                require(
                    route[-1][1] == initial and digest(formatted(route)) == sha,
                    "path identity",
                )
                require(125000000 - round(r["slack"] * 10**15) == fs, "reported slack")
                yield lane, b, initial, fs, r
    require(len(seen) == 128, "incomplete signed reports")


def first_failure(space, net, signals, row, witness, details, criterion):
    """Return a checkable reason on the exact assignment, in source-to-sink order."""
    for p in row["source_path"][1::2]:
        cell, pin = p["pin"].split("/")
        ports = net.pins[cell]
        before, after, _ = signals[ports[pin]]
        actual = [space.evaluate(z, witness) for z in (before, after)]
        expected = EDGES[p["sv_transition"]]
        if actual != [expected, 1 - expected]:
            return {
                "pin": p["pin"],
                "cell": net.kind[cell],
                "required_initial": expected,
                "observed_states": actual,
                "condition": "pin direction",
            }
    for detail in details:
        why = masking.reason_at(space, witness, detail)
        if not why:
            continue
        if criterion == "cofactor" and not why["compatible_rejects"]:
            continue
        require(
            criterion in ("cofactor", "stable"),
            "no unmatched pin on a direction failure",
        )
        return {
            "condition": "side stability" if criterion == "stable" else "cofactor",
            **why,
        }
    raise ValueError("missing exclusion witness")


def lane_tables(mode, corner, doc, net, streams, c):
    space = sy.Space()
    signals = net.evaluate(space, d.SIGNS[c], False, width=64)
    sample = Packed(net, c)
    slots = [[], []]
    records = []
    examples = {}
    history = {}
    for l, b, initial, fs, r in timing_rows(doc, corner, c, streams):
        roots, details = stage(space, net, signals, r, 32 * l + b, c, initial)
        counts = list(map(space.count, roots))
        panel = sample.verify(space, r["source_path"], roots)
        slots[l].append(Slot(fs, b, initial, roots))
        records.append([mode, corner, c, l, b, initial, fs, *counts, *panel])
        # Retain paths with a test difference only. No netlist or input trace is copied.
        if roots[-1] != roots[0]:
            history[l, b, initial] = (r, details)
    for lane in slots:
        lane.sort(key=lambda v: (v.fs, v.bit), reverse=True)
        require(len(lane) == 64, "lane count")
    return space, signals, slots, records, history, examples


def winners(space, scope, lane, level):
    """Partition a class in period order. The last region is explicitly unscored."""
    unread = scope
    selected = []
    for slot in lane:
        active = slot.support[level]
        win = space.both(unread, active)
        if win:
            selected.append((slot, win))
            unread = space.both(unread, space.neg(active))
            if not unread:
                break
    require(
        sum(space.count(x) for _, x in selected) + space.count(unread)
        == space.count(scope),
        "nonpartition",
    )
    return selected


def visible(space, scope, slots):
    return space.both(
        scope,
        *(
            space.b[slot.bit] if slot.initial else space.neg(space.b[slot.bit])
            for slot in slots
        ),
    )


def metrics(space, region, lanes, targets, level, orient, choice):
    """Hold the original selection fixed, then reselect and separate both effects."""
    a, b = targets
    fixed = space.both(region, a.support[level], b.support[level])
    base = orient * (a.fs - b.fs)
    outcome = Counter(
        total=space.count(region),
        fixed=space.count(fixed),
        fixed_visible=space.count(visible(space, fixed, targets)),
    )
    left, right = (winners(space, region, lane, level) for lane in lanes)
    for x, u in left:
        for y, v in right:
            common = space.both(u, v)
            if not common:
                continue
            n = space.count(common)
            delta = orient * (x.fs - y.fs)
            outcome["rankable"] += n
            outcome["new_visible"] += space.count(visible(space, common, (x, y)))
            outcome["changed"] += n * int((x, y) != targets)
            outcome["opposite"] += n * int(delta * base < 0)
            outcome["strict"] += n * int(
                delta * base < 0 and min(abs(delta), abs(base)) > 50000
            )
            outcome["old_sum"] += n * base
            outcome["sum"] += n * delta
            outcome["loss_sum"] += n * max(0, delta if choice <= 0 else -delta)
            outcome["tie"] += n * int(delta == 0)
    require(
        outcome["rankable"] - outcome["changed"] == outcome["fixed"]
        and outcome["rankable"] <= outcome["total"],
        "fixed-mass identity",
    )
    return outcome, fixed


def one_direction(mode, t, doc, net, streams, c, choice):
    space, signals, lanes, records, history, examples = lane_tables(
        mode, t, doc, net, streams, c
    )
    orient = 1 if doc["methods"][0] == "default" else -1
    cells = []
    for k, region in enumerate(class_roots(space)):
        ref = stats.row(mode, t, c, k)
        pairs = [winners(space, region, bank, 0) for bank in lanes]
        require(
            all(len(a) == 1 and a[0][1] == region for a in pairs),
            "partial endpoint class",
        )
        targets = tuple(a[0][0] for a in pairs)
        for lane, x in enumerate(targets):
            require(
                x[:3]
                == tuple(
                    ref[n] for n in (f"period{lane}_fs", f"bit{lane}", f"start{lane}")
                ),
                "endpoint ranking mismatch",
            )
        old = ref["old_gap_fs"]
        prev = None
        for i, label in enumerate(LEVELS):
            data, fixed = metrics(space, region, lanes, targets, i, orient, choice)
            if old != "":
                # Compare the old and expanded choices on their joint logic support.
                original = stats.sources()[1][mode, t, c, k]
                prior = []
                for l, bank in enumerate(lanes):
                    prior.append(
                        next(
                            v
                            for v in bank
                            if v[:3]
                            == tuple(
                                int(original[key])
                                for key in (f"period{l}_fs", f"bit{l}", f"start{l}")
                            )
                        )
                    )
                earlier = space.both(region, *(v.support[i] for v in prior))
                joint = space.count(space.both(earlier, fixed))
                delta = ref["gap_fs"]
                data.update(
                    original=data["total"],
                    original_fixed=space.count(earlier),
                    joint=joint,
                    original_sum=joint * old,
                    expanded_sum=joint * delta,
                    original_opposite=joint * int(delta * old < 0),
                    original_strict=joint
                    * int(delta * old < 0 and min(abs(delta), abs(old)) > 50000),
                )
            if not i:
                require(
                    data["fixed"] == ref["total"] == data["rankable"]
                    and data["sum"] == ref["gap_fs"] * data["total"]
                    and data["fixed_visible"] == ref["visible"],
                    "original means or visibility",
                )
            if prev:
                require(
                    data["rankable"] <= prev["rankable"]
                    and data["fixed"] <= prev["fixed"],
                    "nested populations",
                )
            prev = data
            if data["fixed"] < data["total"] and label not in examples:
                who = space.witness(space.both(region, space.neg(fixed)))
                faults = []
                for l, x in enumerate(targets):
                    if not space.evaluate(x.support[i], who):
                        report, details = history[l, x.bit, x.initial]
                        faults.append(
                            {
                                "lane": l,
                                "bit": x.bit,
                                "period_fs": x.fs,
                                "reason": first_failure(
                                    space, net, signals, report, who, details, label
                                ),
                            }
                        )
                require(faults, "lost case without failed path")
                examples[label] = {
                    "k": k,
                    "carry": c,
                    "operands": sy.pair(who),
                    "faults": faults,
                }
            cells.append((c, k, old, ref["gap_fs"], label, data))
    return records, cells, examples
