"""Reconcile period estimates to the printed arrivals on each routed path."""

import argparse
import csv
import io
import json
import re
import zlib
from collections import Counter
from decimal import Decimal
from fractions import Fraction as Q
from functools import cache
from itertools import pairwise, product
from pathlib import Path

from characterization.exercise.polarity import SENSE
from manufacturing.records import digest, formatted, require

from ... import proof
from ...bypass.design import write
from .. import design
from . import analyze, capture, delivery, forecast, process, report, stage, wires

HERE = stage.HERE / "analysis"
KEYS = ("carry", "lane", "bit", "initial")
PARTS = (
    "common",
    "other_cell",
    "delay_cell",
    "wire",
    "setup",
    "clock",
    "crpr",
    "uncertainty",
    "residual",
)
OUT = (
    "mode",
    "corner",
    "complement",
    *KEYS,
    "period_fs",
    *(k + "_fs" for k in PARTS),
    "delay_count",
    "other_count",
    "net_count",
)
DELAY = "sg13cmos5l_dlygate4sd3_1"
MODES = ((0, "slots.csv.z"), (12, "inverted.csv.z"))


def fs(value):
    result = Decimal(str(value))
    require(result.is_finite() and abs(result) < 1, "time in seconds")
    return round(result * 10**15)


def assignments(mode, doc, files):
    base, width = stage.split(mode)
    source = files["src/project.v"].decode("ascii")
    require(source == design.rtl(base, width), "source mismatch")
    programs = stage.old.programs()
    graph = proof.Network(wires.logical(files[delivery.NET], width).decode("ascii"))
    require(graph.structure() == doc["registers"], "register census")
    order = ["default", "neural"]
    if base == "carryfliptile":
        order.reverse()
    require(doc["methods"] == order, "assignment order")
    bindings = []
    for lane, name in enumerate(order):
        op = f"decoded{lane}" if width else f"q{lane}"
        enable = int(name == "neural")
        module = programs[name].replace("module top(", "module sv_" + name + "(")
        instance = (
            f"sv_{name} lane_{lane}(.a(operand),.b({op}),.cin(delayed_sum),.y(y{lane}));\n"
            f"    always @(posedge clk) begin\n"
            f"        if(!rst_n) q{lane}<=0;\n"
            f"        else if(capture && setting[{enable}])"
        )
        require(
            source.count(instance) == source.count(module) == 1, "program-to-lane map"
        )
        bindings.append(
            {
                "lane": lane,
                "method": name,
                "enable": enable,
                "program_sha256": digest(programs[name].encode()),
                **ancestry(graph, lane, width, enable),
            }
        )
    return graph, bindings


def ancestry(graph, lane, width, enable):
    """Check structural (not sensitized) ancestry, stopping at the two gates."""
    seen = set()

    @cache
    def roots(net):
        if net not in graph.drivers:
            return frozenset()
        name = graph.drivers[net]
        _, out, pins = graph.cells[name]
        if name in ("bypass_gate", "arithmetic_gate"):
            return frozenset([name])
        if out == "Q":
            return frozenset([graph.registers[name][0]])
        seen.add(name)
        return frozenset().union(*(roots(n) for p, n in pins.items() if p != out))

    points = []
    controls = {98 + enable, 102 + lane, 105, 139, "bypass_gate", "arithmetic_gate"}
    if width:
        controls.add(100 + lane)
    for j in range(32):
        name = graph.bybit[lane * 32 + j]
        _, out, pins = graph.cells[name]
        expect = (
            controls | set(range(lane * 32, lane * 32 + j + 1)) | set(range(64, 65 + j))
        )
        available = roots(pins["D"])
        require(
            out == "Q" and available == expect,
            f"lane {lane} bit {j} ancestry extra {available - expect} missing {expect - available}",
        )
        points.append([name + "/D", pins["D"], name + "/Q", pins["Q"]])
    return {
        "endpoint_pins_sha256": digest(formatted(points)),
        "cone_instances": len(seen),
        "cone_sha256": digest(formatted({k: graph.cells[k] for k in sorted(seen)})),
    }


def slots(filename):
    src = report.restore(HERE, filename)
    table = {}
    for r in csv.DictReader(io.StringIO(src.decode("ascii"))):
        key = (r["layout"], r["corner"], *(int(r[k]) for k in KEYS))
        require(key not in table, "duplicate slot")
        table[key] = r
    require(len(table) == 4608, "slot count")
    return table


def partition(row, graph, slot, source, endpoint):
    """Partition printed arrival increments. Cell delay includes loading."""
    path = row["source_path"]
    pins = [r["pin"] for r in path]
    marks = [int(SENSE[r["sv_transition"]]) for r in path]
    require(
        pins[0] == row["startpoint"] == source + "/Q"
        and pins[-1] == row["endpoint"] == endpoint + "/D"
        and row["target_clock_path"][-1]["pin"] == endpoint + "/CLK"
        and pins.count("arithmetic_gate/X") == 1
        and digest(formatted(list(zip(pins, marks, strict=True))))
        == slot["path_sha256"],
        "path identity",
    )
    require(
        Decimal(str(row["data_arrival_time"])) == Decimal(slot["arrival_s"])
        and Decimal(str(row["required_time"])) == Decimal(slot["required_s"])
        and Decimal(str(row["slack"])) == Decimal(slot["slack_s"]),
        "printed times",
    )
    prefix = pins.index("arithmetic_gate/X")
    budget = {
        "common": fs(path[prefix]["arrival"]),
        "other_cell": 0,
        "delay_cell": 0,
        "wire": 0,
        "setup": fs(row["margin"]),
        "clock": -fs(row["target_clock_path"][-1]["arrival"]),
        "crpr": -fs(row["crpr"]),
        "uncertainty": 250_000,
    }
    counts = Counter()
    for a, b in pairwise(path[prefix:]):
        interval = fs(b["arrival"]) - fs(a["arrival"])
        if a["instance"] != b["instance"]:
            require(a["net"] == b["net"], "unconnected report pins")
            key = "wire"
        else:
            inst = b["instance"]
            kind, out, terminals = graph.cells[inst]
            require(
                kind == a["cell"] == b["cell"]
                and b["pin"] == inst + "/" + out
                and a["pin"] != b["pin"]
                and terminals[a["pin"].split("/")[-1]] == a["net"]
                and terminals[out] == b["net"],
                "unknown cell arc",
            )
            named = bool(re.fullmatch("hold[0-9]+", inst))
            require(named == (kind == DELAY), "unexpected delay cell or hold name")
            key = "delay_cell" if named else "other_cell"
        budget[key] += interval
        counts[key] += 1
    arrival = fs(row["data_arrival_time"])
    period = int(slot["period_fs"])
    budget["residual"] = period - sum(budget.values())
    require(
        counts["delay_cell"] + counts["other_cell"] + 1 == counts["wire"]
        and sum(budget[k] for k in PARTS[:4]) == arrival
        and period == 125_000_000 - fs(row["slack"])
        and abs(budget["residual"]) < 100
        and sum(budget.values()) == period,
        "path accounting",
    )
    return (
        period,
        *(budget[k] for k in PARTS),
        counts["delay_cell"],
        counts["other_cell"],
        counts["wire"],
    )


def panel(reports, doc, graph, scores, mode, t, mask):
    names = {name + "/D": j for j, name in enumerate(doc["registers"]["state"][:64])}
    legs = {}
    for c, lane, e in product((0, 1), repeat=3):
        filename = f"lane_{lane}_{analyze.DIRECTIONS[c]}_{analyze.DIRECTIONS[e]}.json"
        rows = json.loads(reports[filename])["checks"]
        require(len(rows) == 32, "missing directions")
        for row in rows:
            j = names[row["endpoint"]]
            key = (c, lane, j % 32, e)
            require(j // 32 == lane and key not in legs, "duplicate or wrong lane")
            slot = scores[mode, t, *key]
            legs[key] = partition(
                row, graph, slot, doc["registers"]["source"], row["endpoint"][:-2]
            )
    for c in (0, 1):
        require(
            len({entry[1] for key, entry in legs.items() if key[0] == c}) == 1,
            f"not a common launch {mode} {t} {mask} {c}",
        )
    return legs


def selected(panel_rows, c, k, lane, discount=False):
    # The frozen endpoint rule. Discount only the reported arcs of cells
    # carrying the hold prefix, without altering any cell load or rerouting.
    positions = []
    i = 1 + PARTS.index("delay_cell")
    for bit in range(min(k, 31) + 1):
        row = panel_rows[c, lane, bit, c ^ int(bit < k)]
        positions.append((row[0] - (row[i] if discount else 0), bit, row))
    return max(positions)


def effects(doc, rows, anchor):
    direct = doc["methods"].index("default")
    weights = {}
    terms = Counter()
    p_ever = 0
    p_equal = 0
    p_switched = 0
    p_move = 0
    p_change = 0
    p_repeat = 0
    new_gap = 0
    old_gap = 0
    for c, k in forecast.CLASSES:
        w = forecast.weight(k)
        weights[c, k] = w
        ref = anchor[c, k]
        a, b = (selected(rows, c, k, i) for i in (direct, 1 - direct))
        require(
            a[0] == int(ref["direct_fs"])
            and b[0] == int(ref["neural_fs"])
            and a[1] == int(ref["bit" + str(direct)])
            and b[1] == int(ref["bit" + str(1 - direct)]),
            "registered class",
        )
        gap = a[0] - b[0]
        delta = {name: a[2][i] - b[2][i] for i, name in enumerate(PARTS, 1)}
        require(
            sum(delta.values()) == gap and delta["common"] == delta["uncertainty"] == 0,
            "cancellation",
        )
        for name, value in delta.items():
            terms[name] += w * value
        p_ever += w * int(a[2][-3] + b[2][-3] > 0)
        p_equal += w * int(a[2][-3] == b[2][-3])
        p_switched += w * int(gap * (gap - delta["delay_cell"]) < 0)
        x, y = (selected(rows, c, k, i, True) for i in (direct, 1 - direct))
        changed = x[0] - y[0]
        p_move += w * int((x[1], y[1]) != (a[1], b[1]))
        p_change += w * int(changed * gap < 0)
        p_repeat += w * int(changed == 0)
        new_gap += w * changed
        old_gap += w * gap
    n = sum(weights.values())
    require(n == 1 << 65 and sum(terms.values()) == old_gap, "mean reconciliation")
    fixed = old_gap - terms["delay_cell"]
    return {
        "mean_gap_fs": str(Q(old_gap, n)),
        "parts_fs": {name: str(Q(value, n)) for name, value in terms.items()},
        "mass_with_delay_cell": str(Q(p_ever, n)),
        "mass_equal_delay_counts": str(Q(p_equal, n)),
        "fixed_endpoint_gap_fs": str(Q(fixed, n)),
        "fixed_switch_mass": str(Q(p_switched, n)),
        "reselected_gap_fs": str(Q(new_gap, n)),
        "reselected_switch_mass": str(Q(p_change, n)),
        "reselected_tie_mass": str(Q(p_repeat, n)),
        "endpoint_moved_mass": str(Q(p_move, n)),
    }


def compare(base, alt):
    require(set(base) == set(alt) and len(base) == 256, "parallel timings")
    idx = {name: i for i, name in enumerate(("period", *PARTS))}
    require(all(base[k][-3:] == alt[k][-3:] for k in base), "changed path count")
    changes = {}
    for name, i in idx.items():
        changes[name] = sum(base[k][i] != alt[k][i] for k in base)
    return changes


def compute():
    contents = (HERE / "classes.csv").read_bytes()
    summary = json.loads((HERE / "results.json").read_bytes())
    require(
        digest(contents) == summary["classes"]
        and summary["physical"] is False
        and summary["decision"] == "HOLD",
        "wrong panel",
    )
    anchor = {
        (r["layout"], r["corner"], int(r["carry"]), int(r["k"])): r
        for r in csv.DictReader(io.StringIO(contents.decode("ascii")))
    }
    require(len(anchor) == 1188, "missing class")
    table = {mask: slots(filename) for mask, filename in MODES}
    csv_text = io.StringIO()
    writer = csv.writer(csv_text, lineterminator="\n")
    writer.writerow(OUT)
    bindings = {}
    panels = {}
    with analyze.restore() as root:
        for mode in stage.MODES:
            _, files = process.project(mode)
            doc = json.loads((delivery.BASE / mode / "delivery.json").read_bytes())
            graph, assign = assignments(mode, doc, files)
            bindings[mode] = assign
            for t in forecast.CORNERS:
                key = mode + "/" + t
                views = capture.read(mode, t, doc, root)
                blocks = {}
                for mask, _ in MODES:
                    rows = panel(
                        views["arithmetic", mask],
                        doc,
                        graph,
                        table[mask],
                        mode,
                        t,
                        mask,
                    )
                    blocks[mask] = rows
                    for pair, values in sorted(rows.items()):
                        writer.writerow([mode, t, mask, *pair, *values])
                controls = compare(blocks[0], blocks[12])
                info = effects(
                    doc, blocks[0], {x: anchor[mode, t, *x] for x in forecast.CLASSES}
                )
                require(
                    info["mean_gap_fs"]
                    == summary["layouts"][key]["uniform"]["actual_gap_fs"],
                    "different reported gap",
                )
                panels[key] = {
                    **info,
                    "complement_changes": controls,
                    "max_abs_residual_fs": max(
                        abs(r[-4]) for m in blocks.values() for r in m.values()
                    ),
                    "max_delay_instances": max(
                        r[-3] for m in blocks.values() for r in m.values()
                    ),
                }
                print(
                    key,
                    "mean, delay, fixed and reselected gaps in ps",
                    *(
                        report.ps(v)
                        for v in (
                            info["mean_gap_fs"],
                            info["parts_fs"]["delay_cell"],
                            info["fixed_endpoint_gap_fs"],
                            info["reselected_gap_fs"],
                        )
                    ),
                    flush=True,
                )
    body = csv_text.getvalue().encode("ascii")
    record = {
        "schema": "sv-f-path-terms-1",
        "evidence": "extracted_static_timing",
        "physical": False,
        "prospective": False,
        "approved": False,
        "measurements": 0,
        "decision": "HOLD",
        "classes_sha256": digest(contents),
        "source_sha256": analyze.TIMING_DIGEST,
        "terms_sha256": digest(body),
        "bindings": bindings,
        "layouts": panels,
    }
    require(len(body.splitlines()) == 9217, "unique rows")
    return {"accounting.json": formatted(record), "terms.csv.z": zlib.compress(body, 9)}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path)
    args = cli.parse_args()
    results = compute()
    if args.out:
        write(args.out, results)
    analyze.verify(results, args.out or HERE)
