"""Generate or check complete and withheld outcomes from the sealed panels."""

import argparse
import json
from collections import Counter
from fractions import Fraction as Q

import evidence
import frame as f
import route_lock
import scoreboard as s

TARGET = f.DATA / "results.json"
DETAIL = f.DATA / "task-results.json"


def clean(v):
    if isinstance(v, Q):
        return str(v)
    if isinstance(v, dict):
        return {k: clean(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [clean(x) for x in v]
    return v


def authenticated():
    route_lock.verify()
    book = f.read()
    indexed = json.loads(evidence.LOCK.read_bytes())
    f.require(indexed == evidence.index(), "stale lock")
    phases = {}
    for name in f.STAGES:
        rec, data = evidence.names(name)
        doc = json.loads(data.read_bytes())
        evidence.validate(
            name, book, json.loads(rec.read_bytes()), doc, phases.get("map")
        )
        phases[name] = doc
    return (
        book,
        json.loads(evidence.run.PREDICTIONS.read_bytes())["decisions"],
        {key: doc["observations"] for key, doc in phases.items()},
    )


def prepare(task, source, forecast):
    by_label = {}
    hashes = {}
    for m in f.METHODS:
        item = source[task + "_" + m]
        ideal = item["map"]["ideal"]["period_fs"]
        hashes[m] = item["identities"]["base"]
        calibrated = Q(forecast["calibrated_fs"][m])
        f.require(
            calibrated == ideal + Q(forecast["adjustment_fs"][m]), "unbound correction"
        )
        ice = item["fpga"]
        by_label[m] = {
            "ideal": ideal,
            "calibrated": calibrated,
            "depth": ice["depth"],
            "ticks": ice["ticks"],
            "fpga": ice["route_ps"],
        }
    return by_label, hashes


def analyse(book, forecast, panels):
    f.require(
        f.METHODS == s.METHODS
        and f.STAGES[1:] == s.RAW
        and set(panels) == set(f.STAGES),
        "order",
    )
    ordinary = book["sample"]
    stress = book["stress"]
    tasks = ordinary + stress
    expected = {t + "_" + m for t in tasks for m in f.METHODS}
    f.require(
        len(set(tasks)) == len(tasks) == len(forecast) == 32
        and len(ordinary) == 24
        and all(set(p) == expected for p in panels.values()),
        "panel size",
    )
    valid = {}
    problems = {}
    tally = Counter()
    for t in tasks:
        reasons = {}
        for m in f.METHODS:
            k = t + "_" + m
            for phase in s.RAW:
                entry = panels[phase][k]
                if "failure" in entry:
                    f.require(bool(entry["failure"]), "incomplete failure")
                    issues = ["failure"]
                else:
                    issues = evidence.run.judgment.qualify(entry["routed"])
                    f.require(entry["issues"] == issues, "inconsistent qualification")
                if issues:
                    reasons[m + "/" + phase] = issues
                    tally.update(issues)
        if reasons:
            problems[t] = reasons
            continue
        methods, hashes = prepare(t, panels["map"], forecast[t])
        valid[t] = {}
        for corner in s.CORNERS:
            values = {
                m: {
                    phase: panels[phase][t + "_" + m]["routed"]["views"][corner][
                        "period_fs"
                    ]
                    for phase in s.RAW
                }
                for m in f.METHODS
            }
            valid[t][corner] = s.evaluate(methods, forecast[t], hashes, values)
    details = {
        "physical": False,
        "approved": False,
        "qualified": valid,
        "excluded": problems,
    }
    counts = {
        "attempt_slots": len(expected) * len(s.RAW),
        "reported_failures": tally["failure"],
        "issue_counts": dict(tally),
        "unqualified_slots": sum(len(q) for q in problems.values()),
        "qualified_tasks": len(valid),
    }
    panels_out = {
        name: {corner: s.cohort(keys, valid, corner) for corner in s.CORNERS}
        for name, keys in (("sample", ordinary), ("stress", stress))
    }
    summary = {
        "physical": False,
        "approved": False,
        "evidence": "modeled_asic",
        "inventory": counts,
        "cohorts": panels_out,
        "regret_unit": "percent",
        "difference": "calibrated_minus_ideal_percentage_points",
        "precision": "exact integers or fraction strings",
        "time_unit": "fs",
    }
    return summary, details


def run(write=False):
    top, rows = analyse(*authenticated())
    schedule = f.hashfile(evidence.LOCK)
    rows["evidence_sha256"] = schedule
    body = f.encoded(clean(rows))
    header = f.encoded(
        clean({**top, "evidence_sha256": schedule, "detail_sha256": f.sha(body)})
    )
    for path, raw in ((DETAIL, body), (TARGET, header)):
        if write and not path.exists():
            with path.open("xb") as stream:
                stream.write(raw)
        f.require(path.read_bytes() == raw, "score drift " + path.name)
    print(f.hashfile(TARGET), top["inventory"])
    for cohort in ("sample", "stress"):
        q = top["cohorts"][cohort]["tt"]
        current = q["cohort"] or q["complete_cases"]
        print(
            cohort,
            "cohort" if q["cohort"] else "complete cases only",
            len(q["included"]),
            "of",
            q["expected"],
        )
        if current:
            print(
                "Calibrated - Ideal",
                float(current["paired"]["mean"]),
                "pp",
                "prediction",
                q["lower_loss_prediction"],
            )
            print(
                "loss",
                {
                    m: round(float(item["mean"]), 5)
                    for m, item in current["strategies"].items()
                },
            )
    print("No physical measurements or approval. HOLD.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--issue", action="store_true")
    run(p.parse_args().issue)
