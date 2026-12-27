"""Read the freeze without importing the new fitter, policy or outcome code."""

import csv
import json
from itertools import combinations
from pathlib import Path

from .. import audit as independent
from ..audit import digest, need, regret
from ..remaining import audit as previous

HOME = Path(__file__).resolve().parent
OLD = HOME.parent / "remaining"
LABELS = independent.METHODS[:10]
BASELINES = [
    "mapped",
    "scenarios",
    "tail",
    "average",
    "controls",
    "alphabetical",
    "parent",
    "area",
    "ticks",
    "direct",
    "arithmetic",
    "filter",
    "pooled",
    "agreement",
]
PROTOCOL = "ebf60a3d72b36ae0a7e6f29bf323d65a39060d8b"
PLAN = "5101bbc201d1ad0570fe07c720c14d2843d3d23dbf9a3c3911998ca10f1edc57"


def rows(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def seal(obj):
    return digest(
        (json.dumps(obj, sort_keys=True, separators=(",", ":")) + "\n").encode()
    )


def derive(parents, matrices):
    need(set(matrices) == set("01234567") and len(parents) == 64, "folds")
    residual = {}
    for group, matrix in sorted(matrices.items()):
        training = [t for name, t in parents.items() if name[1] != group]
        need(len(training) == 56, "incorrect training split")
        beta = independent.check_weights(matrix, training)
        for name in sorted(k for k in parents if k[1] == group):
            data = parents[name]
            direct = data[name + "-direct"][0]
            z = {}
            for method in LABELS:
                x, y = data[name + "-" + method]
                dx = [v - w for v, w in zip(x, direct, strict=True)]
                z[method] = []
                for c, col in enumerate(zip(*beta, strict=True)):
                    pred = (
                        dx[0] + sum(a * b for a, b in zip(dx, col, strict=True))
                    ) / 1000
                    z[method].append(y[c] - round(pred))
            residual[name] = z
    return residual


def search(name, cases, mapped, tick):
    all_pairs = {}
    for i, j in combinations(LABELS, 2):
        margin = mapped[i] - mapped[j]
        # Count predicted reversals separately for the two directions.
        above = [(max(x[i][0], x[i][1]), max(x[j][0], x[j][1])) for x in cases]
        hits = sum((l < r and margin > 0) or (l > r and margin < 0) for l, r in above)
        all_pairs[i, j] = {
            "task": name,
            "first": i,
            "second": j,
            "margin_fs": abs(margin),
            "digest": digest(f"consensus-v1|{name}|{i}|{j}".encode("ascii")),
            "opposed": int((tick[j] - tick[i]) * margin > 0),
            "predicted_reversals": hits,
        }
    reference = sorted(
        [k for k, rec in all_pairs.items() if rec["margin_fs"]],
        key=lambda k: all_pairs[k]["digest"],
    )
    closest = sorted(reference, key=lambda k: all_pairs[k]["margin_fs"])
    directed = sorted(reference, key=lambda k: not all_pairs[k]["opposed"])
    likely = sorted(closest, key=lambda k: -all_pairs[k]["predicted_reversals"])
    for label, order in zip(
        ("reference", "margin", "simulation", "scenarios"),
        (reference, closest, directed, likely),
        strict=True,
    ):
        need(len(order) >= 3, "not enough eligible pairs")
        position = {key: idx for idx, key in enumerate(order[:3], 1)}
        for key, rec in all_pairs.items():
            rec[label] = position.get(key, 0)
    return [{k: str(v) for k, v in r.items()} for r in all_pairs.values()]


def verify_case(name, published, old, screen, residual, parent):
    jobs = [name + "-" + j for j in LABELS]
    need(published["jobs"] == jobs == old["jobs"], "source order")
    by = {j: screen[name + "-" + j] for j in LABELS}
    vectors = {j: independent.features(r) for j, r in by.items()}
    need(
        published["maps"] == {k: v["map"] for k, v in by.items()},
        "map identity",
    )
    projected = old["offsets_fs"]["filter"]
    tables = []
    for s in sorted(residual):
        table = {}
        for j in LABELS:
            representative = next(k for k in LABELS if by[k]["map"] == by[j]["map"])
            bias = residual[s][representative]
            base = projected[name + "-" + representative]
            table[j] = [bias[i] + base[i] for i in range(6)]
        tables.append(table)
    need(seal(tables) == published["scenario_sha256"], "projected tables")
    scores = [regret(table) for table in tables]
    totals = {j: [sum(z[j][c] for z in tables) for c in range(6)] for j in LABELS}
    ordered = {j: sorted(r[j] for r in scores) for j in LABELS}
    values = {
        "scenarios": {j: sum(r) for j, r in ordered.items()},
        "average": regret(totals),
        "tail": {j: sum(r[56:]) for j, r in ordered.items()},
    }
    need(values == published["costs"], "decision costs")
    mapped = {j: x[0] // 1000 for j, x in vectors.items()}
    ticks = {j: x[-1] // 10**8 for j, x in vectors.items()}
    criteria = {
        "mapped": mapped,
        **values,
        "controls": {j: mapped[j] for j in LABELS[:6]},
        "alphabetical": mapped,
        "parent": regret({k.split("-")[1]: y for k, (_, y) in parent.items()}),
        "area": {j: x[4] for j, x in vectors.items()},
        "ticks": ticks,
        "direct": {"direct": 0},
    }
    chosen = {}
    for rule, costs in criteria.items():
        ties = [j for j in LABELS if costs.get(j) == min(costs.values())]
        if rule == "alphabetical":
            ties.sort()
        chosen[rule] = {"chosen": ties[0], "ties": ties}
    for rule in previous.METHODS:
        vote = old["votes"][rule]
        need(vote["chosen"] == old["votes"]["mapped"]["chosen"], "changed comparison")
        chosen[rule] = {
            "chosen": vote["chosen"].split("-")[1],
            "ties": [k.split("-")[1] for k in vote.get("ties", [vote["chosen"]])],
        }
    need(chosen == published["votes"], "selector mismatch")
    picks = {k: v["chosen"] for k, v in chosen.items()}
    a, b = picks["mapped"], picks["scenarios"]
    row = {
        "task": name,
        **picks,
        "mapped_ties": " ".join(chosen["mapped"]["ties"]),
        "scenario_ties": " ".join(chosen["scenarios"]["ties"]),
        "map_switch": str(int(by[a]["map"] != by[b]["map"])),
        "predicted_saving_64_fs": str(values["scenarios"][a] - values["scenarios"][b]),
    }
    return row, search(name, tables, mapped, ticks)


def check():
    lock = json.loads((HOME / "freeze.json").read_bytes())
    old = json.loads((OLD / "decisions.json").read_bytes())
    decision = json.loads((HOME / "decisions.json").read_bytes())
    previous.check()
    need(
        digest((HOME / "plan.md").read_bytes())
        == lock["plan"]
        == decision["plan"]
        == PLAN
        and decision["protocol"] == PROTOCOL
        and decision["status"] == "pre_route"
        and decision["penalty"] == "1/256"
        and decision["columns"] == independent.COLS
        and decision["method_order"] == LABELS
        and decision["previous"] == lock["prior"] == previous.LOCK
        and decision["choices"] == digest((OLD / "decisions.json").read_bytes())
        and decision["physical"] is decision["approved"] is False
        and lock["physical"] is lock["approved"] is False,
        "unbound methodology",
    )
    for path, value in {**lock["files"], **lock["code"]}.items():
        need(digest((HOME / path).read_bytes()) == value, path)
    ledger = OLD / "records/tasks.csv"
    need(
        digest(ledger.read_bytes())
        == decision["ledger"]
        == "5fecae3c78be66e3c52d1aa68630ae778464d6e37ec8bfa9f47b8e60e5c6f4a1",
        "changed source ledger",
    )
    targets = set(old["cases"]) - set(old["required"])
    need(
        targets
        == {r["task"] for r in rows(ledger) if r["state"] == "skipped"}
        == decision["cases"].keys()
        and len(targets) == 37,
        "skipped set",
    )
    fir = independent.FILTER
    parent_maps = independent.report(fir, "abcd")
    parents = independent.training(fir / "records/timing.csv", parent_maps, False)
    residual = derive(parents, decision["weights"])
    need(seal(residual) == decision["bank"], "fold errors")
    screen = independent.report(OLD, "abc")
    target_maps = {v["map"] for j, v in screen.items() if j.split("-")[0] in targets}
    earlier = {v["map"] for j, v in screen.items() if j.split("-")[0] not in targets}
    earlier.update(v["map"] for v in parent_maps.values())
    earlier.update(v["map"] for v in independent.report(HOME.parent, "ab").values())
    need(len(target_maps) == 361 and target_maps.isdisjoint(earlier), "map reuse")
    decisions, sampled = [], []
    for key in sorted(targets):
        row, pairs = verify_case(
            key,
            decision["cases"][key],
            old["cases"][key],
            screen,
            residual,
            parents["f" + key[1:]],
        )
        decisions.append(row)
        sampled.extend(pairs)
    need(decisions == rows(HOME / "choices.csv"), "choice table differs")
    need(sampled == rows(HOME / "pairs.csv"), "search list differs")
    print(
        "Checked", len(decisions), "decisions,", len(sampled), "pairs, 8 held-out folds"
    )
    return decision, screen


if __name__ == "__main__":
    check()
