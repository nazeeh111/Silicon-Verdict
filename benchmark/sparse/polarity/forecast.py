"""The last step before placement. Recompute every choice from mapped reports."""

import argparse
import csv
import io
from collections import Counter

from benchmark.product.sources import put

from ..program import canonical, need, sha
from . import evidence as E
from . import frame as F
from . import policy as P
from . import synthesis as lab

PREDICTION = F.HOME / "predictions.json"
FIT = F.HOME / "fit.json"
PICKS = F.HOME / "choices.csv"
LOCK = F.HOME / "freeze.json"
INPUTS = (
    *lab.METHODS,
    "evidence.py",
    "policy.py",
    "forecast.py",
    "../accumulate/learn.py",
    "../choices.py",
    "../fir/policy.py",
    "../fir/forecast.py",
    "../fir/evidence.py",
)


def public(tasks):
    f = io.StringIO(newline="")
    out = csv.writer(f, lineterminator="\n")
    out.writerow(
        [
            "task",
            "coefficients",
            "maps",
            *P.RULES,
            "same_prediction_map",
            "switch",
            "reference",
            "disagreement",
        ]
    )
    for name, t in sorted(tasks.items()):
        maps = t["maps"]
        picks = {k: t["votes"][k]["chosen"] for k in P.RULES}
        out.writerow(
            [
                name,
                " ".join(map(str, t["coefficients"])),
                len(set(maps.values())),
                *(picks[k].split("-", 1)[1] for k in P.RULES),
                int(t["votes"]["agreement"]["same_map"]),
                int(maps[picks["agreement"]] != maps[picks["mapped"]]),
                *(
                    " ".join("+".join(p) for p in t["samples"][which])
                    for which in ("reference", "stress")
                ),
            ]
        )
    return f.getvalue().encode("ascii")


def assemble():
    screen = E.screen()
    fit, tasks = P.select(screen)
    record = canonical(fit)
    pred = {
        "schema": "sv-polarity-forecast-1",
        "physical": False,
        "approved": False,
        "plan": F.PLAN,
        "frame": lab.POPULATION,
        "producers": E.SOURCE,
        "sources": F.frozen()[0]["sources"],
        "receipts": E.PINS,
        "programs_sha256": sha(canonical(screen)),
        "contexts": P.learn.COLUMNS,
        "fit": sha(record),
        "tasks": tasks,
        "decision": "agreement",
        "reference": "mapped",
        "predicted_lower_mean_loss": True,
    }
    products = {FIT: record, PREDICTION: canonical(pred), PICKS: public(tasks)}
    freeze = {
        "schema": "sv-polarity-freeze-1",
        "plan": F.PLAN,
        "registered": F.REG,
        "mapped": E.SOURCE,
        "physical": False,
        "approved": False,
        "products": {file.name: sha(body) for file, body in products.items()},
        "code": {rel: sha(F.HOME / rel) for rel in INPUTS},
        "archives": {phase: sha(canonical(E.load(phase))) for phase in F.MAP},
    }
    return screen, tasks, {**products, LOCK: canonical(freeze)}


def verify(record=False):
    screen, tasks, products = assemble()
    for file, body in products.items():
        need(
            (record and not file.exists()) or file.read_bytes() == body,
            "different " + file.name,
        )
    for file, body in products.items():
        if record and not file.exists():
            put(file, body)
        need(file.read_bytes() == body, "write failed " + file.name)
    return screen, tasks


def describe(tasks):
    counts = Counter()
    for name, t in tasks.items():
        picks = {r: v["chosen"] for r, v in t["votes"].items()}
        maps = t["maps"]
        counts["maps"] += len(set(maps.values()))
        counts["pairs"] += t["samples"]["pairs"]
        counts["stress"] += len(t["samples"]["stress"])
        counts["reference"] += len(t["samples"]["reference"])
        for tag, j in picks.items():
            counts["sources-" + tag] += int(j != picks["mapped"])
            counts["switch-" + tag] += int(maps[j] != maps[picks["mapped"]])
        if t["votes"]["agreement"]["same_map"]:
            counts["agree"] += 1
        if maps[picks["agreement"]] != maps[picks["mapped"]]:
            print("Changed", name, picks["mapped"], picks["agreement"])
    return dict(counts)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    rows, group = verify(args.record)
    print(len(group), "tasks", len(rows), "sources", describe(group))
    print("Forecast", sha(PREDICTION), "freeze", sha(LOCK))
