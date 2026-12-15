"""Freeze the remaining 88 tasks and fit the second choice from the first 32 only."""

import argparse
import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "gain"))
import compiler as c
from compiler import encoded, hashfile, r, require, sha

PLAN = "f332c6afeaa0747ed5f407ed8103b76e8bf0b3c305c647463f1b3d86ea72b82c"
COSTS = "094070d6ac859a202df78af92b78479c879fbac79635e9a02a5e6d40b914ca99"
SHEET = c.ROOT / "costs.csv"
SIDES = ("north", "south")
OPTIONS = ("signed", "analytic", "learned", "joint", "binary", "shared")
DATA = HERE / "records"
LOCK = DATA / "programs.json"
TRAIN = DATA / "training.json"
PIN = "67df357ca52249c10b895404cb544f3e6e5d6822919529788428e8f25b8aa1c7"


def frames():
    require(hashfile(HERE / "plan.md") == PLAN, "different protocol")
    ordered = sorted(c.FRAME, key=lambda name: sha(("sv-gain-v1|" + name).encode()))
    require(ordered[:32] == c.panel() and len(set(ordered)) == 120, "cohort identity")
    return {"north": ordered[32:76], "south": ordered[76:]}


def unique(models):
    anchor = models["split"]
    seen = {anchor["source"]}
    for m in OPTIONS:
        source = models[m]["source"]
        if source not in seen:
            seen.add(source)
            yield m


def train(book):
    require(
        hashfile(SHEET) == COSTS and book["frame"] == c.panel(),
        "development cost binding",
    )
    with SHEET.open(newline="") as stream:
        data = list(csv.DictReader(stream))
    records = {(v["task"], v["method"]): v for v in data}
    require(
        len(data) == len(records) == 288 and {k for k, _ in records} == set(c.panel()),
        "wrong training set",
    )
    rows = []
    for k in c.panel():
        models = book["programs"][k]

        def entry(m, t=k, programs=models):
            p = programs[m]
            row = records[t, m]
            obj = r.Program(*c.FRAME[t], p["ops"])
            pair = [int(row[j]) for j in ("left", "right")]
            routed = int(row["target"])
            ideal = int(row["mapped_fs"])
            require(
                sha(obj.render().encode()) == p["source"] == row["rtl"]
                and min(*pair, ideal) > 0
                and max(pair) == routed,
                "invalid training outcome",
            )
            return p["source"], r.features(obj.ops), ideal, routed

        src, baseline, ideal, target = entry("split")
        for method in unique(models):
            code, features, i, t = entry(method)
            rows.append(
                {
                    "task": k,
                    "partner": method,
                    "source": code,
                    "anchor": src,
                    "features": [list(features), list(baseline)],
                    "mapped": [i, ideal],
                    "routed": [t, target],
                    "gain": round(100 * (target - t) / target if i < ideal else 0, 12),
                }
            )
    require(
        len({(v["source"], v["task"]) for v in rows}) == len(rows)
        and all(v["source"] != v["anchor"] for v in rows),
        "partner alias",
    )
    return rows


def propose(models, beta, old):
    prior = c.decisions(models, old)
    pairs = {name: ["signed", partner] for name, partner in prior["partners"].items()}
    require(pairs["split"] == ["signed", "split"], "no distinct Split source")
    pairs["anchor"] = ["split", "signed"]
    scores = {}
    base = r.features(models["split"]["ops"])
    for k in unique(models):
        raw, z = c.transform(r.features(models[k]["ops"]), base)
        scores[k] = {
            "prior": round(raw * 1e6),
            "corrected": round((raw + c.dot(z, beta)) * 1e6),
        }
    second = max(scores, key=lambda k: scores[k]["corrected"])
    pairs["adaptive"] = ["split", second]
    require(
        all(models[a]["source"] != models[b]["source"] for a, b in pairs.values()),
        "same source",
    )
    return {"pairs": pairs, "scores": scores, "signed": prior["scores"]}


def create(exhaustive=True):
    old = c.load()
    training = train(old)
    fitted = c.fit(training)
    groups = frames()
    output = {
        "schema": "sv-split-1",
        "protocol": PLAN,
        "development": c.REGISTER,
        "costs": COSTS,
        "training": sha(encoded(training)),
        "beta": fitted,
        "methods": list(c.METHODS),
        "cohorts": groups,
        "programs": {},
        "choices": {},
        "selection": {},
        "physical": False,
        "approved": False,
    }
    for side in SIDES:
        for t in groups[side]:
            models, selection = c.new_case(t, old["prior_compiler"], exhaustive)
            output["programs"][t] = models
            output["choices"][t] = propose(models, fitted, old["beta"])
            output["selection"][t] = selection
            print(side, t, output["choices"][t]["pairs"]["adaptive"], flush=True)
    return output, training


def verify():
    require(hashfile(LOCK) == PIN, "different split register")
    ledger = json.loads(LOCK.read_bytes())
    book = c.load()
    trained = train(book)
    beta = c.fit(trained)
    groups = frames()
    tasks = groups["north"] + groups["south"]
    require(
        len(set(tasks)) == 88
        and not set(tasks).intersection(c.panel())
        and set(tasks)
        == set(ledger["choices"])
        == set(ledger["programs"])
        == set(ledger["selection"])
        and ledger["schema"] == "sv-split-1"
        and ledger["protocol"] == PLAN
        and ledger["costs"] == COSTS
        and ledger["development"] == c.REGISTER
        and ledger["training"] == hashfile(TRAIN)
        and TRAIN.read_bytes() == encoded(trained)
        and ledger["cohorts"] == groups
        and ledger["beta"] == beta
        and ledger["methods"] == list(c.METHODS)
        and ledger["physical"] is ledger["approved"] is False,
        "wrong tasks, estimator or provenance",
    )
    for task in tasks:
        source = ledger["programs"][task]
        require(
            set(source) == set(c.METHODS)
            and propose(source, beta, book["beta"]) == ledger["choices"][task],
            "changed policy or source",
        )
        for key, item in source.items():
            v = c.candidate(*c.FRAME[task], key, ledger["selection"][task]["choice"])
            design = r.Program(*c.FRAME[task], v)
            require(
                [list(x) for x in design.ops] == item["ops"]
                and item["adders"] == design.adders
                and sha(design.render().encode()) == item["source"],
                "program differs",
            )
    return ledger


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--issue", action="store_true")
    cli.add_argument("--exhaustive", action="store_true")
    args = cli.parse_args()
    if args.issue or args.exhaustive:
        book, rows = create(True)
        if args.issue:
            require(PIN is None, "immutable register")
            DATA.mkdir(exist_ok=True, parents=True)
            for dst, raw in ((TRAIN, encoded(rows)), (LOCK, encoded(book))):
                with dst.open("xb") as f:
                    f.write(raw)
        require(
            LOCK.read_bytes() == encoded(book) and TRAIN.read_bytes() == encoded(rows),
            "regeneration changed",
        )
        print("PROGRAMS", hashfile(LOCK), len(rows))
    if not args.issue:
        print("VERIFIED", len(verify()["programs"]))
