"""Recover the registered timing questions from the nine extracted views."""

import argparse
import csv
import json
from io import StringIO
from itertools import combinations, pairwise

from asic.recurrence import archives
from manufacturing.comparison import CORNERS
from manufacturing.records import formatted

from . import timing as t
from .delivery import RECORDS, RUNS
from .stage import METHODS, digest, require

PANEL = RECORDS / "timing"
JOB = "feedback-offset"
ARCHIVE = "1b4e87541a5347e54bb26f2669361d086c393735"
RUN = "50556958179"
REVISION = "699b384ca0c7d0402f9934ddb2e7fd2e580ce398"
PREFIX = "audit/offset-reports/"
RADIUS = 25_000


def filenames():
    return [f"{m}-{c}.rpt" for m in RUNS for c in CORNERS]


def archive(record, raw, fetch):
    if record:
        receipt, data = archives.seal(RUN, ARCHIVE, JOB)
        reports = {name: json.loads(data[PREFIX + name]) for name in filenames()}
    else:
        reports, receipt = archives.read(JOB, filenames(), prefix=PREFIX, root=PANEL)
        data = archives.raw(receipt, JOB, fetch) if raw or fetch else {}
    require(
        receipt["pin"]["commit"] == ARCHIVE
        and receipt["pin"]["run"] == RUN
        and receipt["manifest"]["head_sha"] == REVISION
        and set(receipt["manifest"]["files"])
        == {PREFIX + k[:-4] + e for k in filenames() for e in (".rpt", ".json")},
        "wrong observation archive",
    )
    groups = {}
    for mode in RUNS:
        doc = json.loads((RECORDS / (mode + ".json")).read_bytes())
        groups[mode] = {}
        for corner in CORNERS:
            key = f"{mode}-{corner}.rpt"
            details = reports[key]
            if data:
                original = json.loads(data[PREFIX + key[:-4] + ".json"])
                require(
                    t.decode(original, mode, corner, doc) == details,
                    "different raw interpretation",
                )
            groups[mode][corner] = details
    if record:
        archives.retain(receipt, JOB, data, filenames(), prefix=PREFIX, root=PANEL)
    return groups


def endpoint(rows, i):
    v = rows[i]
    require(
        v["end"] == i and type(v["period_fs"]) is int and 0 < v["period_fs"] < t.PERIOD,
        "invalid endpoint",
    )
    return v


def winner(cost):
    return sorted(k for k, v in cost.items() if v == min(cost.values()))


def contrast(cost):
    return {a + "/" + b: cost[b] - cost[a] for a, b in combinations(METHODS, 2)}


def judge(cases):
    strict = {}
    for name in contrast(dict.fromkeys(METHODS, 0)):
        gaps = [
            cases[c][view][name]
            for c in CORNERS
            for view in ("raw_bit7_gain_fs", "corrected_bit7_gain_fs")
        ]
        sign = 1 if min(gaps) > 0 else -1 if max(gaps) < 0 else 0
        floor = min(abs(v) for v in gaps) if sign else 0
        strict[name] = {
            "stable": bool(sign),
            "minimum_lead_fs": floor,
            "winner": name.split("/")[int(sign < 0)] if sign else None,
            "passes": floor > 2 * RADIUS,
        }
    return strict


def corner_score(by_view, methods):
    require(
        len(methods) == 8 and all(methods.count(m) == 2 for m in METHODS),
        "assignment is not balanced",
    )
    raw = {m: [] for m in METHODS}
    paired = {m: [] for m in METHODS}
    paths = {m: [] for m in METHODS}
    zero = {}
    exported = []
    base = by_view["unrestricted"]
    for direction in t.DIRECTIONS:
        a = by_view["filter"][direction]
        b = by_view["bypass"][direction]
        require(len(a) == len(b) == 80 and a[64:] == b[64:], "tap census")
        fork = []
        reference = [endpoint(a, i)["period_fs"] for i in range(64, 80)]
        for i in range(64):
            lane = i // 8
            j = i % 8
            m = methods[lane]
            main, ctrl = endpoint(a, i), endpoint(b, i)
            req, wire = main["period_fs"], ctrl["period_fs"]
            paths[m].append(req)
            if direction == "rise" and j == 7:
                raw[m].append(req)
                paired[m].append(req - wire)
            fork.extend([main["last_stage_fs"], ctrl["last_stage_fs"]])
            exported.append(
                {
                    "source_edge": direction,
                    "method": m,
                    "lane": lane,
                    "bit": j,
                    "functional_fs": req,
                    "copy_fs": wire,
                    "difference_fs": req - wire,
                    "functional_fork_fs": main["last_stage_fs"],
                    "copy_fork_fs": ctrl["last_stage_fs"],
                    "out_edge": "fall" if main["end_direction"] == "1" else "rise",
                    "copy_out_edge": "fall" if ctrl["end_direction"] == "1" else "rise",
                    "functional_holds": len(main["hold_cells"]),
                    "copy_holds": len(ctrl["hold_cells"]),
                    "functional_path": main["path"],
                    "copy_path": ctrl["path"],
                }
            )
        zero[direction] = {
            "min_fork_fs": min(fork),
            "max_fork_fs": max(fork),
            "spread_fs": max(fork) - min(fork),
            "taps_fs": reference,
            "strict_tap_order": all(a < b for a, b in pairwise(reference)),
        }
    complete = {m: max(v) for m, v in paths.items()}
    raw_cost = {m: max(v) for m, v in raw.items()}
    # Pair at the same polarity, location, replica and bit BEFORE taking the maximum.
    corrected = {m: max(v) for m, v in paired.items()}
    worst = max(complete.values())
    best = min(complete.values())
    return {
        "window_pass": 20_000_000 <= worst <= 100_000_000
        and base["control_fs"] < worst,
        "max_fs": worst,
        "controller_fs": base["control_fs"],
        "controller_headroom_fs": worst - base["control_fs"],
        "winners": winner(complete),
        "period_fs": complete,
        "excess_fs": {m: value - best for m, value in complete.items()},
        "regret": {m: (value - best) / best for m, value in complete.items()},
        "gap_fs": contrast(complete),
        "robust_order": {
            pair: abs(v) > 2 * RADIUS for pair, v in contrast(complete).items()
        },
        "bit7_rise_fs": raw_cost,
        "corrected_bit7_rise_fs": corrected,
        "raw_bit7_gain_fs": contrast(raw_cost),
        "corrected_bit7_gain_fs": contrast(corrected),
        "tap_model": zero,
    }, exported


def assess(groups):
    rows = []
    out = {
        "schema": "sv-offset-assessment-1",
        "physical": False,
        "approved": False,
        "missing": ["offsetswap"],
        "paired": ["offsetwide", "offsetswapwide"],
        "timing_source": ARCHIVE,
        "radius_fs": RADIUS,
        "outcomes": {},
    }
    require(set(groups) == set(RUNS), "missing layout")
    for mode, views in groups.items():
        desc = json.loads((RECORDS / (mode + ".json")).read_bytes())
        require(set(views) == set(CORNERS), "missing corner")
        summaries = {}
        for c in CORNERS:
            a, b = corner_score(views[c], desc["methods"])
            summaries[c] = a
            rows.extend({"layout": mode, "corner": c, **v} for v in b)
        comparisons = judge(summaries)
        out["outcomes"][mode] = {
            "H1": all(v["window_pass"] for v in summaries.values()),
            "H2": "skew" in summaries["tt"]["winners"],
            "H3": any(v["passes"] for v in comparisons.values()),
            "corners": summaries,
            "paired_bit7": comparisons,
        }
    require(len(rows) == 1152, "incomplete endpoint pairing")
    out["paired_layout_verdict"] = {
        h: all(out["outcomes"][mode][h] for mode in out["paired"])
        for h in ("H1", "H2", "H3")
    }
    out["layout_reversals"] = {}
    for c in CORNERS:
        left, right = (
            out["outcomes"][m]["corners"][c]["gap_fs"] for m in out["paired"]
        )
        out["layout_reversals"][c] = {
            k: {
                "left_fs": x,
                "right_fs": right[k],
                "robust": min(abs(x), abs(right[k])) > 2 * RADIUS,
            }
            for k, x in left.items()
            if x * right[k] < 0
        }
    stream = StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    table = stream.getvalue().encode()
    out["table_sha256"] = digest(table)
    return out, table


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    choice = cli.add_mutually_exclusive_group()
    choice.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    choice.add_argument("--raw", action="store_true")
    choice.add_argument("--fetch", action="store_true")
    opts = cli.parse_args()
    summary, table = assess(archive(opts.record, opts.raw, opts.fetch))
    for name, body in (
        ("assessment.json", formatted(summary)),
        ("endpoint_pairs.csv", table),
    ):
        path = RECORDS / name
        if opts.record:
            with path.open("xb") as stream:
                stream.write(body)
        require(path.read_bytes() == body, "different assessment " + name)
    print("Static model", summary["paired_layout_verdict"], "HOLD")
    for mode, result in summary["outcomes"].items():
        print(
            mode,
            result["corners"]["tt"]["period_fs"],
            result["corners"]["tt"]["winners"],
            "bit7",
            [k for k, v in result["paired_bit7"].items() if v["passes"]],
        )
    print("Rechecked 1,152 endpoint pairs", summary["table_sha256"])
