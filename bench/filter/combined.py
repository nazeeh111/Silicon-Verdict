"""Reconcile both stages and score actual selective choices against the complete panel."""

import argparse
import json
from decimal import Decimal as D
from decimal import localcontext
from fractions import Fraction as Q

import defer
import design as d
import evaluate as e
import freeze
import selected
import smooth
import verify

SUMMARY = d.HERE / "smoothing-results.json"
HISTORIES = d.HERE / "smoothing-paths.json.z"


def priorities(metric, original):
    """Apply the signed-filter coefficients as published. No new fit."""
    learned = list(map(D, original["coefficients"]))
    settings = {"seed_order": original["seed_order"], "panels": {}}
    with localcontext() as ctx:
        ctx.prec = 48
        for task, row in metric.items():
            scores = {}
            for design in d.METHODS:
                x = freeze.feature(row, design)
                scores[design] = x[0] + sum(
                    a * b for a, b in zip(learned, x, strict=True)
                )
            order = sorted(d.METHODS, key=scores.get)
            settings["panels"][task] = {
                "order": {
                    "direct": list(d.METHODS),
                    "fold": ["Fold", "Direct", "Delta", "Butterfly"],
                    "lut": sorted(d.METHODS, key=lambda m, r=row: r[m]["lut"]),
                    "depth": sorted(d.METHODS, key=lambda m, r=row: r[m]["depth"]),
                    "residual": order,
                    "residual_seed": order,
                },
                "log_ratio": {k: format(v, ".20f") for k, v in scores.items()},
            }
    return settings


def reconcile(decisions, before, after, metadata):
    need = d.need
    deferred = {
        f"{name}-{m}-{s}"
        for name, r in decisions["tasks"].items()
        for m, s in r["unrouted"]
    }
    need(
        deferred == set(after) and not set(after) & set(before),
        "the two stages overlap or omit a job",
    )
    need(
        len(before) == decisions["selective_jobs"]
        and len(after) == decisions["deferred_jobs"],
        "job counts",
    )
    all_data = before | after
    need(len(all_data) == 72, "not a full panel")
    costs = freeze.prices(smooth.cases(), all_data, metadata)
    raw = {}
    for task, r in costs.items():
        raw[task] = {}
        for m, prices in r.items():
            raw[task][m] = {}
            for seed, expected in zip(d.SEEDS, prices, strict=True):
                entry = all_data[f"{task}-{m}-{seed}"]
                value = verify.inspect(entry)
                need(expected == value, "period discrepancy")
                raw[task][m][seed] = value
    return costs, raw


def build(reference=False):
    stops, observed, graphs = selected.load()
    need = d.need
    need(
        d.sha((d.HERE / "stops.json").read_bytes()) == defer.SHA
        and d.sha(freeze.CHOICES.read_bytes()) == e.PIN,
        "selection drift",
    )
    metric = smooth.verify(graphs, reference)
    late = freeze.read(defer.AUDIT)
    prices, raw = reconcile(stops, observed, late, metric)
    orders = priorities(metric, verify.read("orders.json"))
    histories = []
    rows = {}
    details = {}
    for name, costs in prices.items():
        decision = stops["tasks"][name]
        worst = {m: max(v) for m, v in costs.items()}
        winner = decision["design"]
        achieved = worst[winner] / min(worst.values()) - 1
        need(Q(decision["period"]) == worst[winner], "selected objective")
        q = Q(1_000_000 + selected.LIMIT, 1_000_000)
        lower = {
            m: max(v for k, v in raw[name][m].items() if f"{name}-{m}-{k}" in observed)
            for m in d.METHODS
        }
        certified = worst[winner] / min(lower.values()) - 1
        need(0 <= achieved <= certified <= q - 1, "failed stopping bound")
        for k in e.LIMITS:
            for method in e.POLICIES:
                record = e.simulate(costs, name, orders, method, k)
                verify.verify_path(record, orders, raw)
                histories.append(record)
                rows[name, method, k] = record
        active = rows[name, "racing", 20100]
        need(
            winner == active["selected"]
            and [a[:2] for a in decision["jobs"]]
            == [a[:2] for a in active["transcript"]],
            "selective policy was not followed",
        )
        consulted = len(decision["jobs"])
        details[name] = {
            "period_ps": {m: str(v) for m, v in worst.items()},
            "selected": winner,
            "selected_jobs": consulted,
            "audit_jobs": 12 - consulted,
            "above_hindsight": consulted - 6,
            "achieved_excess": str(achieved),
            "certified_excess": str(certified),
            "exact_winners": [m for m in d.METHODS if worst[m] == min(worst.values())],
            "earlier_model": orders["panels"][name]["order"]["residual"][0],
        }
    panel = verify.recount(selected.tasks(), rows, metric, raw)
    for budget in e.LIMITS:
        grouped = {
            method: [rows[name, method, budget] for name in selected.tasks()]
            for method in e.POLICIES
        }
        verify.same(e.compare(grouped), panel[str(budget)])
    summary = {
        "map_features": metric,
        "replayed_priorities": orders,
        "tasks": details,
        "conditional_limit_ppm": 20100,
        "procedure": smooth.PROTOCOL,
        "selective_commit": defer.STOP,
        "selected_sha256": defer.SHA,
        "audit_sha256": d.sha(defer.AUDIT.read_bytes()),
        "selection_jobs": len(observed),
        "audit_jobs": len(late),
        "selection_ms": sum(v["elapsed_ms"] for v in observed.values()),
        "audit_ms": sum(v["elapsed_ms"] for v in late.values()),
        "hardware_runs": 0,
        "target_violations": sum(
            Q(item["achieved_excess"]) > Q(201, 10000) for item in details.values()
        ),
        "all_paths_from_sample_registers_by_name": all(
            r["start"].startswith("samples_") for r in (observed | late).values()
        ),
        "replay": panel,
        "transcripts_sha256": d.sha(d.encode(histories)),
    }
    return summary, histories


if __name__ == "__main__":
    cmd = argparse.ArgumentParser(description=__doc__)
    cmd.add_argument("--first", action="store_true")
    cmd.add_argument("--reference", action="store_true")
    opt = cmd.parse_args()
    summary, histories = build(opt.reference)
    freeze.put(SUMMARY, d.encode(summary), opt.first)
    freeze.package(HISTORIES, histories, opt.first)
    print("All 72 receipts matched. Violations", summary["target_violations"])
    for task, x in summary["tasks"].items():
        print(
            task,
            x["selected"],
            "exact",
            x["exact_winners"],
            "achieved",
            x["achieved_excess"],
            "bound",
            x["certified_excess"],
            "earlier model",
            x["earlier_model"],
        )
    for level in e.LIMITS:
        print(level, {k: v["jobs"] for k, v in summary["replay"][str(level)].items()})
    print(json.dumps(summary["replay"]["proxies"], sort_keys=True))
    print(summary["selection_ms"], summary["audit_ms"])
