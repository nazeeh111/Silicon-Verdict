"""Replay predeclared baselines and exact primary regret for the three fixed menus."""

import argparse
import itertools
import json
import sys
from fractions import Fraction as Q
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import readback as rd

REGISTRATION = "4f21399c1af833b1a99ef57dd9fc13424bdcb46c"


def inspect_stages():
    for name, log, stage in [
        ("choices.json.z", "choice-report.json", "select"),
        ("audit.json.z", "audit-report.json", "audit"),
    ]:
        doc = rd.public_file(log)
        needle = (
            "d9de5f519413df6a78878d6ff0e18bfb29bc5d7cebb30d87cd29062a12d5672b"
            if stage == "select"
            else "8f8496e172594a8c8a228e408d3ef614af46ff9f4552de26227203abf15a777c"
        )
        rd.require(
            rd.sha(rd.seq(rd.public_file(name))) == doc["records_sha256"] == needle,
            "archive digest",
        )
        actual, _ = rd.public(stage == "audit")
        rd.equal(doc["summary"], actual)
        rd.equal(doc["frozen"], rd.FROZEN)
        rd.equal(doc["stage"], stage)
        rd.equal(doc["hardware_measurements"], 0)


def priority(data, order, seeds):
    queries = []
    seen = {m: {} for m in order}
    chosen = None
    best = None
    for name in order:
        for s in seeds:
            value = data[name][s]
            queries.append([name, s])
            seen[name][s] = value
            if best is not None and value >= best:
                break
        if len(seen[name]) == len(seeds):
            score = max(seen[name].values())
            if best is None or score < best:
                chosen, best = name, score
    rd.require(rd.safe(seen, chosen, len(seeds)), "priority certificate")
    return queries, chosen


def score(data, queries, option):
    objective = {m: max(row.values()) for m, row in data.items()}
    best = min(objective.values())
    first = queries[0][0]
    rd.require(best == objective[option], "positive regret")
    rd.require(len({tuple(k) for k in queries}) == len(queries), "duplicate job")
    return {
        "jobs": len(queries),
        "requested": queries,
        "first_design": first,
        "first_excess": str(objective[first] / best - 1),
        "choice": option,
        "achieved_excess": str(objective[option] / best - 1),
        "above_minimum": len(queries) - (len(data) + len(data[first]) - 1),
    }


def build():
    inspect_stages()
    freeze = rd.public_file("frozen.json")["freeze"]
    early = rd.public_file("choices.json.z")
    observed, matrix = rd.public(True)
    analyses = {}
    for label, record in observed.items():
        info = freeze[label]
        ids = info["plan"]["order"]
        seeds = info["plan"]["seeds"]
        entries = matrix[label]
        scores = {name: max(line.values()) for name, line in entries.items()}
        specs = {m: d["metrics"] for m, d in info["designs"].items()}
        queries = [
            [v["design"], v["seed"]] for v in early[label]["declaration"]["events"]
        ]
        rows = {"actual": score(entries, queries, record["chosen"])}
        controls = {"declared": ids}
        inversions = {}
        for proxy in ("lut", "depth"):
            controls[proxy] = sorted(ids, key=lambda m, p=proxy, v=specs: v[m][p])
            pairs = {"ties": [], "reversed": [], "agree": []}
            for a, b in itertools.combinations(ids, 2):
                gap = (scores[a] - scores[b]) * (specs[a][proxy] - specs[b][proxy])
                category = "ties" if not gap else "reversed" if gap < 0 else "agree"
                pairs[category].append([a, b])
            inversions[proxy] = pairs
        for key, order in controls.items():
            q, w = priority(entries, order, seeds)
            rows[key] = score(entries, q, w)
        rows["all"] = score(
            entries, [[m, s] for m in ids for s in seeds], min(ids, key=scores.get)
        )
        analyses[label] = {
            "objective_ps": {m: str(v) for m, v in scores.items()},
            "values_ps": {
                m: {str(s): str(x) for s, x in y.items()} for m, y in entries.items()
            },
            "comparisons": inversions,
            "policies": rows,
            "lut_depth": {m: [specs[m]["lut"], specs[m]["depth"]] for m in ids},
            "first_margin_ps": record["first_margin_ps"],
            "unique_winner": len(record["winners"]) == 1,
        }
    return {
        "selection_commit": REGISTRATION,
        "timing_reports": 27,
        "board_or_chip_measurements": 0,
        "seed_order": [17, 53, 97],
        "tasks": analyses,
        "evidence": "iCE40 nextpnr timing estimates. Declared, LUT and depth are replays.",
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    cli.add_argument("--first", action="store_true")
    args = cli.parse_args()
    d = build()
    path = HERE / "comparison.json"
    buf = (json.dumps(d, sort_keys=True, indent=2) + "\n").encode("ascii")
    if args.first:
        with path.open("xb") as f:
            f.write(buf)
    rd.require(path.read_bytes() == buf, "comparison changed")
    for name, row in d["tasks"].items():
        print(name, "jobs", {k: r["jobs"] for k, r in row["policies"].items()})
        print(
            "first-choice excess (%)",
            {
                k: round(100 * float(Q(r["first_excess"])), 5)
                for k, r in row["policies"].items()
            },
        )
        print("comparisons", row["comparisons"])
        print("minimum lead (ps)", int(Q(row["first_margin_ps"])))
    print("Verified three original choices, ten audit jobs, all layouts.", rd.sha(buf))
