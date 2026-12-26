"""Score the registered tree change on unchanged decisions and common layouts."""

import argparse
import json
from collections import Counter
from fractions import Fraction
from statistics import median

from .. import choices, routes
from .. import measure as m
from ..program import MODES, canonical, need, sha
from . import audit, recipe

POLICIES = ("base", *MODES, "unit", "ideal")


INDEX_SHA256 = "ecdfb34328a7d025fc799c71a57daf974112b8839c00a5e6262182147b0cbf9f"


def read(forecast):
    need(sha(audit.INDEX) == INDEX_SHA256, "changed clock evidence")
    need(
        set(json.loads(audit.INDEX.read_bytes())) == set(recipe.GROUPS),
        "missing receipt",
    )
    jobs = {}
    for p in range(4):
        group = audit.read(p, forecast)
        need(not set(jobs).intersection(group["results"]), "duplicate job")
        jobs.update(group["results"])
    need(set(jobs) == set(forecast["screen"]), "changed population")
    return jobs


def summary(values):
    """Use whole femtoseconds for all inputs and allow a half-unit median."""
    a = [x for x in values if x is not None]
    return {
        "resolved": len(a),
        "unresolved": len(values) - len(a),
        "min_fs": min(a, default=None),
        "max_fs": max(a, default=None),
        "median_fs": median(a) if a else None,
        "median_abs_fs": median(map(abs, a)) if a else None,
        "beyond_50ps": sum(abs(x) > 50000 for x in a),
    }


def delta(x, y):
    return None if None in (x, y) else y - x


def shift_rows(forecast, before, after):
    """Pair by implementation before comparing clock regimes. Keep each side."""
    for key, meta in forecast["screen"].items():
        r = {"job": key, "p": meta["p"], "mask": meta["mask"], "map": meta["map"]}
        for condition in m.PHYSICAL:
            b, a = before[key][condition], after[key][condition]
            name = "_".join(condition)
            r[name + "_original_fs"] = b
            r[name + "_branch_fs"] = a
            r[name + "_delta_fs"] = delta(b, a)
        yield r


def strict(gap, t):
    return m.sign(gap, 0, t)


def align_pairs(old, new):
    """A strict flip needs two strict rankings. Preserve both tie kinds."""
    for x, y in zip(old, new, strict=True):
        fixed = (
            "task",
            "a",
            "b",
            "sample",
            "a_job",
            "b_job",
            "same_source",
            "same_map",
            "ticks_gap",
            "ideal_gap_fs",
        )
        need(all(x[k] == y[k] for k in fixed), "pair changed")
        b, a = x["routed_gap_fs"], y["routed_gap_fs"]
        yield {
            **{k: x[k] for k in fixed},
            "original_gap_fs": b,
            "branch_gap_fs": a,
            "gap_shift_fs": delta(b, a),
            "order": m.relation(strict(b, 0), strict(a, 0)),
            "order_50ps": m.relation(strict(b, 50000), strict(a, 50000)),
        }


def counts(rows, key):
    return dict(sorted(Counter(r[key] for r in rows).items()))


def summarize_pairs(rows):
    """Count label comparisons and diagnose repeated source pairs separately."""
    result = {}
    for group in ("all", "reference", "stress", "remainder", "unique_sources"):
        if group == "unique_sources":
            unique = {}
            for r in rows:
                a, b = r["a_job"], r["b_job"]
                if a == b:
                    continue
                key = (r["task"], *sorted((a, b)))
                if key in unique:
                    need(
                        all(unique[key][k] == r[k] for k in ("order", "order_50ps")),
                        "duplicate conflict",
                    )
                else:
                    unique[key] = r
            batch = list(unique.values())
        else:
            batch = [r for r in rows if group == "all" or r["sample"] == group]
        result[group] = {
            "pairs": len(batch),
            "order": counts(batch, "order"),
            "order_50ps": counts(batch, "order_50ps"),
            "same_source": sum(x["same_source"] for x in batch),
            "same_map": sum(x["same_map"] for x in batch),
        }
    return result


def by_group(forecast, role, periods, rows):
    """Never treat an unreturned program as a missing layout or vice versa."""
    for policy in POLICIES:
        group = [r for r in rows if r["policy"] == policy]
        for p in (*range(4), "all"):
            chosen = [r for r in group if p == "all" or int(r["task"][1]) == p]
            size = 32 if p == "all" else 8
            need(len(chosen) == size, "missing ballots")
            exact = []
            bounds = []
            for r in chosen:
                items = forecast["cohorts"][role][r["task"]]["available"]
                values = [periods[k][m.PRIMARY] for k in items.values()]
                status, gap = m.loss(r["period_fs"], values)
                need(
                    status == r["loss_status"] and m.percent(gap) == r["loss_pct"],
                    "regret",
                )
                if status == "exact":
                    exact.append(gap)
                elif status == "lower_bound":
                    bounds.append(gap)
            decisions = Counter(r["decision"] for r in chosen)
            wide = Counter(r["decision_50ps"] for r in chosen)
            yield {
                "policy": policy,
                "p": p,
                "tasks": size,
                "proposals": sum(r["included"] for r in chosen)
                if policy in MODES
                else None,
                "changed": sum(r["chosen"] != r["control"] for r in chosen),
                **{k: decisions[k] for k in ("gain", "loss", "tie", "unresolved")},
                **{k + "_50ps": wide[k] for k in ("gain", "loss", "tie")},
                "regret_exact": len(exact),
                "regret_bounded": len(bounds),
                "regret_unknown": size - len(exact) - len(bounds),
                "best_including_ties": exact.count(0),
                "mean_exact_pct": m.percent(sum(exact, Fraction()) / len(exact))
                if exact
                else None,
                "worst_exact_pct": m.percent(max(exact, default=None)),
                "mean_bound_pct": m.percent(sum(bounds, Fraction()) / len(bounds))
                if bounds
                else None,
            }


def compare_choices(before, after):
    for x, y in zip(before, after, strict=True):
        need(
            all(
                x[k] == y[k]
                for k in ("task", "policy", "control", "chosen", "ties", "included")
            ),
            "reselected",
        )
        a, b = x["control_minus_chosen_fs"], y["control_minus_chosen_fs"]
        yield {
            **{k: x[k] for k in ("task", "policy", "chosen", "control")},
            "original_saving_fs": a,
            "branch_saving_fs": b,
            "difference_fs": delta(a, b),
            "original_loss_status": x["loss_status"],
            "branch_loss_status": y["loss_status"],
            "original_loss_pct": x["loss_pct"],
            "branch_loss_pct": y["loss_pct"],
            "order": m.relation(strict(a, 0), strict(b, 0)),
            "order_50ps": m.relation(strict(a, 50000), strict(b, 50000)),
        }


def census(forecast, original, jobs, ledger):
    before = {k: m.views(r, "connected") for k, r in original.items()}
    after = {k: m.views(r, "literal") for k, r in jobs.items()}
    changes = m.changed_sources(forecast, jobs, after)
    ledger["changes"] = [{"interpretation": "branch", **x} for x in changes]
    shifts = list(shift_rows(forecast, before, after))
    ledger["shifts"] = shifts
    clocks = [
        s["clock"] for item in jobs.values() for s in item.get("sides", {}).values()
    ]
    result = {
        "qualified": sum(x[m.PRIMARY] is not None for x in after.values()),
        "exclusions": dict(
            sorted(Counter(flag for x in jobs.values() for flag in x["issues"]).items())
        ),
        "tools_failed": sum("error" in x for x in jobs.values()),
        "clocks": {
            "layouts": len(clocks),
            "fanout": counts(clocks, "root_fanout"),
            "max_fanout": counts(clocks, "max_fanout"),
        },
        "changed_sources": summary([r["routed_delta_fs"] for r in changes]),
        "regime_delta": {
            c + "_" + s: summary([r[c + "_" + s + "_delta_fs"] for r in shifts])
            for c, s in m.PHYSICAL
        },
        "series": {},
        "rank_changes": {},
    }
    for role in m.ROLES:
        result["series"][role] = m.summarize_one(
            forecast, "branch", role, after, ledger
        )
        comparisons = {}
        for condition in m.PHYSICAL:
            votes0, pairs0 = m.comparisons(forecast, role, before, condition)
            votes1, pairs1 = m.comparisons(forecast, role, after, condition)
            paired = list(align_pairs(pairs0, pairs1))
            comparisons["_".join(condition)] = summarize_pairs(paired)
            if condition != m.PRIMARY:
                continue
            ledger["paired"].extend({"run": role, **r} for r in paired)
            ledger["selection_shift"].extend(
                {"run": role, **r} for r in compare_choices(votes0, votes1)
            )
            for rule, periods, rows in (
                ("connected", before, votes0),
                ("branch", after, votes1),
            ):
                ledger["groups"].extend(
                    {"interpretation": rule, "run": role, **x}
                    for x in by_group(forecast, role, periods, rows)
                )
        result["rank_changes"][role] = comparisons
    return result


def replay(save=False):
    m.replay()
    forecast, original = m.acquire()
    jobs = read(forecast)
    ledger = {
        k: []
        for k in ("decisions", "pairs", "timing", "paired", "selection_shift", "groups")
    }
    result = {
        "schema": "sv-clock-pairing-1",
        "physical": False,
        "approved": False,
        "predictions": choices.PIN,
        "original": sha(routes.INDEX),
        "alternate": sha(audit.INDEX),
        "plan": recipe.PLAN,
        "jobs": len(jobs),
        **census(forecast, original, jobs, ledger),
    }
    records = {name + ".csv": m.encode(rows) for name, rows in ledger.items()}
    records["scores.json"] = canonical(result)
    if save:
        need(all(not (audit.ROOT / k).exists() for k in records), "existing scores")
        for name, b in records.items():
            with (audit.ROOT / name).open("xb") as f:
                f.write(b)
    need(
        all((audit.ROOT / k).read_bytes() == b for k, b in records.items()),
        "clock comparison changed",
    )
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    result = replay(cli.parse_args().record)
    for field in ("qualified", "exclusions", "clocks", "changed_sources"):
        print(field, result[field])
    print("period shifts", result["regime_delta"]["tt_both"])
    for role in m.ROLES:
        primary = result["series"][role]["tt_both"]
        print(role, primary["strategies"]["sparse"])
        print(role, "ideal", primary["pairs"]["all"]["ideal"])
        print(role, "clock comparisons", result["rank_changes"][role]["tt_both"]["all"])
