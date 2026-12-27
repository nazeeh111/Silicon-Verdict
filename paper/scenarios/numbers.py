"""Recount results from frozen source, query, layout and error records."""

import csv
import json
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction as Q
from pathlib import Path

NAME = "paired-timing-errors"
PIN = "767da0e8240f20ee4136e11b6f9b49d5b5745bab"
ROOT = Path(__file__).resolve().parents[2]
BASE = "benchmark/sparse/"
L = "polarity/"
STUDY = ROOT / BASE / L
INPUTS = [
    BASE + f
    for f in [
        "accumulate/learn.py",
        "fir/frame.py",
        "design.sdc",
        "route.tcl",
        "fanout/recipe.py",
        "engine.py",
    ]
]
INPUTS += [
    BASE + L + part + f
    for part in ("", "remaining/", "consensus/")
    for f in (
        "plan.md",
        "freeze.json",
        "choices.csv",
        "records/timing.csv",
        "records/summary.json",
        "records/tasks.csv",
    )
]
INPUTS += [
    BASE + L + f
    for f in (
        "fit.json",
        "predictions.json",
        "policy.py",
        "frame.py",
        "proof.py",
        "route.py",
        "remaining/decisions.json",
        "remaining/queries.py",
        "consensus/decision.py",
        "consensus/decisions.json",
        "consensus/pairs.csv",
        "consensus/records/comparisons.csv",
        "consensus/records/census.csv",
        "consensus/records/runs.json",
        "consensus/ordering/thresholds.json",
        "consensus/ordering/method.py",
        "consensus/ordering/verify.py",
        "bounds/model.py",
        "bounds/check.py",
        "bounds/summary.json",
        "bounds/permanent.json",
        "bounds/permanent.py",
        "bounds/check_family.py",
    )
]
INPUTS += [
    BASE + L + "consensus/cost/" + f
    for f in (
        "plan.md",
        "report.json",
        "tie.json",
        "impact.json",
        "distinct.json",
        "ledger.py",
        "envelope.py",
        "check.py",
        "cuts.py",
        "challenge.py",
        "distinct.py",
        "impact.py",
    )
]
REFS = {
    "lag": "2403.18453",
    "timing": "2305.06917",
    "eval": "2601.01765",
    "search": "2606.06530",
    "closure": "2609.23363",
    "learn": "1710.08005",
    "saa": "2207.13554",
    "elicitation": "ijcai.org/proceedings/2005/19",
    "robust": "proceedings.mlr.press/v337/yamao26a.html",
    "sion": "msp.org/pjm/1958/8-1/pjm-v8-n1-p14-p.pdf",
    "bach": "1111.6453",
    "ds": "2506.07952",
    "karp": "www2.eecs.berkeley.edu/Pubs/TechRpts/1977/29121.html",
    "krivu": "1403.0268",
    "tcn": "ics.uci.edu/~csp/r10.pdf",
    "yosys": "github.com/YosysHQ/yosys",
    "rcx": "openroad.readthedocs.io/en/latest/main/openroad/rcx/README.html",
    "sta": "github.com/The-OpenROAD-Project/OpenSTA",
    "ihp": "github.com/IHP-GmbH/IHP-Open-PDK",
    "zthree": "github.com/Z3Prover/z3",
}
ANCHORS = [
    "Circuit Choices",
    "Polarity as a controlled change",
    "Predicting a choice",
    "What changed after routing",
    "The price of leaving a layout unobserved",
    "Finding an inversion",
    "Which mistakes did the searches expose",
    "Bounds for a signed sum",
    "Checking an entire continuum",
    "When the number of reversals matters",
    "Cost of a circuit choice",
    "What if one method is always biased",
    "What can transfer",
    "References",
]
LATEST = "consensus/records/"
COST = "consensus/cost/"
ROWS = ("mapped", "agreement", "arithmetic", "filter", "pooled")
TITLE = {
    "mapped": "Mapped",
    "agreement": "Agreement",
    "arithmetic": "Arithmetic",
    "filter": "Filter",
    "pooled": "Pooled",
    "alphabetical": "Alphabetical",
    "controls": "Six controls",
    "parent": "Parent optimum",
    "ticks": "Simulation",
    "area": "Area",
    "direct": "Direct",
    "scenarios": "Scenarios",
    "margin": "Margin",
    "simulation": "Simulation",
    "reference": "Reference",
}
TIMES = [f"{c}_{s}_fs" for c in ("tt", "ss", "ff") for s in ("left", "right")]


def require(ok, why):
    if not ok:
        raise ValueError(why)


def load(k):
    return json.loads((STUDY / (k + ".json")).read_bytes())


def table(k):
    with (STUDY / (k + ".csv")).open(newline="") as fp:
        return list(csv.DictReader(fp))


def ps(x, d=3):
    if x is None:
        return "--"
    value = Q(x) / 1000
    v = Decimal(value.numerator) / Decimal(value.denominator)
    return format(v.quantize(Decimal(1).scaleb(-d), rounding=ROUND_HALF_UP), "f")


def rows(block):
    return "\n".join(" & ".join(map(str, line)) + r" \\" for line in block)


def saving(value):
    return "$" + ("+" if Q(value) > 0 else "") + ps(value) + "$"


def interval(pair):
    return (
        "$[" + ", ".join(ps(v, 4 if Q(v).denominator > 1 else 3) for v in pair) + "]$"
    )


def report():
    pilot = load("records/summary")
    select = load("remaining/records/summary")
    last = load(LATEST + "summary")
    require(
        all(
            m["primary"] == "failed" and m["physical"] is m["approved"] is False
            for m in (pilot, select, last)
        ),
        "scope",
    )
    require(
        (pilot["complete"], len(select["qualified_menus"]), last["confirmed"])
        == (16, 11, 37),
        "cohorts",
    )
    require(
        select["required"] == select["qualified_menus"]
        and select["placements"] == select["worst_case_queries"] == 220
        and select["unobserved_placements"] == 740,
        "selective cost",
    )
    result = {}
    by_task = {r["task"]: r for r in table(LATEST + "census")}
    require(
        Counter(x["study"] for x in by_task.values())
        == {"pilot": 16, "selective": 11, "consensus": 37},
        "frame",
    )
    timing = {}
    for directory in ("records/", "remaining/records/", LATEST):
        for row in table(directory + "timing"):
            if row.get("state") == "skipped":
                require(
                    not any(row[c] for c in TIMES)
                    and by_task[row["task"]]["study"] == "consensus",
                    "unplaced",
                )
                continue
            require(
                row["job"] not in timing and not row["issues"], "repeat or unqualified"
            )
            timing[row["job"]] = row
    require(
        len(timing) == 640 and len({r["map"] for r in timing.values()}) == 627,
        "netlist count",
    )
    result["Maps"] = 627
    result["Layouts"] = 2 * len(timing)
    result["Periods"] = 6 * len(timing)
    result["QueryCount"] = select["worst_case_queries"]
    result["LimitHits"] = sum(
        int(r["mapped_limit_violations"]) for r in timing.values()
    )
    result["LimitJobs"] = sum(
        int(r["mapped_limit_violations"]) > 0 for r in timing.values()
    )
    require(
        not any(
            int(timing[r["mapped"]]["mapped_limit_violations"])
            for r in by_task.values()
        ),
        "affected winner",
    )
    loss = {}
    best = {}
    for task, ballot in by_task.items():
        menu = {
            j: [int(r[c]) for c in TIMES]
            for j, r in timing.items()
            if r["task"] == task
        }
        require(len(menu) == 10, "missing candidates")
        baseline = list(map(min, zip(*menu.values(), strict=True)))
        local = {
            j: max(a - b for a, b in zip(line, baseline, strict=True))
            for j, line in menu.items()
        }
        best[task] = min(local.values())
        require(
            all(int(timing[j]["loss_fs"]) == n for j, n in local.items())
            and all(local[ballot[k]] == int(ballot[k + "_fs"]) for k in ROWS),
            "loss mismatch",
        )
        loss.update(local)
    sums = {k: sum(loss[r[k]] for r in by_task.values()) for k in ROWS}
    require(sums == last["revisited"]["pooled_tasks"]["sum_loss_fs"], "paired totals")
    full = []
    for k in ROWS:
        changes = [r for r in by_task.values() if r[k] != r["mapped"]]
        hits = sum(loss[r[k]] == best[t] for t, r in by_task.items())
        diff = sums["mapped"] - sums[k]
        if k != "mapped":
            require(
                diff == select["rules"]["pooled_tasks"][k]["all_eligible_sum_fs"],
                "late change",
            )
        full.append(
            [
                TITLE[k],
                len(changes),
                hits,
                ps(sums[k]),
                ps(Q(sums[k], 64)),
                saving(diff),
            ]
        )
    result["CensusRows"] = rows(full)
    result["PooledGain"] = ps(sums["mapped"] - sums["pooled"])
    result["BestLoss"] = ps(sum(best.values()))
    result["AboveZero"] = sum(v > 0 for v in best.values())
    changes = []
    for task, r in sorted(by_task.items()):
        if r["pooled"] == r["mapped"]:
            continue
        a, b = r["mapped"], r["pooled"]
        require(r["study"] == "selective", "unexpected switch")

        def name(j):
            return j.split("-")[1].title().replace("Csa", "CSA")

        changes.append(
            [
                task,
                name(a),
                name(b),
                ps(loss[a]),
                ps(loss[b]),
                saving(loss[a] - loss[b]),
            ]
        )
    result["SwitchRows"] = rows(changes)
    later = []
    rule = last["rules"]["all"]
    require(
        all(
            rule[k]["different_source"] == 0
            for k in ("agreement", "tail", "average", "scenarios")
        ),
        "primary ballot",
    )
    for k in (
        "scenarios",
        "alphabetical",
        "controls",
        "parent",
        "ticks",
        "direct",
        "area",
    ):
        case = rule[k]
        later.append(
            [
                TITLE[k],
                case["different_source"],
                case["minimax"],
                ps(Q(case["mean"]["sum_fs"], 37)),
                ps(case["max_fs"]),
                saving(case["reduction"]["sum_fs"]),
            ]
        )
    result["LaterRows"] = rows(later)
    result["LateWorst"] = ps(rule["scenarios"]["max_fs"])
    result["LateExcess"] = ps(rule["scenarios"]["excess_fs"])
    return result, timing, last


def searches(vals, timing, last):
    stats = load(COST + "report")
    unique = load(COST + "distinct")
    impact = load(COST + "impact")
    scores = load("consensus/ordering/thresholds")
    require(
        all(
            d["physical"] is d["approved"] is False
            for d in (stats, unique, impact, scores)
        ),
        "evidence status",
    )
    pairs = table(LATEST + "comparisons")
    final = last["pair_search"]
    require(
        len(pairs) == 1665
        and sum(int(r["reversal"]) for r in pairs) == 118
        and sum(int(r["tie"]) for r in pairs) == 46,
        "comparisons",
    )
    vals["PairCount"] = len(pairs)
    vals["Flips"] = final["all"]["all"]["reversals"]
    vals["TieCount"] = final["all"]["all"]["ties"]
    totals = {}
    columns = []

    def gap(r):
        return abs(int(r["delta_typical_fs"])) * int(r["reversal"])

    for method in ("scenarios", "margin", "simulation", "reference"):
        kept = [r for r in pairs if int(r[method])]
        s = final["all"][method]
        cost = stats["budget"]["6"][method]
        require(
            len(kept) == s["pairs"] == 111
            and sum(map(gap, kept)) == cost["total"]
            and cost["positive"] == s["reversals"],
            "penalty",
        )
        totals[method] = cost["total"]
        columns.append(
            [
                TITLE[method],
                cost["positive"],
                s["tasks_with_reversal"],
                s["above_50ps"],
                cost["layouts"],
                ps(cost["total"]),
                ps(cost["mean"]),
            ]
        )
        vals[TITLE[method] + "Hits"] = cost["positive"]
    vals["NominationRows"] = rows(columns)
    vals["PenaltyGain"] = ps(totals["scenarios"] - totals["margin"])
    vals["MinDelete"] = ps(min(stats["omit_family"].values()))
    vals["MaxDelete"] = ps(max(stats["omit_family"].values()))
    (large,) = [r for r in pairs if r["large_reversal"] == "1"]
    require(
        (large["task"], large["first"], large["second"]) == ("p3v0", "digits", "csa")
        and large["predicted_reversals"] == "0",
        "wrong illustration",
    )
    for method in ("digits", "csa"):
        circuit = timing["p3v0-" + method]
        vals[method.title() + "Map"] = ps(circuit["mapped_fs"])
        vals[method.title() + "Route"] = ps(max(int(circuit[c]) for c in TIMES[:2]))
    vals["FirstGap"] = ps(abs(int(large["delta_mapped_fs"])))
    vals["LastGap"] = ps(abs(int(large["delta_typical_fs"])))
    vals["MaxPenalty"] = ps(max(gap(r) for r in pairs if int(r["scenarios"])))
    match = final["joint"]["margin-scenarios"]
    vals["Shared"] = match["pairs"]
    vals["SharedHits"] = match["reversals"]
    cap = []
    for key, panel in unique["by_budget"].items():
        a, b = panel["scenarios"], panel["margin"]
        case = impact["distinct"][key]

        def compare(k, a=a, b=b):
            return f"{a[k]}/{b[k]}"

        require(
            case["nominal_fs"] == a["total_fs"] - b["total_fs"], "map budget mismatch"
        )
        cap.append(
            [
                key,
                compare("layouts"),
                compare("pairs"),
                compare("hits"),
                saving(case["nominal_fs"]),
                ps(case["tie_fs"], 6),
            ]
        )
    vals["CapRows"] = rows(cap)
    case = unique["by_budget"]["2"]
    vals["SmallPenalty"] = ps(
        case["margin"]["total_fs"] - case["scenarios"]["total_fs"]
    )
    vals["EqualS"] = ps(case["scenarios"]["total_fs"])
    vals["EqualM"] = ps(case["margin"]["total_fs"])
    vals["EarliestSmall"] = ps(impact["distinct"]["2"]["tie_fs"], 6)
    vals["EarliestFull"] = ps(stats["tie"], 6)
    require(load(COST + "tie")["radius_fs"] == stats["tie"], "tie proof")
    bars = []

    def pic(z):
        value = Q(z)
        return format(Decimal(value.numerator) / Decimal(value.denominator), ".3f")

    for r in [0, 1, 2, 5, 10, 25]:
        pair = stats["sample"][str(1000 * r)]
        a, b = map(Q, pair["shared"])
        bars.append(
            [
                r,
                r"\spanbar{"
                + pic((a + 1000000) / 10000)
                + "}{"
                + pic((b - a) / 10000)
                + "}",
                ps(a),
                ps(b),
            ]
        )
    vals["RangeRows"] = rows(bars)

    def boundary(t):
        operator = r"\geq" if t % 2 == 0 else ">"
        return (
            "$r" + operator + " " + ps(Q(t - t % 2, 4), 4).rstrip("0").rstrip(".") + "$"
        )

    output = []
    for key, title in (
        ("routed", "Routed only"),
        ("separate", "Separate"),
        ("persistent", "Persistent"),
    ):
        t = scores["models"][key]["summary"]
        output.append(
            [
                title,
                boundary(t["first_tie"]),
                boundary(t["first_negative"]),
                *["$[{},{}]$".format(*t["range_at_ps"][r]) for r in ("5", "10", "25")],
            ]
        )
    vals["CountRows"] = rows(output)


def uncertainty(vals):
    grouped = load("bounds/summary")["cohorts"]["combined"]
    repeated = load("bounds/permanent")["cohorts"]["combined"]
    lines = []
    ties = []
    for rule in ["arithmetic", "filter", "pooled"]:
        reset = grouped[rule]["models"]
        held = repeated[rule]
        require(
            reset["source"]["bounds_fs"]["0"] == held["bounds_fs"]["0"],
            "nominal period",
        )
        lines.append(
            [
                TITLE[rule],
                interval(reset["cell"]["bounds_fs"]["10"]),
                interval(reset["source"]["bounds_fs"]["10"]),
                interval(held["bounds_fs"]["10000"]),
            ]
        )
        ties.append(
            [
                TITLE[rule],
                ps(reset["cell"]["tie_radius_fs"], 6),
                ps(reset["source"]["tie_radius_fs"], 6),
                ps(held["tie_radius_fs"], 6),
                ps(reset["two_channels"]["tie_radius_fs"], 6),
            ]
        )
    vals["GroupRows"] = rows(lines)
    vals["RootsRows"] = rows(ties)


def generate():
    vals, timing, last = report()
    searches(vals, timing, last)
    uncertainty(vals)
    return "".join(
        "\\newcommand{\\" + k + "}{%\n" + str(v) + "}\n" for k, v in vals.items()
    ).encode("ascii")
