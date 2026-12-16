"""Four-way loss for a frozen choice on simultaneous two-copy readout."""

from collections import defaultdict

from firmware import fourway as fw

from ..feedback import protocol
from ..model import require
from . import catalog, plan


def regret(bounds, pick):
    # All alternatives, excluding the chosen arm itself. Choosing the best
    # arm in a tied or overlapping comparison must allow zero loss.
    if not all(z is not None for z in bounds.values()):
        return None
    lo, hi = bounds[pick]
    competitors = [z for name, z in bounds.items() if name != pick]
    return [
        max(0, lo - min(x[1] for x in competitors)),
        max(0, hi - min(x[0] for x in competitors)),
    ]


def assess(mode, by_level, endpoint, forecast):
    groups = [[(a, b, r[endpoint]) for a, b, r in block] for block in by_level]
    lanes = {j: protocol.bracket(groups, j) for j in range(6, 14)}
    estimates = {}
    for j, name in enumerate(catalog.NAMES):
        left, right = [lanes[k + 6] for k, c in enumerate(fw.POSITIONS[mode]) if c == j]
        estimates[name] = (
            [max(left[k], right[k]) for k in (1, 2)]
            if left[0] == right[0] == "bracketed"
            else None
        )
    pick = forecast["pick"]
    bounds = regret(estimates, pick) if forecast["passed"] else None
    if not forecast["passed"]:
        status = "screened"
    elif bounds is None:
        status = "unresolved"
    elif bounds[0] > 0:
        status = "reverses"
    elif bounds[1] == 0 and estimates[pick][1] < min(
        lo for k, (lo, _) in estimates.items() if k != pick
    ):
        status = "agrees"
    else:
        status = "overlap"
    return {
        "forecast": forecast,
        "status": status,
        "regret_ps": bounds,
        "lanes": {str(k): v for k, v in lanes.items()},
        "method_ps": estimates,
        "by_level": [
            {
                "repeats": len(group),
                "earliest_ps": min(x for x, _, _ in group),
                "latest_ps": max(y for _, y, _ in group),
                "failures": {str(j): sum(j in v for _, _, v in group) for j in lanes},
            }
            for group in groups
        ],
    }


def summarize(f, events):
    results = {}
    samples = defaultdict(lambda: defaultdict(list))
    rail = defaultdict(dict)
    for entry in events:
        kind, key, rep, level = entry["event"]
        spot = entry.pop("target_misses")
        entry.pop("rail_minus_zero_pj")
        entry["observation"] = spot
        if kind == "sample":
            samples[key][level].append((*entry["interval_ps"], spot))
        if kind in (*catalog.NAMES, "idle"):
            require(
                entry["rail_pj"] is not None
                and not spot["byte"]
                and kind not in rail[key, rep],
                "invalid energy contrast",
            )
            rail[key, rep][kind] = entry["rail_pj"]
    for tag, arm in f["profile"]["arms"].items():
        blocks = [samples[tag][p] for p in f["sweep_ps"]]
        require(all(len(b) == f["repeats"] for b in blocks), "missing repeats")
        entry = {
            "bit_index": arm["bit"],
            "group": arm["group"],
            "collateral_samples": sum(
                bool(e["collateral"]) for b in blocks for _, _, e in b
            ),
        }
        for column in plan.ENDPOINTS:
            profile = (
                {"pick": "binary", "passed": True, "basis": "injected_fixture"}
                if f["source"] == plan.EXAMPLE
                else f["exposure"]["screens"][tag][column]
            )
            entry[column] = assess(f["layout"], blocks, column, profile)
        energy = []
        if f["calibration"]["energy"] is not None:
            for n in range(f["repeats"]):
                batch = rail[tag, n]
                require(set(batch) == {"idle", *catalog.NAMES}, "rail coverage")
                x, y = batch["idle"]
                energy.append(
                    {k: [batch[k][0] - y, batch[k][1] - x] for k in catalog.NAMES}
                )
        entry["two_copies_minus_idle_pj"] = energy or None
        results[tag] = entry
    return results
