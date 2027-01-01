"""Reconstruct the declared wire-delay stress tests from the path envelopes."""

import argparse
import sys
from collections import Counter
from fractions import Fraction as Q
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import catalog as cat
import ledger
import robust as r

need = cat.need
BANDS = {"main": r.MAIN, "wide": r.WIDE}
TESTS = {"exact": Q(0), "allow": r.ALLOWANCE}


def table(task, order, mode):
    def values(obj):
        if mode == "first" and not obj["initial"]:
            return ()
        return [
            tuple(x)
            for x in ([obj["nominal"]] if mode == "single" else obj["segments"])
        ]

    return {m: {k: values(data) for k, data in task[m].items()} for m in order}


def describe(full, first, original, band, rho):
    allrows = r.choose(full, band, rho)
    chosen = next(row for row in allrows["rows"] if row["design"] == original)
    out = {"all": allrows}
    if first is not None:
        earlier = r.assessment(first, original, band, rho)
        out["first"] = earlier
    for key, allow in TESTS.items():
        info = {"minimum": r.minimum(full, original, band, rho, allow)}
        if first is not None:
            info["earlier"] = r.minimum(first, original, band, rho, allow)
            info["extra"] = r.minimum(full, original, band, rho, allow, first)
        need((info["minimum"] is not None) == r.acceptable(chosen, allow), "witness")
        out[key] = info
    return out


def case(group, task, block):
    order = cat.order(group, task)
    full = table(block, order, "all")
    first = table(block, order, "first") if group != "panel" else None
    nominal = table(block, order, "single")
    times = {
        m: max(sum(row[0]) for row in jobs.values()) for m, jobs in nominal.items()
    }
    original = min(order, key=times.get)
    if first is not None:
        need(
            r.acceptable(r.assessment(first, original, (Q(1), Q(1))), 0),
            "original choice",
        )
    item = {"nominal": original, "scores_ps": times, "radii": {}}
    for rule, allow in TESTS.items():
        item["radii"][rule] = r.radius(full, original, r.MAIN, allow)
    for mode, band in BANDS.items():
        shared = describe(full, first, original, band, Q(0))
        local = describe(full, first, original, band, r.ONE)
        changes = r.crossings(full, band)
        naive = r.choose(nominal, band)
        quick = r.choose(full, band, Q(0), True)
        count = 0
        max_error = Q(0)
        for name, row in full.items():
            for job, lines in row.items():
                error = r.extreme(lines, nominal[name][job], band, Q(0))[0] - 1
                need(error >= 0, "inconsistent path comparison")
                count += int(error > 0)
                max_error = max(max_error, error)
        item[mode] = {
            "shared": shared,
            "local": local,
            "winners": changes,
            "single": naive,
            "endpoints": quick,
            "job_path_changes": count,
            "max_single_error": str(max_error),
        }
    return item


def report(rows):
    for group, data in rows.items():
        print("\nGroup", group)
        for mode in BANDS:
            totals = Counter()
            maximum = Q(0)
            for task, res in data.items():
                info = res[mode]
                common = info["shared"]
                err = info["local"]
                original = res["nominal"]
                totals["job changes"] += info["job_path_changes"]
                maximum = max(maximum, Q(info["max_single_error"]))

                def get(rec, label=original):
                    return next(v for v in rec["rows"] if v["design"] == label)

                chosen = get(common["all"])
                totals["reversals"] += int(Q(chosen["versus"]) > 1)
                totals["no exact"] += int(Q(common["all"]["excess"]) > 0)
                for col in ("single", "endpoints"):
                    test = info[col]
                    totals[col + " wrong"] += int(
                        Q(test["excess"]) == 0
                        and Q(get(common["all"], test["choice"])["excess"]) > 0
                    )
                    totals[col + " optimistic"] += int(
                        Q(get(test)["versus"]) < Q(chosen["versus"])
                    )
                for kind, rec in [("shared", common), ("local", err)]:
                    for rule in TESTS:
                        rr = rec[rule]
                        tag = kind + " " + rule
                        if rr["minimum"] is not None:
                            totals[tag] += 1
                            totals[tag + " jobs"] += rr["minimum"]["jobs"]
                            if rr.get("earlier") is not None:
                                totals[tag + " first"] += 1
                            if rr.get("extra") is not None:
                                totals[tag + " add"] += rr["extra"]["jobs"]
                if mode == "main":
                    rad = res["radii"]["exact"]
                    print(
                        task,
                        original,
                        "nonnegative margin (%)",
                        round(float(100 * Q(rad["radius"])), 4) if rad else "none",
                        "common worst excess (%)",
                        round(float(100 * Q(chosen["excess"])), 4),
                        "local",
                        round(float(100 * Q(get(err["all"])["excess"])), 4),
                    )
            print(
                mode,
                dict(totals),
                "largest path miss (%)",
                round(float(100 * maximum), 4),
            )


def build(matrix):
    return {
        group: {key: case(group, key, obj) for key, obj in block.items()}
        for group, block in matrix.items()
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    cli.add_argument("--first", action="store_true")
    args = cli.parse_args()
    data = cat.decode((HERE / "paths.json").read_bytes())
    results = build(data)
    report(results)
    ledger.same("decisions.json", results, args.first)
