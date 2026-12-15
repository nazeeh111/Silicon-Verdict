"""Check the prospective two-mapping study from the fixed reports and raw archives."""

import argparse
import json
import math
import random
import sys
from collections import Counter
from fractions import Fraction
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "unmapped"))
import assess
import panel  # Binds the earlier toolchain to the separate experiment.
from panel import DATA, STAGES, a, c, evidence, issue, judgment
from rewrite import encoded, hashfile, require, sha

from asic.recurrence import archives

PREFIX = "audit/gain/records/"
PINS = {
    "right": "99625ce27c23eb3abc8c0470b54e10dcab6f775330c5ba240ed7c9b6b30d7c40",
    "left": "655d761864669bbc51a885e5fbfacbe7f4c69dd3c0bfb68a6331f1cc4b6940d9",
    "prepare": "98398e3cd1de20a70559493cf7bce4e27889db4ede33ca39f3136e28f8bdd48a",
}
SECOND = ("analytic", "prior", "conventional", "learned", "split", "corrected")
TABLE = DATA / "costs.csv"
RESULT = DATA / "result.json"


def strict_files(stage, raw, fetch, admit, project):
    key = "gain-" + stage
    receipt = DATA / (key + ".json")
    pin = hashfile(receipt)
    require(
        pin == PINS.get(stage) or (raw and admit and stage not in PINS),
        "unknown execution",
    )
    doc = json.loads(receipt.read_bytes())
    manifest = archives.check(doc, key)
    core, names = evidence.names(stage, project.JOBS)
    expected = {PREFIX + name.removeprefix(evidence.PREFIX) for name in names}
    require(
        len(expected) == manifest["artifacts"][0]["selected"]
        and expected == manifest["files"].keys()
        and all(manifest["files"][PREFIX + n] == hashfile(DATA / n) for n in core),
        "wrong job set or local report",
    )
    native = None
    if raw:
        targets = [c.HERE / n for n in ("compiler.py", "panel.py", "run.sh", "plan.md")]
        targets.extend(
            [
                *issue.FILES,
                c.PROGRAMS,
                c.TRAINING,
                c.r.TRAINING,
                c.r.HOME / "recipe_guard.py",
            ]
        )
        for f, _, csv, _ in c.TRAIN:
            targets.extend([c.HERE.parent / f, c.HERE.parent / csv])
        if stage != "prepare":
            targets.extend(
                [
                    panel.BEFORE,
                    panel.PICKS,
                    DATA / "gain-prepare.json",
                    a.PREPARE,
                    *(DATA / n for n in evidence.PROJECTIONS),
                ]
            )
        evidence.version(manifest["head_sha"], targets)
        files = archives.raw(doc, key, fetch)
        native = {
            evidence.PREFIX + n.removeprefix(PREFIX): body for n, body in files.items()
        }
    return native, {
        "run": manifest["html_url"],
        "revision": manifest["head_sha"],
        "archive": doc["pin"]["commit"],
        "receipt": pin,
    }


def save(path, body, write):
    if write:
        with path.open("xb") as f:
            f.write(body)
    require(path.read_bytes() == body, "record differs " + path.name)


def read(stages, raw=False, fetch=False, admit=False, record=False):
    require(
        stages in (("prepare",), ("prepare", "left"), ("prepare", "right"), STAGES)
        and (raw or not (record or admit or fetch)),
        "stage or raw option",
    )
    ledger = c.load()
    jobs = {}
    provenance = {}
    original_files = {}
    with panel.linked(ledger) as p:
        for stage in stages:
            native, source = strict_files(stage, raw, fetch, admit, p)
            provenance[stage] = source
            sheet = json.loads((DATA / (stage + ".json")).read_bytes())
            rows = a.validate_sheet(sheet, stage, ledger, p)
            if stage == "prepare":
                tools = sheet["tools"]
                ice_meta = json.loads((DATA / "fpga.json").read_bytes())
                ice = a.verify_ice(
                    ledger, p, ice_meta, (DATA / "fpga.csv").read_bytes()
                )
                evidence.network(p, ice, ice_meta, native)
                plan, decisions = panel.decision(ledger, p)
            else:
                require(sheet["tools"] == tools, "toolchain changed")
                panel.confirm(ledger, p)
            for t, m in p.JOBS:
                row = rows[t, m]
                if stage != "prepare":
                    require(
                        stage in row
                        and {k: v for k, v in row.items() if k != stage}
                        == jobs["prepare"][t, m],
                        "new mapping",
                    )
                if native is not None:
                    blob = native[evidence.PREFIX + t + "_" + m + ".json"]
                    data = panel.recipe(p, t, m, stage, blob)
                    digest = {
                        k: sha(v.encode())
                        for k, v in data.items()
                        if "/" not in k and not k.endswith(".log")
                    }
                    require(
                        original_files.setdefault((t, m), digest) == digest
                        and a.report(blob, t, m, stage) == row,
                        "inconsistent raw route",
                    )
            jobs[stage] = rows
            print("VERIFIED", stage, source["receipt"], len(rows), flush=True)
        require(
            len({q["run"] for q in provenance.values()}) == len(stages), "duplicate run"
        )
        if stages == ("prepare",):
            if record or panel.BEFORE.exists() or panel.PICKS.exists():
                save(panel.BEFORE, encoded(plan), record)
                save(panel.PICKS, encoded(decisions), record)
            print("PLAN", sha(encoded(decisions)))
            return
        if stages != STAGES:
            return
        complete = judgment.check_aliases(jobs, ice)
        costs = {k: {} for k in c.panel()}
        for t, m in p.JOBS:
            row = judgment.describe(
                jobs["prepare"][t, m], ice[t, m], {k: jobs[k][t, m] for k in STAGES[1:]}
            )
            require(
                all(row[k] == v[m] for k, v in plan["choices"][t]["cost"].items()),
                "forecast drift",
            )
            costs[t][m] = row
        table = assess.csv_bytes(
            [{"task": t, "method": m, **costs[t][m]} for t, m in p.JOBS]
        )
        report = {
            "schema": "sv-gain-result-1",
            "evidence": "simulated_asic_layout",
            "approved": False,
            "physical": False,
            "arms": list(c.METHODS),
            "training": hashfile(c.TRAINING),
            "sources": c.REGISTER,
            "protocol": c.PROTOCOL,
            "decisions": hashfile(panel.PICKS),
            "inputs": provenance,
            "csv": sha(table),
            "aliases": complete,
            "scores": score(costs, decisions["tasks"]),
        }
    save(TABLE, table, record)
    save(RESULT, encoded(report), record)
    print(report["scores"]["complete"], report["scores"]["contrasts"]["analytic"])


def action(task, rows, pairs):
    require(set(pairs) == set(SECOND), "unrecognized budget")
    choices = judgment.winners(rows)
    backup = {}
    for name, entry in pairs.items():
        candidates = entry["partners"]
        a, b = candidates
        require(a == "signed" and rows[a]["rtl"] != rows[b]["rtl"], "partner identity")
        times = [rows[k]["mapped_fs"] for k in candidates]
        available = [k for k in candidates if rows[k]["mapped_limits"] == 0]
        selected = candidates[times.index(min(times))]
        cleared = (
            min(available, key=lambda k, items=rows: items[k]["mapped_fs"])
            if available
            else None
        )
        require(
            times == entry["mapped_fs"]
            and entry["select"] == selected
            and entry["clear"] == cleared,
            "selection differs",
        )
        choices["pair_" + name] = selected
        backup[name] = cleared
    base = judgment.single(rows, choices)
    best = base["best_available_fs"]
    ready = base["complete"]

    def inspect(label):
        value = rows[label]
        period = value["target"]
        return {
            "choice": label,
            "rtl": value["rtl"],
            "period_fs": period,
            "flags": value["mapped_limits"],
            "excess_fs": period - best if ready else None,
            "regret_pct": float(100 * Fraction(period - best, best)) if ready else None,
        }

    return {
        "task": task,
        "complete": ready,
        "best_available_fs": best,
        "policies": {k: inspect(v) for k, v in choices.items()},
        "clear_only": {k: inspect(v) if v else None for k, v in backup.items()},
        "distinct": len({v["rtl"] for v in rows.values()}),
    }


def paired(records, name):
    """The speed comparisons use actual endpoints only. Incomplete rows never gain synthetic costs."""
    observed = []
    labels = []
    missing = []
    changed = 0
    for item in records:
        a, b = [item["policies"]["pair_" + k] for k in ("corrected", name)]
        changed += a["rtl"] != b["rtl"]
        if None in (a["period_fs"], b["period_fs"]):
            missing.append(item["task"])
            continue
        d = a["period_fs"] - b["period_fs"]
        labels.append(d)
        if item["complete"]:
            observed.append(
                (item["task"], 100 * Fraction(d, item["best_available_fs"]))
            )
    n = len(observed)
    report = {
        "changed_rtl": changed,
        "wins": sum(d < 0 for d in labels),
        "losses": sum(d > 0 for d in labels),
        "ties": labels.count(0),
        "missing": missing,
        "largest_period_loss_fs": max(labels, default=None),
        "usable": n,
        "full_delta_pp": None,
        "complete_tasks": None,
    }
    if not observed:
        return report
    worst = max(observed, key=lambda v: v[1])
    values = [v for _, v in observed]
    full = float(mean(values))
    if n == len(records):
        report["full_delta_pp"] = full
    drop = [float((sum(values) - v) / (n - 1)) for v in values] if n > 1 else []
    gen = random.Random(65095)
    numbers = list(map(float, values))
    series = sorted(
        math.fsum(numbers[gen.randrange(n)] for _ in numbers) / n for _ in range(10000)
    )
    report["complete_tasks"] = {
        "mean_pp": full,
        "worst_task": worst[0],
        "worst_pp": float(worst[1]),
        "leave_one_out": [min(drop), max(drop)] if drop else None,
        "sensitivity_95": [series[249], series[9749]],
    }
    return report


def score(costs, plans):
    require(list(costs) == c.panel() and costs.keys() == plans.keys(), "test frame")
    records = [action(k, v, plans[k]) for k, v in costs.items()]
    complete = sum(r["complete"] for r in records)

    def aggregate(options):
        usable = [x for x in options if x is not None and x["regret_pct"] is not None]
        observed = [x["regret_pct"] for x in usable]
        return {
            "issued": len(options),
            "abstain": options.count(None),
            "scored": len(usable),
            "mean_regret_pct": mean(observed) if len(usable) == len(records) else None,
            "conditional_mean_pct": mean(observed) if observed else None,
            "worst_pct": max(observed, default=None),
            "worst_excess_fs": max((x["excess_fs"] for x in usable), default=None),
            "ideal_flags": sum(x is not None and x["flags"] > 0 for x in options),
            "chosen": dict(Counter(x["choice"] for x in options if x)),
        }

    contrasts = {k: paired(records, k) for k in SECOND if k != "corrected"}
    return {
        "n": len(records),
        "complete": complete,
        "primary": "corrected_minus_analytic",
        "withheld": complete != len(records),
        "contrasts": contrasts,
        "records": records,
        "policies": {
            k: aggregate([r["policies"][k] for r in records])
            for k in records[0]["policies"]
        },
        "clear_only": {
            k: aggregate([r["clear_only"][k] for r in records]) for k in SECOND
        },
        "reversals": judgment.reversals(list(costs.values())),
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for arg in ("raw", "fetch", "admit", "record"):
        cli.add_argument("--" + arg, action="store_true")
    cli.add_argument("--stage", choices=STAGES)
    args = cli.parse_args()
    stages = (
        STAGES if args.stage is None else tuple(dict.fromkeys(("prepare", args.stage)))
    )
    read(stages, args.raw or args.fetch, args.fetch, args.admit, args.record)
