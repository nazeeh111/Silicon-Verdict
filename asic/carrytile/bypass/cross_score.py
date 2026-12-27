"""Score the frozen six-layout transfer experiment. No hardware operations."""

import argparse
import csv
import gzip
import io
import json
import zlib
from pathlib import Path
from types import SimpleNamespace

from asic.carryspan import timing
from asic.recurrence import archives
from characterization.library import verify
from manufacturing.records import digest, formatted, require

from ..density78 import placement
from . import counterpart as x
from . import cross_route as route
from . import design, review

ROOT = route.HOME
ARCHIVES = {
    "broadcast": [
        "52133153937",
        "f6d9be9c59065b2ab38c581c3bad3c5b681c158e",
        "073ac7ca4b9a8216752f71effc28a8c7798e345f",
    ],
    "tagged": [
        "52133216752",
        "30398dd762f9532586a5c06dbc983e121f8fb2a1",
        "073ac7ca4b9a8216752f71effc28a8c7798e345f",
    ],
    "matched": [
        "52134781174",
        "3e2ca604e3c52183c7b6735f458a7594cf285138",
        "1a6089eff09c3af9a8e98867da4190637488630c",
    ],
}
INTERRUPTED = "52133272660"
ORIGINAL = design.HERE.parent / "records"
NUMERIC = ("original", "control", "placement", "midpoint")
RULES = (*NUMERIC, "always_direct", "always_neural")


def gap(report, methods):
    require(sorted(methods) == ["default", "neural"], "two implementations")
    maximum = {}
    for lane, name in enumerate(methods):
        selected = []
        for sign in review.SIGNS:
            bank = report["arithmetic"][sign][32 * lane : 32 * lane + 32]
            require(
                [s["end"] for s in bank] == list(range(32 * lane, 32 * lane + 32)),
                "wrong physical lane",
            )
            for data in bank:
                value = data["period_fs"]
                require(type(value) is int and 0 < value < review.PERIOD, "period")
                selected.append(value)
        maximum[name] = max(selected)
    return maximum["default"] - maximum["neural"]


def check_raw(doc, corner, payload, result):
    """Cross-check the slack arithmetic and register binding without report ordering."""
    raw = json.loads(payload)
    require(
        formatted(timing.decode(raw, doc["mode"], corner, doc)) == result,
        "different timing table",
    )
    table = json.loads(result)
    for kind in ("arithmetic", "bypass"):
        for sign in review.SIGNS:
            for lane in range(2):
                reports = raw["views"][kind]["files"]
                text = timing.unpack(reports[f"lane_{lane}_{sign}.json"])
                checks = json.loads(text, parse_float=str)["checks"]
                recovered = {
                    p["endpoint"]: review.reconstruct(
                        p["data_arrival_time"], p["required_time"], p["slack"]
                    )
                    for p in checks
                }
                require(
                    len(checks) == len(recovered) == 32
                    and all(
                        recovered[doc["registers"]["state"][i] + "/D"]
                        == table[kind][sign][i]["period_fs"]
                        for i in range(32 * lane, 32 * lane + 32)
                    ),
                    "arrival and required time replay",
                )


def heldout(group, folder, raw):
    run, commit, source = ARCHIVES[group]
    directory = folder / group
    receipt = json.loads((directory / "receipt.json").read_bytes())
    stage = "feedback-cross-" + group
    header = archives.check(receipt, stage)
    names = {review.PREFIX + m + "-delivery.json" for m in route.modes(group)}
    names.update(
        review.PREFIX + m + "-" + c + "." + e
        for m in route.modes(group)
        for c in x.LABELS
        for e in ("rpt", "json")
    )
    require(
        receipt["pin"]
        == {"commit": commit, "run": run, "manifest_sha256": digest(formatted(header))}
        and set(header["files"]) == names
        and header["head_sha"] == source,
        "changed held-out archive",
    )
    full = archives.raw(receipt, stage) if raw else {}

    def take(name):
        data = zlib.decompress((directory / (name + ".z")).read_bytes())
        k = review.PREFIX + name
        require(
            digest(data) == header["files"][k] and (not raw or data == full[k]),
            "changed report",
        )
        return data

    for mode in route.modes(group):
        doc = json.loads(take(mode + "-delivery.json"))
        spec = x.specification(mode)
        _, _, density = x.parent(mode)
        require(
            doc["mode"] == mode
            and doc["pin"] == route.pins()[mode]
            and doc["methods"]
            == json.loads(x.LOCK.read_bytes())["inputs"][mode]["methods"]
            and doc["projects"] == route.LOCK
            and doc["plan"] == spec.PLAN
            and doc["target_density"] == density
            and doc["gate_result"] == spec.SIGNATURE
            and doc["net_sha256"] == doc["relation"]["net"]
            and doc["relation"]["state_functions"] == 142
            and doc["relation"]["output_functions"] == 24
            and doc["physical"]
            is doc["approved_for_submission"]
            is doc["qualified_for_hardware"]
            is False
            and doc["decision"] == "HOLD"
            and len(doc["prechecks"]) == 10
            and doc["fanout"]["violations"] == 0
            and min(doc["hold_slack_ns"], doc["setup_slack_ns"]) > 0,
            "unsupported layout",
        )
        observed = {}
        for c in x.LABELS:
            key = mode + "-" + c
            result = take(key + ".rpt")
            if raw:
                check_raw(doc, c, full[review.PREFIX + key + ".json"], result)
            observed[c] = gap(json.loads(result), doc["methods"])
        yield mode, doc, observed


def earlier():
    """Bind all six training values to archived observations for each corner."""
    e = review.run(review.HOME / "timing", False, False)
    root = ORIGINAL / "timing" / "carrytile"
    receipt = json.loads((root / "manifest.json").read_bytes())
    files = archives.check(receipt, "feedback-tile-timing")["files"]
    prior = {}
    for order in x.ORDERS:
        d = json.loads((ORIGINAL / (order + ".json")).read_bytes())
        prior[order] = d
        for v in ("tagged", "matched"):
            name = order + "-" + v
            prior[name] = review.delivered(name)
        for c in x.LABELS:
            name = order + "-" + c + ".rpt"
            data = gzip.decompress((root / (name + ".gz")).read_bytes())
            require(digest(data) == files[review.PREFIX + name], "D timing table")
            baseline = [gap(json.loads(data), d["methods"])]
            for v in ("tagged", "matched"):
                baseline.append(
                    e["scores"][order + "-" + v][c]["default_minus_neural_fs"]
                )
            require(baseline == x.SEEN[order][c], "training mismatch")
    return prior


def loss(twice, delta):
    """Negative favors Direct. Select Direct on ties."""
    require(type(twice) is int and type(delta) is int, "integer gap")
    return max(0, delta if twice <= 0 else -delta)


def crosses(a, b):
    return min(abs(a), abs(b)) > 50_000 and (a < 0) != (b < 0)


def evaluate(corner, observed):
    require(set(observed) == set(x.MODES), "incomplete held-out group")
    inputs = json.loads(x.LOCK.read_bytes())["inputs"]
    decisions = {}
    for mode in x.MODES:
        order, case = x.split(mode)
        delta = observed[mode][corner]
        rules = inputs[mode]["forecast_twice_fs"][corner]
        require(rules == x.forecast(case, *x.SEEN[order][corner]), "changed forecasts")
        a, b = sorted([rules["control"], rules["placement"]])
        choices = {**rules, "always_direct": -1, "always_neural": 1}
        decisions[mode] = {
            "gap_fs": delta,
            "twice_prediction_fs": rules,
            "outside_segment": not a <= 2 * delta <= b,
            "decisions": {
                rule: ("neural" if v > 0 else "default") for rule, v in choices.items()
            },
            "excess_fs": {rule: loss(v, delta) for rule, v in choices.items()},
        }
    scores = {}
    for rule in RULES:
        costs = [s["excess_fs"][rule] for s in decisions.values()]
        values = {
            "total_excess_fs": sum(costs),
            "maximum_excess_fs": max(costs),
            "wrong_choices": sum(v > 0 for v in costs),
        }
        if rule in NUMERIC:
            values["twice_total_absolute_error_fs"] = sum(
                abs(2 * s["gap_fs"] - s["twice_prediction_fs"][rule])
                for s in decisions.values()
            )
        scores[rule] = values
    matched = sum(
        s["decisions"]["midpoint"] == s["decisions"]["original"]
        for s in decisions.values()
    )
    deltas = {}
    assignments = {}
    for order in x.ORDERS:
        a, b, c = x.SEEN[order][corner]
        p, q, r = [observed[order + "-" + case][corner] for case in x.CASES]
        grid = {"D": (a, p), "tagged": (q, b), "matched": (r, c)}
        assignments[order] = {k: list(v) for k, v in grid.items()}
        effects = {k: y - x0 for k, (x0, y) in grid.items()}
        deltas[order] = {
            "request_82_minus_76_fs": effects,
            "tagged_minus_D_fs": [q - a, b - p],
            "matched_minus_tagged_fs": [r - q, c - b],
            "interaction_tag_fs": effects["tagged"] - effects["D"],
            "interaction_selector_fs": effects["matched"] - effects["tagged"],
            "changed_winner_over_50ps": {k: crosses(*v) for k, v in grid.items()},
        }
    first, second = [assignments[k] for k in x.ORDERS]
    return {
        "held_out": decisions,
        "totals": scores,
        "denominator": len(decisions),
        "same_primary_choices": matched,
        "outside_segment": sum(v["outside_segment"] for v in decisions.values()),
        "gaps_fs_76_82": assignments,
        "contrasts": deltas,
        "reversals_on_exchange_76_82": {
            k: [crosses(a, b) for a, b in zip(first[k], second[k], strict=True)]
            for k in first
        },
    }


def evaluate_all(folder, raw):
    require(
        digest(x.LOCK.read_bytes()) == route.LOCK
        and x.LOCK.read_bytes() == x.manifest(),
        "study lock",
    )
    docs = earlier()
    previous = ROOT / "previous"
    keys = {"carrytile": 156300931687, "carryfliptile": 156300941949}
    schedules = placement.verify(
        logs=previous,
        home=previous,
        pairs={76: (keys, SimpleNamespace(PINS={k: docs[k]["pin"] for k in keys}))},
    )
    schedules.update(route.settings())
    orig = json.loads((review.HOME / "placement.json").read_bytes())
    schedules.update({(row["target"], row["mode"]): row["placement"] for row in orig})
    observed = {}
    for group in ARCHIVES:
        for mode, doc, gaps in heldout(group, folder, raw):
            require(mode not in docs, "duplicate held-out design")
            docs[mode] = doc
            observed[mode] = gaps
    require(len(docs) == len(schedules) == 12, "layout census")
    versions = {digest(formatted(d["process"])) for d in docs.values()}
    dimensions = {
        k: len({d[k] for d in docs.values()})
        for k in ("net_sha256", "sdc_sha256", "spef_sha256", "gds_sha256")
    }
    scores = {c: evaluate(c, observed) for c in x.LABELS}
    return {
        "schema": "sv-crossed-density-1",
        "forecast": route.SOURCE,
        "registry": route.LOCK,
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "evidence": "extracted_model",
        "interrupted_before_analysis": INTERRUPTED,
        "archives": ARCHIVES,
        "unique_hashes": dimensions,
        "process_record_count": len(versions),
        "settings": {
            m: {
                "target": t,
                "initial": row["initial"],
                "minimum": row["minimum"],
                "adjustments": row["adjustments"],
            }
            for (t, m), row in schedules.items()
        },
        "primary_corner": "tt",
        "scores": scores,
    }


def table(result):
    target = io.StringIO()
    w = csv.writer(target, lineterminator="\n")
    w.writerow(
        [
            "layout",
            "corner",
            "method",
            "twice_predicted_gap_fs",
            "observed_gap_fs",
            "choice",
            "excess_fs",
            "inside_segment",
        ]
    )
    for c in x.LABELS:
        for name in x.MODES:
            row = result["scores"][c]["held_out"][name]
            for rule in RULES:
                w.writerow(
                    [
                        name,
                        c,
                        rule,
                        row["twice_prediction_fs"].get(rule, ""),
                        row["gap_fs"],
                        row["decisions"][rule],
                        row["excess_fs"][rule],
                        int(not row["outside_segment"]),
                    ]
                )
    return target.getvalue().encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", action="store_true")
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument(
        "--derive",
        type=Path,
        help="write results in the folder containing the three collected experiments",
    )
    options = parser.parse_args()
    folder = options.derive or ROOT
    if options.raw or options.fetch:
        verify(options.fetch)
    if options.fetch:
        with review.detached([r[1] for r in ARCHIVES.values()]):
            result = evaluate_all(folder, True)
    else:
        result = evaluate_all(folder, options.raw)
    files = {"results.json": formatted(result), "choices.csv": table(result)}
    if options.derive:
        design.write(folder, files)
    require(
        all((folder / k).read_bytes() == v for k, v in files.items()),
        "stored comparison differs",
    )
    print(result["unique_hashes"], result["process_record_count"])
    print(formatted(result["scores"]["tt"]["totals"]).decode())
    print(
        "Matched primary actions",
        result["scores"]["tt"]["same_primary_choices"],
        "of 6. HOLD.",
    )
