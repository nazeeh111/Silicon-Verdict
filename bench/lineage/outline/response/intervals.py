"""Reconstruct fixed pulse choices and independent intersections for the SPEF study."""

import gzip
import json
from fractions import Fraction

from manufacturing.records import digest, formatted, require

from ... import screen
from ...spacing import protocol as trial
from ...stored import check as stored
from ...stored import inventory, replay
from .. import check, stage
from . import probe

CORNERS = screen.CORNERS
METHODS = ("executed", "stored")
PRIMARY = "sub_conventional"


def baseline():
    result = check.document(stage.ROOT / "result.json", trial.RESULT)
    return result["shapes"][check.SHAPE]["comparisons"]


def analyze(name, paths, results, hold):
    design, _, scripts = probe.roster()
    impl = check.document(check.DEST / "implementation.json", trial.IMPL)
    check.caps(check.SHAPE, design, impl)
    nominal = design["hold_fs"]
    require(set(hold) == set(CORNERS), "missing same-edge check")
    body = formatted(paths)
    metadata = json.loads((check.DEST / "timing.json").read_bytes())
    if name == "nominal":
        with gzip.open(check.DEST / "paths.json.gz", "rb") as stream:
            original = stream.read(32_000_000)
        require(
            body == original and metadata["results"] == results and nominal == hold,
            "original signed checks or hold floor differ",
        )
    metadata["results"] = results
    # The gate treatment and pin requests are invariant. Each network supplies
    # its own min and max reports, summary and recomputed hold reserve.
    pairs, totals = stored.checked_reports(
        check.SHAPE,
        design,
        design["netlist_sha256"],
        metadata,
        body,
        check.GATES,
        check.FORECAST,
    )
    for key, (path, script, corner) in scripts.items():
        data = paths[key].encode()
        require(
            results[key]
            == dict(
                corner=corner,
                sha256=digest(data),
                **replay.classify(path, script, data),
            ),
            "unverified signed classification",
        )
    design["hold_fs"] = hold
    cases = {}
    for label, row in design["comparisons"].items():
        require(set(row["chosen"]) == set(inventory.METHODS), "method roster")
        for method, choice in row["chosen"].items():
            pred = row["evaluations"][method]
            pred["forecast"] = inventory.compare(
                [pred["sdf"]], design["duty_floor_fs"], hold, pred["order"]
            )
            cases[label, method] = stored.trial(design, label, method, choice, pairs)
    require(len(cases) == 24, "missing selection")
    if name == "nominal":
        old = baseline()
        require(
            all(v == old[k][m]["stored"] for (k, m), v in cases.items()),
            "nominal interval reproduction failed",
        )
    return cases, totals["status"]


def edges(sdf, sta, floor, hold, order):
    """Independent inequalities, also retaining valid corners if another corner fails."""
    require(order in ("direct", "alternative"), "wrong target")
    new = (0, 1) if order == "direct" else (2, 3)
    old = (2, 3) if order == "direct" else (0, 1)
    result = {}
    for c in CORNERS:
        lo, hi = {"width": floor[c]}, {}
        for label, view in [("sdf", sdf)] + list(sta.items()):
            for i in (*new, 4):
                lo[f"{label}/new/{i}"] = view[c][i][1]
            for i in old:
                hi[f"{label}/old/{i}"] = view[c][i][0]
        a, b, h = max(lo.values()) + 25000, min(hi.values()) - 25000, hold[c] - 25000
        result[c] = {
            "lower_fs": a,
            "upper_fs": b,
            "hold_fs": h,
            "lower_sources": sorted(k for k, v in lo.items() if v + 25000 == a),
            "upper_sources": sorted(k for k, v in hi.items() if v - 25000 == b),
            "eligible": a < b and h > 0,
        }
    return result


def fixed(edge, period2):
    """Strict margin. Both period and signed output distances have half-fs resolution."""
    terms = {
        "lower": period2 - 2 * edge["lower_fs"],
        "upper": 2 * edge["upper_fs"] - period2,
        "hold": 2 * edge["hold_fs"],
    }
    z = min(terms.values())
    return {
        "period_twice_fs": period2,
        "margin_twice_fs": z,
        "binding": sorted(k for k, x in terms.items() if x == z),
        "pass": z > 0,
    }


def limits(summary, qualified):
    return {
        g + "/" + r: qualified and t["passes"]
        for g in ("0", "250")
        for r in ("0", "25", "50")
        for t in [
            summary[g]["uncertainty"][r] if summary is not None else {"passes": False}
        ]
    }


def evaluate(cases, holds, qualified):
    """Cross-check the direct joint system against independent interval intersections."""
    names = tuple(probe.TREATMENTS)
    require(
        set(cases) == set(names) == set(holds) == set(qualified)
        and qualified["nominal"]
        and all(cases[k].keys() == cases["nominal"].keys() for k in names),
        "network subjects",
    )
    design, _, _ = probe.roster()
    floor = design["duty_floor_fs"]
    old = baseline()
    labels = {label: (label,) for label in names}
    labels["common"] = ("nominal", "default")
    results = {}
    for label, nets in labels.items():
        good = all(qualified[n] for n in nets)
        hold = {c: min(holds[n][c] for n in nets) for c in CORNERS}
        rows, primary = {}, {}
        for key, method in sorted(cases["nominal"]):
            pred = design["comparisons"][key]["evaluations"][method]
            sdf = pred["sdf"]
            timing = {n: cases[n][key, method]["limits_fs"] for n in nets}
            selection = key + "/" + method
            interval, table = None, None
            if all(v is not None for v in timing.values()):
                table = inventory.compare(
                    [sdf, *timing.values()], floor, hold, pred["order"]
                )
                interval = edges(sdf, timing, floor, hold, pred["order"])
                normal = table["0"]["uncertainty"]["25"]
                require(
                    normal["passes"] == all(w["eligible"] for w in interval.values()),
                    "disputed eligibility",
                )
                for c, w in interval.items():
                    if normal["passes"]:
                        require(
                            all(
                                w[t] == normal["open_fs"][c][t]
                                for t in ("lower_fs", "upper_fs")
                            ),
                            "endpoints disagree",
                        )
                    if label == "common":
                        base = [
                            results[n]["selections"][selection]["interval"][c]
                            for n in nets
                        ]
                        require(
                            w["lower_fs"] == max(e["lower_fs"] for e in base)
                            and w["upper_fs"] == min(e["upper_fs"] for e in base)
                            and w["hold_fs"] == min(e["hold_fs"] for e in base),
                            "cross-network intersection",
                        )
                if label != "common":
                    require(
                        table == cases[label][key, method]["joint"], "trial discrepancy"
                    )
            rows[selection] = {
                "interval": interval,
                "eligible": limits(table, good),
                "reason": "incomplete pin chain"
                if interval is None
                else ("register gate" if not good else None),
            }
            if key == PRIMARY and method in METHODS:
                reference = old[key][method]["stored"]["joint"]["0"]["uncertainty"][
                    "25"
                ]
                require(reference["passes"], "missing anchor")
                for c in CORNERS:
                    period2 = reference["open_fs"][c]["midpoint_twice_fs"]
                    token = method + "/" + c
                    if interval is None:
                        primary[token] = {
                            "pass": False,
                            "period_twice_fs": period2,
                            "margin_twice_fs": None,
                        }
                        continue
                    point = fixed(interval[c], period2)
                    if label != "common":
                        audit = trial.margins(
                            Fraction(period2, 2),
                            floor[c],
                            hold[c],
                            sdf[c],
                            timing[label][c],
                        )
                        require(
                            min(audit["slack_twice_fs"].values())
                            == point["margin_twice_fs"]
                            and (not audit["failed"]) == point["pass"],
                            "independent fixed pulse arithmetic",
                        )
                    point["pass"] = point["pass"] and good
                    primary[token] = point
        require(len(primary) == 6 and len(rows) == 24, "incomplete primary table")
        results[label] = {
            "selections": rows,
            "fixed": primary,
            "qualified": good,
            "success_of_6": sum(x["pass"] for x in primary.values()),
            "all_corners_of_2": sum(
                all(primary[m + "/" + c]["pass"] for c in CORNERS) for m in METHODS
            ),
            "eligible_of_24": {
                setting: sum(item["eligible"][setting] for item in rows.values())
                for setting in ("0/0", "0/25", "0/50", "250/0", "250/25", "250/50")
            },
        }
    return results
