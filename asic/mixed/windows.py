"""Post-study sensitivity to pairing, shared paths and a single period for both functions."""

import argparse
import json
from itertools import product

from . import recount as r

HERE = r.ROOT
RADIUS = 25000


def open_interval(a, b, control, radius=RADIUS):
    """A setup-model separator must be strictly between both perturbed bounds."""
    lo = max(max(a), control) + radius
    hi = min(b) - radius
    return {
        "above_fs": lo,
        "below_fs": hi,
        "width_fs": hi - lo,
        "integer_fs": None if hi - lo < 2 else (lo + hi) // 2,
    }


def intervals(study):
    """A period in the interval separates directed setup requirements only."""
    fast = study["prediction"]
    a, b = [study["copies_fs"][n] for n in (fast, 1 - fast)]
    q = study["control_fs"]
    edges = [open_interval([x], [y], q) for x, y in zip(a, b, strict=True)]
    common = open_interval(a, b, q)
    r.need(
        common["above_fs"] == max(w["above_fs"] for w in edges)
        and common["below_fs"] == min(w["below_fs"] for w in edges),
        "separator construction",
    )
    return {"pairs": edges, "all": common}


def passing(trial, limits, calibration=False):
    if not trial["uniform"]:
        return False
    return all(
        min(
            v["paired_lower_fs"],
            min(map(min, v["copies_fs"]))
            - (limits[c]["calibration_fs"] if calibration else v["control_fs"]),
        )
        > r.LIMIT
        for c, v in trial["views"].items()
    )


def lane_summary(key, paths):
    d = paths["tests"]
    pairs = zip(d["target"], d[key], strict=True)
    out = []
    for a, b in pairs:
        row = {"lane": a["lane"], "available": a["status"] == b["status"] == "stable"}
        if row["available"]:
            row["same_endpoints"] = (a["launch_q"], a["capture_d"]) == (
                b["launch_q"],
                b["capture_d"],
            )
            row["same_pins"] = [x[2:] for x in a["path"]] == [x[2:] for x in b["path"]]
            row["same_transitions"] = a["path"] == b["path"]
            row["same_static_inputs"] = (
                a["side"] == b["side"] and a["case"] == b["case"]
            )
        out.append(row)
    return out


def layout(mode):
    data = r.data(HERE / mode, "result.json")
    graph = r.data(HERE / mode, "chains.json")
    groups = data["study"]["families"]
    counters = {}
    separation = {}
    for family, g in groups.items():
        target = g["trials"]["target"]["views"]
        paired = all(d["clear_paired"] for d in target.values())
        cross = all(d["clear_all"] for d in target.values())
        paired_worst = all(d["clear_paired"] for d in g["limits"].values())
        cross_worst = all(d["clear_all"] for d in g["limits"].values())

        def controls(calibration, g=g):
            return sorted(
                name
                for name, t in g["trials"].items()
                if name != "target" and passing(t, data["timing"], calibration)
            )

        counters[family] = {
            "both_signs": g["two_orders"],
            "paired_target": paired,
            "cross_target": cross,
            "signed_paired_both": g["two_orders"] and paired and paired_worst,
            "signed_cross_both": g["two_orders"] and cross and cross_worst,
            "min_paired_fs": min(
                min(t["paired_lower_fs"], t["headroom_fs"]) for t in target.values()
            ),
            "min_cross_fs": min(
                min(t["all_lower_fs"], t["headroom_fs"]) for t in target.values()
            ),
            "draws": controls(False),
            "calibration_only": controls(True),
            "windows": {c: intervals(v) for c, v in target.items()},
        }
        r.need(
            counters[family]["draws"]
            == sorted(
                n for n, t in g["trials"].items() if n != "target" and t["clear"]
            ),
            "registered reference count",
        )
    for c in r.CORNERS:

        def periods(k, corner=c):
            return [
                t
                for pair in groups[k]["trials"]["target"]["views"][corner]["copies_fs"]
                for t in pair
            ]

        a, b = periods("product"), periods("filter")
        windows = [counters[f]["windows"][c]["pairs"] for f in r.FAMILIES]
        # Even allowing a different local pair on each function, test for overlap.
        gaps = [
            min(x["below_fs"], y["below_fs"]) - max(x["above_fs"], y["above_fs"])
            for x, y in product(*windows)
        ]
        separation[c] = {
            "fastest_product_minus_slowest_filter_fs": min(a) - max(b),
            "joint_widths_fs": gaps,
            "some_joint_period": max(gaps) > 0,
            "mask_controls_limit": data["timing"][c]["control_fs"]
            > data["timing"][c]["calibration_fs"],
        }
    return {
        "families": counters,
        "joint": separation,
        "chains": {k: lane_summary(k, graph) for k in r.TESTS[1:]},
    }


def compute():
    book, table = r.recount()
    r.need(table == (HERE / "contrasts.csv").read_bytes(), "changed trials")
    source = {mode: layout(mode) for mode in r.ORDERS}
    counts = {
        k: sum(g[k] for t in source.values() for g in t["families"].values())
        for k in (
            "both_signs",
            "paired_target",
            "cross_target",
            "signed_paired_both",
            "signed_cross_both",
        )
    }
    return {
        "schema": "sv-paired-sensitivity-1",
        "physical": False,
        "approved": False,
        "post_study": True,
        "registration": book["registration"],
        "table": book["table"],
        "radius_fs": RADIUS,
        "counts": counts,
        "references_in_both": {
            f: sorted(
                set.intersection(
                    *(set(m["families"][f]["draws"]) for m in source.values())
                )
            )
            for f in r.FAMILIES
        },
        "assignments": source,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    result = compute()
    path = HERE / "windows.json"
    blob = (json.dumps(result, indent=2, sort_keys=True) + "\n").encode()
    if args.record:
        with path.open("xb") as f:
            f.write(blob)
    r.need(path.read_bytes() == blob, "window replay differs")
    print(result["counts"], result["references_in_both"])
    for k, v in result["assignments"].items():
        print(
            k,
            [
                (
                    q["min_paired_fs"],
                    q["min_cross_fs"],
                    q["draws"],
                    q["calibration_only"],
                )
                for q in v["families"].values()
            ],
        )
        print(k, v["joint"])
        print(
            "Reused pins",
            [q["lane"] for q in v["chains"]["draw0"] if q.get("same_pins")],
        )
