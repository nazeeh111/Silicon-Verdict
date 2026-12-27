"""Recompute every contribution and enumerate denominators without the scorer."""

import csv
import json
import zlib
from fractions import Fraction
from pathlib import Path

from ...fir.audit import timing as replay_slacks
from .. import audit as old
from ..audit import digest, need
from ..verify_results import score_bound
from . import audit

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "records"
PIN = [
    "e7d5b719c803e4d3fdc03af22ed798d8a3eabea49ad59d7fe52d4b5019d73c45",
    "510c59da529025650827607bbfcdfa8ccfb21dbaeca0e6a391d660b02dae29a3",
    "8496067401e35f9d154f0160730594f918fd2f1e806a6c5b3a5d7fd05b5e2a91",
]
BATCHES = [
    [
        "52050364723",
        "369ce27476fcd6959b1656b5c71f2abe28f9476f",
        "a26769e659c4cc12fef085576c1b868667c0cc7b907876d762ea979116043310",
    ],
    [
        "52051139777",
        "a04d25275c9d76884e64c8fdeb1cef7df32c7416",
        "5a4f19c40bf131738f8f8007e4c33145e28f1a8fe7a22ab195c9053c884d77db",
    ],
    [
        "52050398978",
        "8dcacbd31f974497f4216cd3a582718ef78fd5af",
        "5e06f4cbaccdde6e1fe856d9b0b24c13f139abc7f7f61f369a64be87414b5fb3",
    ],
]
SAMPLE = "cab0579e4c03a0ccc480ec10e2e980481018720927c11faeceaa0cbaf4d0af75"


def read(path):
    return json.loads(path.read_bytes())


def table(path, key):
    result = {}
    with path.open(newline="") as f:
        for row in csv.DictReader(f):
            need(row[key] not in result, "duplicate publication row")
            result[row[key]] = row
    return result


def enumerate_counts(total, n, unknown):
    possible = [Fraction(total, i) for i in range(n, n + unknown + 1) if i > 0]
    limits = [str(min(possible)), str(max(possible))] if possible else None
    return {"possible_empty": n == 0, "nonempty_range_fs": limits}


def recount(group, method, reported):
    values = []
    dropped = []
    skipped = 0
    ns = nm = 0
    for k, entry in group.items():
        base = entry["mapped"]
        chosen = entry[method]
        ns += chosen != base
        nm += int(
            entry[method + "_map_switch"]
            if "state" in entry
            else entry[method + "_changed_map"]
        )
        state = entry.get("state", "complete")
        if state == "disqualified":
            dropped.append(k)
            continue
        if state == "skipped":
            need(
                base == chosen and entry[method + "_reduction_fs"] == "0",
                "unrouted cost",
            )
            skipped += 1
            continue
        suffix = "_loss_fs" if "state" in entry else "_fs"
        diff = int(entry["mapped" + suffix]) - int(entry[method + suffix])
        need(diff == int(entry[method + "_reduction_fs"]), "incorrect difference")
        values.append(diff)
    n, total = len(values), sum(values)
    need(
        reported
        == {
            "tasks": len(group),
            "confirmed": n,
            "unknown": skipped,
            "disqualified": dropped,
            "source_switches": ns,
            "map_switches": nm,
            "confirmed_help": sum(v > 0 for v in values),
            "confirmed_hurt": sum(v < 0 for v in values),
            "confirmed_equal": values.count(0),
            "confirmed_sum_fs": total,
            "eligible_mean": enumerate_counts(total, n, skipped),
            "all_eligible_sum_fs": None if dropped else total,
            "all_eligible_mean_fs": None
            if dropped
            else str(Fraction(total, len(group))),
        },
        "bad conditional denominator or paired result " + method,
    )


def check_cases(pred, screen, routed, rows, clocks, sensitive):
    verified = 0
    budgets = {r: {str(v): [0, 0] for v in (0, 5, 10, 25)} for r in audit.METHODS}
    for name, t in pred["cases"].items():
        entry = rows[name]
        votes = t["votes"]
        wanted = any(p["chosen"] != votes["mapped"]["chosen"] for p in votes.values())
        need((name in pred["required"]) == wanted, "unexpected selection")
        invalid = sorted(j for j in t["jobs"] if wanted and routed[j]["issues"])
        state = "skipped" if not wanted else "disqualified" if invalid else "complete"
        need(
            entry["state"] == state and entry["invalid"] == " ".join(invalid),
            "eligibility",
        )
        times = {}
        saved = {}
        for job in t["jobs"]:
            m = screen[job]
            row = clocks.pop(job)
            saved[job] = row["loss_fs"]
            need(
                row["state"] == state
                and row["source"] == m["source"]
                and row["map"] == m["map"]
                and row["task"] == name
                and int(row["mapped_fs"]) * 1000 == old.features(m)[0]
                and int(row["mapped_limit_violations"])
                == m["ideal"]["limit_violations"]
                and int(row["ticks"]) == m["logic"]["ticks"],
                "table mapping",
            )
            need(
                wanted == (job in routed)
                and row["issues"]
                == (" ".join(routed[job]["issues"]) if wanted else ""),
                "unexpected layout or missing issue",
            )
            if wanted and job not in invalid:
                times[job] = replay_slacks(
                    routed[job], m, {**row, "status": "complete"}, 34
                )
                verified += 6
            else:
                need(not any(row[c] for c in old.COLS), "timing on unobserved source")
        base = votes["mapped"]["chosen"]
        for r, v in votes.items():
            j = v["chosen"]
            need(
                entry[r] == j
                and int(entry[r + "_map_switch"])
                == (screen[base]["map"] != screen[j]["map"]),
                "changed decision",
            )
        if state != "complete":
            need(
                not any(saved.values())
                and not entry["best_loss_fs"]
                and all(
                    not entry[r + "_loss_fs"]
                    and entry[r + "_reduction_fs"] == ("0" if not wanted else "")
                    for r in votes
                )
                and name not in sensitive,
                "invented timing",
            )
            continue
        losses = old.regret(times)
        need(
            {k: int(v) for k, v in saved.items()} == losses
            and int(entry["best_loss_fs"]) == min(losses.values()),
            "incomplete minimum",
        )
        changed = sensitive.pop(name)
        need(changed.keys() == set(t["changed"]), "sensitivity coverage")
        for rule, v in votes.items():
            chosen = v["chosen"]
            need(
                int(entry[rule + "_loss_fs"]) == losses[chosen]
                and int(entry[rule + "_reduction_fs"]) == losses[base] - losses[chosen],
                "wrong loss",
            )
            if chosen != base:
                score_bound(times, base, chosen, changed[rule])
                for radius, limits in budgets[rule].items():
                    for i in (0, 1):
                        limits[i] += changed[rule]["endpoints"][radius][i]
    need(not clocks and not sensitive, "extra evidence")
    return verified, budgets


def run():
    audit.check()
    pred = read(ROOT / "decisions.json")
    summary = read(OUT / "summary.json")
    screen = old.report(ROOT, "abc")
    routed = {}
    for tag, pin in zip("abc", PIN, strict=True):
        buf = zlib.decompress((OUT / f"{tag}.json.z").read_bytes())
        record = json.loads(buf)
        need(
            digest(buf) == pin
            and record["phase"] == tag
            and record["physical"] is record["approved"] is False,
            "archived layouts",
        )
        need(not record["results"].keys() & routed.keys(), "duplicate implementation")
        routed.update(record["results"])
    expected = {j for name in pred["required"] for j in pred["cases"][name]["jobs"]}
    need(expected == routed.keys() and len(expected) == 110, "placement union")
    rows = table(OUT / "tasks.csv", "task")
    need(rows.keys() == pred["cases"].keys(), "incomplete ledger")
    verified, extrema = check_cases(
        pred,
        screen,
        routed,
        rows,
        table(OUT / "timing.csv", "job"),
        read(OUT / "sensitivity.json"),
    )
    first = ROOT.parent / "records/tasks.csv"
    need(digest(first.read_bytes()) == SAMPLE, "historical outcomes")
    pilot = table(first, "task")
    need(len(pilot) == 16 and pilot.keys().isdisjoint(rows), "independent task split")
    for k, group in (
        ("initial", pilot),
        ("remaining", rows),
        ("pooled_tasks", {**pilot, **rows}),
    ):
        need(summary["rules"][k].keys() == set(audit.METHODS), "unregistered method")
        for r in audit.METHODS:
            recount(group, r, summary["rules"][k][r])
    complete = [k for k, r in rows.items() if r["state"] == "complete"]
    need(
        summary["required"] == pred["required"]
        and summary["qualified_menus"] == complete
        and summary["placements"] == summary["worst_case_queries"] == 2 * len(routed)
        and summary["possible"] == 2 * len(screen)
        and summary["unobserved_placements"] == 2 * len(screen.keys() - routed.keys())
        and summary["views"] == old.COLS,
        "counts",
    )
    need(
        summary["archive_pins"] == BATCHES
        and summary["choices"] == "8bca2ff28e756df6230af0d1ea00246c1ad5a173"
        and summary["original_outcomes"] == "95f903fa63a8f4c754abfea658d31add32541bde"
        and summary["registration"] == pred["registration"]
        and summary["source"] == "7945a0682bf85b7b93d71d247660d30b403ee741"
        and summary["schema"] == "sv-selective-contrast-1"
        and summary["physical"] is summary["approved"] is False,
        "provenance",
    )
    need(
        summary["remaining_sum_bounds"]
        == (extrema if len(complete) == len(pred["required"]) else {})
        and summary["sensitivity_unit"] == "quarter fs",
        "sensitivity totals",
    )
    ex = summary["two_source_example"]
    full = old.regret(ex["periods"])
    pair = old.regret({k: ex["periods"][k] for k in "AB"})
    need(
        ex["three_losses"] == full
        and ex["two_losses"] == pair
        and pair["A"] < pair["B"]
        and full["A"] > full["B"],
        "counterexample",
    )
    need(
        all(r["agreement"] == r["mapped"] for r in rows.values())
        and summary["primary"] == "failed",
        "hypothesis",
    )
    print(
        "Checked",
        verified,
        "periods from slacks,",
        len(complete),
        "qualified menus and",
        len(rows) - len(expected) // 10,
        "unrouted menus. Checked each possible eligibility count.",
    )


if __name__ == "__main__":
    run()
