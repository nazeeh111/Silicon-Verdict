"""Summarize the frozen collision of path forecasts without counting repeated words as dice."""

import argparse
import csv
import io
import json
from itertools import combinations

from asic.fourway import stage
from manufacturing.records import digest, formatted, require

from . import decks as d
from . import verify

OUT = verify.BASE / "findings.json"
SHEET = verify.BASE / "readback.csv"
GRIDS = tuple(d.PERIODS.values())
METHODS = stage.METHODS
COMPARE = (("signed", "direct"), ("binary", "skew"))


def both(outcomes):
    """Only classify where all requested states can be read independently."""
    if any(v is None for v in outcomes):
        return None
    return all(outcomes)


def bracket(passes):
    require(len(passes) == len(GRIDS), "grid mismatch")
    end = max((i for i, flag in enumerate(passes) if flag is not True), default=-1)
    last_fail = max(
        (t for t, v in zip(GRIDS, passes, strict=True) if v is False), default=None
    )
    suffix = GRIDS[end + 1] if end + 1 < len(GRIDS) else None
    first = min(
        (t for t, v in zip(GRIDS, passes, strict=True) if v is True), default=None
    )
    holes = first is not None and last_fail is not None and first < last_fail
    flag = (
        "guard_failed"
        if passes[-1] is not True
        else "nonmonotonic"
        if holes
        else "unresolved"
        if None in passes
        else "left_censored"
        if not last_fail
        else "bracketed"
    )
    return {
        "passes": passes,
        "status": flag,
        "holes": holes,
        "last_fail_ps": last_fail,
        "first_pass_ps": first,
        "suffix_ps": suffix,
        "bounds_ps": [last_fail, first] if flag == "bracketed" else None,
    }


def compare(x, y):
    a, b = x["bounds_ps"], y["bounds_ps"]
    if a is None or b is None:
        return {"order": "unresolved", "delta_ps": None}
    lo, hi = b[0] - a[1], b[1] - a[0]
    return {
        "order": "first" if lo > 0 else "second" if hi < 0 else "overlap",
        "delta_ps": [lo, hi],
    }


def capture(group, label, key):
    entry = group[label + "-" + key]
    # Withhold the entire trial from ranking on any failed control or a lost wide check.
    qualified = entry["valid"] and group[label + "-d"]["all_correct"]
    return {
        "period_ps": d.PERIODS[key],
        "run": entry["run"],
        "qualified": qualified,
        "raw_bytes": entry["observed"]["bytes"],
        "unresolved": entry["differences"],
        **{
            x: entry["verdict"][x] if qualified else [None] * 8
            for x in ("bit", "bytes")
        },
    }


def analyze_cycle(mode, group, tag):
    pos = stage.positions(mode)
    owner = {i: METHODS[k] for i, k in pos.items()}
    points = {k: capture(group, tag, k) for k in d.PERIODS}
    data = {}
    for column in ("bit", "bytes"):
        tests = {
            name: bracket(
                [
                    both(
                        [
                            v[column][j - 6]
                            for j, which in owner.items()
                            if which == name
                        ]
                    )
                    for v in points.values()
                ]
            )
            for name in METHODS
        }
        data[column] = {
            "methods": tests,
            "orders": {
                x + "-" + y: compare(tests[x], tests[y])
                for x, y in combinations(METHODS, 2)
            },
        }
    for point in points.values():
        matches = []
        pairs = {}
        for proposed, other in COMPARE:
            relevant = [j - 6 for j, name in owner.items() if name in (proposed, other)]
            values = [
                point["bit"][j] == (owner[j + 6] == proposed)
                if point["bit"][j] is not None
                else None
                for j in relevant
            ]
            matches.extend(values)
            pairs[proposed] = both(values)
        point["predictions"] = pairs
        point["matches"] = matches.count(True)
        point["classified"] = sum(v is not None for v in matches)
    return {"points": points, **data}


def activity(all_trials):
    tests = {}
    for level in d.PERIODS:
        samples = []
        for mode, results in all_trials.items():
            for label in d.CASES:
                row = results[label]["points"][level]
                samples.append(row)
        result = {
            "matches": sum(r["matches"] for r in samples),
            "classified": sum(r["classified"] for r in samples),
            "expected": len(samples) * 8,
            "qualified": sum(r["qualified"] for r in samples),
            "agreement_by_pair": {
                k: sum(r["predictions"][k] is True for r in samples) for k, _ in COMPARE
            },
        }
        for column in ("bit", "bytes"):
            shifts = []
            for mode, results in all_trials.items():
                for j in range(8):
                    outcomes = [
                        results[label]["points"][level][column][j] for label in d.CASES
                    ]
                    if True in outcomes and False in outcomes:
                        shifts.append(
                            {
                                "mode": mode,
                                "lane": j + 6,
                                "method": METHODS[stage.positions(mode)[j + 6]],
                                "passes": outcomes,
                            }
                        )
            result[column + "_changes"] = shifts
            result[column + "_correct"] = sum(r[column].count(True) for r in samples)
            result[column + "_known"] = sum(
                len(r[column]) - r[column].count(None) for r in samples
            )
        tests[level] = result
    return tests


def energy(group):
    trials = {"all": group["short-d"], **{name: group[name + "-d"] for name in d.MASKS}}
    results = {}
    for key, obs in trials.items():
        if key == "idle":
            continue
        base = trials["idle"]
        if not base["all_correct"] or not obs["all_correct"]:
            results[key] = None
            continue
        contrasts = [
            x - y for x, y in zip(obs["rail_aJ"], base["rail_aJ"], strict=True)
        ]
        results[key] = {
            "difference_aJ": contrasts,
            "cross_setting_range_aJ": [
                min(obs["rail_aJ"]) - max(base["rail_aJ"]),
                max(obs["rail_aJ"]) - min(base["rail_aJ"]),
            ],
        }
    return {
        "absolute_aJ": {k: v["rail_aJ"] for k, v in trials.items()},
        "relative": results,
        "window_ps": [d.LAUNCH - 250, d.LAUNCH + 5000 + 3000],
    }


def calculate(series):
    layouts = {}
    rail = {}
    csvrows = io.StringIO()
    writer = csv.writer(csvrows, lineterminator="\n")
    writer.writerow(
        [
            "mode",
            "case",
            "a",
            "preload",
            "level",
            "period_ps",
            "lane",
            "method",
            "expected",
            "observed",
            "bit3_correct",
            "byte_correct",
            "qualified",
            "run",
        ]
    )
    for mode in d.MODES:
        group = series[mode]
        layouts[mode] = {label: analyze_cycle(mode, group, label) for label in d.CASES}
        rail[mode] = energy(group)
        for label, result in layouts[mode].items():
            a, b = d.CASES[label]
            expected = (21 * a + 25 * ((21 * a + 25 * b) % 256)) % 256
            for level, point in result["points"].items():
                for j, v in enumerate(point["raw_bytes"]):
                    i = j + 6
                    writer.writerow(
                        [
                            mode,
                            label,
                            a,
                            b,
                            level,
                            point["period_ps"],
                            i,
                            METHODS[stage.positions(mode)[i]],
                            expected,
                            v,
                            point["bit"][j],
                            point["bytes"][j],
                            point["qualified"],
                            point["run"],
                        ]
                    )
    data = csvrows.getvalue().encode()
    summary = activity(layouts)
    main = summary["b"]
    report = {
        "schema": "sv-common-waveform-1",
        "evidence": "simulated_sequential_closure",
        "physical": False,
        "approved": False,
        "source": d.LOCK,
        "index": verify.PIN,
        "csv": digest(data),
        "labels": list(d.CASES),
        "primary": "b",
        "bit_forecast_success": main["matches"] == 48,
        "byte_shift_observed": bool(main["bytes_changes"]),
        "conditions": summary,
        "layouts": layouts,
        "rail": rail,
        "incomplete": [
            [m, k]
            for m, v in series.items()
            for k, x in v.items()
            if not x["known"] or not x["valid"]
        ],
        "printed_threshold_ambiguities": sum(
            x["near_threshold"] for v in series.values() for x in v.values()
        ),
    }
    return report, data


def replay(record=False):
    buf = verify.INDEX.read_bytes()
    require(digest(buf) == verify.PIN, "unknown trace index")
    result, data = calculate(json.loads(buf))
    for path, value in ((OUT, formatted(result)), (SHEET, data)):
        if record:
            with path.open("xb") as f:
                f.write(value)
        require(value == path.read_bytes(), "different integrated result")
    for label, x in result["conditions"].items():
        print(
            label,
            x["matches"],
            x["classified"],
            x["bytes_correct"],
            x["bytes_known"],
            [(v["mode"], v["lane"]) for v in x["bytes_changes"]],
        )
    print(result["incomplete"], result["printed_threshold_ambiguities"])
    print(digest(OUT.read_bytes()))
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true")
    a = p.parse_args()
    replay(a.record)
