"""Score frozen placement forecasts, then solve specified clock comparisons."""

import argparse
import json
from collections import Counter
from fractions import Fraction as Q
from itertools import product
from pathlib import Path

from bench.carrytile.orders import guards, replay, retiming
from manufacturing.records import digest, formatted, require

from ..bypass.design import write
from . import forecast as f
from . import stage

BASE = stage.HERE / "analysis"
RESULT = "outcomes.json"
FLOORS = (0, 1, 4)
LEVELS = ("arithmetic", "control", "targets", "word")
ARMS = ("common", "separate")


def observations(values):
    """The forecast is a conservative extreme over signs and bits, not a mean."""
    observed = {}
    endpoints = {}
    for mode, t, c in product(f.MODES, f.CORNERS, (0, 1)):
        rec = values[mode, t]
        p = rec["sums"]
        b = rec["bypass"]
        signed = [
            (p[l][u][c][e][i], l, u, e, i)
            for l, u, e, i in product(range(2), range(2), range(2), range(32))
        ]
        broadcast = [
            (b[mask][c][i], mask, i // 32, i % 32)
            for mask, i in product(range(4), range(64))
        ]
        require(len(signed) == len(broadcast) == 256, "directional counts")
        shortest = min(signed)
        longest = max(broadcast)
        name = f.key(mode, t, c)
        observed[name] = shortest[0] - longest[0]
        endpoints[name] = {
            "arithmetic_min": list(shortest),
            "bypass_max": list(longest),
        }
    return observed, endpoints


def loss(predictions, observed, depth):
    keys = [f.key(f"{base}-b{depth}", t, c) for base, t, c in f.SPACES]
    rows = {}
    for rule in f.RULES:
        pairs = [(Q(predictions[k][rule]), observed[k]) for k in keys]
        errors = [abs(a - b) for a, b in pairs]
        rows[rule] = {
            "mae_fs": str(f.mean(errors)),
            "worst_error_fs": str(max(errors)),
            "mistakes": {
                str(limit): sum((x >= limit) != (y >= limit) for x, y in pairs)
                for limit in (0, f.TARGET)
            },
        }
    return rows


def trial(lane_order, c, k, input_row, layout):
    """Match stored bits, arithmetic direction and the independent bypass view."""
    _, _, _, period, bits, a, q, _, _, stored, settings = input_row
    b = 2 * lane_order
    ids = bits[b : b + 2]
    mask = settings[lane_order] >> 4
    words = stored[b : b + 2]
    new = (a + q + 1 - c) & replay.MAX
    old = (a + q + c) & replay.MAX
    for l, idx in enumerate(ids):
        complement = int(not (settings[lane_order] & (4 << l)))
        require((words[l] ^ (255 if complement else 0)) == q, "decode")
        start = (old >> idx) & 1
        require(
            start
            == ((words[l] >> idx) & 1)
            == (c ^ int(idx < k))
            == (c ^ ((mask >> l) & 1))
            and start != ((new >> idx) & 1),
            "unobserved transition",
        )
        require(
            period[b + l] == layout["sums"][l][complement][c][start][idx],
            "wrong endpoint",
        )
    paths = layout["bypass"][mask][c]
    fast, slow = sorted(period[b : b + 2])
    return guards.Limits(
        fast,
        slow,
        layout["control_fs"],
        (paths[ids[0]], paths[32 + ids[1]]),
        (max(paths[:32]), max(paths[32:])),
        tuple(layout["taps"][c]),
    )


def population(pair, t):
    """Adapt the kit's logical lane labels in memory. No F delay data are loaded."""
    require(len(pair) == 2, "two orders")
    source = {
        (order + "-f8", t, u, c, l, i, e): pair[j]["sums"][l][u][c][e][i]
        for j, order in enumerate(replay.ORDERS)
        for u, c, l, i, e in product(range(2), range(2), range(2), range(32), range(2))
    }
    # Each candidate must identify the same target after the lane's complement
    # changes. The independent register reader rejects an unstable assignment.
    all_inputs = replay.rows(source, 8, t, "encode")
    totals = Counter()
    selected = []
    gaps = [0, 0]
    for row in all_inputs:
        n, seen, delta, p, bits, a, q, c, k, stored, settings = row
        totals["inputs"] += n
        totals["visible"] += n * int(seen)
        for j, v in enumerate(delta):
            gaps[j] += n * v
        if delta[0] * delta[1] >= 0:
            continue
        totals["opposite"] += n
        if not seen or min(map(abs, delta)) <= 50_000:
            continue
        totals["strict_visible"] += n
        arms = tuple(trial(j, c, k, row, layout) for j, layout in enumerate(pair))
        example = {
            "a": a,
            "q": q,
            "c": c,
            "k": k,
            "bits": bits,
            "stored": stored,
            "control": settings,
            "period_fs": p,
        }
        selected.append(guards.Test(arms, n, example))
    require(totals["inputs"] == replay.TOTAL, "wrong population")
    return selected, dict(totals), [str(Q(g, replay.TOTAL)) for g in gaps]


def solve(group):
    """Run the event sweep, direct pass inequalities and independent endpoint search."""
    data = [
        (
            x.mass,
            min(x.case["bits"]),
            [
                ((v.fast, v.control, max(v.targets), max(v.peaks), max(v.taps)), v.slow)
                for v in x.pair
            ],
        )
        for x in group
    ]
    answers = {}
    for arm in ARMS:
        prior = replay.TOTAL
        answers[arm] = {}
        for i, level in enumerate(LEVELS):
            same = arm == "common"
            n, points, ids = guards.solve(group, level, same)
            require(
                (n, list(points), ids) == retiming.recalc(data, i, same)
                and n <= prior
                and (same or answers["common"][level]["mass"] <= n),
                "contradictory optimizers",
            )
            prior = n
            proportions = Counter()
            for j in ids:
                case = group[j].case
                proportions[f"{case['c']}/{case['k']}"] += group[j].mass
            answers[arm][level] = {
                "mass": n,
                "fraction": str(Q(n, replay.TOTAL)),
                "requests_ps": list(points),
                "classes": dict(proportions),
                "components": len(ids),
                "first": group[ids[0]].case if ids else None,
            }
    return answers


def clock(values):
    rows = {}
    for depth, t in product(f.DEPTHS, f.CORNERS):
        pair = [values[f"{x}-b{depth}", t] for x in replay.ORDERS]
        selected, totals, gaps = population(pair, t)
        item = {"counts": totals, "mean_direct_minus_neural_fs": gaps, "floors": {}}
        prev = None
        for m in FLOORS:
            subset = [x for x in selected if min(x.case["bits"]) >= m]
            estimates = solve(subset)
            if prev is not None:
                require(
                    all(
                        estimates[a][k]["mass"] <= prev[a][k]["mass"]
                        for a, k in product(ARMS, LEVELS)
                    ),
                    "floor",
                )
            prev = estimates
            item["floors"][str(m)] = estimates
        rows[f"{depth}/{t}"] = item
    return rows


def verdict(observed, losses, schedules):
    improvement = {}
    counts = {}
    for order, t, c in f.SPACES:
        k = f.key(order, t, c)
        improvement[k] = (
            observed[f.key(order + "-b108", t, c)]
            - observed[f.key(order + "-b112", t, c)]
        )
    for d in f.DEPTHS:
        active = [observed[f.key(f"{o}-b{d}", t, c)] for o, t, c in f.SPACES]
        unchanged = 0
        empty = 0
        lower = 0
        for t, arm in product(f.CORNERS, ARMS):
            test = schedules[f"{d}/{t}"]["floors"]["0"][arm]
            mass = test["control"]["mass"]
            if mass == 0:
                empty += 1
            elif mass == test["word"]["mass"]:
                unchanged += 1
            else:
                lower += 1
        counts[str(d)] = {
            "minimum_fs": min(active),
            "nonnegative": sum(x >= 0 for x in active),
            "target": sum(x >= f.TARGET for x in active),
            "positive_unchanged": unchanged,
            "empty": empty,
            "reduced": lower,
            "higher_bit_typical": schedules[f"{d}/tt"]["floors"]["1"]["common"]["word"][
                "mass"
            ]
            >= replay.TOTAL // 512,
        }
    main = counts["108"]
    return {
        "paired_improvement_fs": improvement,
        "improved_pairs": sum(v > 0 for v in improvement.values()),
        "primary": min(improvement.values()) > 0 and main["target"] == 12,
        "nonnegative": main["nonnegative"] == 12,
        "linear_beats_transfer": Q(losses["108"]["linear"]["mae_fs"])
        < Q(losses["108"]["transfer"]["mae_fs"]),
        "coverage_prediction": main["positive_unchanged"] == 6
        and counts["112"]["reduced"] > 0,
        "higher_bit_prediction": main["higher_bit_typical"],
        "by_depth": counts,
    }


def study(table):
    forecasts = f.locked()
    observed, who = observations(table)
    losses = {str(d): loss(forecasts["predicted_fs"], observed, d) for d in f.DEPTHS}
    schedules = clock(table)
    verdicts = verdict(observed, losses, schedules)
    return {
        "schema": "sv-direct-outcomes-1",
        "decision": "HOLD",
        "physical": False,
        "approved": False,
        "measurements": 0,
        "evidence": "model_on_extracted_static_timing",
        "registration": digest(f.LOCK.read_bytes()),
        "population": replay.TOTAL,
        "clearance_fs": observed,
        "extrema": who,
        "errors": losses,
        "clocks": schedules,
        "verdict": verdicts,
    }


if __name__ == "__main__":
    from . import records

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path)
    args = cli.parse_args()
    raw = study(records.read())
    print(json.dumps(raw["verdict"], sort_keys=True))
    for k, row in raw["clocks"].items():
        print(
            k,
            *[
                [v[arm]["word"]["fraction"] for arm in ARMS]
                for v in row["floors"].values()
            ],
        )
    out = formatted(raw)
    if args.out:
        write(args.out, {RESULT: out})
    require(((args.out or BASE) / RESULT).read_bytes() == out, "changed score")
