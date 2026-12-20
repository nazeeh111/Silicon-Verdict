"""Check the placement transfer forecasts, including excluded and stopped cases."""

import argparse
import gzip
import json
import math
from collections import Counter
from itertools import combinations

from asic.carryline import assess
from asic.carryspan import mixed_results, outcome, score
from asic.recurrence import archives
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, formatted, require

from . import certify, trials

RUNS = {
    "60": {
        "run": "50641005032",
        "commit": "e77e63ec6f066964f9ee43dbc430f6cfba47ef07",
        "source": "ccb82267735438ace8415fc8783678a348cdafda",
        "manifest_sha256": "366651ed423f8505fa36bfbb87cc91a03f9353f75ecc10a08476b49547ab3fcf",
        "count": 10,
        "size": 253427,
        "job": "feedback-repeated-retry",
    },
    "64": {
        "run": "50640985999",
        "commit": "3eefd8d1ae3070e4d0d7d0c65e4a09a044cf1bc3",
        "source": "ccb82267735438ace8415fc8783678a348cdafda",
        "manifest_sha256": "7ebc2163905826808c2552434111a2afc9d4b660cc0914254d7aa7bd9091da67",
        "count": 10,
        "size": 253163,
        "job": "feedback-repeated-primary",
    },
}
RADIUS = 25000  # femtoseconds per method
FULL = 1 << 64


def reports(density, record=False, raw=False, fetch=False):
    spec = RUNS[density]
    job = spec["job"]
    root = trials.ROOT / density / "assay"
    manifest = root / "manifest.json"
    expected = {
        m + suffix + ".json"
        for m in trials.modes(density)
        for suffix in ["-banks", "-checks", *["-" + c + "-support" for c in CORNERS]]
    }
    if record:
        receipt, files = archives.seal(spec["run"], spec["commit"], job)
    else:
        receipt = json.loads(manifest.read_bytes())
        files = archives.raw(receipt, job, fetch) if raw or fetch else {}
    m = archives.check(receipt, job)
    require(
        m["head_sha"] == spec["source"]
        and receipt["pin"] == {k: spec[k] for k in ("run", "commit", "manifest_sha256")}
        and set(m["files"]) == {trials.PREFIX + n for n in expected}
        and digest(formatted(m)) == spec["manifest_sha256"],
        "wrong archive",
    )
    trials.put(manifest, formatted(receipt), record)
    data = {}
    for name in sorted(expected):
        path = root / (name + ".gz")
        key = trials.PREFIX + name
        if record and not path.exists():
            trials.put(path, gzip.compress(files[key], compresslevel=9, mtime=0), True)
        blob = gzip.decompress(path.read_bytes())
        require(
            digest(blob) == m["files"][key] and (not files or blob == files[key]),
            "support or replay changed",
        )
        data[name] = json.loads(blob)
    return data


def comparison(views):
    values = {
        m: max(row["period_fs"][m] for row in views.values()) for m in score.PROGRAMS
    }
    result = assess.compare_costs(values, RADIUS)
    result["neural_minus_skip8_fs"] = values["neural"] - values["skip8"]
    result["minimum_separation_fs"] = min(
        abs(a - b) for a, b in combinations(values.values(), 2)
    )
    return result


def corner_result(m, c, doc, table, row, proposal, refs, lock, stats, support):
    name = m + "-" + c
    require(
        {k: v for k, v in row.items() if k != "signs"}
        == {
            "schema": "sv-joint-support-1",
            "mode": m,
            "corner": c,
            "approved": False,
            "physical": False,
            "trace": refs[trials.PREFIX + name + ".json"],
            "net": doc["net_sha256"],
            "sdf": doc["sdf_sha256"][c],
            "scheduled": lock,
        },
        "trace provenance",
    )
    require(set(row["signs"]) == {"rise", "fall"}, "wrong signs")
    ctx = {"signs": {s: data["timing"] for s, data in row["signs"].items()}}
    views = {}
    for sign, obs in row["signs"].items():
        view = score.scan(doc, table, ctx, sign, stats)
        region = obs["support"]
        restrictions = proposal["signs"][sign]["classes"][c]
        support.update(outcome.space(region, restrictions))
        endpoints = obs["timing"]["rows"]
        missing = Counter()
        for j, (path, pop) in enumerate(zip(endpoints, region["rows"], strict=True)):
            for k in ("arithmetic", "bypass", "paired"):
                require(
                    pop[k][1] == path[k]["population"],
                    "different side input cardinality",
                )
            # Count signals exercised by any of the 32 reference inputs or 72 stresses.
            flag = int(path["paired"]["panel"], 16)
            stats["reference_endpoints"] += int(bool(flag & ((1 << 32) - 1)))
            stats["stress_endpoints"] += int(bool(flag >> 32))
            stats["either_panel"] += int(bool(flag))
            if not int(path["arithmetic"]["population"]):
                missing[doc["methods"][j // 32]] += 1
            support["arithmetic_cofactor_formula"] += int(
                int(pop["arithmetic"][2]) == 1 << (63 - j % 32)
            )
            support["paired_cofactor_formula"] += int(
                int(pop["paired"][2]) == 1 << (63 - j % 32)
            )
        lane = [
            max(x["arithmetic_fs"] for x in endpoints[i : i + 32])
            for i in range(0, 256, 32)
        ]
        twins = {
            k: [i for i, n in enumerate(doc["methods"]) if n == k]
            for k in score.PROGRAMS
        }
        require(all(len(v) == 2 for v in twins.values()), "replica count")
        deficits = {
            k: view["period_fs"][k] - min(lane[i] for i in v) for k, v in twins.items()
        }
        high = [
            r["end"]
            for r in table["arithmetic"][sign][:256]
            if r["period_fs"] == lane[r["end"] // 32]
        ]
        steps = obs["timing"]["taps"][1:]
        require(len(steps) == 15 and high, "incomplete ramp")
        controls = table["unrestricted"]["control_fs"]
        views[sign] = {
            "lane_fs": lane,
            "lane_max_indices": high,
            "period_fs": view["period_fs"],
            "duplicate_spread_fs": deficits,
            "headroom_fs": view["headroom_fs"],
            "first_fs": view["first_fs"],
            "last_fs": view["last_fs"],
            "first_minus_control_fs": view["first_fs"] - controls,
            "smallest_step_fs": min(v["step_fs"] for v in steps),
            "minimum_common_path_lower_ps": min(v["shared_ps"][0] for v in steps),
            "missing_strict": dict(missing),
        }
    return {"rank": comparison(views), "views": views, "control": table["unrestricted"]}


def placements(first, second):
    result = []
    for i, (a, b) in enumerate(
        zip(first["placement"]["lanes"], second["placement"]["lanes"], strict=True)
    ):
        require(
            i == a["lane"] == b["lane"] and a["method"] != b["method"],
            "missing exchange",
        )
        points = [
            doc["placement"]["state_origins_nm"][32 * i : 32 * i + 32]
            for doc in (first, second)
        ]
        moved = [
            (x[0] - y[0]) ** 2 + (x[1] - y[1]) ** 2
            for x, y in zip(*points, strict=True)
        ]
        result.append(
            {
                "lane": i,
                "methods": [a["method"], b["method"]],
                "changed_sites": sum(v > 0 for v in moved),
                "centroid_distance_nm": round(
                    math.dist(a["mean_origin_nm"], b["mean_origin_nm"])
                ),
                "rms_same_bit_nm": round(math.sqrt(sum(moved) / len(moved))),
            }
        )
    return result


def evaluate(density, record=False, raw=False, fetch=False):
    root = trials.ROOT / density
    certify.verify(density)
    lock = certify.LOCKS[density]
    inputs = json.loads(certify.reader.fixed(root / certify.filename(density), lock))
    data = reports(density, record, raw, fetch)
    samples, _ = trials.summaries(density, record=False, raw=False, fetch=False)
    refs = json.loads((root / "timing/manifest.json").read_bytes())["manifest"]["files"]
    stats = Counter()
    support = Counter()
    checks = {}
    layouts = {}
    modes = trials.modes(density)
    for mode in modes:
        doc = trials.doc(mode)
        sample = samples[mode]
        proposal = trials.design(sample, mode)
        item = inputs["layouts"][mode]
        checks[mode] = mixed_results.evaluate(
            mode,
            item,
            doc,
            proposal,
            data[mode + "-checks.json"],
            data[mode + "-banks.json"],
            lock,
            refs,
        )
        results = {
            c: corner_result(
                mode,
                c,
                doc,
                sample[c],
                data[mode + "-" + c + "-support.json"],
                proposal,
                refs,
                lock,
                stats,
                support,
            )
            for c in CORNERS
        }
        layouts[mode] = {
            "electrical_exclusion": doc["electrical_exception"],
            "methods": doc["methods"],
            "corners": results,
        }
        print(
            mode,
            [
                (c, v["rank"]["cost_fs"], v["rank"]["winners"])
                for c, v in results.items()
            ],
            flush=True,
        )
    totals = mixed_results.total(checks.values())
    require(
        totals["pairs"] == stats["paths"] == support["cases"] == 3072
        and stats["traces"] == 12
        and stats["maxima"] == 48
        and totals["bytes_per_build"] == 43 * totals["transactions"]
        and (totals["mixed"], totals["best_pure"], totals["transactions"])
        == tuple(inputs["cost"][k] for k in ("mixed", "pure", "transactions")),
        "missing evidence",
    )
    changes = {}
    for c in CORNERS:
        a, b = [layouts[m]["corners"][c]["rank"] for m in modes]
        changes[c] = {}
        for i, j in combinations(score.PROGRAMS, 2):
            g, h = [t["cost_fs"][i] - t["cost_fs"][j] for t in (a, b)]
            changes[c][i + " vs " + j] = {
                "primary_fs": g,
                "exchange_fs": h,
                "reversal": g * h < 0,
                "resolved": min(abs(g), abs(h)) > 2 * RADIUS,
                "regret_using_primary_choice_on_exchange_fs": abs(h)
                if g * h < 0
                else (0 if g else None),
            }
    triple = [r for d in layouts.values() for r in d["corners"].values()]
    clear = not any(v["electrical_exclusion"] for v in layouts.values())
    summary = {
        "paths": dict(stats),
        "coverage": dict(support),
        "bus": totals,
        "all_electrically_eligible": clear,
        "min_control_margin_fs": min(
            v["first_minus_control_fs"] for r in triple for v in r["views"].values()
        ),
        "skip8_unique_wins": sum(r["rank"]["winners"] == ["skip8"] for r in triple),
        "neural_gap_gt_50ps": sum(
            r["rank"]["neural_minus_skip8_fs"] > 50000 for r in triple
        ),
        "exchange_reversals": sum(
            g["reversal"] for row in changes.values() for g in row.values()
        ),
        "resolved_reversals": sum(
            g["reversal"] and g["resolved"]
            for row in changes.values()
            for g in row.values()
        ),
        "resolved_excluding_skip8": sum(
            g["reversal"] and g["resolved"] and "skip8" not in pair
            for row in changes.values()
            for pair, g in row.items()
        ),
        "max_copy_spread_fs": max(
            t
            for r in triple
            for v in r["views"].values()
            for t in v["duplicate_spread_fs"].values()
        ),
    }
    report = {
        "schema": "sv-joint-result-1",
        "density": int(density),
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "model": "directional STA, nominal parasitics",
        "uncertainty_per_score_fs": RADIUS,
        "input_lock": lock,
        "input_status": "post_failure_counting"
        if density == "60"
        else "post_failure_three_credit",
        "receipt": RUNS[density]["manifest_sha256"],
        "summary": summary,
        "layouts": layouts,
        "replay": checks,
        "placements": placements(*map(trials.doc, modes)),
        "exchanges": changes,
    }
    trials.put(root / "assessment.json", formatted(report), record)
    print(density, summary, flush=True)
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    args = cli.parse_args()
    for target in RUNS:
        evaluate(target, **vars(args))
