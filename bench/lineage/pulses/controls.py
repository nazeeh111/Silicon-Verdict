"""Classify all 304 control data inputs on a two-edge Johnson trial."""

from collections import defaultdict
from functools import cache
import re
from pathlib import Path

from characterization.paired.search import describe
from manufacturing.records import require, digest, formatted
from transitions import BITS, FULL, Signal, expression, logic, PathRecord, score
from ..period import model as m

BASE = Path(__file__).resolve().parent
PLAN = "2357a965b56f8ea855f5748363890447f7082c2cfad43de8ce68fac427e75a39"


def clock(tables, device):
    """Propagate both polarities. Index 0 is WIDTH(posedge CLK), i.e. high."""
    cells = {ff for ff, q in device.out.items() if q == "Q"}
    require(len(cells) == 400, "not a Johnson layout")
    result = {}
    for c, t in tables.items():
        require(
            set(t.width) == {(ff, r) for ff in cells for r in range(2)},
            "unreported pulse",
        )
        choices = []
        for ff in sorted(cells):
            edges = [t.clock(ff, e) for e in range(2)]
            for e in (0, 1):
                width = t.width[ff, e][1]
                latest_start = edges[e][1]
                earliest_end = edges[1 - e][0]
                choices.append(
                    dict(
                        cell=ff,
                        level=["high", "low"][e],
                        limit_ps=width,
                        open_ps=latest_start,
                        close_ps=earliest_end,
                        period_fs=2000 * (width + latest_start - earliest_end),
                    )
                )
        result[c] = dict(
            registers=len(cells),
            hash=digest(formatted(choices)),
            worst=max(choices, key=lambda q: q["period_fs"]),
        )
    require(set(result) == set(m.CORNERS), "clock corners")
    return result


def bitmask(bit, index):
    return BITS[index], BITS[index] ^ (FULL if bit == index else 0)


def word_state(name, bit):
    """Return Q before/after edge 7 and D at edge 8. Exclude arithmetic captures."""
    prefix, part = name.split("[")
    k = int(part[:-1])
    require(0 <= k < 8 and part.endswith("]"), "invalid state")
    if prefix == "edges":
        require(k in (3, 7), "unexpected counter alias")
        prefix = "monitor.lo" if k == 3 else "monitor.hi"
        k = 7
    if prefix in ("monitor.lo", "monitor.hi"):
        return tuple(FULL if prefix == "monitor.lo" and k < n else 0 for n in (6, 7, 8))
    if prefix in ("a0", "b0", "a1", "b1"):
        v = bitmask(bit, k + 8 * (prefix[0] == "b"))[int(prefix[1])]
        return v, v, v
    p = re.fullmatch(r"lane_(\d+)\.(a_q|b_q|sampled)", prefix)
    require(p, "unknown register")
    idx = int(p[1])
    if p[2] != "sampled":
        a, b = bitmask(bit, k + 8 * (p[2] == "b_q"))
        return a, b, b
    if 2 <= idx <= 13:
        return None
    require(idx in (0, 1, 14), "bad reference")
    a, b = bitmask(bit, k)
    if idx:
        x, y = bitmask(bit, k + 8)
        a ^= x
        b ^= y
    return a, a, b


def partition(mask, side):
    result = [mask]
    for bits in side:
        result = [u for cover in result for u in (cover & bits, cover & ~bits) if u]
    require(sum(x.bit_count() for x in result) == mask.bit_count(), "incorrect cases")
    return result


def classes(device, bit, delays):
    """Propagate all initial words as bitsets with an adversarial arrival order."""
    assignments = {}
    roles = {}
    gates = {}
    for q, inst in device.source.items():
        if device.out[inst] != "Q":
            continue
        expected = word_state(q, bit)
        if expected is not None:
            assignments[q] = expected
            roles[q] = inst
    require(len(roles) == 304, "dropped control")
    values = {}
    traces = defaultdict(list)
    visiting = set()

    @cache
    def visit(w):
        require(w not in visiting, "cycle")
        visiting.add(w)
        seq = traces[w]
        if w in ("ena", "rst_n") or re.fullmatch(r"(ui|uio)_in\[[0-7]\]", w):
            high = w in ("ena", "rst_n", "uio_in[4]", "uio_in[6]", "uio_in[7]")
            a = b = FULL if high else 0
            stable = FULL
        elif w in assignments:
            a, b, _ = assignments[w]
            stable = FULL ^ (a ^ b)
            for edge, bits in enumerate((b, a)):
                active = bits & ~stable
                if active:
                    seq.append(PathRecord(active, edge, roles[w], ()))
        else:
            n = device.source[w]
            port = device.out[n]
            require(port != "Q", "dependence on a competing output")
            inputs = {p: u for p, u in device.pins[n].items() if p != port}
            active = {p: visit(u) for p, u in inputs.items()}
            expr = expression(device.kind[n], port)
            pre = logic(expr, {p: Signal(x, z) for p, (x, y, z) in active.items()})
            post = logic(expr, {p: Signal(y, FULL) for p, (x, y, z) in active.items()})
            a, b, stable = pre.value, post.value, pre.stable
            gates[n] = port
            moving = a ^ b
            for p, u in inputs.items():
                admitted = moving
                for peer, state in active.items():
                    if peer != p:
                        admitted &= state[2]
                if not admitted:
                    continue
                for chain in traces[u]:
                    for edge, mask in enumerate((b, a)):
                        ok = admitted & chain.mask & mask
                        if ok:
                            hop = (n, p, chain.edge, edge)
                            seq.append(
                                PathRecord(ok, edge, chain.launch, chain.hops + (hop,))
                            )
        require(not (stable & (a ^ b)), "unstable constant")
        visiting.remove(w)
        values[w] = a, b, stable
        return values[w]

    valid = FULL
    paths = {}
    leaves = []
    for q, inst in sorted(roles.items()):
        w = device.pins[inst]["D"]
        a, b, stable = visit(w)
        require((a, b) == assignments[q][1:], "unexpected update " + q)
        data = []
        admitted = stable
        for chain in traces[w]:
            require(not admitted & chain.mask, "ambiguous trace")
            admitted |= chain.mask
            times = {c: score(t, chain, inst) for c, t in delays.items()}
            entry = (chain, times, inst, values)
            tmp = describe(
                device, -1, 0, (chain.mask & -chain.mask).bit_length() - 1, entry
            )
            side = {values[name][0] for name in tmp["side"].values()}
            for mask in sorted(partition(chain.mask, sorted(side))):
                probe = describe(device, -1, 0, (mask & -mask).bit_length() - 1, entry)
                del probe["lane"], probe["output"]
                probe["register"] = q
                data.append((mask, probe))
        valid &= admitted
        if data:
            paths[q] = data
        leaves.append(
            [
                q,
                w,
                stable.bit_count(),
                (a ^ b).bit_count(),
                digest(admitted.to_bytes(8192, "little")),
            ]
        )
    expected = {
        "lane_1.sampled[" + str(bit % 8) + "]",
        "lane_14.sampled[" + str(bit % 8) + "]",
        "edges[3]" if "edges[3]" in roles else "monitor.lo[7]",
    }
    if bit < 8:
        expected.add(f"lane_0.sampled[{bit}]")
    moving = {q for q, (old, b, c) in assignments.items() if b != c}
    require(
        moving == expected and set(paths) <= moving, "unexpected switching registers"
    )
    require(
        all(assignments[q][1] ^ assignments[q][2] == FULL for q in moving),
        "partial switching",
    )
    joint = [(valid, [])] if valid else []
    for q in sorted(moving):
        joint = [
            (mask & extra, pins + [p])
            for mask, pins in joint
            for extra, p in paths.get(q, [])
            if mask & extra
        ]
    require(
        sum(x.bit_count() for x, _ in joint) == valid.bit_count(),
        "missing control condition",
    )
    visit.cache_clear()
    return sorted(joint, key=lambda t: t[0]), dict(
        endpoints=len(leaves),
        gates=len(gates),
        endpoint_sha256=digest(formatted(leaves)),
        admitted=valid.bit_count(),
        stable=sum(row[2] == 65536 for row in leaves),
        switching=sorted(moving),
    )


def audit(name, dev, delays):
    require(digest((BASE / "plan.md").read_bytes()) == PLAN, "changed plan")
    floors = clock(delays, dev)
    print(
        name,
        "50 percent duty floor",
        {c: r["worst"]["period_fs"] for c, r in floors.items()},
        flush=True,
    )
    groups = {}
    probes = {}
    record = []
    for bit in range(16):
        rows, summary = classes(dev, bit, delays)
        groups[bit] = []
        for mask, paths in rows:
            keys = []
            for p in paths:
                key = digest(formatted(p))
                probes[key] = p
                keys.append(key)
            group = {
                c: max(
                    floors[c]["worst"]["period_fs"],
                    *(1000 * p["timing"][c]["period_ps"][1] for p in paths),
                )
                for c in m.CORNERS
            }
            groups[bit].append((mask, keys, group))
        record.append(
            dict(
                bit=bit,
                **summary,
                classes=[
                    dict(
                        mask=digest(mask.to_bytes(8192, "little")),
                        count=mask.bit_count(),
                        controls=keys,
                        ceiling_fs=values,
                    )
                    for mask, keys, values in groups[bit]
                ],
            )
        )
    require(len(record) == 16, "incomplete transitions")
    print(
        name,
        "controls",
        len(probes),
        "cases",
        sum(map(len, groups.values())),
        "words",
        sum(v["admitted"] for v in record),
        flush=True,
    )
    return groups, dict(census=record, controls=probes, clock=floors)
