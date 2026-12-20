"""Evaluate the original one-tile forecasts, then the separate exploratory position model."""

import argparse
from collections import Counter
from fractions import Fraction
from itertools import pairwise

from asic.carryjoint.trials import put
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, formatted, require

from . import audit, minimax, stage, vertices
from .analysis import PAIRS

SENSITIVITY = 25000
RULE = "9edd8731e3a46d917e21d3a1b1929461910750f51cfa48773ac81d1981fd0995"


def decision(scores):
    lo = min(scores.values())
    high = max(scores.values())
    return {
        "period_fs": scores,
        "winners": sorted(k for k, v in scores.items() if v == lo),
        "regret_fs": {k: v - lo for k, v in scores.items()},
        "resolved": high - lo > 2 * SENSITIVITY,
    }


def view(methods, frame, sign, stats):
    ar, by = [frame[k][sign] for k in ("arithmetic", "bypass")]
    for rows in (ar, by):
        require(
            [r["end"] for r in rows] == [*range(64), *range(106, 122)],
            "missing result or reference",
        )
        require(
            all(type(r["period_fs"]) is int and r["period_fs"] > 0 for r in rows),
            "period",
        )
    require(ar[64:] == by[64:], "different references")
    ref = [r["period_fs"] for r in ar[64:]]
    steps = [b - a for a, b in pairwise(ref)]
    stats["views"] += 1
    stats["increasing"] += int(min(steps) > 0)
    stats["adjacent"] += len(steps)
    stats["nonincreasing"] += sum(v <= 0 for v in steps)
    block = {
        "first_fs": ref[0],
        "last_fs": ref[-1],
        "min_step_fs": min(steps),
        "control_fs": frame["unrestricted"]["control_fs"],
    }
    for kind, rows in (("arithmetic", ar), ("bypass", by)):
        costs = {}
        for i, m in enumerate(methods):
            result = rows[32 * i : 32 * (i + 1)]
            peak = max(r["period_fs"] for r in result)
            margin = min(peak - ref[0], ref[-1] - peak)
            costs[m] = {
                "peak_fs": peak,
                "peak_bits": [r["end"] % 32 for r in result if r["period_fs"] == peak],
                "margin_fs": margin,
                "within": ref[0] <= peak <= ref[-1],
                "resolved": margin > 2 * SENSITIVITY,
            }
            stats[kind + "_maxima"] += 1
            stats[kind + "_bracketed"] += int(costs[m]["within"])
            stats[kind + "_clear"] += int(costs[m]["resolved"])
        block[kind] = costs
    return block


def exchange(a, b, rows):
    # The differences have the SAME sign convention even after lane exchange.
    raw = [rows[i, j][a] - rows[i, j][b] for i, j in ((a, b), (b, a))]

    def loss(x, y):
        return 0 if x * y > 0 else abs(y)

    return {
        "methods": [a, b],
        "primary_fs": raw[0],
        "exchange_fs": raw[1],
        "strict": 0 not in raw,
        "reversal": raw[0] * raw[1] < 0,
        "resolved": min(map(abs, raw)) > 2 * SENSITIVITY,
        "primary_to_exchange_loss_fs": None if raw[0] == 0 else loss(*raw),
        "exchange_to_primary_loss_fs": None if raw[1] == 0 else loss(*raw[::-1]),
    }


def cycle(rows):
    # Representative edges use the midpoint of the two paired observations.
    # Ties cannot close a strict cycle.
    return all(x > 0 for x in rows) or all(x < 0 for x in rows)


def evaluate(areas, tables):
    require(
        digest((stage.HERE / "position-model.md").read_bytes()) == RULE,
        "different exploratory rule",
    )
    stats = Counter()
    for key in [
        "arithmetic_clear",
        "bypass_clear",
        "arithmetic_bracketed",
        "bypass_bracketed",
        "nonincreasing",
        "changes",
        "resolved_changes",
        "ties",
        "mean_cycles",
        "position_fits",
        "skip8_wins",
        "skip8_trials",
    ]:
        stats[key] = 0
    summaries = {}
    views = {}
    for m in stage.MODES:
        doc = audit.document(m)
        methods = doc["methods"]
        item = {
            "methods": methods,
            "area_mapped_um2": areas[m],
            "electrical_exclusion": doc["electrical_exception"],
            "corners": {},
        }
        for c in CORNERS:
            frame = tables[m][c]
            ctrl = frame["unrestricted"]
            require(
                ctrl["setup_slack_fs"] > 0
                and ctrl["hold_slack_fs"] > 0
                and ctrl["rest"] == 142
                and not ctrl["fanout_violations"],
                "unrestricted check",
            )
            both = {s: view(methods, frame, s, stats) for s in ("rise", "fall")}
            costs = {
                k: max(sign["arithmetic"][k]["peak_fs"] for sign in both.values())
                for k in methods
            }
            outcome = decision(costs)
            item["corners"][c] = {
                "scores": outcome,
                "views": both,
                "source": digest(formatted(frame)),
            }
            views.setdefault(c, {})[tuple(methods)] = costs
            if "skip8" in costs:
                stats["skip8_trials"] += 1
                stats["skip8_wins"] += int(outcome["winners"] == ["skip8"])
        summaries[m] = item
    results = {}
    for c, rows in views.items():
        pairs = [exchange(a, b, rows) for a, b in minimax.EDGES]
        for r in pairs:
            stats["changes"] += int(r["reversal"])
            stats["resolved_changes"] += int(r["reversal"] and r["resolved"])
            stats["ties"] += int(not r["strict"])
        regression = minimax.fit(rows)
        z = vertices.verify(rows, regression)
        require(z == Fraction(regression["minimum_fs"]), "different offset estimate")
        stats["position_fits"] += int(z <= SENSITIVITY)
        order = [1, 1, -1]
        cycles = {
            k: cycle([sign * r[k] for r, sign in zip(pairs, order, strict=True)])
            for k in ("primary_fs", "exchange_fs")
        }
        cycles["mean"] = cycle(
            [
                sign * (r["primary_fs"] + r["exchange_fs"])
                for r, sign in zip(pairs, order, strict=True)
            ]
        )
        stats["mean_cycles"] += int(cycles["mean"])
        results[c] = {"contrasts": pairs, "cycle": cycles, "position": regression}
        print(
            c,
            [(p["primary_fs"], p["exchange_fs"]) for p in pairs],
            "error per score",
            str(z),
            "fs",
            flush=True,
        )
    require(
        stats["views"] == 36
        and stats["adjacent"] == 540
        and stats["arithmetic_maxima"] == stats["bypass_maxima"] == 72
        and stats["skip8_trials"] == 12,
        "incomplete population",
    )
    tests = {
        "ordinary_block_checks": all(
            not item["electrical_exclusion"] for item in summaries.values()
        ),
        "skip8_always_first": stats["skip8_wins"] == stats["skip8_trials"],
        "direct_neural_reversal": any(
            v["contrasts"][0]["reversal"] for v in results.values()
        ),
        "direct_neural_resolved": any(
            v["contrasts"][0]["reversal"] and v["contrasts"][0]["resolved"]
            for v in results.values()
        ),
        "increasing": stats["increasing"] == 36,
        "bracket": stats["arithmetic_clear"] == 72,
    }
    return {
        "schema": "sv-tile-study-1",
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "protocol": stage.PLAN,
        "exploratory_rule": RULE,
        "radius_per_score_fs": SENSITIVITY,
        "layouts": summaries,
        "statistics": dict(stats),
        "tests": tests,
        "corners": results,
        "pairs": PAIRS,
    }


def run(record=False, raw=False, fetch=False):
    areas, tables = audit.run(record=False, raw=raw, fetch=fetch)
    doc = evaluate(areas, tables)
    put(audit.ROOT / "comparison.json", formatted(doc), record)
    print("Forecast checks", doc["tests"])
    print("Totals", doc["statistics"])
    return doc


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    run(**vars(cli.parse_args()))
