"""Compare the two frozen fill proposals on each of six one-tile placements.

Units for exact loads and bounded differences are 1e-24 F. No delay, energy or
transition waveform is reconstructed. A population counts a layout and net once.
"""

import argparse
import csv
import io
import re
from collections import Counter
from decimal import Decimal
from pathlib import Path

from asic.carryjoint.trials import put
from manufacturing.panels import extract
from manufacturing.records import digest, formatted, require

from . import carry, check_carry, rational, recount
from . import compare_fills as paired

RESULT = Path(__file__).with_name("tile-comparison.json")
ORDER = tuple(n.removeprefix("strict-") for n in extract.TILE_STRICT)
PROPOSALS = ("manual", "strict")
INPUTS = ("7FFFFFFF", "FFFFFFFF")
METHODS = ("default", "neural")
SENSITIVE = "carryflipbase"


def interval(row):
    """Compute a difference from the endpoints alone, before reading its sign."""

    def get(key):
        return int(row[key])

    lo = get("filler_lo") - get("bare_hi")
    hi = get("filler_hi") - get("bare_lo")
    require(
        (lo, hi) == (get("filler_change_lo"), get("filler_change_hi")),
        "difference bound mismatch",
    )
    return recount.sign(lo, hi)


def classify(a, b):
    if "open" in (a, b):
        return "unresolved"
    if a == b:
        return "same"
    return "zero_change" if "equal" in (a, b) else "opposite"


def tabulate(nets):
    """Independent enclosures may leave signs open. Exact zeros never count as reversals."""
    require(nets, "empty population")
    tally = Counter()
    signs = Counter()
    open_count = [0, 0]
    higher = [0, 0]
    for name, (values, bands) in nets.items():
        exact = tuple(map(rational.sign, values))
        require(len(exact) == len(bands) == 2, "proposal count")
        for i, (sign, band) in enumerate(zip(exact, bands, strict=True)):
            require(band == "open" or sign == band, "wrong enclosure sign for " + name)
            open_count[i] += band == "open"
            higher[i] += sign == "higher"
        tally[classify(*exact), classify(*bands)] += 1
        signs[exact] += 1
    opposite = tally["opposite", "opposite"]
    unconfirmed = tally["opposite", "unresolved"]
    return {
        "count": len(nets),
        "higher": higher,
        "manual_by_strict": [[signs[x, y] for y in paired.SIGNS] for x in paired.SIGNS],
        "opposite": opposite + unconfirmed,
        "opposite_certified": opposite,
        "zero_change": tally["zero_change", "zero_change"]
        + tally["zero_change", "unresolved"],
        "unresolved_signs": open_count,
        "unresolved_pairs": sum(n for (_, k), n in tally.items() if k == "unresolved"),
    }


def shared_record(records):
    old, new = records
    for key in (
        "paths",
        "nets",
        "fingers",
        "diodes",
        "nodes",
        "controls",
        "units",
        "overlap",
    ):
        require(old[key] == new[key], "changed " + key)
    require(old["paths"] == 960, "wrong endpoint census")
    x, y = (r["terminals"] for r in records)
    require(x == y, "different transistor or path correspondence")
    expected = {
        "mapping",
        "cells",
        "controls",
        "history",
        "transistors",
        "diodes",
        "membership",
        "powered_netlist",
        "bare_passive",
    }
    require(
        set(x) == {"identity", "examples"}
        and set(x["identity"]) == expected
        and all(re.fullmatch(r"[a-f0-9]{64}", v) for v in x["identity"].values()),
        "incomplete control set",
    )
    return x


def path_populations(record, data):
    """Partition a common input into a shared set and the two private sets."""
    require(set(record) == set(METHODS), "operand lane set")
    direct, neural = [set(record[m]["nets"]) for m in METHODS]
    union = direct | neural
    require(
        union <= set(data) and direct and neural,
        "selected endpoint outside arithmetic paths",
    )
    split = {
        "shared": direct & neural,
        "direct_only": direct - neural,
        "neural_only": neural - direct,
    }
    require(sum(map(len, split.values())) == len(union), "non-disjoint wire partition")
    return {"union": union, **split}


def examples(mode, stored, groups):
    if mode not in carry.tile.PAIRS["carrytile"]:
        require(not stored, "unexpected common input")
        return {}
    require(set(stored) == set(INPUTS), "missing common input")
    order = carry.tile.document(mode)["methods"]
    table = carry.tiles(mode)[0][mode + "-tt.rpt"]["arithmetic"]["fall"]
    timing = {r["end"]: r for r in table}
    out = {}
    for q in INPUTS:
        choices = stored[q]
        parts = path_populations(choices, groups["arithmetic"])
        for lane, method in enumerate(order):
            v = choices[method]
            end = 32 * lane + v["bit"]
            require(
                type(v["bit"]) is int
                and 0 <= v["bit"] < 32
                and v["end"] == end
                and timing[end]["path"] == v["path"]
                and timing[end]["period_fs"] == v["period_fs"],
                "wrong signed timing path",
            )
        counts = {
            k: tabulate({n: groups["arithmetic"][n] for n in ids})
            for k, ids in parts.items()
        }
        for key in (
            "count",
            "opposite",
            "zero_change",
            "opposite_certified",
            "unresolved_pairs",
        ):
            require(
                counts["union"][key]
                == sum(
                    counts[q][key] for q in ("shared", "direct_only", "neural_only")
                ),
                "wrong path split",
            )
        out[q] = {
            "bits": [choices[m]["bit"] for m in METHODS],
            "direct_minus_neural_fs": choices["default"]["period_fs"]
            - choices["neural"]["period_fs"],
            "populations": counts,
            "any_opposite": counts["union"]["opposite"] > 0,
        }
    return out


def attach(matched, files):
    tables = []
    for f in files:
        spans = paired.rows(f, "signals")
        index = {r["signal"]: interval(r) for r in spans}
        require(len(index) == len(spans), "duplicate interval")
        tables.append(index)
    result = {}
    for group, values in matched.items():
        result[group] = {
            n: (pair, tuple(a[n] for a in tables)) for n, pair in values.items()
        }
    require(
        set.union(*(set(v) for v in result.values()))
        == set(tables[0])
        == set(tables[1]),
        "missing interval",
    )
    return result


def compare(mode, fetch=False, paths=False):
    pair = tuple(k + "-" + mode for k in PROPOSALS)
    geometry = paired.headers(*(extract.verify(x) for x in pair))
    files = [check_carry.load(x, fetch=fetch) for x in pair]
    reports = [check_carry.verify(x, f) for x, f in zip(pair, files, strict=True)]
    common = shared_record(reports)
    if paths or fetch:
        refs = carry.trace_packet(pair[0], fetch)
        pnl, *_ = carry.source(pair[0], fetch)
        membership = carry.physical(pair[0], pnl, refs)[4]
        require(
            digest(formatted(membership)) == common["identity"]["membership"]
            and carry.selected_paths(mode, membership) == common["examples"],
            "recovered path differs",
        )
    groups = attach(paired.match(*files), files)
    counts = {k: tabulate(data) for k, data in groups.items()}
    for key, census in counts.items():
        mat = census["manual_by_strict"]
        for j, vals in enumerate((mat, zip(*mat, strict=True))):
            before = reports[j]["populations"][key]
            require(
                [sum(x) for x in vals]
                == [before["directions"].get(s, 0) for s in paired.SIGNS]
                and before["count"] == census["count"]
                and before["intervals"]["filler"]["sign"]["floating"].get("open", 0)
                == census["unresolved_signs"][j],
                "marginal or interval totals",
            )
    local = examples(mode, common["examples"], groups)
    deltas = geometry["isolated_minus_bare_fF"]
    return (
        {
            "bare": geometry,
            "identity": common["identity"],
            "paths": reports[0]["paths"],
            "nodes": reports[0]["nodes"],
            "fingers": reports[0]["fingers"],
            "diodes": reports[0]["diodes"],
            "populations": counts,
            "examples": local,
            "forecasts": {
                "opposite": counts["data"]["opposite"] > 0,
                "lower_total_with_higher_load": [
                    Decimal(d) < 0 and n > 0
                    for d, n in zip(deltas, counts["data"]["higher"], strict=True)
                ],
            },
        },
        groups,
        common["examples"],
    )


def export_rows(mode, groups, selected, writer):
    membership = {
        q: path_populations(record, groups["arithmetic"])
        for q, record in selected.items()
    }
    for wire, ((a, b), (lo, hi)) in sorted(groups["data"].items()):
        tags = [
            next(
                (
                    tag
                    for tag, ids in membership.get(q, {}).items()
                    if tag != "union" and wire in ids
                ),
                "",
            )
            for q in INPUTS
        ]
        writer.writerow(
            [
                mode,
                wire,
                a,
                b,
                lo,
                hi,
                classify(rational.sign(a), rational.sign(b)),
                *tags,
            ]
        )


def run(*, fetch=False, paths=False):
    require(len(set(ORDER)) == len(ORDER) == 6 and SENSITIVE in ORDER, "placement set")
    records = {}
    pooled = {k: {} for k in check_carry.GROUPS}
    export = io.StringIO()
    writer = csv.writer(export, lineterminator="\n")
    writer.writerow(
        [
            "layout",
            "net",
            "manual_minus_bare",
            "strict_minus_bare",
            "interval_manual",
            "interval_strict",
            "class",
            *INPUTS,
        ]
    )
    for mode in ORDER:
        item, groups, selected = compare(mode, fetch, paths)
        records[mode] = item
        export_rows(mode, groups, selected, writer)
        for k, values in groups.items():
            pooled[k].update({mode + "/" + net: v for net, v in values.items()})
    total = {k: tabulate(values) for k, values in pooled.items()}
    other = tabulate(
        {n: v for n, v in pooled["data"].items() if not n.startswith(SENSITIVE + "/")}
    )
    outcome = {
        "schema": "sv-tile-load-comparison-1",
        "plan": carry.TILE_PLAN,
        "units": "1e-24 F",
        "approved": False,
        "physical": False,
        "decision": "HOLD",
        "sign_order": list(paired.SIGNS),
        "proposal_order": list(PROPOSALS),
        "endpoint_order": list(METHODS),
        "layouts": records,
        "pooled": total,
        "excluding_" + SENSITIVE: other,
        "csv_sha256": digest(export.getvalue().encode()),
    }
    return outcome, export.getvalue().encode()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument(
        "--paths",
        action="store_true",
        help="rebuild the complete path index from local Git objects",
    )
    ap.add_argument(
        "--fetch",
        action="store_true",
        help="retrieve missing archives and reconstruct the index",
    )
    ap.add_argument(
        "--csv",
        type=Path,
        help="write data wires and common-input classes to a new file",
    )
    args = ap.parse_args()
    report, body = run(fetch=args.fetch, paths=args.paths)
    put(RESULT, formatted(report), args.record)
    if args.csv:
        with args.csv.open("xb") as out:
            out.write(body)
    for key, data in report["layouts"].items():
        t = data["populations"]["data"]
        print(key, t["count"], t["opposite"], t["zero_change"], data["forecasts"])
    print("All", report["pooled"]["data"])
    print("Excluding reduced margin", report["excluding_" + SENSITIVE])
