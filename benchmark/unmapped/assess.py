"""Join the two implementations by issued source and score the two cohorts separately."""

import argparse
import csv
import io
import json

import evidence as e
import issue
import judgment as j
import rewrite as r
from rewrite import encoded, hashfile, require


def evaluate(frame, ice, rows, before):
    groups = j.population(frame)
    jobs = [(t, m) for keys in groups.values() for t in keys for m in j.METHODS]
    require(
        set(rows) == set(e.a.STAGES)
        and all(list(side) == jobs for side in (*rows.values(), ice)),
        "omitted, repeated, pooled or shuffled jobs",
    )
    checked = j.check_aliases(rows, ice)
    panels = {}
    for t, m in jobs:
        item = j.describe(
            rows["prepare"][t, m],
            ice[t, m],
            {k: rows[k][t, m] for k in ("left", "right")},
        )
        panels.setdefault(t, {})[m] = item
    results = {name: j.score(name, panels, frame, before["choices"]) for name in groups}
    return checked, panels, results


def csv_bytes(data):
    buf = io.StringIO(newline="")
    cols = list(dict.fromkeys(k for row in data for k in row))
    writer = csv.DictWriter(buf, fieldnames=cols, lineterminator="\n")
    writer.writeheader()
    for row in data:
        writer.writerow(
            {
                k: json.dumps(v, sort_keys=True, separators=(",", ":"))
                if isinstance(v, (list, dict))
                else v
                for k, v in row.items()
            }
        )
    return buf.getvalue().encode()


def tables(panels, groups):
    placements = []
    tasks = []
    decisions = []
    for name, scores in groups.items():
        for t, summary in scores["per_task"].items():
            main = {"cohort": name, "task": t, "complete": summary["complete"]}
            for m, q in panels[t].items():
                placements.append({**main, "method": m, **q})
            for policy, m in summary["pick"].items():
                tasks.append(
                    {
                        **main,
                        "policy": policy,
                        "selected": m,
                        "selected_fs": panels[t][m]["target"],
                        "best_available_fs": summary["best_available_fs"],
                        "excess_pct": summary["regret_pct"][policy],
                    }
                )
        for stage, pairs in scores["decisions"].items():
            decisions.append({"cohort": name, "comparison": stage, **pairs})
    require(
        len(placements) == 288 and len(tasks) == 448 and len(decisions) == 56,
        "scoreboard dimensions",
    )
    return {
        "outcomes.csv": csv_bytes(placements),
        "choices.csv": csv_bytes(tasks),
        "rankings.csv": csv_bytes(decisions),
    }


def summaries(raw=False, fetch=False):
    frame, ledger = issue.verify()
    ice, rows, trace, before = e.load(frame, ledger, raw=raw or fetch, fetch=fetch)
    checked, panels, results = evaluate(frame, ice, rows, before)
    files = tables(panels, results)
    report = {
        "schema": "sv-before-regret-1",
        "evidence": "simulated_design_estimates",
        "physical": False,
        "approved": False,
        "device_tested": False,
        "stages": trace,
        "aliases": checked,
        "protocol": hashfile(r.HOME / "plan.md"),
        "criteria": hashfile(r.HOME / "analysis.md"),
        "inputs": {
            p.name: hashfile(p)
            for p in (e.a.NEXT, issue.LOCK, issue.digits.SCHEDULE, issue.digits.TRACE)
        },
        "outputs": {k: r.sha(v) for k, v in files.items()},
        "groups": results,
    }
    return {**files, "observed.json": encoded(report)}


def compare(files, write):
    if write:
        require(
            not any((issue.DATA / name).exists() for name in files),
            "would overwrite a published result",
        )
        for name, data in files.items():
            with (issue.DATA / name).open("xb") as f:
                f.write(data)
    for name, data in files.items():
        require((issue.DATA / name).read_bytes() == data, "score drift " + name)
        print(name, r.sha(data))
    for name, stats in json.loads(files["observed.json"])["groups"].items():
        print(
            name,
            stats["complete"],
            "of",
            stats["tasks"],
            "complete",
            stats["incomplete"],
        )
        for policy, v in stats["policies"].items():
            print(name, policy, v["complete_cases"])
        for k, d in stats["learned_minus"].items():
            print(name, "learned minus", k, "complete cases", d["complete_cases"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    require(
        not args.record or args.raw or args.fetch,
        "verify every raw report before issuing results",
    )
    compare(summaries(args.raw, args.fetch), args.record)
