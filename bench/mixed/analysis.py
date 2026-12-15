"""Estimate per-lane thresholds and incremental rail integrals with explicit screens."""

from collections import defaultdict

from ..feedback import protocol
from ..model import require
from ..recording import worst_copy
from . import plan


def per_pair(data, arm, forecast, column):
    groups = [[(a, b, fault[column]) for a, b, fault in block] for block in data]
    winner = forecast["winner"]
    stats = protocol.compare(groups, dict(arm, winner=winner))
    stats["worst_copy"] = worst_copy(stats["thresholds_ps"], arm["lanes"], winner)
    if not forecast["passed"] or column != "miss":
        # A per-word boundary is a separate descriptive diagnostic. The registered
        # forecast is a target-bit choice and cannot win on the fallback endpoint.
        reason = "screened" if column == "miss" else "descriptive_only"
        for item in [*stats["copies"], stats["worst_copy"]]:
            item.update(order=reason, regret_ps=None)
        stats["status"] = reason
    return stats


def summarize(f, events):
    sweep = defaultdict(lambda: defaultdict(list))
    rail = defaultdict(dict)
    for row in events:
        kind, tag, rep, period = row["event"]
        outcome = row.pop("target_misses")
        row.pop("rail_minus_zero_pj")
        row["capture"] = outcome or None
        if kind == "sample":
            sweep[tag][period].append((*row["interval_ps"], outcome))
        if kind in ("first", "second", "idle"):
            require(
                row["rail_pj"] is not None
                and period == f["guard_ps"]
                and outcome["whole_state_correct"],
                "uncertain rail baseline",
            )
            rail[tag, rep][kind] = row["rail_pj"]
    results = {}
    for tag, arm in f["profile"]["arms"].items():
        points = [sweep[tag][p] for p in f["sweep_ps"]]
        require(
            all(len(block) == f["repeats"] for block in points), "unbalanced capture"
        )
        fixture = f["source"] == plan.EXAMPLE
        forecast = (
            {"winner": 0, "passed": True, "min_lead_fs": None, "min_clearance_fs": None}
            if fixture
            else f["exposure"]["screens"][tag]
        )
        stats = per_pair(points, arm, forecast, "miss")
        extra = per_pair(points, arm, forecast, "word_failures")
        energy = []
        if f["calibration"]["energy"] is not None:
            for rep in range(f["repeats"]):
                block = rail[tag, rep]
                require(
                    set(block) == {"idle", "first", "second"},
                    "incomplete paired rail record",
                )
                baseline = block["idle"]
                energy.append(
                    {
                        name: [block[k][0] - baseline[1], block[k][1] - baseline[0]]
                        for name, k in zip(
                            arm["methods"], ("first", "second"), strict=True
                        )
                    }
                )
        results[tag] = dict(
            stats,
            word_diagnostic=extra,
            methods=arm["methods"],
            basis="injected_fixture" if fixture else "declared_post_integration",
            forecast=arm["methods"][forecast["winner"]],
            screen=forecast,
            bit=arm["bit"],
            group=arm["group"],
            launch=arm["launch"],
            lanes=arm["lanes"],
            samples_with_collateral=sum(
                bool(r[2]["other_bit_or_function"]) for b in points for r in b
            ),
            two_copies_minus_clocked_idle_pj=energy or None,
        )
    return results
