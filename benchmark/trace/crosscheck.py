"""Standalone check of all choices, matched layout costs and finite sampling.

Run with python3 -B benchmark/trace/crosscheck.py. Uses only the Python
standard library. Does not import the data collectors or the estimator.
"""

import csv
import json
import sys
import zlib
from collections import Counter, defaultdict
from fractions import Fraction as Q
from hashlib import sha256
from io import StringIO
from itertools import combinations
from pathlib import Path

BASE = Path(__file__).resolve().parent
INPUT_HASH = "57de171f36b0000bbcaca9ce5aedbee982b7b4628905a84954c90cecdb5e926b"
FORECAST_HASH = "de6b6fe4767a60c4037536956075e2250ba77784140b7f9361f137ec60a1292c"
ROUTE_HASH = "48c11656131a3499ddd1dd702b18fe5825d308cdccc33d449f0d991eaa80e44a"
SUMMARY_HASH = "a128bef4a21d2047bcf4e7478d8d9949524a2470d143edfa68408dce36aa706d"


def require(x, msg):
    if not x:
        raise ValueError(msg)


def read(name, pin=None):
    raw = (BASE / name).read_bytes()
    if name.endswith(".z"):
        engine = zlib.decompressobj()
        raw = engine.decompress(raw, 24_000_000)
        require(
            engine.eof and not engine.unused_data and not engine.unconsumed_tail,
            "compressed data",
        )
    if pin:
        require(sha256(raw).hexdigest() == pin, "pin " + name)
    return json.loads(raw)


def encode(rows):
    dest = StringIO()
    writer = csv.DictWriter(dest, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return dest.getvalue().encode()


def diagnose(case, results, est):
    metrics = {}
    records = []
    for m, d in sorted(results.items()):
        require(
            d["source"] == est[m]["source"] and d["ideal"] == est[m]["ideal"],
            "source or map drift",
        )
        cells = {}
        valid = True
        for side, item in sorted(d["layouts"].items()):
            corners = item["timing"]
            setup = max(c["period_fs"] for c in corners.values())
            hold = min(c["hold_fs"] for c in corners.values())
            count = sum(c["limits"] for c in corners.values())
            clean = bool(
                0 < setup <= 20000000
                and hold >= 0
                and all(c["constrained"] for c in corners.values())
                and count == item["antenna"] == item["router_markers"] == 0
            )
            require(clean == item["clean"], "route flag")
            valid = valid and clean
            cells[side] = setup * item["area_nm2"]
            records.append(
                {
                    "case": case,
                    "program": m,
                    "side": side,
                    "rtl_sha256": d["source"],
                    "area_nm2": item["area_nm2"],
                    **{v + "_fs": corners[v]["period_fs"] for v in ("tt", "ff", "ss")},
                    "min_hold_fs": hold,
                    "antenna": item["antenna"],
                    "limits": count,
                    "drc": item["router_markers"],
                    "clean": int(clean),
                    "product_nm2_fs": cells[side],
                }
            )
        require(set(cells) == {"left", "right"}, "orientation")
        metrics[m] = dict(cells, cost=max(cells.values()), qualified=valid)
    return metrics, records


def consensus(early):
    result = {}
    for m, v in early.items():
        a = v["ideal"]
        seeds = v["fpga"]["seeds_khz_lc"]
        t = max(c["period_fs"] for c in a["ideal"].values())
        f = sorted(i[0] for i in seeds.values())[1]
        result[m] = {
            "area": a["area_nm2"],
            "period": t,
            "product": t * a["area_nm2"],
            "ticks": a["simulation"]["ticks"],
            "inverse_fpga": Q(1, f),
            "logic_depth": a["depth"],
        }
    return result


def loss_panels(deltas):
    # Discrete convolution of the six within-operation distributions.
    counts = Counter({Q(0): 1})
    for values in deltas.values():
        next_counts = Counter()
        require(len(values) == 4, "operation size")
        for a, b in combinations(values, 2):
            for v, c in counts.items():
                next_counts[v + (a + b) / 12] += c
        counts = next_counts
    return counts


def recount():
    initial = read("inputs.json.z", INPUT_HASH)
    late = read("routed.json.z", ROUTE_HASH)
    choices = read("predictions.json", FORECAST_HASH)
    source = read("roster.json", choices["roster"])
    score = read("scores.json", SUMMARY_HASH)
    all_obs = []
    policies = []
    panels = defaultdict(list)
    groups = defaultdict(list)
    trials = {}
    for name, data in sorted(late.items()):
        frozen = choices["tasks"][name]
        early = initial[name]["results"]
        row = score["cases"][name]
        arm = frozen["arm"]
        require(row["arm"] == arm, "sample drift")
        methods = source["methods"]
        order = [k for k in methods if k in early]
        programs = source["tasks"][name]["decisions"]
        m, records = diagnose(name, data["results"], early)
        require(set(m) == set(order), "program frame")
        all_obs.extend(dict(x, arm=arm) for x in records)
        pre = consensus(early)
        scores = {
            k: {m: t[k] for m, t in pre.items()} for k in next(iter(pre.values()))
        }
        scores["fitted"] = {k: Q(v) for k, v in frozen["scores"].items()}
        for k, s in scores.items():
            predicted = min(order, key=s.get)
            require(predicted == frozen["choices"][k], "decision mismatch " + k)
        for k in methods:
            require(frozen["choices"][k] == programs[k]["alias"], "alias")
        best = min(t["cost"] for t in m.values())
        usable = all(t["qualified"] for t in m.values())
        require(
            usable == row["eligible"]
            and row["flagged"] == sorted(k for k in m if not m[k]["qualified"]),
            "excluded case",
        )
        losses = {}
        groups[arm].append(name)
        for policy, implementation in sorted(frozen["choices"].items()):
            actual = m[implementation]
            cost = actual["cost"]
            extra = Q(cost - best, best)
            losses[policy] = extra
            require(
                row["decisions"][policy]
                == {
                    "program": implementation,
                    "regret": str(extra),
                    "cost": cost,
                    "excess": cost - best,
                    "clean": actual["qualified"],
                },
                "score " + name,
            )
            policies.append(
                {
                    "case": name,
                    "arm": arm,
                    "policy": policy,
                    "program": implementation,
                    "cost_nm2_fs": cost,
                    "best_nm2_fs": best,
                    "regret_fraction": str(extra),
                    "program_clean": int(actual["qualified"]),
                    "all_programs_clean": int(usable),
                }
            )
        panels[name.split("-")[0]].append(losses["fitted"] - losses["product"])
        expected = Counter()
        for pair, census in row["comparisons"].items():
            left, right = pair.split("/")
            source_metric = "logic_depth" if left == "depth" else left
            signs = Counter()
            for a, b in combinations(m, 2):
                s = (
                    m[a][left] - m[b][left]
                    if left == "left"
                    else scores[source_metric][a] - scores[source_metric][b]
                )
                t = m[a][right] - m[b][right]
                signs[
                    "opposite"
                    if s * t < 0
                    else "same"
                    if s * t > 0
                    else "tie_both"
                    if s == t == 0
                    else "tie_first"
                    if s == 0
                    else "tie_last"
                ] += 1
            require(Counter(census) == signs, "pair recount " + name + " " + pair)
            expected[pair] = sum(signs.values())
        require(
            len(expected) == 22
            and set(expected.values()) == {len(m) * (len(m) - 1) // 2},
            "missing comparison",
        )
        trials[name] = (losses, usable)
    for label, member in groups.items():
        for tag in ("all", "eligible"):
            ids = [k for k in member if tag == "all" or trials[k][1]]
            expected = score["arms"][label][tag]
            require(expected["tasks"] == sorted(ids), "subset")
            for method, rec in expected["policy"].items():
                losses = [trials[k][0][method] for k in ids]
                require(
                    Q(rec["mean"]) == sum(losses) / len(losses)
                    and Q(rec["worst"]) == max(losses)
                    and rec["optimal"] == losses.count(0),
                    "aggregate cost",
                )
    histogram = loss_panels(panels)
    u = score["uncertainty"]
    require(
        sum(histogram.values()) == 46656
        and min(histogram) == Q(u["min"])
        and max(histogram) == Q(u["max"])
        and histogram[0] == u["same"]
        and sum(v for k, v in histogram.items() if k < 0) == u["better"]
        and sum(v for k, v in histogram.items() if k > 0) == u["worse"],
        "distribution",
    )
    require(len(all_obs) == 522 and len(policies) == 456, "coverage")
    return {
        "layouts.csv": encode(all_obs),
        "decisions.csv": encode(policies),
    }, histogram


if __name__ == "__main__":
    require(sys.argv[1:] in ([], ["--export"]), "usage: crosscheck.py [--export]")
    tables, histogram = recount()
    for key, body in tables.items():
        if "--export" in sys.argv:
            with (BASE / key).open("xb") as stream:
                stream.write(body)
        require(body == (BASE / key).read_bytes(), "stale " + key)
        print(key, len(body.splitlines()) - 1, sha256(body).hexdigest())
    print("Paired distribution", [(str(k), v) for k, v in sorted(histogram.items())])
