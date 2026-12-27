"""Examine time order and carry-only side-input stability on each E-series netlist."""

import argparse
import csv
import io
import json
import zlib
from collections import Counter

from asic.carrytile.bypass import review
from characterization.library import verify
from characterization.timing import blocks, cells, prop
from manufacturing.records import digest, formatted, require

from . import bounds, edges, endpoints, probes, truth
from . import protocol as wire

HERE = bounds.ROOT
REPORT = HERE / "edges/order.json.z"
CSV = HERE / "edges/order.csv"


def functions(net):
    """The namespace check in verify() precedes comparison of the Boolean models."""
    kinds = {(kind, out) for kind, out, _ in net.cells.values() if out != "Q"}
    views = []
    for name in bounds.NAMES:
        lib = cells(name)
        view = {}
        for kind, out in sorted(kinds):
            text = lib[kind.replace("sg13cmos5l_", "sg13g2_")]
            expr = prop(dict(blocks(text, "pin", 4))[out], "function")
            require(expr, "unnamed function")
            view[kind + "/" + out] = expr
        views.append(view)
    require(views[0] == views[1] == views[2], "Boolean function depends on corner")
    return digest(formatted(views[0]))


def result(mode):
    doc = review.delivered(mode)
    body = probes.bound(doc["pin"]["evidence"], probes.NET, doc["net_sha256"])
    net = probes.Network(body, 64)
    logic = functions(net)
    raw = edges.record(mode)
    require(raw["net_sha256"] == digest(body), "different gate model")
    timing = {}
    for corner in endpoints.CORNERS:
        sdf = bounds.sdf(doc, corner)
        timing[corner] = bounds.bounds(net, doc, corner, sdf)
    rows = []
    cache = {}
    for group, (info, shots) in enumerate(endpoints.schedule(mode)):
        for path in raw["paths"][group * 6 : group * 6 + 6]:
            cut = 1 if path["branch"] == "bypass" else 0
            gate = "/".join(bounds.CUT[cut])
            require(
                gate in dict(path["path"])
                and info["corner"] == path["corner"]
                and info["carry"] == path["carry"],
                "path does not cross intended input",
            )
            row = truth.witness(net, raw, path, shots, cache)
            row["time_ordered"] = (
                row["logic_pass"] and timing[info["corner"]]["ordered"]
            )
            row["shared"] = not info["different_bits"]
            rows.append(row)
    require(len(rows) == 36, "missing target")
    return {
        "net": digest(body),
        "liberty_functions": logic,
        "timing": timing,
        "lanes": rows,
    }


def pair_totals(layouts):
    counts = Counter()
    changes = []
    for key, data in layouts.items():
        rows = data["lanes"]
        for i in range(0, len(rows), 2):
            a, b = rows[i : i + 2]
            pair = {k: a[k] for k in ("branch", "carry", "corner", "shared")}
            require(
                (a["lane"], b["lane"]) == (0, 1)
                and all(b[k] == v for k, v in pair.items()),
                "lane alignment",
            )
            ordered = a["time_ordered"] and b["time_ordered"]
            strict = a["paired_strict"] and b["paired_strict"]
            target = a["matches_target"] and b["matches_target"]
            for group in (
                "all",
                "shared" if a["shared"] else "split",
                key.split("-")[1],
            ):
                prefix = group + "/" + a["branch"] + "/"
                counts[prefix + "n"] += 1
                counts[prefix + "paired"] += int(strict)
                counts[prefix + "ordered"] += int(ordered)
                counts[prefix + "ordered_target"] += int(ordered and target)
            if ordered != strict:
                changes.append(
                    {"layout": key, **pair, "ordered": ordered, "paired": strict}
                )
    return {"pairs": dict(sorted(counts.items())), "differences": changes}


def build():
    require(
        digest((HERE / "ordering.md").read_bytes()) == bounds.PLAN, "changed protocol"
    )
    layouts = {}
    for mode in wire.LAYOUTS:
        layouts[mode] = result(mode)
        print(
            mode,
            "separation after reserve, half ps",
            [v["separation"] for v in layouts[mode]["timing"].values()],
            flush=True,
        )
    return {
        "schema": "sv-carry-order-1",
        "protocol": bounds.PLAN,
        "freeze": bounds.COMMIT,
        "unit_fs": 500,
        "reserve": bounds.RESERVE,
        "evidence": "bounded_SDF_model",
        "physical": False,
        "timing_signoff": False,
        "approved": False,
        "layouts": layouts,
        **pair_totals(layouts),
    }


def table(report):
    stream = io.StringIO(newline="")
    w = csv.writer(stream, lineterminator="\n")
    w.writerow(
        [
            "layout",
            "corner",
            "earliest_carry_fs",
            "latest_other_fs",
            "reserve_fs",
            "gap_fs",
            "strict_order",
            "symmetric_limit_numerator",
            "symmetric_limit_denominator",
        ]
    )
    for key in wire.LAYOUTS:
        for corner in endpoints.CORNERS:
            r = report["layouts"][key]["timing"][corner]
            w.writerow(
                [
                    key,
                    corner,
                    500 * r["earliest"],
                    500 * r["latest"],
                    500 * report["reserve"],
                    500 * r["separation"],
                    int(r["ordered"]),
                    *r["relative_threshold"],
                ]
            )
    return stream.getvalue().encode("ascii")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--record", action="store_true")
    args = p.parse_args()
    verify(args.fetch)
    if args.fetch:
        probes.obtain(wire.LAYOUTS)
    r = build()
    b = formatted(r)
    if args.record:
        require(not REPORT.exists() and not CSV.exists(), "existing ordering record")
        payload = zlib.compress(b, 9)
        with REPORT.open("xb") as stream:
            stream.write(payload)
        with CSV.open("xb") as stream:
            stream.write(table(r))
    require(
        zlib.decompress(REPORT.read_bytes()) == b and table(r) == CSV.read_bytes(),
        "different ordering calculation",
    )
    print(json.dumps({k: v for k, v in r["pairs"].items() if k.startswith("all/")}))
    print("Changed pairs", len(r["differences"]), digest(b))


if __name__ == "__main__":
    main()
