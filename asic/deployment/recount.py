"""Reconstruct the six primary decisions using raw endpoint tables alone."""

import csv
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "records"
ARMS = {
    "ordinary": ("k39x45", "learned", "analytic"),
    "compiler": ("k37x45", "learned", "signed"),
    "digits": ("k53x59", "digits", "signed"),
}
CORNERS = ("ff", "tt", "ss")


def need(condition, why):
    if not condition:
        raise ValueError(why)


def read(p):
    if p.suffix == ".json":
        return json.loads(p.read_bytes())
    with p.open(newline="") as f:
        return list(csv.DictReader(f))


def endpoints(side, rows, study):
    need(
        side == study["side"] and study["approved"] is study["physical"] is False,
        "assignment",
    )
    table = {}
    flags = Counter()
    for r in rows:
        k = (r["corner"], int(r["lane"]), int(r["output_bit"]))
        need(
            k not in table and int(r["period_fs"]) > 0,
            "duplicate or nonpositive endpoint",
        )
        table[k] = r
    need(len(table) == 288, "endpoint coverage")
    banks = {}
    for corner in CORNERS:
        detail = study["corners"][corner]
        period = detail["bank_fs"]
        limit = max(period[k] for k in ("1", "14", "15"))
        need(limit == detail["ceiling_fs"], "control")
        for lane in range(2, 14):
            a, j = divmod(lane - 2, 4)
            task, u, v = list(ARMS.values())[a]
            label = u if ((j in (0, 3)) == (side == "base")) else v
            items = [table[corner, lane, n] for n in range(8)]
            maximum = max(int(r["period_fs"]) for r in items)
            need(maximum == period[str(lane)], "lane maximum")
            for r in items:
                top = int(r["period_fs"]) == maximum
                need(
                    (r["task"], r["method"]) == (task, label)
                    and int(r["limiting"]) == int(top),
                    "unexpected copy or maximum",
                )
                for field in (
                    "direction",
                    "settled_sides",
                    "stable_sides",
                    "single_bit",
                ):
                    count = int(r[field])
                    need(count >= 0, "witness count")
                    flags[field, False] += int(count > 0)
                    flags[field, True] += int(top and count > 0)
            banks[corner, lane] = maximum
        banks[corner, 0] = limit
    for peak, key in [(False, "all"), (True, "limit")]:
        need(
            [flags[k, peak] for k in study["coverage"]["order"]]
            == study["coverage"][key],
            "coverage",
        )
    return banks


def order(d):
    return "first" if d < 0 else "second" if d > 0 else "tie"


def compare(tables, forecast, rows, report):
    changes = {}
    for r in rows:
        k = r["assignment"], r["arm"], r["corner"], r["copy"]
        need(k not in changes, "duplicate decision")
        changes[k] = r
    need(len(changes) == 54, "comparison table")
    tally = Counter()
    output = {}
    exchanged = 0
    for n, (a, (task, u, v)) in enumerate(ARMS.items()):
        prior = forecast[a]
        early = [max(p[i] for p in prior["assignments"].values()) for i in (0, 1)]
        predict = order(early[0] - early[1])
        need(
            prior["methods"] == [u, v]
            and prior["task"] == task
            and early == prior["cost_fs"]
            and predict == prior["predicted"]
            and predict != "tie",
            "isolated prediction",
        )
        starts = []
        deltas = []
        margins = []
        for side, bank in tables.items():
            i = 4 * n + 2
            lanes = [(i, i + 1), (i + 3, i + 2)]
            if side == "exchange":
                lanes = [(q, p) for p, q in lanes]
            for corner in CORNERS:
                ceilings = bank[corner, 0]
                copies = [(bank[corner, p], bank[corner, q]) for p, q in lanes]
                union = [max(k) for k in zip(*copies, strict=True)]
                for idx, (p, q) in enumerate([*copies, union]):
                    label = ("1", "2", "worst")[idx]
                    line = changes[side, a, corner, label]
                    delta = p - q
                    margin = min(p, q) - ceilings
                    actual = order(delta)
                    agreement = (
                        "same"
                        if predict == actual
                        else "tie"
                        if not delta
                        else "reversed"
                    )
                    excess = (p if predict == "first" else q) - min(p, q)
                    need(
                        [
                            line[k]
                            for k in (
                                "task",
                                "first",
                                "second",
                                "order",
                                "isolated",
                                "transfer",
                            )
                        ]
                        == [task, u, v, actual, predict, agreement]
                        and [
                            int(line[k])
                            for k in (
                                "first_fs",
                                "second_fs",
                                "first_minus_second_fs",
                                "control_ceiling_fs",
                                "control_margin_fs",
                                "isolated_excess_fs",
                            )
                        ]
                        == [p, q, delta, ceilings, margin, excess],
                        "incorrect decision",
                    )
                    if idx != 2:
                        need(
                            (int(line["first_lane"]), int(line["second_lane"]))
                            == lanes[idx],
                            "copy map",
                        )
                        deltas.append(delta)
                        margins.append(margin)
                    else:
                        need(
                            not line["first_lane"] and not line["second_lane"],
                            "unearned lane",
                        )
                        if corner == "tt":
                            starts.append(actual)
                            tally[agreement] += 1
                            output[a, side] = (delta, excess)
        exchanged += int(set(starts) == {"first", "second"})
        checks = report["comparisons"][a]
        radius = (
            order(deltas[0])
            if (all(d > 50000 for d in deltas) or all(d < -50000 for d in deltas))
            and min(margins) > 50000
            else "withheld"
        )
        need(
            checks["radius_25_ps"] == radius
            and checks["least_control_margin_fs"] == min(margins)
            and checks["least_separation_fs"] == min(map(abs, deltas)),
            "sensitivity",
        )
    observed = report["primary_per_assignment"]["isolated"]
    need(
        sum(tally.values()) == observed["number_of_pairs"] == 6
        and all(
            observed[k] == tally[k] for k in ("same", "tie", "reversed", "withheld")
        )
        and exchanged == report["strict_assignment_reversals"],
        "primary count",
    )
    return output


def check(root=ROOT):
    table = {
        s: endpoints(s, read(root / s / "paths.csv"), read(root / s / "study.json"))
        for s in ("base", "exchange")
    }
    return compare(
        table,
        read(root / "isolated.json")["questions"],
        read(root / "changes.csv"),
        read(root / "comparison.json"),
    )


if __name__ == "__main__":
    print(check())
