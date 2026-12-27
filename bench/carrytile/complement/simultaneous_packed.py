"""Two-state lockstep evaluation of the routed one-tile gates using Liberty logic.

Each bit in a Python integer holds one independent 124-step transaction.
Clocks are ideal. Reads use settled combinational logic. A probe samples
between the two fire edges. No path delays, glitches or X propagation.
"""

import argparse
import csv
import json
import operator
import zlib
from collections import Counter
from functools import cache
from pathlib import Path

from asic.carryline import proof as prior
from asic.carryspan.proof import Network
from characterization.exercise.model import expression
from characterization.library import verify
from manufacturing.records import digest, formatted, require

from . import archive, routes
from . import simultaneous_bus as bus

DIGITS = tuple(bytes(48 + (i >> j & 1) for i in range(256)) for j in range(8))


def columns(raw):
    reverse = raw[::-1]
    return tuple(int(reverse.translate(table), 2) for table in DIGITS)


def bits(x):
    while x:
        flag = x & -x
        yield flag.bit_length() - 1
        x ^= flag


class Vector(int):
    """Tag a column to distinguish it from scalar literals in the Liberty AST."""


class Packed:
    def __init__(self, count):
        self.count = count
        self.mask = (1 << count) - 1

    def expand(self, v):
        if isinstance(v, Vector):
            return v
        require(v in (0, 1), "non-Boolean literal")
        return Vector(self.mask if v else 0)

    def gate(self, op, lhs, rhs):
        return Vector(
            {"&": operator.and_, "|": operator.or_, "^": operator.xor}[op](
                self.expand(lhs), self.expand(rhs)
            )
        )


def drive(graph, d, state, reset_n, op, data, clk=0):
    """Settle a frame without clocking. Combinational logic is reset per frame."""
    values = {
        "clk": d.expand(clk),
        "ena": Vector(d.mask),
        "rst_n": d.expand(reset_n),
        "1'h0": 0,
        "1'h1": 1,
        "1'b0": 0,
        "1'b1": 1,
    }
    for port, levels in (("ui_in", data), ("uio_in", op)):
        values.update((f"{port}[{j}]", Vector(v)) for j, v in enumerate(levels))

    @cache
    def at(wire):
        if wire in values:
            return d.expand(values[wire])
        if wire in graph.other:
            return at(graph.other[wire])
        n = graph.drivers[wire]
        kind, out, ports = graph.cells[n]
        if out == "Q":
            return state[graph.registers[n][0]]
        pins = {k: at(w) for k, w in ports.items() if k != out}
        return d.expand(prior.formula(d, expression(kind, out), pins))

    return at


def next_state(graph, at, d):
    result = []
    for bit in range(142):
        c = graph.cells[graph.bybit[bit]][2]
        require(at(c["CLK"]) == 0 and at(c["RESET_B"]) == d.mask, "clock or reset")
        result.append(at(c["D"]))
    return result


def read(at, expected, where):
    bus_data = columns(expected)
    for port in ("uo_out", "uio_out", "uio_oe"):
        for j, w in enumerate(bus_data):
            value = at(f"{port}[{j}]")
            error = value ^ (w if port == "uo_out" else 0)
            if error:
                raise ValueError(
                    f"first mismatch at {where} case {next(bits(error))} {port}[{j}]"
                )


def flatten(cases):
    ops = []
    expected = []
    flags = None
    for case in cases:
        if flags is None:
            flags = tuple((s.reset_n, s.edge) for s in case.command)
        require(
            flags == tuple((s.reset_n, s.edge) for s in case.command),
            "divergent controls",
        )
        ops.append(bytes(v for s in case.command for v in (s.op, s.data)))
        expected.append(case.expected)
    require(len(flags) == 124 and sum(edge for _, edge in flags) == 16, "step census")
    return flags, ops, expected


def simulate(graph, names, flat):
    flags, ops, expected = flat
    d = Packed(len(ops))
    state = [Vector(d.mask)] * 142
    n = 0
    probes = None
    for j, (reset, edge) in enumerate(flags):
        op, data = (columns(bytes(w[2 * j + i] for w in ops)) for i in (0, 1))
        at = drive(graph, d, state, reset, op, data)
        if j == 14:
            pre = state
        if j == 69:
            probes = [
                at(graph.cells[cell][2][port])
                for cell, port in (p.split("/") for p in names)
            ]
        if edge:
            high = drive(graph, d, state, reset, op, data, 1)
            for _, connections in graph.registers.values():
                require(
                    high(connections["CLK"]) == d.mask
                    and high(connections["RESET_B"]) == d.mask,
                    "missing rising edge",
                )
            high.cache_clear()
            state = next_state(graph, at, d)
        else:
            read(at, bytes(v[n] for v in expected), j)
            n += 1
        at.cache_clear()
    require(n == 108 and probes, "incomplete capture")
    return pre, state, probes


def match_icarus(raw, doc, expected, probes):
    require(raw == b"".join(expected[:1584]), "archived readouts")
    width = len(probes)
    require(
        len(doc["pins"]) == 1584
        and all(len(v) == (width + 3) // 4 for v in doc["pins"]),
        "probe dimensions",
    )
    packed = [int(v, 16).to_bytes((width + 7) // 8, "little") for v in doc["pins"]]
    mask = (1 << 1584) - 1
    for b in range(len(packed[0])):
        for j, target in enumerate(columns(bytes(row[b] for row in packed))):
            pos = 8 * b + j
            value = probes[pos] & mask if pos < width else 0
            require(value == target, f"archived probe {pos}")
    return {"reference_read_bytes": len(raw), "reference_probe_bits": width * 1584}


def model(group, mode, net, items):
    base = (
        routes.earlier(mode)
        if group == "six"
        else json.loads(items[mode + "-basis.json"])
    )
    doc = json.loads(items[mode + "-result.json"])
    require(
        doc["mode"] == mode
        and doc["group"] == group
        and doc["physical"] is False
        and doc["decision"] == "HOLD",
        "reference identity",
    )
    require(digest(net) == doc["net"] == base["net"], "different routed circuit")
    routes.audit_basis(group, mode, base)
    require(digest(formatted(base)) == doc["basis"], "path selection identity")
    graph = Network(net.decode(), width=64)
    require(len(graph.registers) == 142, "register census")
    graph.structure()
    return graph, base, doc


def repack(rows, width):
    octets = [int(s, 16).to_bytes((width + 7) // 8, "little") for s in rows]
    return [
        v for j in range(len(octets[0])) for v in columns(bytes(q[j] for q in octets))
    ][:width]


def pin_test(probes, rule, shift):
    """Bit i compares the held word at i+shift with its active neighbor."""
    link, initial, others = (int(s, 16) for s in rule)
    hit = steady = -1
    for j in bits(link):
        p = probes[j] >> shift
        hit &= (p & ~(p >> 1)) if initial >> j & 1 else (~p & (p >> 1))
    for j in bits(others):
        p = probes[j] >> shift
        steady &= ~(p ^ (p >> 1))
    return hit, steady


def selectors(selection, trials):
    fields = {}
    for name, (lo, hi) in selection.items():
        for carry in (0, 1):
            rows = [
                (i, trials[i] // 8 % 33)
                for i in range(lo, hi)
                if trials[i] % 8 == 4 * carry
            ]
            require(len(rows) * 8 == hi - lo, "control balance")
            mask = sum(1 << i for i, _ in rows)
            edge0 = tuple(sum(1 << i for i, k in rows if j == k) for j in range(32))
            edge1 = tuple(sum(1 << i for i, k in rows if j < k) for j in range(32))
            fields[name, carry] = (mask, edge0, edge1)
    return fields


def compare_pins(probes, base, bounds, trials, fields):
    """Count all views, including masks that fail the strict support filter."""
    previous = repack([base["pins"][i] for i in trials], len(probes))
    results = {name: Counter() for name in bounds}
    for carry, sign in enumerate(routes.SIGNS):
        for corner in routes.CORNERS:
            key = corner + "-" + sign
            for j, (end, _, weight, _) in enumerate(base["table"][key]):
                bit = j % 32
                arithmetic = base["paths"][key + "-arithmetic"][j]
                bypass = base["paths"][key + "-bypass"][j]
                a, x = pin_test(probes, arithmetic, 0)
                b, y = pin_test(probes, bypass, 2)
                u, r = pin_test(previous, arithmetic, 0)
                v, s = pin_test(previous, bypass, 2)
                for label, counts in results.items():
                    m, at, below = fields[label, carry]
                    expected = at[bit] if end == carry else below[bit]
                    strict = expected if weight == (1 << (63 - bit)) else 0
                    counts["checks"] += m.bit_count()
                    counts["strict"] += strict.bit_count()
                    counts["strict_hits"] += (strict & a & b & x & y).bit_count()
                    counts["sum_direction_changes"] += (m & (a ^ u)).bit_count()
                    counts["copy_direction_changes"] += (m & (b ^ v)).bit_count()
                    counts["paired_changes"] += (m & ((a & b) ^ (u & v))).bit_count()
                    counts["side_changes"] += (m & ((x ^ r) | (y ^ s))).bit_count()
                    counts["outside_strict_side_changes"] += (
                        m & ~strict & ((x ^ r) | (y ^ s))
                    ).bit_count()
                    counts["stable_changes"] += (
                        m & ((a & b & x & y) ^ (u & v & r & s))
                    ).bit_count()
    for label, (lo, hi) in bounds.items():
        counts = results[label]
        require(counts["checks"] == (hi - lo) * 48, "view census")
        mask = ((1 << (hi - lo)) - 1) << lo
        counts["pin_values"] = len(probes) * (hi - lo)
        counts["changed_values"] = sum(
            ((p ^ r) & mask).bit_count() for p, r in zip(probes, previous, strict=True)
        )
    return {k: dict(v) for k, v in results.items()}


def inputs(record, manifests):
    bounds = {}
    ids = []
    csvs = {}
    commands = []
    expected = []

    def batch(bank):
        for case in bus.cases(bank):
            ids.append(case.trial)
            yield case

    for label in bus.LABELS:
        lo = len(ids)
        menu = record["representatives"][label]
        summary, raw, _ = bus.build(label, record)
        require(summary == manifests[label], "unregistered command stream")
        csvs[label] = list(csv.DictReader(raw.decode("ascii").splitlines()))
        flags, ops, replies = flatten(batch(menu))
        bounds[label] = (lo, len(ids))
        commands.extend(ops)
        expected.extend(replies)
    return (flags, commands, expected), ids, bounds, csvs


def perturb(group, mode, graph, pre, post, expected, trials, bounds, csvs):
    """Per branch, use only the first complete same-trial witness for each view."""
    source = []
    incidents = []
    results = {}
    for name, (lo, hi) in bounds.items():
        counts = Counter()
        resident = set()
        for row in csvs[name]:
            if (row["group"], row["mode"]) != (group, mode):
                continue
            for x, key in enumerate(("sum_transaction", "copy_transaction")):
                field = row[key]
                if field in ("absent", "miss"):
                    counts[field] += 1
                    continue
                i = lo + int(field)
                start = 8 * int(row["row"]) + 4 * int(row["initial_carry"])
                require(
                    lo <= i < hi and trials[i] == start + 1 + 2 * x,
                    "misaddressed witness",
                )
                a = int(row["lane_0_bit"])
                b = 32 + int(row["lane_1_bit"])
                require(0 <= a < 32 <= b < 64, "register address")
                require(
                    all((pre[z] ^ post[z]) >> i & 1 for z in (a, b)),
                    "invisible gate witness",
                )
                source.append(i)
                incidents.append((a, b))
                resident.add((i, a, b))
                counts["selected"] += 1
        require(sum(counts.values()) == 1188, "selection census")
        counts["distinct_within_menu"] = len(resident)
        results[name] = dict(counts)
    d = Packed(len(source))
    width = (len(expected) + 7) // 8
    clean = []
    for col in post:
        raw = col.to_bytes(width, "little")
        clean.append(
            Vector(
                int(
                    bytes(
                        48 + ((raw[i >> 3] >> (i & 7)) & 1) for i in reversed(source)
                    ),
                    2,
                )
            )
        )
    masks = [0] * 64
    for j, (a, b) in enumerate(incidents):
        masks[a] |= 1 << j
        masks[b] |= 1 << j
    # A contrast was checked on both ports above, so flipping those bits
    # replaces both by their own preloads. No clock follows the override.
    forced = [Vector(x ^ masks[j]) if j < 64 else x for j, x in enumerate(clean)]
    idle = (0,) * 8
    for now, values in enumerate((forced, clean)):
        for addr in (*range(27), *range(26, -1, -1)):
            port = tuple(d.mask * ((addr >> j) & 1) for j in range(8))
            at = drive(graph, d, values, 1, port, idle)
            want = bytearray(expected[i][54 + addr] for i in source)
            if now == 0 and addr < 8:
                lane = addr // 4
                for num, pair in enumerate(incidents):
                    bit = pair[lane]
                    if bit // 8 == addr:
                        want[num] = expected[source[num]][addr] & (1 << (bit % 8)) | (
                            want[num] & ~(1 << (bit % 8))
                        )
            read(at, bytes(want), ("release" if now else "retention", addr))
            at.cache_clear()
    for item in results.values():
        item["forced_and_released_read_bytes"] = 108 * item["selected"]
    return results


def pin_bytes(probes, trial_count):
    """Little-endian bit columns in the archive's ordered port list."""
    require(trial_count % 8 == 0 and probes, "pin packing")
    return b"".join(p.to_bytes(trial_count // 8, "little") for p in probes)


def store_columns(folder, key, raw, names):
    # Never replace a previous run. Store names and the exact gate responses.
    payload = zlib.compress(raw, 9)
    require(zlib.decompress(payload) == raw, "column encoding")
    root = folder / key
    root.mkdir(parents=True, exist_ok=False)
    with (root / "names.json").open("xb") as f:
        f.write(formatted(names))
    with (root / "probes.bin.z").open("xb") as f:
        f.write(payload)
    require(
        zlib.decompress((root / "probes.bin.z").read_bytes()) == raw
        and json.loads((root / "names.json").read_bytes()) == names,
        "probe roundtrip",
    )


def execute(group, mode, net, items, prepared, fields):
    flat, ids, bounds, tables = prepared
    graph, base, doc = model(group, mode, net, items)
    pre, after, probes = simulate(graph, base["names"], flat)
    earlier = match_icarus(items[mode + "-reads.bin"], doc, flat[2], probes)
    pins = compare_pins(probes, base, bounds, ids, fields)
    visible = perturb(group, mode, graph, pre, after, flat[2], ids, bounds, tables)
    raw = pin_bytes(probes, len(ids))
    return (
        {
            "net": digest(net),
            "basis": doc["basis"],
            "reference": earlier,
            "pins": pins,
            "injections": visible,
        },
        raw,
        base["names"],
    )


def transfer_net(directory, mode):
    """Allow a low-storage replay with two files per additional layout.

    The manifest digest is taken from the original release record.
    Its Verilog entry also has to match both archived probe identities.
    """
    pin = routes.second.PINS[mode]
    routes.second.validate(mode, pin)
    base = directory / mode
    mf = (base / "manifest.json").read_bytes()
    require(digest(mf) == pin["manifest_sha256"], "transfer manifest")
    stem = "submission/" + routes.second.stage.TOP + ".v"
    net = (base / stem).read_bytes()
    require(digest(net) == json.loads(mf)["files"][stem], "transfer netlist")
    return net


def verify_record(record):
    require(
        record["physical"] is record["approved"] is False
        and record["decision"] == "HOLD"
        and record["method"] == "liberty-two-state"
        and record["schema"] == "sv-simultaneous-logic-1"
        and record["operands_sha256"] == bus.SCHEDULE,
        "experiment identity",
    )
    return record["layouts"]


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fetch", action="store_true", help="retrieve missing pinned sources"
    )
    parser.add_argument(
        "--transfer-root", type=Path, help="two manifest and netlist directories"
    )
    parser.add_argument(
        "--export", type=Path, help="store all raw pin columns in a new directory"
    )
    parser.add_argument("--group", choices=routes.GROUPS)
    parser.add_argument("--mode", help="run one mode within --group")
    args = parser.parse_args()
    if args.mode and (not args.group or args.mode not in routes.GROUPS[args.group]):
        parser.error("choose a valid group and mode")
    verify(args.fetch)
    menus = bus.load()
    streams = json.loads((bus.ROOT / "simultaneous_bus.json").read_bytes())
    experiment = json.loads((bus.ROOT / "simultaneous_logic.json").read_bytes())
    gold = verify_record(experiment)
    require(
        set(gold) == {g + "/" + m for g, names in routes.GROUPS.items() for m in names},
        "layout census",
    )
    if args.export:
        args.export.mkdir(parents=True, exist_ok=False)
    work = inputs(menus, streams)
    fields = selectors(work[2], work[1])
    for group, names in routes.GROUPS.items():
        if args.group and group != args.group:
            continue
        items = archive.read(group)
        for mode in names:
            if args.mode and mode != args.mode:
                continue
            if group == "transfer" and args.transfer_root:
                net = transfer_net(args.transfer_root, mode)
            else:
                net = routes.source(group, mode, args.fetch)
            result, raw, names = execute(group, mode, net, items, work, fields)
            key = group + "/" + mode
            print(key, json.dumps(result, sort_keys=True), flush=True)
            require(result == gold[key], "changed gate experiment " + key)
            print("Probe bytes", key, len(raw), digest(raw), flush=True)
            if args.export:
                store_columns(args.export, key, raw, names)
    print("HOLD. Functional two-state replay. No device or timing measurement.")


if __name__ == "__main__":
    run()
