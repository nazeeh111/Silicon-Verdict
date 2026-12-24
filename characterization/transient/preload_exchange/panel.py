"""Compare three input policies without reselecting the primary destinations.

This module never reruns ngspice. In --raw mode the two voltage readers consume
the twelve retained archives. Compact replay checks all derived bracket records
against their digests, recomputes the comparisons and needs no EDA software.
"""

import argparse
import csv
import sys
from collections import Counter
from itertools import combinations

from bench.carrytile import protocol
from manufacturing.records import digest, formatted, require

from . import circuit, evidence, independent, metric, monitor, recovery, retained
from .resolution import decision

VIEWS = evidence.VIEWS
POLICIES = ("original", "coupled", "applied")
PAIRS = tuple(combinations(POLICIES, 2))
BASE = {
    "carrytile-tt": "928cfed5261d3e0c720babf1e70dc00690fee16f6188f8b2a57dccc1a572c2d4",
    "carryfliptile-tt": "97efdaebe0e25ca3dbc60b681ed532200efd361c7d51081cab4ef7c3f8ce48b5",
    "carrytile-ff": "fe248ab59dfb067f83b797cb3e0394067c069e7c01ee35fb83c83638dc3449da",
    "carryfliptile-ff": "0084f5bd452434fb4adcfb649c1a8758df5d6bd23c2557fbb4a9b85c93b047d0",
    "carrytile-ss": "42721436996930269aa596073a6f735981ac1ac7c81cfd368e5dab74a79d9c31",
    "carryfliptile-ss": "79799bc13e6bc57ad43408a5ee9155099cbb95d5da626c4c8b504386d0825803",
}
OUT = circuit.HOME / "outcomes.json"


def load(mode, corner, raw=False, fetch=False):
    name = mode + "-" + corner
    ref = evidence.load(mode, corner, raw, fetch)
    require(
        digest(formatted(ref)) == BASE[name], "different projected control observations"
    )
    if (mode, corner) != VIEWS[0]:
        for old in recovery.compare(ref).values():
            require(
                old["same_request"]
                and old["same_samples"]
                and old["same_startup"]
                and not any(old["delay_change_fs"]),
                "changed first-run summary",
            )
    follow = monitor.load(mode, corner, raw=raw, fetch=fetch)
    observations = {}
    for entries, doc in (
        (evidence.cases(mode, corner), ref),
        (retained.entries(mode, corner), follow),
    ):
        for tag, key in entries.items():
            require(key not in observations, "duplicate wave")
            observations[key] = doc["observations"][tag]
    require(
        len(observations)
        == len({r["input_sha256"] for r in observations.values()})
        == 12,
        "study size",
    )
    return observations


def compare(mode, corner, observations, pair):
    """Adapt the two readers' original labels to the left and right treatments."""
    require(pair in PAIRS, "ordered policy pair")
    timing = {
        (k, temp, grid): observations[k, policy, grid]["summary"]
        for k in (31, 32)
        for temp, policy in zip(("original", "coupled"), pair, strict=True)
        for grid in ("coarse", "fine")
    }
    primary = metric.compare(mode, corner, timing)
    require(
        independent.paired_read(mode, corner, timing) == primary,
        "paired arithmetic disagreement",
    )
    return {row["ones"]: row for row in primary["rows"]}


def corner_pins(record):
    by_method = {}
    for lane in record["lanes"]:
        (bit,) = lane["target_bits"]
        pin = bit + 32 * lane["lane"]
        require(
            pin in independent.PINS and lane["method"] not in by_method,
            "unobserved destination",
        )
        by_method[lane["method"]] = pin
    return by_method["default"], by_method["neural"]


def observation(obs, bit):
    record = obs["summary"]
    point = record["endpoints"][str(bit)]
    bounds = obs["brackets_fs"][str(bit)][-1]
    return {
        "delay_fs": point["last_delay_fs"],
        "bracket_fs": [v - record["trigger_fs"] for v in bounds],
        "crossings": len(point["directions"]),
        "fallback": bool(obs["solver_messages"]),
    }


def reduce_view(mode, corner, waves):
    contrasts = {pair: compare(mode, corner, waves, pair) for pair in PAIRS}
    estimates = protocol.estimates(mode, corner, [253, 261])["cases"]
    rows = []
    for k, pins in independent.PAIRS[mode].items():
        fixed = contrasts[PAIRS[0]][k]["selected"]
        require((fixed["default"], fixed["neural"]) == pins, "moved fixed destination")
        static = estimates[str(8 * k + 5)]
        chosen = corner_pins(static)
        delays = {
            policy: {
                grid: {
                    str(bit): observation(waves[k, policy, grid], bit)
                    for bit in independent.PINS
                }
                for grid in circuit.SOLVERS
            }
            for policy in POLICIES
        }
        gaps = {
            kind: {
                policy: {
                    grid: decision.contrast(waves[k, policy, grid], ends)
                    for grid in circuit.SOLVERS
                }
                for policy in POLICIES
            }
            for kind, ends in (("fixed", pins), ("corner", chosen))
        }
        pairs = {}
        for (a, b), by_k in contrasts.items():
            changes = {}
            for grid in circuit.SOLVERS:
                previous = gaps["fixed"][a][grid]["gap_fs"]
                after = gaps["fixed"][b][grid]["gap_fs"]
                require(
                    by_k[k]["direct_minus_neural"][grid]
                    == {
                        "original_fs": previous,
                        "coupled_fs": after,
                        "change_fs": after - previous,
                    },
                    "recomputed gap",
                )
                changes[grid] = after - previous
            pairs[b + "_minus_" + a] = {"change_fs": changes, "lanes": by_k[k]["lanes"]}
        rows.append(
            {
                "mode": mode,
                "corner": corner,
                "ones": k,
                "pins": list(pins),
                "corner_pins": list(chosen),
                "static_gap_fs": static["gap_fs"],
                "static_order": static["ordinal"],
                "delays": delays,
                "gaps": gaps,
                "comparisons": pairs,
            }
        )
    return rows


def reduce_panel(raw=False, fetch=False):
    all_rows = []
    sources = {}
    for mode, corner in VIEWS:
        samples = load(mode, corner, raw, fetch)
        rows = reduce_view(mode, corner, samples)
        all_rows.extend(rows)
        sources[mode + "-" + corner] = {
            policy: {
                "traces": len(items),
                "rows": sum(t["summary"]["rows"] for t in items),
                "fallback": sum(bool(t["solver_messages"]) for t in items),
                "multi": sum(
                    len(s["directions"]) != 1
                    for t in items
                    for s in t["summary"]["endpoints"].values()
                ),
            }
            for policy in POLICIES
            if (items := [t for (_, name, _), t in samples.items() if name == policy])
        }
    require(len(all_rows) == 12 and len(sources) == 6, "unbalanced panel")
    return all_rows, sources


def limits(items):
    return [min(items), max(items)]


def report(rows, sources):
    out = {
        "schema": "sv-branch-summary-1",
        **evidence.FLAGS,
        "sources": sources,
        "endpoint_changes": {},
        "gap_changes_fs": {},
        "endpoint_selection": {},
    }
    for corner in ("tt", "ff", "ss"):
        group = [r for r in rows if r["corner"] == corner]
        require(len(group) == 4, "corner coverage")
        for first, last in PAIRS:
            key = last + "_minus_" + first

            def values(which, key=key, group=group):
                entries = [
                    r["comparisons"][key]["lanes"][str(p)]
                    for r in group
                    for p in (r["pins"] if which == "selected" else independent.PINS)
                ]
                return {
                    "count": len(entries),
                    "delta_fs": limits([v["delta_fs"]["fine"] for v in entries]),
                    "max_paired_refinement_fs": max(
                        v["paired_grid_change_fs"] for v in entries
                    ),
                    "max_expanded_fs": max(v["sensitivity_fs"] for v in entries),
                    "outcome": dict(Counter(v["classification"] for v in entries)),
                }

            out["endpoint_changes"].setdefault(corner, {})[key] = {
                s: values(s) for s in ("selected", "all_six")
            }
            out["gap_changes_fs"].setdefault(corner, {})[key] = limits(
                [r["comparisons"][key]["change_fs"]["fine"] for r in group]
            )
        for r in group:
            key = f"{r['mode']}-{corner}-{r['ones']}"
            gaps = {
                s: [r["gaps"][s][policy]["fine"]["gap_fs"] for policy in POLICIES]
                for s in ("fixed", "corner")
            }
            out["endpoint_selection"][key] = {
                "fixed": r["pins"],
                "corner": r["corner_pins"],
                "static_fs": r["static_gap_fs"],
                "static_order": r["static_order"],
                "policies": list(POLICIES),
                "gaps_fs": gaps,
                "fixed_intervals_fs": [
                    r["gaps"]["fixed"][p]["fine"]["bracket_fs"] for p in POLICIES
                ],
            }
    return out


def export(rows, stream):
    """One row per saved endpoint. Population, polarity and evidence type are explicit."""
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(
        [
            "evidence",
            "layout",
            "view",
            "low_ones",
            "policy",
            "grid",
            "physical_index",
            "method",
            "bit",
            "fixed",
            "selected_in_view",
            "delay_fs",
            "lower_sample_fs",
            "upper_sample_fs",
            "crossings",
            "fallback",
        ]
    )
    for r in rows:
        direct_lane = r["pins"][0] // 32
        for policy, data in r["delays"].items():
            for grid, points in data.items():
                for k, point in points.items():
                    i = int(k)
                    writer.writerow(
                        [
                            "simulated_branch",
                            r["mode"],
                            r["corner"],
                            r["ones"],
                            policy,
                            grid,
                            i,
                            "Direct" if i // 32 == direct_lane else "Neural",
                            i % 32,
                            int(i in r["pins"]),
                            int(i in r["corner_pins"]),
                            point["delay_fs"],
                            *point["bracket_fs"],
                            point["crossings"],
                            int(point["fallback"]),
                        ]
                    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", action="store_true")
    parser.add_argument("--fetch", action="store_true")
    fmt = parser.add_mutually_exclusive_group()
    fmt.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    fmt.add_argument(
        "--csv",
        action="store_true",
        help="write all 432 endpoint records to standard output",
    )
    fmt.add_argument(
        "--json",
        action="store_true",
        help="write all pairwise comparisons to standard output",
    )
    args = parser.parse_args()
    require(not args.fetch or args.raw, "use --fetch with --raw")
    if args.raw and (args.csv or args.json):
        parser.error("use separate commands for the raw audit and offline export")
    rows, sources = reduce_panel(args.raw, args.fetch)
    doc = report(rows, sources)
    if args.record:
        with OUT.open("xb") as fp:
            fp.write(formatted(doc))
    require(formatted(doc) == OUT.read_bytes(), "different summary")
    if args.csv:
        export(rows, sys.stdout)
    elif args.json:
        sys.stdout.buffer.write(
            formatted(
                {"schema": "sv-branch-contrasts-1", **evidence.FLAGS, "rows": rows}
            )
        )
    else:
        obs = [s for tab in sources.values() for s in tab.values()]
        print(
            "Traces",
            sum(s["traces"] for s in obs),
            "rows",
            sum(s["rows"] for s in obs),
            "DC fallback",
            sum(s["fallback"] for s in obs),
        )
        for corner, results in doc["endpoint_changes"].items():
            for pair, v in results.items():
                print(
                    corner,
                    pair,
                    v["selected"],
                    "gap range fs",
                    doc["gap_changes_fs"][corner][pair],
                )
        print("Isolated transistor propagation only. HOLD", digest(formatted(doc)))


if __name__ == "__main__":
    main()
