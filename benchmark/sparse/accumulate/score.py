"""Score the public forecasts once, retaining omitted placements and ties."""

import argparse
import csv
import hashlib
import io
import zlib
from collections import Counter
from itertools import combinations

from ..program import canonical, need, sha
from . import frame as F
from . import learn as L
from . import placement as P
from . import sensitivity as S

RULES = (
    "mapped",
    "fitted",
    "fixed",
    "direct",
    "unit",
    "area",
    "controls",
    "plus_sparse",
)
NOTE = "997c5d3654b12cfa71df702f2ca3857fde8e59b859cb70247add7eb5787dc56b"
COMPARISON = "c1d051a649ee7b4ecd1c6a0d21e23ffaa026862e"
DATA = P.ROOT


def csv_data(rows):
    need(
        rows and all(row.keys() == rows[0].keys() for row in rows),
        "inconsistent columns",
    )
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode("ascii")


def observations():
    forecast = P.frozen()
    programs = {}
    for phase in P.PHASES:
        group = P.read(phase, forecast)
        need(programs.keys().isdisjoint(group), "overlapping job")
        programs.update(group)
    need(programs.keys() == forecast["screen"].keys(), "missing jobs")
    return forecast, programs


def periods(entry):
    if entry["issues"]:
        return None
    results = entry["sides"]
    values = []
    for k in L.COLUMNS:
        corner, side, _ = k.split("_")
        table = results[side]["views"][corner]
        cost = 20000000 - min(s for s, _ in table["setup"])
        need(cost == table["period_fs"] and cost > 0, "setup census")
        values.append(cost)
    return values


def pair_rows(task, group, screen, table):
    selected = {}
    for tag in ("reference", "stress"):
        for x, y in group["samples"][tag]:
            labels = tuple(task + "-" + name for name in (x, y))
            need(
                labels not in selected and labels == tuple(sorted(labels)), "pair reuse"
            )
            selected[labels] = tag
    out = []
    complete = all(x is not None for x in table.values())
    for a, b in combinations(sorted(table), 2):
        mapped = screen[a]["ideal"]["period_fs"] - screen[b]["ideal"]["period_fs"]
        ticks = screen[a]["logic"]["ticks"] - screen[b]["logic"]["ticks"]
        panel = selected.pop((a, b), "other")
        need(panel != "stress" or ticks * mapped < 0, "bad stress pair")
        final = direction = wide = None
        if complete:
            final = max(table[a][:2]) - max(table[b][:2])
            product = mapped * final
            direction = (
                "reversal" if product < 0 else "preserved" if product > 0 else "tie"
            )
            wide = int(product < 0 and min(abs(mapped), abs(final)) > 50000)
        out.append(
            {
                "task": task,
                "a": a,
                "b": b,
                "sample": panel,
                "unit_difference": ticks,
                "mapped_fs": mapped,
                "typical_slower_side_fs": final,
                "result": direction if complete else "task_excluded",
                "reversal_over_50ps": wide,
            }
        )
    need(not selected, "unseen registered pair")
    return out


def cases(forecast, programs):
    tasks, rows, pairs = [], [], []
    bounds = {}
    screen = forecast["screen"]
    for p, m in F.TASKS:
        task = F.task(p, m)
        group = forecast["tasks"][task]
        jobs = group["jobs"]
        table = {j: periods(programs[j]) for j in jobs}
        bad = [j for j in jobs if table[j] is None]
        chosen = {name: group["votes"][name]["chosen"] for name in RULES}
        need(all(j in table for j in chosen.values()), "choice outside menu")
        for j in jobs:
            meta = screen[j]
            rows.append(
                {
                    "task": task,
                    "job": j,
                    "labels": " ".join(
                        sorted(k for k, v in group["aliases"].items() if v == j)
                    ),
                    "status": "excluded" if bad else "complete",
                    "issues": " ".join(programs[j]["issues"]),
                    "map": meta["map"],
                    "ticks": meta["logic"]["ticks"],
                    "mapped_fs": meta["ideal"]["period_fs"],
                    **dict(zip(L.COLUMNS, table[j] or [None] * 6, strict=True)),
                }
            )
        pairs.extend(pair_rows(task, group, screen, table))
        loss = L.loss(table) if not bad else None
        minimum = min(loss.values()) if loss else None
        oracle = sorted(k for k, v in loss.items() if v == minimum) if loss else []
        item = {
            "task": task,
            "products": p,
            "status": "excluded" if bad else "complete",
            "failed_jobs": " ".join(bad),
            "sources": len(jobs),
            "maps": group["distinct_maps"],
            "oracle_fs": minimum,
            "optimal_jobs": " ".join(oracle) if loss else None,
            "common_winner": int(minimum == 0) if loss else None,
        }
        for name, k in chosen.items():
            item.update(
                {
                    name: k,
                    name + "_fs": loss[k] if loss else None,
                    name + "_excess_fs": loss[k] - minimum if loss else None,
                }
            )
        a, b = chosen["mapped"], chosen["fitted"]
        item.update(
            changed=int(a != b),
            mapped_minus_fitted_fs=loss[a] - loss[b] if loss else None,
        )
        if loss and a != b:
            checks = S.study(table, a, b, {k: screen[k]["map"] for k in jobs})
            need(
                all(
                    v["radii"]["0"]["low"]["value_quarter_fs"]
                    == 4 * (loss[a] - loss[b])
                    for v in checks.values()
                ),
                "unperturbed loss",
            )
            bounds[task] = checks
        tasks.append(item)
    return tasks, rows, pairs, bounds


def policy(table, rule):
    result = {"complete": len(table)}
    if not table:
        return result
    values = [r[rule + "_fs"] for r in table]
    excess = [r[rule + "_excess_fs"] for r in table]
    return {
        **result,
        "sum_fs": sum(values),
        "worst_fs": max(values),
        "sum_excess_fs": sum(excess),
        "worst_excess_fs": max(excess),
        "minimax_choices": excess.count(0),
        "wins_everywhere": values.count(0),
        "over_50ps": sum(v > 50000 for v in values),
    }


def primary(table):
    if not table:
        return {"tasks": 0}
    terms = [r["mapped_minus_fitted_fs"] for r in table]
    return {
        "tasks": len(table),
        "total_fs": sum(terms),
        "changed": sum(r["changed"] for r in table),
        "improved": sum(v > 0 for v in terms),
        "equal": sum(v == 0 for v in terms),
        "worse": sum(v < 0 for v in terms),
        "min_change_fs": min(terms),
        "max_change_fs": max(terms),
    }


def pair_score(rows):
    result = {}
    for group in ("reference", "stress", "other", "all"):
        part = [r for r in rows if group == "all" or r["sample"] == group]
        counts = Counter(r["result"] for r in part)
        result[group] = {
            "pairs": len(part),
            **{k: counts[k] for k in ("reversal", "preserved", "tie", "task_excluded")},
            "both_over_50ps": sum(r["reversal_over_50ps"] or 0 for r in part),
        }
    return result


def intervals(tasks, cases):
    output = []
    for kind in ("source", "mapped"):
        for model in S.PARTITIONS:
            label = kind + "-" + model
            for ps in S.RADII:
                lo = hi = 0
                for t in tasks:
                    if t["changed"]:
                        r = cases[t["task"]][label]["radii"][str(ps)]
                        lo += r["low"]["value_quarter_fs"]
                        hi += r["high"]["value_quarter_fs"]
                output.append(
                    {
                        "unit": kind,
                        "settings": model,
                        "radius_ps": ps,
                        "tasks": len(tasks),
                        "sum_low_quarter_fs": lo if tasks else None,
                        "sum_high_quarter_fs": hi if tasks else None,
                    }
                )
    return output


def analyze(forecast, programs):
    tasks, periods, pairs, bounds = cases(forecast, programs)
    complete = [r for r in tasks if r["status"] == "complete"]
    need(
        len(tasks) == 24
        and len(periods) == 190
        and len({r["job"] for r in periods}) == 190,
        "census",
    )
    need(sha(F.HERE / "sensitivity.md") == NOTE, "supplement changed")
    model = {
        "schema": "sv-four-term-evaluation-v1",
        "physical": False,
        "approved": False,
        "freeze": P.FROZEN,
        "predictions": P.PREDICTION,
        "supplement": NOTE,
        "supplement_revision": COMPARISON,
        "inputs": sha(P.INDEX),
        "scope": "full" if len(complete) == len(tasks) else "conditional",
        "tasks": len(tasks),
        "sources": len(periods),
        "unique_maps": sum(t["maps"] for t in tasks),
        "complete_tasks": len(complete),
        "failed_jobs": sum(bool(r["issues"]) for r in periods),
        "primary": primary(complete),
        "policies": {k: policy(complete, k) for k in RULES},
        "leave_out": {
            str(p): primary([t for t in complete if t["products"] != p])
            for p in range(3)
        },
        "pairs": pair_score(pairs),
        "agreement_thresholds_quarter_fs": {
            task: {k: v["erase_quarter_fs"] for k, v in panel.items()}
            for task, panel in bounds.items()
        },
    }
    data = {
        "tasks.csv": csv_data(tasks),
        "timing.csv": csv_data(periods),
        "pairs.csv": csv_data(pairs),
        "intervals.csv": csv_data(intervals(complete, bounds)),
        "certificates.json.z": canonical(bounds),
    }
    model["uncompressed_sha256"] = {
        name: hashlib.sha256(value).hexdigest() for name, value in data.items()
    }
    return model, {**data, "summary.json": canonical(model)}


def run(record=False):
    doc, outputs = analyze(*observations())
    if record:
        need(not any((DATA / k).exists() for k in outputs), "existing score")
    for name, raw in outputs.items():
        file = DATA / name
        if record:
            with file.open("xb") as f:
                f.write(zlib.compress(raw, 9) if name.endswith(".z") else raw)
        body = file.read_bytes()
        need(
            (zlib.decompress(body) if name.endswith(".z") else body) == raw,
            "changed " + name,
        )
    print(doc["scope"], doc["primary"])
    for name, r in doc["policies"].items():
        print(name, r)
    for name, r in doc["pairs"].items():
        print(name, r)
    print(doc["leave_out"])
    return doc


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    run(cli.parse_args().record)
