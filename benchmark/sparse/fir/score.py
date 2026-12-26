"""Score the published choices for the full filter population with no reselection."""

import argparse
import json
import zlib
from collections import Counter
from fractions import Fraction

from ..accumulate import learn as L
from ..accumulate import score as counts
from ..accumulate import sensitivity as S
from ..program import canonical, need, sha
from . import frame as F
from . import place, policy, radius, routes

DIR = F.HERE / "records"
RULES = (*policy.RULES, "conventional_oracle")


def measured():
    book = place.frozen()
    all_programs = {}
    repeats = {}
    for phase in F.ROUTES:
        doc = routes.read(phase, book)
        data = doc["results"]
        need(data.keys().isdisjoint(all_programs), "duplicate occurrence")
        all_programs.update(data)
        if doc["interruption"]:
            repeats[phase] = doc["interruption"]["differences"]
    need(all_programs.keys() == book["screen"].keys(), "missing records")
    return book, all_programs, repeats


def analyze(book, records):
    need(book["screen"].keys() == records.keys(), "different circuit set")
    primary = []
    observations = []
    pairs = []
    decisions = []
    games = []
    intervals = {}
    aliases = []
    for i, v in F.TASKS:
        task = F.task(i, v)
        case = book["tasks"][task]
        choices = {key: case["votes"][key]["chosen"] for key in policy.RULES}
        names = case["jobs"]
        table = {j: counts.periods(records[j]) for j in names}
        maps = {j: book["screen"][j]["map"] for j in names}
        need(all(j in table for j in choices.values()), "policy outside menu")
        need(choices["updated"] == choices["conservative"], "guard forecast drift")
        failed = [j for j, ts in table.items() if ts is None]
        ok = not failed
        costs = L.loss(table) if ok else {}
        best = min(costs.values()) if ok else None
        controls = {case["aliases"][n] for n in F.BASELINES}
        choices["conventional_oracle"] = (
            policy.pick({j: costs[j] for j in controls})["chosen"] if ok else None
        )
        a, b = choices["mapped"], choices["fitted"]
        first = {}
        local = []
        for j in names:
            row = book["screen"][j]
            name = first.setdefault(maps[j], j)
            if name != j:
                aliases.append(
                    {
                        "task": task,
                        "a": name,
                        "b": j,
                        "matched_periods": int(table[j] == table[name])
                        if table[j] and table[name]
                        else None,
                        "matched_both_layouts": int(
                            all(
                                records[j]["sides"][s]["def_sha256"]
                                == records[name]["sides"][s]["def_sha256"]
                                for s in ("left", "right")
                            )
                        )
                        if table[j] and table[name]
                        else None,
                    }
                )
            local.append(
                {
                    "task": task,
                    "job": j,
                    "labels": " ".join(
                        label for label in F.METHODS if case["aliases"][label] == j
                    ),
                    "status": "complete" if ok else "excluded",
                    "issues": " ".join(records[j]["issues"]),
                    "map": maps[j],
                    "area_um2": row["area_um2"],
                    "ticks": row["logic"]["ticks"],
                    "mapped_fs": row["ideal"]["period_fs"],
                    **dict(
                        zip(
                            L.COLUMNS, table[j] if table[j] else [None] * 6, strict=True
                        )
                    ),
                    "loss_fs": costs.get(j),
                }
            )
        observations.extend(local)
        pairs.extend(counts.pair_rows(task, case, book["screen"], table))
        optimal = sorted(j for j, r in costs.items() if r == best)
        case_row = {
            "task": task,
            "family": i,
            "variant": v,
            "coefficients": " ".join(map(str, F.coefficients(i, v))),
            "status": "complete" if ok else "excluded",
            "failed_jobs": " ".join(failed),
            "maps": len(set(maps.values())),
            "sources": len(names),
            "oracle_fs": best,
            "optimal_jobs": " ".join(optimal),
            "common_winner": int(best == 0) if ok else None,
            "changed": int(a != b),
            "changed_map": int(maps[a] != maps[b]),
            "mapped_minus_fitted_fs": costs[a] - costs[b] if ok else None,
        }
        for key, j in choices.items():
            loss = costs.get(j)
            case_row.update(
                {
                    key: j,
                    key + "_fs": loss,
                    key + "_excess_fs": loss - best if ok else None,
                }
            )
        decisions.append(case_row)
        if ok:
            primary.append(case_row)
            games.append((table, a, b, maps))
            if a != b:
                bounds = S.study(table, a, b, maps)
                need(
                    all(
                        d["radii"]["0"]["low"]["value_quarter_fs"]
                        == 4 * (costs[a] - costs[b])
                        for d in bounds.values()
                    ),
                    "incorrect origin",
                )
                intervals[task] = bounds
    need(
        len(observations) == 640
        and len(decisions) == 64
        and len(pairs) == 2880
        and len(aliases) == 13,
        "population size",
    )
    need(
        sum(r["changed"] for r in decisions)
        == sum(r["changed_map"] for r in decisions)
        == 11,
        "decision count",
    )
    first = radius.first_ties(games)
    ranges = counts.intervals(primary, intervals)
    for row in ranges:
        t = first[row["unit"] + "-" + row["settings"]]
        tie = t["tie"]
        if primary:
            low = row["sum_low_quarter_fs"]
            high = row["sum_high_quarter_fs"]
            need(
                low <= 4 * t["sum_fs"] <= high
                and (
                    (low <= 0 <= high)
                    == (
                        tie is not None
                        and Fraction(tie["radius_ps"]) <= row["radius_ps"]
                    )
                ),
                "root or envelope inconsistency",
            )
    return (
        primary,
        {
            "tasks.csv": counts.csv_data(decisions),
            "timing.csv": counts.csv_data(observations),
            "pairs.csv.z": counts.csv_data(pairs),
            "aliases.csv": counts.csv_data(aliases),
            "offsets.json.z": canonical(intervals),
            "intervals.csv": counts.csv_data(ranges),
        },
        first,
        counts.pair_score(pairs),
    )


def group(table):
    return {
        "contrast": counts.primary(table),
        "policies": {k: counts.policy(table, k) for k in RULES},
    }


def evaluate(book, records, repeats):
    primary, products, ties, stats = analyze(book, records)
    complete = len(primary) == 64
    contrast = counts.primary(primary)
    outcome = "incomplete"
    if complete:
        diff = contrast["total_fs"]
        outcome = "lower" if diff > 0 else "higher" if diff < 0 else "equal"
    families = {i: group([r for r in primary if r["family"] == i]) for i in range(8)}
    omitted = {i: group([r for r in primary if r["family"] != i]) for i in range(8)}
    doc = {
        "schema": "sv-four-tap-verdict-v1",
        "plan": F.PLAN,
        "physical": False,
        "approved": False,
        "forecast": place.VERSION,
        "freeze": place.FREEZE,
        "routed_index": sha(F.HERE / "placed.json"),
        "prior_attempt_differences": repeats,
        "complete": complete,
        "result_fitted_mean_loss": outcome,
        "qualification": dict(
            Counter(flag for rec in records.values() for flag in rec["issues"])
        ),
        "overall": group(primary),
        "families": families,
        "leave_one_out": omitted,
        "roots": ties,
        "pairs": stats,
        "settings": list(L.COLUMNS),
        "uncompressed_sha256": {k: routes.E.digest(b) for k, b in products.items()},
    }
    return doc, products


def verify(record=False):
    doc, products = evaluate(*measured())
    for name, buf in {**products, "summary.json": canonical(doc)}.items():
        output = DIR / name
        if record and not output.exists():
            with output.open("xb") as file:
                file.write(zlib.compress(buf, 9) if name.endswith(".z") else buf)
        test = output.read_bytes()
        need(
            (zlib.decompress(test) if name.endswith(".z") else test) == buf,
            "stale " + name,
        )
    return doc


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    d = verify(p.parse_args().record)
    print(
        "Frozen forecast",
        place.VERSION,
        "mean fitted loss",
        d["result_fitted_mean_loss"],
    )
    print("Primary", d["overall"]["contrast"], "flags", d["qualification"])
    print(
        "Families", {k: v["contrast"].get("total_fs") for k, v in d["families"].items()}
    )
    for k, v in d["overall"]["policies"].items():
        print(k, v)
    print("Pairs", d["pairs"])
    print("First possible ties", json.dumps(d["roots"], sort_keys=True))
    print("Prior attempts", d["prior_attempt_differences"])
