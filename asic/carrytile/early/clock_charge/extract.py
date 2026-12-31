"""Recompute clock-port response coefficients from archived Magic text.

Use the matching CMOS5L cell library. Nothing is written except with an
explicit new output path. Never use a resulting number as post-fill delay.
"""

import argparse
import hashlib
import io
import json
import lzma
import struct
import zlib
from collections import Counter, defaultdict
from fractions import Fraction as Q
from itertools import combinations
from pathlib import Path

from .bounds import require
from .bounds import sha as digest

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent
MODES = ("carrytile-b108", "carryfliptile-b108", "carrytile-b112", "carryfliptile-b112")
RAILS = frozenset(("VGND", "VPWR"))
STABLE = (
    RAILS
    | {"ena", "rst_n"}
    | {f"{name}[{i}]" for name in ("ui_in", "uio_in") for i in range(8)}
)
LABELS = (
    "comparison",
    "selection",
    "bare-checks",
    "filler-checks",
    "bare",
    "filler",
    "drawing",
)
HOLD = {
    "decision": "HOLD",
    "physical": False,
    "measurements": 0,
    "approved": False,
    "integrated": False,
}


def unpack(path, keys, hashes, checksum):
    raw = path.read_bytes()
    require(digest(raw) == checksum, "different compressed archive")
    with lzma.open(io.BytesIO(raw)) as f:
        for k in keys:
            size = struct.unpack(">I", f.read(4))[0]
            require(0 < size <= 64 * 1024 * 1024, "unrecognized member size")
            content = f.read(size)
            require(
                len(content) == size and digest(content) == hashes[k], "changed " + k
            )
            if k in ("bare", "filler", "filler-checks", "identity"):
                yield k, content
        require(not f.read(1), "unrecognized trailing member")


def project(mode, lib):
    from manufacturing.devices import schematic
    from manufacturing.devices.sources import PNL
    from manufacturing.flat import graph
    from manufacturing.loading import carry

    from .. import delivery

    raw = delivery.capture(mode)[0][PNL]
    document = json.loads((delivery.STORE / mode / "delivery.json").read_bytes())
    require(
        digest(raw) == document["files"][PNL]
        and document["physical"] is False
        and document["decision"] == "HOLD",
        "unbound netlist",
    )
    ant = {}
    edges, pins, _ = graph.schematic_graph(raw, lib, antennas=ant)
    inst, _, _ = schematic.netlist(raw, schematic.library(lib))
    clocks, inverted = trace(inst, pins)
    verify_inverters(inst, pins, edges, clocks, inverted)
    return edges, carry.placed_diodes(ant), clocks, inverted, digest(raw)


def verify_inverters(inst, pins, edges, clocks, inverted):
    # Require the first CMOS stage on the clock buffers and the dummy
    # inverter loads. Both the P and N channels must use the same input.
    for name, kind in inverted.items():
        key, source, terminal = kind
        require(
            source in clocks
            and (name == key + "/net1" or name == pins.get(key + "/Y")),
            "unknown inverted net",
        )
        for fet, supply in (("sg13_lv_nmos", "VGND"), ("sg13_lv_pmos", "VPWR")):
            require(
                any(
                    model == fet
                    and b == supply
                    and g == source
                    and {d, s} == {name, supply}
                    for model, _, _, g, b, d, s in edges
                ),
                "missing first inverter",
            )
            if terminal:
                require(
                    any(
                        model == fet
                        and b == supply
                        and g == name
                        and {d, s} == {terminal, supply}
                        for model, _, _, g, b, d, s in edges
                    ),
                    "missing second inverter",
                )
        require(inst[key][0].startswith("sg13cmos5l_"), "clock device")


def trace(inst, pins):
    """Walk from clk to actual CLK pins. A name prefix alone cannot select a wire."""
    consumers = defaultdict(list)
    registers = set()
    drivers = {}
    for key, (kind, raw) in inst.items():
        if kind == "sg13cmos5l_dfrbpq_1":
            registers.add(key)
        for label in raw:
            x = pins[key + "/" + label]
            consumers[x].append((key, kind, label))
    tree = {"clk": {"parent": None, "sinks": [], "loads": []}}
    inverted = {}
    pending = ["clk"]
    reached = set()
    while pending:
        root = pending.pop()
        for key, kind, label in consumers[root]:
            if (key, label) == drivers.get(root):
                continue
            if label == "CLK" and key in registers:
                require(key not in reached, "repeated clock sink")
                tree[root]["sinks"].append(key)
                reached.add(key)
                continue
            if kind == "sg13cmos5l_inv_1" and label == "A":
                output = pins[key + "/Y"]
                require(
                    output == "__floating_" + key and len(consumers[output]) == 1,
                    "driven inverter output",
                )
                inverted[output] = (key, root, None)
                tree[root]["loads"].append(key)
                continue
            if kind == "sg13cmos5l_antennanp" and label == "A":
                continue
            require(
                kind in ("sg13cmos5l_buf_16", "sg13cmos5l_buf_8", "sg13cmos5l_buf_1")
                and label == "A",
                "unrecognized clock terminal " + key + " " + kind + " " + label,
            )
            dest = pins[key + "/X"]
            require(dest not in tree, "cycle or multiple clock drivers")
            tree[dest] = {"parent": root, "sinks": [], "loads": []}
            inverted[key + "/net1"] = (key, root, dest)
            drivers[dest] = (key, "X")
            pending.append(dest)
        tree[root]["sinks"].sort()
    require(registers == reached and len(reached) == 142, "missing register")
    return tree, inverted


def eliminate(edges, internal, active):
    """Eliminate capacitor-only nodes. Retain every edge incident to a clock."""
    adj = defaultdict(Counter)
    active = set(active)
    internal = set(internal)
    keep = active | internal
    require(active.isdisjoint(internal), "ambiguous boundary")
    for (a, b), c in edges.items():
        require(c >= 0 and a < b, "non-passive coupling")
        if not c or (a not in keep and b not in keep):
            continue
        if a in keep:
            adj[a][b] += c
        if b in keep:
            adj[b][a] += c
    for k in sorted(internal):
        partners = adj.pop(k, None)
        if not partners:
            continue
        total = sum(partners.values())
        for i, x in partners.items():
            if i in keep:
                require(adj[i].pop(k) == x, "asymmetric edge")
        for (a, u), (b, v) in combinations(partners.items(), 2):
            if a not in keep and b not in keep:
                continue
            transfer = Q(u * v, total)
            if a in keep:
                adj[a][b] += transfer
            if b in keep:
                adj[b][a] += transfer
        keep.remove(k)
    require(set(adj) == active, "missing reduced clock")
    return adj


def mapped(text, source, clocks, prior=None):
    """Do not align renamed nodes by guessed physical identifiers."""
    from manufacturing.flat import graph, network
    from manufacturing.loading import carry, passive, rational

    expected, diodes = source
    mos, found = carry.split(text.decode("ascii"))
    e = network.Extracted(mos)
    if prior is not None and prior[0] == e.edges:
        link = prior[1]
        graph.verify(expected, e.edges, link)
    else:
        link, _ = graph.match(expected, e.edges)
    carry.check_diodes(diodes, found, link)
    require(all(link[p] == p for p in graph.PORTS), "port remap")
    labels = {v: k for k, v in link.items()}
    terminals = {k: link[k] for k in clocks}
    reduced = eliminate(e.load, e.other, terminals.values())
    reference = rational.reduce_network(passive.project(terminals, e.nodes, e.load))
    out = {}
    for name, physical in terminals.items():
        row = reduced[physical]
        require(
            sum(row.values()) == reference[name], "different diagonal after reduction"
        )
        # Other clock-bearing nodes have the same positive step, hence zero
        # difference. Hold the supply rails and command terminals fixed.
        out[name] = {labels[k]: c for k, c in row.items() if labels[k] not in clocks}
    detail = {
        "nodes": len(e.nodes),
        "other": len(e.other),
        "capacitors": sum(e.caps.values()),
        "mos": sum(e.edges.values()),
        "diodes": sum(found.values()),
        "text_sha256": digest(text),
    }
    return out, detail, (e.edges, link)


def sources(mode):
    path = SOURCE / "devices"
    note = (path / (mode + ".json")).read_bytes()
    original = json.loads(note)["record"]
    ref = json.loads((SOURCE / "process-records.json").read_bytes())["records"][mode]
    require(
        digest(note) == ref["receipt"]
        and original["packet"] == ref["packet"]
        and original["decision"] == "HOLD"
        and original["physical"] is original["approved"] is False
        and original["measurements"] == 0
        and original["mode"] == mode,
        "different extraction",
    )
    marks = None
    for k, row in unpack(
        path / (mode + ".xz"), LABELS, original["networks"], original["packet"]
    ):
        if k == "filler-checks":
            marks = json.loads(row)["drc"]["markers"]
        elif k == "bare":
            yield "bare", row, ref["run"], None
        elif k == "filler":
            yield "initial", row, ref["run"], marks
    if mode != MODES[1]:
        return
    folder = SOURCE / "boundary" / "checks"
    rec = json.loads((folder / "record.json").read_bytes())
    require(
        rec["mode"] == mode
        and rec["shared_bare"]
        and rec["content_sha256"]["bare"] == original["networks"]["bare"]
        and all(rec[k] == v for k, v in HOLD.items()),
        "different bare comparison",
    )
    hashes = rec["content_sha256"] | {
        "bare": digest(
            b"Same bare extraction as the first direct bypass device check.\n"
        )
    }
    marks = None
    for k, row in unpack(
        folder / "networks.xz",
        ("identity", "networks", *LABELS[2:]),
        hashes,
        rec["archive_sha256"],
    ):
        if k == "filler-checks":
            marks = json.loads(row)["drc"]["markers"]
        if k == "filler":
            yield "revised", row, rec["run"], marks


def compress(rows, inverted):
    """Fold only identical columns, preserving independent multiplicity."""
    labels = sorted(rows)
    keys = sorted(set().union(*(row.keys() for row in rows.values())))
    index = {k: j for j, k in enumerate(labels)}
    columns = defaultdict(list)
    fixed = Counter()
    for label, row in rows.items():
        for k, c in row.items():
            if k in STABLE:
                fixed[label] += c
            elif k in inverted:
                fixed[label] += 2 * c
            elif c:
                columns[k].append((index[label], str(c)))
    counter = Counter(tuple(sorted(values)) for values in columns.values())
    return {
        "clocks": labels,
        "fixed": [str(fixed[k]) for k in labels],
        "terminals": len(keys),
        "moving": len(columns),
        "columns": [[n, seq] for seq, n in sorted(counter.items())],
    }


def payload(mode, lib):
    expected, diodes, clocks, inverted, pnl = project(mode, lib)
    prior = None
    models = {}
    runs = {}
    print(mode, "clock wires", len(clocks), flush=True)
    for view, text, run, markers in sources(mode):
        rows, info, prior = mapped(text, (expected, diodes), clocks, prior)
        print(mode, view, info["capacitors"], "markers", markers, flush=True)
        runs[view] = {**info, "run": run, "markers": markers}
        models[view] = rows
    require(
        set(models)
        == (
            {"bare", "initial", "revised"} if mode == MODES[1] else {"bare", "initial"}
        ),
        "missing extraction",
    )
    diffs = {}
    for name, base in [
        ("initial", "bare"),
        ("revised", "bare"),
        ("revised", "initial"),
    ]:
        if name not in models:
            continue
        left, right = models[base], models[name]
        change = {
            key: {
                k: Q(right[key].get(k, 0)) - left[key].get(k, 0)
                for k in right[key].keys() | left[key].keys()
            }
            for key in clocks
        }
        diffs[name + "-" + base] = compress(change, inverted)
    return {
        "schema": "sv-clock-response-1",
        "mode": mode,
        **HOLD,
        "evidence": "isolated_capacitor_model",
        "netlist": pnl,
        "library": digest(lib),
        "tree": clocks,
        "negative_steps": len(inverted),
        "extractions": runs,
        "changes": diffs,
    }


def encode(doc):
    return (json.dumps(doc, sort_keys=True, separators=(",", ":")) + "\n").encode()


def main():
    from manufacturing.devices import schematic

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=[*MODES, "all"])
    p.add_argument("--library", type=Path, default=schematic.DEFAULT)
    p.add_argument("--save", action="store_true")
    args = p.parse_args()
    for mode in MODES if args.mode == "all" else [args.mode]:
        path = HERE / (mode + ".json.z")
        if args.save:
            require(not path.exists() and not path.is_symlink(), "already saved")
        raw = encode(payload(mode, args.library.read_bytes()))
        if args.save:
            with path.open("xb") as f:
                f.write(zlib.compress(raw, 9))
        require(zlib.decompress(path.read_bytes()) == raw, "different coefficients")
        print(
            mode,
            len(raw),
            path.stat().st_size,
            hashlib.sha256(raw).hexdigest(),
            flush=True,
        )


if __name__ == "__main__":
    main()
