"""Replay the entire published conditional census using only the standard library."""

import argparse
import csv
import gzip
import json
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

BASE = Path(__file__).resolve().parent
RECORDS = BASE / "records"
PILOT = BASE.parent / "deployment/records"
SIDES = ("base", "exchange")
CORNERS = ("ff", "tt", "ss")
LABELS = ("interval", "midpoint", "low", "high", "corrected")
BUDGET = 8
GAP = 50_000


def ensure(x, why):
    if not x:
        raise ValueError(why)


def sha(raw):
    return sha256(raw).hexdigest()


def prior():
    book = json.loads((PILOT / "shared.json").read_bytes())["arms"]
    seeds = {v["word"] for b in book.values() for v in [b["target"], *b["draw"]]}
    training = {}
    with (PILOT / "conditional/rows.csv").open(newline="") as stream:
        for item in csv.DictReader(stream):
            k = item["assignment"], item["request"]
            value = int(item["required_fs"])
            ensure(
                item["status"] == "exact" and training.setdefault(k, value) == value,
                "pilot disagreement",
            )
    ensure(len(seeds) == 27 and len(training) == 600, "training set")
    return seeds, training


def observation(tasks, results, index):
    identity = []
    deltas = []
    headroom = []
    for side in SIDES:
        for c in CORNERS:
            costs = []
            for k in tasks["paths"][side]:
                t = results["observations"][side][c][k]
                ensure(
                    t["status"] == "exact"
                    and type(t["fs"]) is int
                    and t["fs"] > 0
                    and t["input"] == index["scripts"][side][c][k],
                    "unconfirmed period",
                )
                identity.append((side, t["input"]))
                costs.append(t["fs"])
            ensure(len(costs) == 4, "wrong lane count")
            a, b, x, y = costs
            deltas.extend((x - a, y - b))
            headroom.append(min(costs) - index["controls"][side][c])
    return tuple(identity), min(headroom), tuple(deltas)


def fixed(targets, demand, method):
    def sortkey(k):
        t = targets[k]
        if method == "draw":
            val = sha(f"cross-layout|{t['arm']}|{t['bit']}|{t['word']}".encode())
            return val, t["bit"], t["word"]
        v = t["estimates"][method]
        return -v["score"], v["winner"], t["bit"], t["word"]

    ranked = sorted(targets, key=sortkey)
    ensure(demand == ranked[:BUDGET], "post-hoc shortlist")
    return ranked


def derive(mode, item, head, delta):
    p = item["estimates"][mode]
    w = p["winner"]
    oriented = [d if w == 0 else -d for d in delta]
    choices = [min(p["headroom"], v) for v in p["leads"]]
    ensure(
        p["score"] == max(choices) and w == choices.index(max(choices)), "forecast link"
    )
    tag = (
        "agreement"
        if min(oriented) > 0
        else "reversal"
        if max(oriented) < 0
        else "mixed"
    )
    attainable = max(min(delta), -max(delta)) > GAP and head > GAP
    margin = min(min(oriented), head)
    regret = [max(0, -t) for t in oriented]
    return tag, attainable, margin, regret, min(oriented), choices[0] == choices[1]


def inspect():
    raw = (RECORDS / "orders.csv").read_bytes()
    x = json.loads((RECORDS / "response.json").read_bytes())
    selected = json.loads((BASE / "selection.json").read_bytes())
    score = json.loads((RECORDS / "scores.json").read_bytes())
    forecast = gzip.decompress((BASE / "forecasts.json.gz").read_bytes())
    data = gzip.decompress((BASE / "paths.json.gz").read_bytes())
    issued = json.loads(forecast)
    plans = issued["rows"]
    inputs = json.loads(data)
    ensure(
        not any(
            o[k] for o in (x, selected, score, inputs) for k in ("physical", "approved")
        )
        and sha(forecast) == score["registration"] == x["registration"]
        and sha(data) == x["paths"] == selected["paths"]
        and x["plan"] == sha((BASE / "plan.md").read_bytes())
        and selected == issued["summary"]
        and score["orders"] == sha(raw)
        and not score["withheld"]
        and x["controls"] == {"flags": [], "settings": 600},
        "sealed population",
    )
    seeds, training = prior()
    calls = {}
    known = set()
    for s in SIDES:
        for c in CORNERS:
            group = x["observations"][s][c]
            ensure(
                set(group) == set(issued["scripts"][s][c]) == set(inputs["paths"][s]),
                "script sets",
            )
            for k, v in group.items():
                j = s, v["input"]
                ensure(
                    issued["scripts"][s][c][k] == j[1] and calls.setdefault(j, v) == v,
                    "changed input",
                )
                if j in training:
                    ensure(training[j] == v["fs"], "changed training period")
                    known.add(j)
    ensure(
        len(calls) == x["scripts"] == 15054 and len(known) == 600,
        "missing training data",
    )
    rows = list(csv.DictReader(raw.decode().splitlines()))
    ensure(
        len(rows) == len(plans) * 5 == 21325 and set(plans) == set(inputs["tasks"]),
        "missing population",
    )
    roster = defaultdict(dict)
    answer = {}
    classes = {}
    groups = defaultdict(set)
    index = {"scripts": issued["scripts"], "controls": inputs["controls"]}
    points = {}
    for i, (name, item) in enumerate(sorted(plans.items())):
        task = inputs["tasks"][name]
        ids, head, delta = observation(task, x, index)
        overlap = sum(z in training for z in ids)
        group = "pilot" if item["word"] in seeds else "shared" if overlap else "new"
        ensure(
            overlap == item["pilot_matches"]
            and item["set"] == group
            and all(item[k] == task[k] for k in ("arm", "word", "bit", "group")),
            "training leakage",
        )
        ensure(
            classes.setdefault(ids, (head, delta)) == (head, delta),
            "changed answer on repeated input",
        )
        arm = item["arm"]
        roster[group, arm][name] = item
        groups[group, arm].add(ids)
        points[name] = ids
        for j, method in enumerate(LABELS):
            entry = item["estimates"][method]
            tag, possible, margin, regret, lead, tied = derive(
                method, item, head, delta
            )
            actual = [
                name,
                arm,
                group,
                item["word"],
                item["bit"],
                item["group"],
                overlap,
                method,
                entry["winner"],
                entry["score"],
                tag,
                lead,
                head,
                margin,
                possible,
                margin > GAP,
                margin > GAP and entry["score"] > GAP,
                " ".join(map(str, regret)),
            ]
            ensure(
                list(rows[i * 5 + j].values()) == list(map(str, actual)),
                "incorrect CSV cell",
            )
            answer[name, method] = (tag, margin, tied, possible, head, regret)
    table = {}
    for (group, arm), tasks in sorted(roster.items()):
        study = score["groups"][group][arm]
        plan = selected["groups"][group][arm]
        entry = {
            "commands": len(tasks),
            "unique_scripts_tuples": len(groups[group, arm]),
            "methods": {},
        }
        ensure(study["n"] == plan["n"] == len(tasks), "assignment size")
        for rule in (*LABELS, "draw"):
            method = "midpoint" if rule == "draw" else rule
            first = plan["shortlists"][rule]
            ranking = fixed(tasks, first, rule)
            p = study["policies"][rule]
            counts = Counter()
            kept = set()
            distinct = []
            for name in ranking:
                tag, margin, tie, possible, head, regret = answer[name, method]
                counts[tag] += 1
                counts["tied"] += int(tie)
                counts["possible"] += int(possible)
                counts["passes"] += int(margin > GAP)
                counts["tie_reversals"] += int(tie and tag == "reversal")
                counts["clears_control"] += int(head > GAP)
                counts["total_loss_fs"] += sum(regret)
                if points[name] not in kept:
                    kept.add(points[name])
                    distinct.append(name)
            pop = p["population"]
            ensure(
                counts["possible"] == pop["possible"]
                and counts["passes"] == pop["actual_passes"]
                and all(
                    pop["orders"].get(k, 0) == counts[k]
                    for k in ("agreement", "reversal", "mixed")
                ),
                "wrong totals",
            )

            def qualified(names, m=method):
                return sum(answer[n, m][1] > GAP for n in names)

            for k in (1, 8):
                b = p["budgets"][str(k)]
                ensure(
                    b["targets"] == first[:k]
                    and b["passes_bounds"] == [qualified(first[:k])] * 2,
                    "budget",
                )
            entry["methods"][rule] = {
                **dict(counts),
                "first_eight": qualified(first),
                "distinct_in_eight": len({points[n] for n in first}),
                "distinct_passes_in_eight": len(
                    {points[n] for n in first if answer[n, method][1] > GAP}
                ),
                "skip_duplicate_passes": qualified(distinct[:BUDGET]),
                "skip_duplicate_trials": len(distinct[:BUDGET]),
                "distinct_paths_with_opportunity": sum(
                    answer[n, method][3] for n in distinct
                ),
                "unique_reversals": sum(
                    answer[n, method][0] == "reversal" for n in distinct
                ),
                "unique_mixed": sum(answer[n, method][0] == "mixed" for n in distinct),
            }
        table.setdefault(group, {})[arm] = entry
    total = {
        m: sum(q["methods"][m]["first_eight"] for q in table["new"].values())
        for m in (*LABELS, "draw")
    }
    ensure(
        total["corrected"] - total["midpoint"]
        == score["primary"]["difference_of_verified_counts"],
        "primary",
    )
    return {
        "physical": False,
        "approved": False,
        "evidence": "conditional_static_timing",
        "post_study": True,
        "csv": sha(raw),
        "table": table,
        "primary_counts": total,
        "scripts": len(calls),
        "trials": len(plans),
        "script_tuples": len(classes),
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    result = inspect()
    path = RECORDS / "dependence.json"
    buf = (json.dumps(result, indent=2, sort_keys=True) + "\n").encode()
    if args.record:
        with path.open("xb") as f:
            f.write(buf)
    ensure(buf == path.read_bytes(), "dependence report")
    print("CHECKED", result["primary_counts"], result["script_tuples"], result["csv"])
