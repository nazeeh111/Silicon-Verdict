"""Score all locked requests and keep censored, conflicting and tied orders distinct."""

import argparse
import csv
import io
from collections import Counter

from asic.mixed.design import digest, formatted, require, write

from . import population as p
from . import query

RULES = ("winner", "lead", "last")
CAP = 50_000
ROOT = p.HERE / "records"
TABLE = ROOT / "orders.csv"
REPORT = ROOT / "result.json"


def truth(periods, controls):
    require(
        len(periods) == len(controls) == 6 and all(len(z) == 4 for z in periods),
        "two assignments times three libraries",
    )
    if any(v is None for z in periods for v in z):
        return None
    require(
        all(type(t) is int and t > 0 for z in periods for t in z)
        and all(type(k) is int and k > 0 for k in controls),
        "period units",
    )
    delta = [
        b - a for costs in periods for a, b in zip(costs[:2], costs[2:], strict=True)
    ]
    headroom = min(min(z) - ctrl for z, ctrl in zip(periods, controls, strict=True))
    limits = [min(delta), -max(delta)]
    winner = 0 if limits[0] > 0 else 1 if limits[1] > 0 else None
    loss = [sum(max(0, -d) for d in delta), sum(max(0, d) for d in delta)]
    return {
        "headroom": headroom,
        "leads": limits,
        "winner": winner,
        "loss_fs": loss,
        "passes": [min(headroom, u) > CAP for u in limits],
        "delta": delta,
    }


def inputs(row, book, replies):
    key = []
    conditions = []
    limits = []
    for layout in p.MODES:
        paths = book["paths"][layout]
        lanes = [paths[k] for k in row["paths"][layout]]
        require(
            [x["lane"] for x in lanes] == p.lanes(layout, row["family"]),
            "lane sequence",
        )
        for c in p.CORNERS:
            costs = []
            limits.append(book["summary"]["inputs"][layout]["controls"][c])
            for chain in lanes:
                uid = chain["scripts"][c]
                reply = replies["results"][layout][uid]
                key.append([layout, uid])
                if reply["status"] == "exact":
                    require(
                        type(reply["fs"]) is int and reply["fs"] > 0, "missing delay"
                    )
                    costs.append(reply["fs"])
                else:
                    require(reply["fs"] is None, "ineligible delay")
                    costs.append(None)
            conditions.append(costs)
    require(len(key) == 24, "missing path")
    return digest(p.encoded(key)), truth(conditions, limits)


def detail(item, y):
    a, b = item["leads"]
    q = item["headroom"]
    x, z = min(q, a), min(q, b)
    require(
        (item["winner"], item["last"], item["lead"], item["score"], item["tie"])
        == (int(z > x), int(z >= x), int(b > a), max(x, z), z == x),
        "inconsistent rule",
    )
    names = {k: item[k] for k in RULES}
    d = {
        "tie": item["tie"],
        "predicted_fs": item["score"],
        "lead_tie": a == b,
        "action_changed": item["winner"] != item["lead"],
        "screen": item["score"] > CAP,
        **names,
    }
    if y is None:
        return {**d, "status": "unresolved"}
    strict = y["winner"] is not None
    d.update(
        status="uniform" if strict else "mixed",
        actual=y["winner"],
        headroom_fs=y["headroom"],
        true_leads=y["leads"],
    )
    for k, i in names.items():
        d[k + "_opposite"] = strict and i != y["winner"]
        d[k + "_passes"] = y["passes"][i]
        d[k + "_loss_fs"] = y["loss_fs"][i]
    return d


def aggregate(rows):
    counts = Counter(v["status"] for v in rows)
    unresolved = counts["unresolved"]
    n = len(rows)
    strict = counts["uniform"]
    exact = [r for r in rows if r["status"] != "unresolved"]
    status = {
        "n": n,
        "uniform": strict,
        "mixed": counts["mixed"],
        "unresolved": unresolved,
        "score_ties": sum(r["tie"] for r in rows),
        "raw_lead_ties": sum(r["lead_tie"] for r in rows),
        "changed": sum(r["action_changed"] for r in rows),
        "strict_both": sum(not r["tie"] and r["status"] == "uniform" for r in rows),
        "strict_reversals": sum(not r["tie"] and r["winner_opposite"] for r in exact),
        "screened_in": sum(r["screen"] for r in rows),
        "local_pairs": 12 * len(exact),
    }
    for k in RULES:
        bad = sum(r[k + "_opposite"] for r in exact)
        found = sum(r[k + "_passes"] for r in exact)
        cost = sum(r[k + "_loss_fs"] for r in exact)
        status[k] = {
            "opposite": bad,
            "fraction_uniform": bad / strict if strict else None,
            "opposite_bounds": [bad, bad + unresolved],
            "passes": found,
            "pass_bounds": [found, found + unresolved],
            "joint_passes": sum(r["screen"] and r[k + "_passes"] for r in exact),
            "excess_sum_fs": cost,
            "mean_local_excess_fs": cost / status["local_pairs"] if exact else None,
        }
    delta = status["lead"]["opposite"] - status["winner"]["opposite"]
    uncertainty = sum(r["action_changed"] and r["status"] == "unresolved" for r in rows)
    status["lead_minus_original"] = {
        "difference": delta,
        "bounds": [delta - uncertainty, delta + uncertainty],
    }
    return status


def analyze(book, data):
    series = []
    seen = {}
    grid = io.StringIO(newline="")
    writer = csv.writer(grid, lineterminator="\n")
    writer.writerow(
        [
            "id",
            "script_set",
            "group",
            "forecast",
            "status",
            "actual",
            "tie",
            "original",
            "lead",
            "reversed_labels",
            "score_fs",
            "headroom_fs",
            "original_opposite",
            "lead_opposite",
            "original_loss_sum_fs",
            "lead_loss_sum_fs",
            "original_passes",
            "lead_passes",
        ]
    )
    for item in book["cases"]:
        uid, y = inputs(item, book, data)
        if item["group"] == "stress":
            mid = item["forecast"]["midpoint"]
            require(mid["winner"] != mid["lead"], "not a challenge row")
        record = {key: detail(item["forecast"][key], y) for key in p.POLICIES}
        require(seen.setdefault(uid, record) == record, "conflicting shared query data")
        series.append((item["group"], item["family"], uid, record))
        for method, v in record.items():
            writer.writerow(
                [
                    item["id"],
                    uid,
                    item["group"],
                    method,
                    *(
                        v.get(k)
                        for k in (
                            "status",
                            "actual",
                            "tie",
                            "winner",
                            "lead",
                            "last",
                            "predicted_fs",
                            "headroom_fs",
                            "winner_opposite",
                            "lead_opposite",
                            "winner_loss_fs",
                            "lead_loss_fs",
                            "winner_passes",
                            "lead_passes",
                        )
                    ),
                ]
            )
    out = {}
    for group in ("random", "stress"):
        buckets = {}
        for family in (*p.FAMILIES, "pooled"):
            values = [
                (i, r)
                for g, f, i, r in series
                if g == group and (family == "pooled" or f == family)
            ]
            distinct = {}
            for key, v in values:
                distinct.setdefault(key, v)
            buckets[family] = {
                arm: {
                    method: aggregate([v[method] for v in rows])
                    for method in p.POLICIES
                }
                for arm, rows in (
                    ("all", [r for _, r in values]),
                    ("distinct", list(distinct.values())),
                )
            }
        out[group] = buckets
    report = out["random"]["pooled"]["all"]["midpoint"]
    table = grid.getvalue().encode()
    return {
        "evidence": "conditional_static_timing",
        "physical": False,
        "approved": False,
        "registration": p.PIN,
        "responses": query.PIN,
        "table": digest(table),
        "cases": len(series),
        "calls": data["coverage"],
        "primary": report["lead_minus_original"],
        "groups": out,
    }, table


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    report, table = analyze(p.read(), query.source())
    if args.record:
        write(TABLE, table)
        write(REPORT, formatted(report))
    require(
        table == TABLE.read_bytes() and formatted(report) == REPORT.read_bytes(),
        "score drift",
    )
    print("RESULT", report["primary"], report["calls"])
    for g, q in report["groups"].items():
        for n, v in q.items():
            r = v["all"]["midpoint"]
            print(
                g,
                n,
                r["n"],
                r["uniform"],
                r["unresolved"],
                r["score_ties"],
                r["strict_reversals"],
                [r[k]["opposite"] for k in RULES],
                r["lead_minus_original"],
            )
