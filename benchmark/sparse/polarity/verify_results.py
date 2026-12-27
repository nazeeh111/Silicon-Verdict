"""Read frozen votes, retained slacks and active intervals without importing score.py."""

import csv
import json
import zlib
from collections import Counter
from itertools import combinations
from pathlib import Path

from ..fir import audit as clock
from ..fir import certificate as proof
from ..program import need, sha
from . import audit as before

HERE = Path(__file__).resolve().parent
REC = HERE / "records"
METHODS = (
    "mapped",
    "agreement",
    "arithmetic",
    "filter",
    "pooled",
    "parent",
    "direct",
    "controls",
    "area",
    "ticks",
)
LIMITS = METHODS[1:]
RADII = (0, 5, 10, 25)
# Digests of uncompressed projections after full raw replay. Bind the
# slacks independently of the reported summary and the scoring program.
ARCHIVES = {
    "a": "c023e1b74a1a2c124aa8c9e6b3328e728c2effd2ed04f878239dfef9cc1e4b3a",
    "b": "9a4c5ac2be7def847bf645d9f4e67670b9463d2c5408e08ea92a26e39136393a",
    "c": "ec61e100c5b95c53747f7083ca3db0535a65cc230d06a09c26e72861e98aa121",
    "d": "7b84b8243700aee2277a436770fe13ea3db1afe205f17d2b6c892c3f70d3a003",
}


def read(file):
    return json.loads((REC / file).read_bytes())


def parse(name, columns):
    rows = {}
    with (REC / name).open(newline="") as f:
        for row in csv.DictReader(f):
            key = tuple(row[c] for c in columns)
            need(key not in rows, "duplicate row")
            rows[key] = row
    return rows


def census(pairs):
    tab = {}
    for sample in ("all", "reference", "stress", "other"):
        used = [p for p in pairs if sample == "all" or p["sample"] == sample]
        c = Counter(item["result"] for item in used)
        tab[sample] = {
            "pairs": len(used),
            "both_over_50ps": sum(int(p["reversal_over_50ps"] or 0) for p in used),
            **{k: c[k] for k in ("tie", "reversal", "preserved", "task_excluded")},
        }
    return tab


def score_bound(times, a, b, record):
    need(record["same_choice"] is (a == b), "choice changed")
    if a == b:
        need(record["endpoints"] == {str(r): [0, 0] for r in RADII}, "unequal self")
        return
    codes = {j: j for j in times}
    right = proof.Certificate(times, a, b, codes, range(6))
    left = proof.Certificate(times, b, a, codes, range(6))
    for r in RADII:
        lo, hi = record["endpoints"][str(r)]
        witnesses = record["witness"][str(r)]
        need(
            -left.upper(r * 4000, witnesses["low"], -1)
            == lo
            <= hi
            == right.upper(r * 4000, witnesses["high"]),
            "paired extrema",
        )
    delta = proof.losses(times)
    toward = right if delta[a] < delta[b] else left
    k = record["first_tie_quarter_fs"]
    need(
        isinstance(k, int)
        and k >= 0
        and toward.upper(k) >= 0
        and (k == 0 or toward.upper(k - 1) < 0),
        "first tie",
    )


def pair_check(name, trial, table, screen, table_rows):
    tagged = {
        (name + "-" + a, name + "-" + b): kind
        for kind in ("reference", "stress")
        for a, b in trial["samples"][kind]
    }
    keep = {}
    for j in trial["jobs"]:
        keep.setdefault(screen[j]["map"], j)
    for a, b in combinations(sorted(table), 2):
        row = table_rows.pop((name, a, b))
        diff = screen[a]["ideal"]["period_fs"] - screen[b]["ideal"]["period_fs"]
        ticks = screen[a]["logic"]["ticks"] - screen[b]["logic"]["ticks"]
        need(
            row["sample"] == tagged.pop((a, b), "other")
            and int(row["mapped_fs"]) == diff
            and int(row["unit_difference"]) == ticks
            and int(row["representatives"])
            == int(a in keep.values() and b in keep.values()),
            "pair identity",
        )
        if None in table.values():
            need(
                row["result"] == "task_excluded"
                and row["typical_slower_side_fs"] == row["reversal_over_50ps"] == "",
                "credit to incomplete pair",
            )
            continue
        routed = max(table[a][:2]) - max(table[b][:2])
        sign = (
            "tie"
            if not diff or not routed
            else "preserved"
            if (routed > 0) == (diff > 0)
            else "reversal"
        )
        need(
            int(row["typical_slower_side_fs"]) == routed
            and row["result"] == sign
            and int(row["reversal_over_50ps"])
            == (sign == "reversal" and min(abs(diff), abs(routed)) > 50000),
            "rank change",
        )
    need(not tagged, "missing pair")


def summarize(rows, policy):
    n = len(rows)
    if not n:
        return {"complete": 0}
    loss = [int(r[policy + "_fs"]) for r in rows]
    base = [int(r["mapped_fs"]) for r in rows]
    reduction = [a - b for a, b in zip(base, loss, strict=True)]
    leave = {}
    for i in range(8):
        keep = [v for j, v in enumerate(reduction) if int(rows[j]["pair"]) != i]
        leave[str(i)] = {"sum_fs": sum(keep), "tasks": len(keep)}
    return {
        "complete": n,
        "mean": {"sum_fs": sum(loss), "tasks": n},
        "max_fs": max(loss),
        "costliest": [r["task"] for j, r in enumerate(rows) if loss[j] == max(loss)],
        "different_source": sum(r[policy] != r["mapped"] for r in rows),
        "different_map": sum(int(r[policy + "_changed_map"]) for r in rows),
        "loss_over_50ps": sum(t > 50000 for t in loss),
        "minimax": sum(loss[j] == int(r["best_fs"]) for j, r in enumerate(rows)),
        "most_costly_switch_fs": max(0, -min(reduction)),
        "help": sum(t > 0 for t in reduction),
        "hurt": sum(t < 0 for t in reduction),
        "equal": reduction.count(0),
        "reduction": {"sum_fs": sum(base) - sum(loss), "tasks": n},
        "without_pair": leave,
    }


def run():
    before.run()
    data = read("summary.json")
    need(
        data["physical"] is data["approved"] is False
        and data["freeze"] == before.LOCK
        and data["layout_sources"] == 160
        and data["archives"] == ARCHIVES
        and data["before"] == "8bb7b374e8ffb570d7c4b1c0c9897329d9b5bb0c"
        and data["layout_source"] == "d1498b89119f705f129d2e39bc104a574948a95e"
        and data["context_headers"] == before.COLS
        and data["scope"] == "isolated routed ASIC estimates"
        and data["schema"] == "sv-polarity-result-1",
        "scope or population",
    )
    forecast = json.loads((HERE / "predictions.json").read_bytes())
    tasks = parse("tasks.csv", ["task"])
    results = parse("timing.csv", ["task", "job"])
    pairs = parse("pairs.csv", ["task", "a", "b"])
    all_pairs = list(pairs.values())
    sens = read("sensitivity.json")
    mapped = before.report(HERE, "ab")
    payload = (
        json.dumps(mapped, sort_keys=True, allow_nan=False, separators=(",", ":"))
        + "\n"
    ).encode()
    need(sha(payload) == forecast["programs_sha256"], "map data changed")
    routed = {}
    for part in "abcd":
        b = zlib.decompress((REC / (part + ".json.z")).read_bytes())
        d = json.loads(b)
        need(
            sha(b) == data["archives"][part]
            and d["phase"] == part
            and not routed.keys() & d["results"].keys()
            and d["physical"] is d["approved"] is False,
            "batch",
        )
        routed.update(d["results"])
    need(
        set(mapped) == set(routed) and len(results) == 160 and len(pairs) == 720,
        "census",
    )
    good = []
    failed = []
    aliases = []
    disqualified = Counter()
    endpoints = 0
    for task, t in sorted(forecast["tasks"].items()):
        x = tasks.pop((task,))
        need(
            int(x["pair"]) == int(task[1]) and int(x["variant"]) == int(task[-1]),
            "case",
        )
        bad = sorted(j for j in t["jobs"] if routed[j]["issues"])
        status = "excluded" if bad else "complete"
        need(x["invalid"] == " ".join(bad) and x["status"] == status, "exclusion")
        table = {}
        keys = {}
        saved_costs = {}
        for j in t["jobs"]:
            z = results.pop((task, j))
            saved_costs[j] = z["loss_fs"]
            u = routed[j]
            first = keys.setdefault(mapped[j]["map"], j)
            need(
                z["status"] == status
                and z["first"] == first
                and int(z["mapped_limit_violations"])
                == mapped[j]["ideal"]["limit_violations"]
                and z["area_um2"] == mapped[j]["area_um2"]
                and z["issues"] == " ".join(u["issues"]),
                "timing status",
            )
            if j in bad:
                need(all(not z[c] for c in before.COLS), "credited period")
                table[j] = None
            else:
                table[j] = clock.timing(u, mapped[j], {**z, "status": "complete"}, 34)
                endpoints += 6
            if first != j:
                aliases.append(
                    {
                        "task": task,
                        "map": z["map"],
                        "first": first,
                        "next": j,
                        "same_periods": table[j] is not None
                        and table[j] == table[first],
                        "same_layouts": all(
                            u["sides"][s]["def_sha256"]
                            == routed[first]["sides"][s]["def_sha256"]
                            for s in ("left", "right")
                        ),
                    }
                )
        pair_check(task, t, table, mapped, pairs)
        for name in METHODS:
            expected = t["votes"][name]["chosen"]
            disqualified[name] += int(expected in bad)
            need(
                x[name] == expected
                and int(x[name + "_changed_map"])
                == (mapped[expected]["map"] != mapped[x["mapped"]]["map"])
                and int(x[name + "_disqualified"]) == (expected in bad),
                "vote substitution",
            )
        if bad:
            failed.append(task)
            need(all(not v for v in saved_costs.values()), "loss on incomplete task")
            need(
                task not in sens
                and all(
                    not x[r + "_fs"] and not x[r + "_reduction_fs"] for r in METHODS
                ),
                "incomplete ballot",
            )
            continue
        losses = proof.losses(table)
        need(all(int(saved_costs[j]) == losses[j] for j in table), "source losses")
        best = min(losses.values())
        need(
            int(x["best_fs"]) == best
            and set(x["best_sources"].split())
            == {j for j in table if losses[j] == best},
            "optimum",
        )
        for policy in METHODS:
            need(losses[x[policy]] == int(x[policy + "_fs"]), "decision cost")
            need(
                int(x[policy + "_reduction_fs"])
                == losses[x["mapped"]] - losses[x[policy]],
                "wrong gain",
            )
        need(sens[task].keys() == set(LIMITS), "unreported comparison")
        for name in LIMITS:
            score_bound(table, x["mapped"], x[name], sens[task][name])
        good.append(x)
    need(
        not pairs
        and not results
        and not tasks
        and len(good) == data["complete"]
        and failed == data["excluded"],
        "partial record",
    )
    need(
        sens.keys() == {r["task"] for r in good} and aliases == data["aliases"],
        "cost evidence",
    )
    need(
        census(all_pairs) == data["pairs"]
        and census([r for r in all_pairs if r["representatives"] == "1"])
        == data["map_pairs"],
        "pair totals",
    )
    need(data["rules"] == {k: summarize(good, k) for k in METHODS}, "summary mismatch")
    need(data["disqualified"] == dict(disqualified), "disqualification counts")
    need(
        data["primary"]
        == (
            "incomplete"
            if failed
            else "lower"
            if sum(int(r["mapped_fs"]) - int(r["agreement_fs"]) for r in good) > 0
            else "failed"
        ),
        "unexpected inference",
    )
    if good:
        need(data["reduction_quarter_fs"].keys() == set(LIMITS), "reported bounds")
        for name in LIMITS:
            for r in RADII:
                expected = list(
                    map(
                        sum,
                        zip(
                            *(d[name]["endpoints"][str(r)] for d in sens.values()),
                            strict=True,
                        ),
                    )
                )
                need(
                    expected == data["reduction_quarter_fs"][name][str(r)],
                    "aggregate sensitivity",
                )
    print(
        "Checked",
        endpoints,
        "periods from setup slacks and",
        len(all_pairs),
        "pairs. No hardware evidence.",
    )


if __name__ == "__main__":
    run()
