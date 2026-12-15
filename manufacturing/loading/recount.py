"""Recheck structural correspondence and compute two independent load bounds."""

import argparse
import csv
import gzip
import io
import json
from collections import Counter
from pathlib import Path

from manufacturing.flat import graph, network, proof
from manufacturing.records import digest, formatted, require

from . import collect, passive
from .rational import PINS

DEST = collect.HERE / "records"
CASES = network.CASES
METHODS = ("cut", "grounded", "floating")


def limits(v, rule):
    return v[rule] if rule == "floating" else [v[rule], v[rule]]


def difference(a, b, key):
    """a minus b with separate, outward-rounded endpoints."""
    x, y = limits(a, key), limits(b, key)
    return [x[0] - y[1], x[1] - y[0]]


def sign(lo, hi):
    require(lo <= hi, "inverted bounds")
    return (
        "lower" if hi < 0 else "higher" if lo > 0 else "equal" if lo == hi else "open"
    )


def compare(table, signals, case):
    contrasts = {}
    width = {}
    for method in METHODS:
        contrasts[method] = {
            s: difference(table[case][s], table["bare"][s], method) for s in signals
        }
        width[method] = {s: sign(*x) for s, x in contrasts[method].items()}
    counts = {k: dict(Counter(v.values())) for k, v in width.items()}
    disagreement = {}
    for key in METHODS[:2]:
        tally = Counter()
        for s, v in width[key].items():
            y = width["floating"][s]
            category = (
                "open"
                if "open" in (v, y)
                else "same"
                if v == y
                else "tie_change"
                if "equal" in (v, y)
                else "opposite"
            )
            tally[category] += 1
        disagreement[key] = dict(tally)

    def absolute(row):
        a, b = row
        return [0 if a <= 0 <= b else min(abs(a), abs(b)), max(abs(a), abs(b))]

    changes = {s: absolute(v) for s, v in contrasts["floating"].items()}
    maximum = [max(v[j] for v in changes.values()) for j in (0, 1)]
    return {
        "count": len(changes),
        "sign": counts,
        "different_sign": disagreement,
        "abs_max": maximum,
        "possible_maximizers": sorted(
            s for s, v in changes.items() if v[1] >= maximum[0]
        ),
        "sum_delta_interval": [
            sum(v[j] for v in contrasts["floating"].values()) for j in (0, 1)
        ],
    }


def buckets(members):
    seen = {a + "_" + b: set() for a in ("target", "draws") for b in ("data", "clocks")}
    unavailable = []
    for member in members:
        if member["status"] != "resolved":
            unavailable.append([member["trial"], member["lane"]])
            continue
        arm = "target" if member["trial"] == "target" else "draws"
        for k in ("data", "clocks"):
            seen[arm + "_" + k].update(member[k])
    return seen, unavailable


def report(mode, search=False):
    blob = gzip.decompress((DEST / (mode + ".json.gz")).read_bytes())
    require(PINS[mode] == digest(blob), "different portable certificate")
    cert = json.loads(blob)
    source, info, paths, receipt = collect.inputs(mode)
    require(
        cert["approved"] is cert["physical"] is False
        and cert["layout"] == mode
        and cert["plan"] == digest((collect.HERE / "plan.md").read_bytes())
        and cert["pnl"] == digest(source)
        and cert["source"] == receipt["pin"]["commit"],
        "wrong input or claims",
    )
    groups, nets = collect.members(paths, cert["ports"])
    require(cert["paths"] == groups and len(set(cert["networks"])) == 3, "coverage")
    left = proof.recover(cert["placed"])
    witness = cert["extracted"]
    right = proof.recover(witness["edges"])
    mapping = witness["nets"]
    graph.verify(left, right, mapping)
    if search:
        new, history = graph.match(left, right)
        require(new == mapping and history == witness["history"], "unique mapping")
    require(
        witness["history"][-1] == [len(mapping), 1]
        and collect.controls(left, right, mapping, cert["ports"], paths)
        == witness["controls"]
        and set(witness["controls"]["rejected"]) == {"gate", "width", "swap"}
        and len(graph.PORTS) == 45
        and sum(int(k) * n for k, n in cert["cells"]["ng"].items())
        == sum(left.values()),
        "transistor mismatch",
    )
    ports = graph.multiset(right)
    screens = {}
    table = {}
    for key in CASES:
        part = cert["networks"][key]
        e = info["records"][key]
        stats = part["stats"]
        model = part["model"]
        require(
            part["gds"] == e["gds"]
            and part["input_sha256"] == e["text_sha256"]
            and stats["fingers"] == e["elements"]["X"] == sum(left.values())
            and stats["signature"] == ports
            and stats["nets"] == len(mapping)
            and stats["capacitor_rows"] == e["elements"]["C"]
            and stats["signs"] == e["signs"]
            and not stats["signs"].get("negative")
            and set(model["sources"]) == nets
            and len(model["floating"]) == stats["capacitor_only"]
            and not set(model["floating"]) & set(mapping.values()),
            "network identity",
        )
        box = passive.Passive(model)
        rows = {name: box.solve(name) for name in sorted(nets)}
        table[key] = rows
        screens[key] = {
            "gds": part["gds"],
            "capacitors": stats["capacitor_rows"],
            "zeros": stats["signs"].get("zero", 0),
            "free": len(box.d),
            "links": len(model["mutual"]),
            "max_steps": max(r["sweeps"] for r in rows.values()),
            "max_gap": max(r["floating"][1] - r["floating"][0] for r in rows.values()),
            "wide": sum(r["wide"] for r in rows.values()),
        }
        print(mode, key, screens[key], flush=True)
    sets, unavailable = buckets(groups)
    studies = {}
    for category, signals in sets.items():
        studies[category] = {
            "distinct": len(signals),
            "changes": {key: compare(table, signals, key) for key in CASES[1:]},
            "clamp_minus_float": {
                key: clamp(rows, signals) for key, rows in table.items()
            },
        }
    summary = {
        "layout": mode,
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "units": "1e-24 F",
        "certificate": PINS[mode],
        "nodes": len(mapping),
        "ports": len(graph.PORTS),
        "channels": sum(left.values()),
        "mos_calls": cert["cells"]["calls"],
        "refinement_rounds": len(witness["history"]) - 1,
        "rejected": witness["controls"]["rejected"],
        "selected_signals": len(nets),
        "unresolved": unavailable,
        "screens": screens,
        "shared_data": len(sets["target_data"] & sets["draws_data"]),
        "shared_clocks": len(sets["target_clocks"] & sets["draws_clocks"]),
        "groups": studies,
    }
    return summary, changes_csv(mapping, table, sets)


def clamp(table, signals):
    gaps = [
        [table[k]["grounded"] - table[k]["floating"][j] for j in (1, 0)]
        for k in signals
    ]
    return {
        "positive": sum(a > 0 for a, _ in gaps),
        "exact_zero": sum(b == 0 for _, b in gaps),
        "open": sum(a == 0 < b for a, b in gaps),
        "maximum": [max(q[j] for q in gaps) for j in (0, 1)],
    }


def changes_csv(mapping, table, sets):
    f = io.StringIO()
    writer = csv.writer(f, lineterminator="\n")
    columns = (
        "cut",
        "grounded",
        "lo",
        "hi",
        "flux_lo",
        "flux_hi",
        "change_lo",
        "change_hi",
        "active",
        "sweeps",
    )
    writer.writerow(
        ["signal", "spice_node", *sets, *[a + "_" + b for a in CASES for b in columns]]
    )
    for name in sorted(table["bare"]):
        row = [
            name,
            mapping[name],
            *[int(name in signals) for signals in sets.values()],
        ]
        for case in CASES:
            r = table[case][name]
            lo, hi = (
                difference(r, table["bare"][name], "floating")
                if case != "bare"
                else (0, 0)
            )
            row.extend(
                [
                    r["cut"],
                    r["grounded"],
                    *r["floating"],
                    *r["flux"],
                    lo,
                    hi,
                    r["active"],
                    r["sweeps"],
                ]
            )
        writer.writerow(row)
    return f.getvalue().encode()


def run(mode, search=False, record=False):
    summary, spread = report(mode, search)
    for suffix, blob in (("summary.json", formatted(summary)), ("signals.csv", spread)):
        file = DEST / (mode + "-" + suffix)
        if record:
            with file.open("xb") as f:
                f.write(blob)
        require(file.read_bytes() == blob, "different calculation " + suffix)
    print("TARGET", mode, summary["groups"]["target_data"]["changes"]["filler"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--search", action="store_true")
    p.add_argument(
        "--rebuild",
        type=Path,
        metavar="NEW_DIRECTORY",
        help="derive certificates again from archived extraction and library",
    )
    p.add_argument(
        "--fetch", action="store_true", help="fetch missing sources for --rebuild"
    )
    p.add_argument("--record", action="store_true")
    p.add_argument("--layout", choices=collect.bounds.MATCHED)
    args = p.parse_args()
    if args.fetch and not args.rebuild:
        p.error("--fetch requires --rebuild")
    if args.rebuild:
        args.rebuild.mkdir(parents=True, exist_ok=False)
    for name in (args.layout,) if args.layout else collect.bounds.MATCHED:
        if args.rebuild:
            require(
                collect.generate(name, args.rebuild, args.fetch) == PINS[name],
                "different raw reconstruction",
            )
        run(name, args.search, args.record)
