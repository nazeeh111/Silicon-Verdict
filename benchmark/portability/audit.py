"""Independent SV4 readback. Use endpoint slacks, fixed choices and exact ratios.

No imports from the design, forecast, timing reader or scoring code. This
checks the complete published panel only. Partial replications must be labeled
separately and must never inherit these denominators.
"""

import csv
import json
from fractions import Fraction
from hashlib import sha256
from itertools import combinations
from math import lcm
from pathlib import Path
from random import Random

DATA = Path(__file__).resolve().parent / "records"
LOCK = "e835fcbae720cc60cfef30b68b26b0e23444cd2304ce1e40f5fb46f48b883fff"
RECEIPT = "e259df31d1a6a3d4505693d705e1e9c8811afc06dd3cb85051fc214479636eef"
METHODS = ("direct", "binary", "signed", "skew")
VIEWS = [side + "_" + cell for side in ("left", "right") for cell in ("tt", "ff", "ss")]


def check(ok, why):
    if not ok:
        raise ValueError(why)


def read(name):
    return json.loads((DATA / name).read_bytes())


def rows(name):
    with (DATA / name).open(newline="") as stream:
        return list(csv.DictReader(stream))


def evidence():
    for name, pin in (("lock.json", LOCK), ("evaluation-run.json", RECEIPT)):
        check(sha256((DATA / name).read_bytes()).hexdigest() == pin, name)
    receipt = read("evaluation-run.json")
    check(
        receipt["source"] == "a0d7a2b16a9352af3ef661ace4dcfc6826b2b63e",
        "forecast source",
    )
    for name in (
        "before.json",
        "fpga.csv",
        "physical.json",
        "periods.csv",
        "pairs.csv",
        "decisions.csv",
        "summary.json",
    ):
        key = "map.json" if name == "before.json" else name
        check(
            sha256((DATA / name).read_bytes()).hexdigest()
            == receipt["publication"]["files"]["audit/sv4/records/" + key],
            name,
        )
    report = read("summary.json")
    check(
        report["forecast_sha256"] == LOCK
        and report["primary_available"]
        and report["device_tested"] is False
        and report["approved_for_manufacture"] is False,
        "evidence class",
    )
    return report


def period(view):
    setup, hold = view["setup_slack_fs"], view["hold_slack_fs"]
    check(
        len(setup) == len(hold) == 8
        and min(hold) == view["hold_fs"] >= 0
        and min(setup) >= 0
        and not view["missing_checks"],
        "endpoint coverage",
    )
    value = 20_000_000 - min(setup)
    check(value == view["period_fs"] > 0, "clock minus slack")
    return value


def panel():
    raw = read("physical.json")["panel"]
    check(
        len(raw) == 48
        and [{k: v for k, v in r.items() if k != "routes"} for r in raw]
        == read("before.json")["panel"],
        "pre-layout correspondence",
    )
    table = {}
    for r, f in zip(raw, rows("fpga.csv"), strict=True):
        t, m = r["task"], r["method"]
        check(
            r["proof"]
            and (t, m, r["rtl"]) == (f["task"], f["method"], f["rtl_sha256"]),
            "implementation identity",
        )
        item = {
            "ideal": period(r["ideal"]),
            "fpga": sorted(int(f[f"seed_{s}_ps"]) for s in (11, 29, 47))[1],
            "warnings": r["ideal"]["limit_violations"],
        }
        for side in ("left", "right"):
            block = r["routes"][side]
            check(
                block["eligible"] and block["drc"] == block["antenna"] == 0, "routing"
            )
            for cell in ("tt", "ff", "ss"):
                view = block["views"][cell]
                check(
                    view["signal_annotation"] and not view["limit_violations"],
                    "timing limits",
                )
                item[side + "_" + cell] = period(view)
        item["routed"] = max(item["left_tt"], item["right_tt"])
        check(m not in table.setdefault(t, {}), "duplicate circuit")
        table[t][m] = item
    check(
        len(table) == 12 and all(tuple(g) == METHODS for g in table.values()), "census"
    )
    return table


def contrast(values):
    n = len(values)
    # Convert the observed rational differences to a common integer scale
    # before resampling. Keep zeros, including the all-zero primary contrast.
    scale = lcm(*(v.denominator for v in values))
    units = [int(v * scale) for v in values]
    rng = Random(404)
    draws = sorted(sum(rng.choice(units) for _ in range(n)) for _ in range(10_000))
    return {
        "mean_pp": round(sum(units) / (scale * n), 6),
        "paired_95_pp": [round(draws[i] / (scale * n), 6) for i in (249, 9749)],
        "leave_one_out_pp": [
            round((sum(units) - x) / (scale * (n - 1)), 6)
            for x in (max(units), min(units))
        ],
    }


def audit():
    s = evidence()
    table = panel()
    lock = read("lock.json")["test"]
    check(list(table) == s["eligible"] and table.keys() == lock.keys(), "task order")
    decisions = rows("decisions.csv")
    by_key = {(r["task"], r["rule"]): r for r in decisions}
    check(len(by_key) == len(decisions) == 144, "decision census")
    losses = {}
    for rule, result in s["selectors"].items():
        samples = losses[rule] = []
        for t, g in table.items():
            m = lock[t]["choices"][rule]
            cost, best = g[m]["routed"], min(r["routed"] for r in g.values())
            loss = Fraction(cost - best, best)
            row = by_key[t, rule]
            check(
                row["method"] == m
                and row["complete"] == "1"
                and [int(row[k]) for k in ("cost_fs", "best_fs", "excess_fs")]
                == [cost, best, cost - best]
                and abs(Fraction(row["regret"]) - loss) <= Fraction(1, 2 * 10**12),
                (t, rule),
            )
            samples.append(100 * loss)
        check(
            result["switches"]
            == sum(lock[t]["choices"][rule] != "direct" for t in table),
            "departures from Direct",
        )
        check(
            result["n"] == 12
            and samples.count(0) == result["best"]
            and round(float(sum(samples) / 12), 6) == result["mean_regret_pct"]
            and round(float(max(samples)), 6) == result["worst_regret_pct"],
            rule,
        )
    for record, (a, b) in zip(
        s["contrasts"], [("residual", "ideal"), ("fpga", "signed")], strict=True
    ):
        changes = [x - y for x, y in zip(losses[a], losses[b])]
        check(record == dict(first=a, second=b, n=12, **contrast(changes)), (a, b))
        print(a, b, "nonzero differences", [t for t, v in zip(table, changes) if v])
    for sample in ("all_pairs", "draw"):
        for predictor in ("fpga", "ideal"):
            stats = dict.fromkeys(
                (
                    "pairs",
                    "strict",
                    "tie",
                    "reversed",
                    "clear",
                    "clear_reversed",
                    "reversed_stable_six",
                    "clear_reversed_all_six",
                ),
                0,
            )
            for t, g in table.items():
                for a, b in combinations(METHODS, 2):
                    if sample == "draw" and (a, b) != ("direct", lock[t]["reference"]):
                        continue

                    def order(k, first=g[a], second=g[b]):
                        return first[k] - second[k]

                    def clear(k, first=g[a], second=g[b]):
                        return Fraction(
                            max(first[k], second[k]), min(first[k], second[k])
                        ) > Fraction(101, 100)

                    product = order(predictor) * order("routed")
                    strong = clear(predictor) and clear("routed")
                    stable = all(order(predictor) * order(v) < 0 for v in VIEWS)
                    stats["pairs"] += 1
                    stats["strict"] += product != 0
                    stats["tie"] += product == 0
                    stats["reversed"] += product < 0
                    stats["clear"] += strong
                    stats["clear_reversed"] += strong and product < 0
                    stats["reversed_stable_six"] += stable
                    stats["clear_reversed_all_six"] += (
                        stable and clear(predictor) and all(map(clear, VIEWS))
                    )
            check(
                stats == s["cohorts"]["test"][sample][predictor + "_vs_routed"],
                (sample, predictor),
            )
    print(
        "Verified 144 decisions, two paired intervals and both reversal samples from endpoint slacks."
    )


if __name__ == "__main__":
    audit()
