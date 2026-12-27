"""Counterbalance the three frozen preload choices on a single device and condition.

Both arithmetic implementations are read together. The timing observations are
conditional on a validated acquisition. They describe endpoint readout, without
identifying a transistor delay or the underlying failure mechanism.
"""

from collections import Counter, defaultdict
from itertools import combinations

from bench.model import digest, require

from . import protocol as p
from .targets import check, stimulus

SETTING = "original_coupled_applied"
POLICIES = stimulus.POLICIES
PAIRS = tuple(combinations(POLICIES, 2))


def identify(label):
    """Branch and preload labels are distinct from the two lane names."""
    if label in p.BRANCHES:
        return "original", label
    policy, sep, arm = label.partition(".")
    require(
        sep == "." and policy in (*POLICIES[1:], *p.PRELOADS) and arm in p.BRANCHES,
        "unregistered branch",
    )
    return policy, arm


def key(policy, branch):
    return branch if policy == "original" else policy + "." + branch


def schedule(cfg, active, policies=POLICIES):
    """Adjacent preloads, matched within repetition and nominal period.

    Reverse the run order within each pair of consecutive repetitions.
    Rotate the starting position after each pair.
    """
    require(policies in (POLICIES, p.PRELOADS), "unregistered preloads")
    ref = cfg["calibration"]["reference_ps"]
    yield ["before", None, None, 0, ref]
    controls = [(i, key(s, b)) for i in active for b in p.BRANCHES for s in policies]
    for i, command in controls:
        yield ["guard", i, command, 0, cfg["guard_ps"]]
    for rep in range(cfg["repeats"]):
        blocks = [(i, t) for i in active for t in cfg["sweep_ps"]]

        def shuffle(value, rep=rep):
            return digest(p.canonical([cfg["seed"], rep, value]))

        for i, t in sorted(blocks, key=shuffle):
            for branch in sorted(
                p.BRANCHES, key=lambda b, i=i, t=t, f=shuffle: f((i, t, b))
            ):
                order = sorted(
                    policies,
                    key=lambda s, i=i, t=t, b=branch: digest(
                        p.canonical(["preload", cfg["seed"], i, t, b, s])
                    ),
                )
                pos = (rep // 2) % len(policies)
                order = order[pos:] + order[:pos]
                if rep % 2:
                    order.reverse()
                for policy in order:
                    yield ["sample", i, key(policy, branch), rep, t]
    for i, command in reversed(controls):
        yield ["guard", i, command, 1, cfg["guard_ps"]]
    yield ["after", None, None, 0, ref]


def forecasts(plan):
    """Mark aliases separately for each recorded lane mask, including ties."""
    predictions = {}
    programs = {}
    stimulus.frozen.cache_clear()
    for name, row in plan["predictions"]["cases"].items():
        i = int(name)
        variants = {}
        for policy in POLICIES:
            a, q = stimulus.operands(i, policy)
            total = (a + q + 1 - row["carry"]) % 2**32
            targets = {}
            for lane in row["lanes"]:
                bits = lane["target_bits"]
                changed = [j for j in bits if ((q ^ total) >> j) & 1]
                targets[lane["method"]] = {
                    "visible": changed,
                    "unchanged": [j for j in bits if j not in changed],
                    "all_visible": len(bits) == len(changed) if bits else None,
                }
            variants[policy] = {
                "a": a,
                "q": q,
                "sum": total,
                "changed_mask": q ^ total,
                "targets": targets,
            }
            for index in p.controls(i).values():
                require(
                    stimulus.operands(index, policy) == (a, q), "mismatched controls"
                )
                text = "".join(s.encode() for s in stimulus.program(index, policy))
                programs[f"{policy}.{index}"] = digest(text.encode("ascii"))
        require(len({x["sum"] for x in variants.values()}) == 1, "inconsistent sum")
        predictions[name] = variants
    return {
        **plan,
        "schema": "sv-tile-paired-pretest-1",
        "comparison": {
            "policies": list(POLICIES),
            "frozen_inputs": stimulus.FROZEN,
            "selection_sha256": check.WORDS,
            "byte_sha256": check.BYTE,
            "cases": predictions,
            "target": "same named bit set, observed correctness on each preload",
            "sign": "later policy minus earlier in listed order",
        },
        "procedure": programs,
    }


def difference(later, earlier):
    """Bounds for later minus earlier. None at an end means no finite bound."""
    if later is None or earlier is None:
        return None
    return [
        None if later[0] is None or earlier[1] is None else later[0] - earlier[1],
        None if later[1] is None or earlier[0] is None else later[1] - earlier[0],
    ]


def direction(span):
    if span is not None:
        if span[0] is not None and span[0] > 0:
            return 1
        if span[1] is not None and span[1] < 0:
            return -1
    return None


def compare_endpoints(left, right):
    bounds = {}
    for method in left["methods"]:
        before = left["methods"][method]["bracket_ps"]
        after = right["methods"][method]["bracket_ps"]
        shift = difference(after, before)
        bounds[method] = {"shift_ps": shift, "sign": direction(shift)}
    gap = difference(right["first_minus_second_ps"], left["first_minus_second_ps"])
    a, b = left["observed_order"], right["observed_order"]
    return {
        "methods": bounds,
        "gap_change_ps": gap,
        "gap_change_sign": direction(gap),
        "order_changed": a != b if a is not None and b is not None else None,
    }


def rail_shift(left, right):
    require((left is None) == (right is None), "unpaired instrumentation")
    if left is None:
        return None
    require(left["rail"] == right["rail"], "different rails")
    items = []
    for a, b in zip(left["levels"], right["levels"], strict=True):
        require(
            (a["request_ps"], a["pairs"]) == (b["request_ps"], b["pairs"]),
            "different energy levels",
        )
        items.append(
            {
                "request_ps": a["request_ps"],
                "matched_blocks": a["pairs"],
                "mean_shift_pj": b["mean_active_minus_held_pj"]
                - a["mean_active_minus_held_pj"],
                "instrument_interval_pj": difference(
                    b["instrument_interval_pj"], a["instrument_interval_pj"]
                ),
            }
        )
    return {"rail": left["rail"], "lane_attribution": False, "levels": items}


def matched_readings(before, after):
    """Count paired discrepancies, including failures at the same setting."""

    def pairs(rows):
        lookup = {(r["event"][3], r["event"][4]): r for r in rows}
        require(len(rows) == len(lookup), "duplicate reading")
        return lookup

    old, new = pairs(before), pairs(after)
    require(old.keys() == new.keys(), "unmatched repetition or period")
    results = defaultdict(Counter)
    for point, left in old.items():
        right = new[point]
        for lane in (0, 1):
            a, b = (s["target_failed"][lane] for s in (left, right))
            outcomes = results[lane]
            if a is None or b is None:
                require(a is b is None, "changed target availability")
                outcomes["missing"] += 1
            else:
                outcomes[
                    ["pass_pass", "pass_fail", "fail_pass", "fail_fail"][
                        int(a) * 2 + int(b)
                    ]
                ] += 1
    return [dict(results[j]) for j in (0, 1)]


def summarize(plan, rows):
    from .analysis import groups_report

    cfg = plan["config"]
    forecasts_by_case = plan["comparison"]["cases"]
    require(
        plan["schema"] == "sv-tile-paired-pretest-1"
        and cfg["preload_comparison"] == SETTING,
        "unexpected plan for comparison",
    )
    require(
        plan["events"] == list(schedule(cfg, p.select(cfg["sample_count"]))),
        "matched order",
    )
    by_variant = {k: defaultdict(list) for k in POLICIES}
    refs = {k: Counter() for k in POLICIES}
    for row in rows:
        kind, index, label, _, _ = row["event"]
        if kind != "sample":
            continue
        policy, arm = identify(label)
        by_variant[policy][index, arm].append(row)
        refs[policy][f"{row['reference']:04X}"] += 1
    outcomes = {}
    counts = {}
    for policy in POLICIES:
        outcomes[policy], counts[policy] = groups_report(
            cfg, plan["predictions"], by_variant[policy]
        )
    contrasts = {}
    for earlier, later in PAIRS:
        by_case = {}
        for k, variant in forecasts_by_case.items():
            item = plan["predictions"]["cases"][k]
            x, y = outcomes[earlier][k], outcomes[later][k]
            require(
                x["methods"] == y["methods"] == item["methods"], "method order changed"
            )
            same = all(variant[earlier][t] == variant[later][t] for t in ("a", "q"))
            exposure = [
                variant[name]["targets"][method]["all_visible"]
                for method in item["methods"]
                for name in (earlier, later)
            ]
            sensitivity = (
                "missing"
                if None in exposure
                else "fully_exposed"
                if all(exposure)
                else "retention_alias"
            )
            by_case[k] = {
                "arm": item["arm"],
                "same_operands": same,
                "retention_check": sensitivity,
                "endpoints": {
                    point: compare_endpoints(
                        x["endpoints"][point], y["endpoints"][point]
                    )
                    for point in ("selected", "word", "bypass")
                },
                "selected_by_lane": matched_readings(
                    by_variant[earlier][int(k), "addition"],
                    by_variant[later][int(k), "addition"],
                ),
                "rail": {
                    branch: rail_shift(x["rail"][branch], y["rail"][branch])
                    for branch in ("addition", "bypass")
                },
            }
        contrasts[later + "_minus_" + earlier] = by_case
    return {
        "schema": "sv-tile-paired-analysis-1",
        "decision": "HOLD",
        "approved": False,
        "source": cfg["source"],
        "device_verified": False,
        "physical_claim": False,
        "layout": cfg["layout"],
        "chip": cfg["device_id"],
        "condition": cfg["condition_id"],
        "pretest": digest(p.canonical(plan)),
        "events": len(rows),
        "counts": counts,
        "policies": outcomes,
        "contrasts": contrasts,
        "reference_bitmaps": {k: dict(x) for k, x in refs.items()},
        "notes": [
            "Estimates are for logical readback under one monotone threshold per endpoint.",
            "An unchanged selected bit cannot distinguish a retained value from a correct write.",
            "Open bounds, timing contradictions and ties cannot establish a direction.",
            "Each rail shift is a difference of two whole-instrument contrasts.",
            "All repeats and all policies share one device and condition.",
        ],
    }
