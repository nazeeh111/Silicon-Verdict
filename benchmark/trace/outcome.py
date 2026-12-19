"""Score ordered pairs and choices on whole tasks, without pooling sampling arms."""

from collections import Counter
from fractions import Fraction as F
from itertools import combinations, product
from math import comb, lcm
from statistics import median

from manufacturing.records import require

from . import selector as s

ARMS = ("reference", "stress", "remainder")
DIMENSIONS = ("ticks", "depth", "period", "inverse_fpga", "area", "product", "fitted")
ENDPOINTS = ("left", "right", "cost")


def layout(t):
    return {
        "area": t["area_nm2"],
        "period": max(v["period_fs"] for v in t["timing"].values()),
        "hold": min(v["hold_fs"] for v in t["timing"].values()),
        "limits": sum(v["limits"] for v in t["timing"].values()),
        "unconstrained": sum(not v["constrained"] for v in t["timing"].values()),
        "markers": t["router_markers"],
        "antenna": t["antenna"],
        "clean": t["clean"],
    }


def measure(sample):
    x = {side: layout(t) for side, t in sample["layouts"].items()}
    for t in x.values():
        t["product"] = t["area"] * t["period"]
    require(min(t["product"] for t in x.values()) > 0, "invalid time product")
    cost = max(t["product"] for t in x.values())
    require(cost == s.cost(sample), "orientation product")
    return {"layouts": x, "cost": cost, "clean": all(t["clean"] for t in x.values())}


def pairs(x, y):
    require(set(x) == set(y), "pair keys")
    counts = Counter()
    for a, b in combinations(x, 2):
        left = x[a] - x[b]
        right = y[a] - y[b]
        if not left and not right:
            label = "tie_both"
        elif not left:
            label = "tie_first"
        elif not right:
            label = "tie_last"
        else:
            label = "opposite" if left * right < 0 else "same"
        counts[label] += 1
    return {
        k: counts[k] for k in ("opposite", "same", "tie_first", "tie_last", "tie_both")
    }


def historical(group, obs):
    """Primary cin-32 claim. Test the neural proposal against all method names."""
    names = group["decisions"]
    actual = {m: measure(obs["results"][m]) for m in sorted(obs["results"])}
    nn = names["neural"]["alias"]
    qualified = all(t["clean"] for t in actual.values())
    evidence = {}
    for side in ("left", "right"):
        side_table = {name: row["layouts"][side] for name, row in actual.items()}
        area = {name: row["area"] for name, row in side_table.items()}
        ai = area[nn]
        original = area["default"]
        evidence[side] = {
            "area_nm2": area,
            "area_saving_fraction": str(F(original - ai, original)),
            "smaller": [k for k, v in area.items() if v < ai],
            "tied": [k for k, v in area.items() if v == ai and k != nn],
            "vs_direct": ai < original,
            "unique": all(ai < area[names[k]["alias"]] for k in names if k != "neural"),
            "vs_fixed": all(
                ai < area[names[k]["alias"]]
                for k in (
                    "default",
                    "ripple",
                    "skip2",
                    "skip4",
                    "skip8",
                    "ks",
                    "brent",
                    "stagger",
                )
            ),
            "period_fs": {k: v["period"] for k, v in side_table.items()},
        }
    cost = {k: t["cost"] for k, t in actual.items()}
    winner = min(cost.values())
    return {
        "eligible": qualified,
        "distinct": len(actual),
        "program": nn,
        "layouts": evidence,
        "strict_transfer": qualified
        and all(v["vs_direct"] and v["unique"] for v in evidence.values()),
        "cost": cost,
        "best": [m for m, v in cost.items() if v == winner],
        "neural_regret": str(F(cost[nn], winner) - 1),
    }


def task(proposal, group, source, late):
    """No decision may be revised after acquiring the hidden physical views."""
    prior = source["results"]
    tested = late["results"]
    require(set(prior) == set(tested) == set(proposal["sources"]), "unequal programs")
    for k, sample in tested.items():
        require(
            prior[k]["ideal"] == sample["ideal"]
            and prior[k]["source"] == proposal["sources"][k] == sample["source"],
            "changed pre-route design",
        )
    # Set-valued diagnostics have canonical spellings even when the reports
    # arrive in another order. All choices come from the frozen proposal.
    actual = {m: measure(tested[m]) for m in sorted(tested)}
    c = {m: t["cost"] for m, t in actual.items()}
    low = min(c.values())
    off = [m for m, t in actual.items() if not t["clean"]]
    v = {"cost": c}
    for side in ("left", "right"):
        v[side] = {m: t["layouts"][side]["product"] for m, t in actual.items()}
    v["fitted"] = {k: F(s) for k, s in proposal["scores"].items()}
    for field in DIMENSIONS[:-1]:
        v[field] = {m: F(t[field]) for m, t in proposal["proxy"].items()}
    compare = {a + "/" + b: pairs(v[a], v[b]) for a in DIMENSIONS for b in ENDPOINTS}
    compare["left/right"] = pairs(v["left"], v["right"])
    decisions = {
        k: {
            "program": m,
            "cost": c[m],
            "excess": c[m] - low,
            "regret": str(F(c[m], low) - 1),
            "clean": actual[m]["clean"],
        }
        for k, m in proposal["choices"].items()
    }
    change = F(decisions["fitted"]["regret"]) - F(decisions["product"]["regret"])
    return {
        "arm": proposal["arm"],
        "family": group["operation"],
        "width": group["width"],
        "observations": actual,
        "flagged": off,
        "eligible": not off,
        "oracle": [k for k, x in c.items() if x == low],
        "comparisons": compare,
        "decisions": decisions,
        "change": str(change),
    }


def summary(cases):
    if not cases:
        return None
    sample = list(cases.values())
    decisions = {}
    for policy in sample[0]["decisions"]:
        records = [j["decisions"][policy] for j in sample]
        loss = [F(d["regret"]) for d in records]
        decisions[policy] = {
            "mean": str(s.mean(loss)),
            "median": str(median(loss)),
            "worst": str(max(loss)),
            "optimal": loss.count(0),
            "failed_checks": sum(not t["clean"] for t in records),
            "mean_excess_nm2_fs": str(s.mean(d["excess"] for d in records)),
        }
    diff = [F(r["change"]) for r in sample]
    counts = {}
    for k in sample[0]["comparisons"]:
        grouped = [r["comparisons"][k] for r in sample]
        group = {label: sum(v[label] for v in grouped) for label in grouped[0]}
        require(
            sum(group.values()) == sum(comb(len(x["observations"]), 2) for x in sample),
            "pair total",
        )
        counts[k] = group
    return {
        "tasks": sorted(cases),
        "size": len(sample),
        "policy": decisions,
        "pairs": counts,
        "mean_change": str(s.mean(diff)),
        "median_change": str(median(diff)),
        "improved": sum(v < 0 for v in diff),
        "worse": sum(v > 0 for v in diff),
        "tied": diff.count(0),
        "same_choice": sum(
            r["decisions"]["fitted"]["program"] == r["decisions"]["product"]["program"]
            for r in sample
        ),
    }


def uncertainty(cases):
    """Exact sampling distribution over this finite panel under the registered draw."""
    require(len(cases) == 24, "panel")
    changes = {k: F(row["change"]) for k, row in cases.items()}
    denominator = lcm(*(x.denominator for x in changes.values()))
    scaled = {k: int(x * denominator) for k, x in changes.items()}
    groups = sorted({item["family"] for item in cases.values()})
    require(len(groups) == 6, "six operations")
    options = []
    for name in groups:
        panel = [k for k, v in cases.items() if v["family"] == name]
        require(
            len(panel) == 4 and sum(cases[k]["arm"] == "reference" for k in panel) == 2,
            "two of four",
        )
        options.append([scaled[a] + scaled[b] for a, b in combinations(panel, 2)])
    distribution = sorted(sum(parts) for parts in product(*options))
    n = len(distribution)
    observed = sum(scaled[k] for k, d in cases.items() if d["arm"] == "reference")
    unit = 12 * denominator
    require(
        n == 46656
        and observed in distribution
        and F(sum(distribution), unit * n) == s.mean(changes.values()),
        "sampling check",
    )
    select = {
        "min": 0,
        "p025": (n + 39) // 40 - 1,
        "p975": (39 * n + 39) // 40 - 1,
        "max": n - 1,
    }
    return {
        "samples": n,
        "observed": str(F(observed, unit)),
        "better": sum(t < 0 for t in distribution),
        "worse": sum(t > 0 for t in distribution),
        "same": distribution.count(0),
        "below_observed": sum(t < observed for t in distribution),
        "at_observed": distribution.count(observed),
        "all_eligible": all(k["eligible"] for k in cases.values()),
        **{k: str(F(distribution[i], unit)) for k, i in select.items()},
    }


def outcomes(board, records, forecast, late):
    require(set(late) == set(forecast["tasks"]) and len(late) == 24, "missing test")
    groups = board["tasks"]
    cases = {
        k: task(forecast["tasks"][k], groups[k], records[k], trial)
        for k, trial in late.items()
    }
    arms = {}
    for label, size in zip(ARMS, (12, 6, 6), strict=True):
        cohort = {k: t for k, t in cases.items() if t["arm"] == label}
        require(len(cohort) == size, "incorrect arm size")
        accepted = {k: t for k, t in cohort.items() if t["eligible"]}
        arms[label] = {
            "all": summary(cohort),
            "eligible": summary(accepted),
            "complete": set(cohort) == set(accepted),
        }
    u = uncertainty(cases)
    require(
        u["observed"] == arms["reference"]["all"]["mean_change"], "estimand disagrees"
    )
    return {
        "schema": "sv-trace-outcomes-1",
        "physical": False,
        "approved": False,
        "prior_selected": historical(groups["cin-32"], records["cin-32"]),
        "cases": cases,
        "arms": arms,
        "uncertainty": u,
    }
