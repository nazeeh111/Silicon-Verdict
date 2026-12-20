"""Condition the original path scores on a common A, Q and carry across two layouts."""

import argparse
import gzip
from collections import Counter

from asic.carryjoint.trials import put
from manufacturing.records import digest, formatted, require

from . import read_pins as pins

ROOT = pins.ROOT
PLAN = "79b7bb3623dec3989a3d6363e9124f3ad7e3c88f39d2f0cbdccae7dd73a4fe94"
SOURCE = "211ef3bb03086bdc90434cabbaf6c147320d4b27"
SCORES = "02947871a95578f1e68285f84cc12bcb32d829acd236db01a8b5b396da04924c"
TESTS = "6160a3b8494585792b9c1d5aad79c01c55c8d1e961601d846d9ff49979faa994"
SIGNS = ("rise", "fall")
COST = 50_000
POPULATION = 2**65


def frequency(k, width=32):
    """For every A, fix the low k XOR bits, then the stop bit if there is one."""
    require(0 <= k <= width and width > 0, "bad class")
    return 1 << (2 * width - min(width, k + 1))


def active(k, j, carry, initial):
    return j <= k and (carry ^ int(j < k)) == initial


def compare(a, b):
    if a is None or b is None:
        return "incomplete"
    if min(abs(a), abs(b)) <= COST:
        return "unresolved"
    if a < 0:
        return "first_both" if b < 0 else "first_then_second"
    return "second_both" if b > 0 else "second_then_first"


def winner(diff):
    return (
        "unavailable"
        if diff is None
        else ("tie" if diff == 0 else ("first" if diff < 0 else "second"))
    )


def delta(a, b):
    return None if a is None or b is None else a - b


def read_lanes(report, case, scores, methods):
    paths = {key: [] for key in methods}
    for carry, sign in enumerate(SIGNS):
        data = report["signs"][sign]
        control = case["signs"][sign]
        n = len(control["assignment"]["q"])
        offset = sum(len(control[p]["q"]) for p in pins.POLICIES[:3])
        selected = ((1 << n) - 1) << offset
        for j, (row, counts, probe) in enumerate(
            zip(
                data["timing"]["rows"],
                data["support"]["rows"],
                data["probes"],
                strict=True,
            )
        ):
            bit = j % 32
            full = 1 << (63 - bit)
            strict = int(counts["paired"][1])
            require(
                counts["equal"] is True
                and int(counts["paired"][2]) == full
                and int(counts["bypass"][1]) == 2**64
                and 0 <= strict <= full,
                "cannot use direction partition",
            )
            require(
                row["bit"] == bit and row["end"] in (0, 1) and row["copy_end"] == carry,
                "direction",
            )
            paths[row["method"]].append(
                {
                    "bit": bit,
                    "carry": carry,
                    "fs": row["arithmetic_fs"],
                    "initial": row["end"],
                    "stable": "full"
                    if strict == full
                    else "none"
                    if strict == 0
                    else "partial",
                    "assignment_strict": bool(int(probe[2], 16) & selected),
                    "assignment_cofactor": bool(int(probe[3], 16) & selected),
                }
            )
    lanes = []
    for m in methods:
        data = paths[m]
        require(
            len(data) == 64
            and {(r["bit"], r["carry"]) for r in data}
            == {(b, c) for b in range(32) for c in range(2)},
            "row count",
        )
        period = max(r["fs"] for r in data)
        require(period == scores[m], "changed extremum")
        lanes.append(
            {"method": m, "mode": case["mode"], "period_fs": period, "paths": data}
        )
    return lanes


def peak(lane):
    crit = [p for p in lane["paths"] if p["fs"] == lane["period_fs"]]
    observed = max(
        (p["fs"] for p in lane["paths"] if p["assignment_strict"]), default=None
    )
    return {
        "mode": lane["mode"],
        "method": lane["method"],
        "maxima": crit,
        "strict_possible": any(p["stable"] != "none" for p in crit),
        "assignment_strict": any(p["assignment_strict"] for p in crit),
        "assignment_cofactor": any(p["assignment_cofactor"] for p in crit),
        "score_fs": lane["period_fs"],
        "restricted_fs": observed,
        "loss_fs": delta(lane["period_fs"], observed),
    }


def class_score(lane, k, carry, strict):
    """All bits on the eligible selected paths. Keep ties for independent review."""
    rows = [
        p
        for p in lane["paths"]
        if carry == p["carry"]
        and active(k, p["bit"], carry, p["initial"])
        and (not strict or p["stable"] == "full")
    ]
    val = max((p["fs"] for p in rows), default=None)
    return val, [p["bit"] for p in rows if p["fs"] == val]


def conditioned(lanes, strict):
    if strict and any(
        p["stable"] == "partial" for lane in lanes for p in lane["paths"]
    ):
        return {"indeterminate": True}
    histogram = Counter()
    weights = Counter()
    records = []
    largest = {}
    for carry in (0, 1):
        for k in range(33):
            row = [class_score(lane, k, carry, strict) for lane in lanes]
            values = [v for v, _ in row]
            gaps = [
                delta(lane["period_fs"], v)
                for lane, v in zip(lanes, values, strict=True)
            ]
            a, b = (delta(values[i], values[i + 1]) for i in (0, 2))
            label = compare(a, b)
            count = frequency(k)
            histogram[label] += 1
            weights[label] += count
            item = [
                carry,
                k,
                count,
                label,
                a,
                b,
                None if None in gaps else max(gaps),
                gaps,
                [bits for _, bits in row],
            ]
            records.append(item)
            if label in ("first_then_second", "second_then_first"):
                for key, loss in (
                    ("primary_to_exchange", abs(b)),
                    ("exchange_to_primary", abs(a)),
                ):
                    slot = label + "_" + key
                    if slot not in largest or largest[slot]["loss_fs"] < loss:
                        largest[slot] = {
                            "loss_fs": loss,
                            "carry": carry,
                            "ones": k,
                            "deltas_fs": [a, b],
                        }
    require(
        sum(histogram.values()) == 66 and sum(weights.values()) == POPULATION,
        "word count",
    )
    complete = [r for r in records if r[6] is not None]
    best = min(complete, key=lambda t: t[6], default=None)
    maxima = {}
    for key, start, end in (("primary", 0, 2), ("exchange", 2, 4), ("joint", 0, 4)):
        both = [v for v in records if all(x == 0 for x in v[7][start:end])]
        maxima[key] = {
            "classes": [v[:2] for v in both],
            "inputs": sum(v[2] for v in both),
        }
    return {
        "indeterminate": False,
        "counts": dict(histogram),
        "words": dict(weights),
        "maxima": maxima,
        "closest": None
        if best is None
        else {"carry": best[0], "ones": best[1], "max_loss_fs": best[6]},
        "largest_shortfall_fs": max((r[6] for r in complete), default=None),
        "worst_switches": largest,
        "classes": records,
    }


def classify(lanes):
    peaks = [peak(lane) for lane in lanes]
    scores = []
    for i in (0, 2):
        a, b = peaks[i : i + 2]
        gap = delta(a["score_fs"], b["score_fs"])
        new = delta(a["restricted_fs"], b["restricted_fs"])
        scores.append(
            {
                "mode": a["mode"],
                "gap_fs": gap,
                "restricted_gap_fs": new,
                "winner": winner(gap),
                "restricted_winner": winner(new),
            }
        )
    return {
        "methods": [p["method"] for p in peaks[:2]],
        "peaks": peaks,
        "scores": scores,
        "cofactor": conditioned(lanes, False),
        "strict": conditioned(lanes, True),
    }


def run(record=False):
    require(
        digest((ROOT.parent / "common-input.md").read_bytes()) == PLAN,
        "changed question",
    )
    comparison = pins.read(ROOT / "comparison.json", SCORES)
    require(
        pins.analyze() == pins.read(ROOT / "pins" / "findings.json", TESTS),
        "changed bus test",
    )
    packets = pins.read(ROOT / "packets" / "selection.json", pins.LOCK)
    result = {}
    summary = Counter()
    for group, modes in comparison["pairs"].items():
        read = pins.archive(group)
        cases = [
            pins.read(ROOT / "packets" / (m + ".json"), packets["descriptions"][m])
            for m in modes
        ]
        result[group] = {}
        for c in pins.CORNERS:
            # JSON keys are sorted. Identify the actual pair by program names.
            names = set(
                comparison["layouts"][modes[0]]["corners"][c]["scores"]["period_fs"]
            )
            (reference,) = (
                r
                for r in comparison["corners"][c]["contrasts"]
                if set(r["methods"]) == names
            )
            methods = reference["methods"]
            lanes = []
            for mode, case in zip(modes, cases, strict=True):
                report = read(mode + "-" + c + "-support")
                scores = comparison["layouts"][mode]["corners"][c]["scores"][
                    "period_fs"
                ]
                lanes.extend(read_lanes(report, case, scores, methods))
            r = classify(lanes)
            result[group][c] = r
            for j, v in enumerate(r["scores"]):
                require(
                    v["gap_fs"] == reference[("primary_fs", "exchange_fs")[j]],
                    "orientation",
                )
                summary["layout_corners"] += 1
                summary["changed_winner"] += int(v["winner"] != v["restricted_winner"])
                summary["missing_score"] += int(v["restricted_gap_fs"] is None)
            for peak_row in r["peaks"]:
                summary["lanes"] += 1
                summary["tied_maxima"] += int(len(peak_row["maxima"]) > 1)
                for key in (
                    "strict_possible",
                    "assignment_strict",
                    "assignment_cofactor",
                ):
                    summary[key] += int(peak_row[key])
            for name in ("cofactor", "strict"):
                window = r[name]
                if window["indeterminate"]:
                    summary[name + "_unknown"] += 1
                    continue
                categories = window["counts"]
                flips = sum(
                    categories.get(s, 0)
                    for s in ("first_then_second", "second_then_first")
                )
                summary[name + "_complete"] += 66 - categories.get("incomplete", 0)
                summary[name + "_reversal_classes"] += flips
                summary[name + "_joint"] += int(
                    bool(window["maxima"]["joint"]["classes"])
                )
                summary[name + "_two"] += sum(
                    int(bool(window["maxima"][k]["classes"]))
                    for k in ("primary", "exchange")
                )
                print(
                    group,
                    c,
                    name,
                    window["counts"],
                    "shortfall",
                    window["closest"],
                    "peak classes",
                    [len(v["classes"]) for v in window["maxima"].values()],
                    flush=True,
                )
    require(
        (summary["lanes"], summary["layout_corners"]) == (36, 18), "missing conditions"
    )
    data = {
        "schema": "sv-common-input-1",
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "source": SOURCE,
        "plan": PLAN,
        "scores": SCORES,
        "observations": TESTS,
        "threshold_fs": COST,
        "population_per_comparison": POPULATION,
        "class_columns": [
            "carry",
            "low_ones",
            "inputs",
            "order",
            "primary_fs",
            "exchange_fs",
            "max_loss_fs",
            "losses_fs",
            "maximizing_bits",
        ],
        "summary": dict(summary),
        "results": result,
    }
    target = ROOT / "common-input.json.gz"
    if record and not target.exists():
        put(target, gzip.compress(formatted(data), compresslevel=9, mtime=0), True)
    require(
        gzip.decompress(target.read_bytes()) == formatted(data),
        "different conditional result",
    )
    print("Overall", dict(summary), flush=True)
    return data


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    run(**vars(cli.parse_args()))
