"""Two pre-filter fits and an endpoint rule. No filter observation is training data."""

import csv
import json
from collections import defaultdict
from fractions import Fraction as Q

from .. import choices
from ..accumulate import learn as prior
from ..program import need, sha
from . import frame as F

ACC = F.HERE.parent / "accumulate"
PENALTY = "1/256"
DATA = {
    "fit.json": "48d7fe260a65915899925fe682fc8341058ce816a6ff91b254a93c74751277f8",
    "records/timing.csv": "fd76e763db68437ce0e718d98bb6e37de314e45b49e96805afc9972fe33e79ce",
    "predictions.json": "9dc5118841f5abc2917656d632d7233735c1aee954a96ae32168287961d29f34",
}
RULES = (
    "mapped",
    "fitted",
    "updated",
    "conservative",
    "direct",
    "unit",
    "area",
    "controls",
    "plus_sparse",
)


def additional():
    for key, h in DATA.items():
        need(sha(ACC / key) == h, "prior results changed")
    doc = json.loads((ACC / "predictions.json").read_bytes())
    candidates = doc["screen"]
    points = defaultdict(dict)
    with (ACC / "records/timing.csv").open(newline="") as file:
        for row in csv.DictReader(file):
            name, j = row["task"], row["job"]
            g = points[name]
            d = candidates[j]
            need(
                row["status"] == "complete"
                and not row["issues"]
                and j in doc["tasks"][name]["jobs"]
                and j not in g
                and row["map"] == d["map"]
                and int(row["ticks"]) == d["logic"]["ticks"]
                and int(row["mapped_fs"]) == d["ideal"]["period_fs"],
                "prior source, timing or eligibility",
            )
            g[j] = (prior.inputs(d), tuple(int(row[k]) for k in prior.COLUMNS))
    need(
        len(points) == 24
        and sum(map(len, points.values())) == len(candidates) == 190
        and all(
            set(g) == set(doc["tasks"][name]["jobs"]) for name, g in points.items()
        ),
        "partial prior cohort",
    )
    return dict(points)


def train():
    old = prior.training()
    extra = additional()
    need(old.keys().isdisjoint(extra) and len(old) == 32, "unseen-task boundary")
    moments = [prior.moment(v) for v in old.values()]
    base = prior.fit(moments, PENALTY)
    saved = json.loads((ACC / "fit.json").read_bytes())
    need(
        saved["selected"] == PENALTY
        and base == [list(map(Q, r)) for r in saved["beta"][PENALTY]],
        "original coefficients changed",
    )
    update = prior.fit(moments + [prior.moment(v) for v in extra.values()], PENALTY)
    models = {"fitted": base, "updated": update}
    record = {
        "schema": "sv-filter-residuals-v1",
        "physical": False,
        "approved": False,
        "plan": F.PLAN,
        "training": {
            "three_map": choices.PIN,
            "three_periods": prior.TRAIN_PIN,
            "four": DATA,
        },
        "penalty": PENALTY,
        "features": prior.NAMES,
        "contexts": prior.COLUMNS,
        "tasks": {"fitted": 32, "updated": 56},
        "sources": {"fitted": 198, "updated": 388},
        "beta": {
            k: [[str(z) for z in row] for row in mat] for k, mat in models.items()
        },
    }
    return record, models


def pick(metric):
    best = min(metric.values())
    tied = sorted(
        [j for j, val in metric.items() if val == best],
        key=lambda j: F.METHODS.index(j.split("-", 1)[1]),
    )
    return {"chosen": tied[0], "ties": tied}


def guard(mapped, correction, den):
    """Max regret over the line segment equals max regret at its two ends."""
    need(set(mapped) == set(correction) and den > 0, "forecast mismatch")
    floor = min(mapped.values())
    regret = prior.loss(correction)
    return {k: max((mapped[k] - floor) * den, regret[k]) for k in mapped}


def decide(screen, models):
    need(screen.keys() == F.jobs("all").keys(), "missing filter")
    tasks = {}
    for i, v in F.TASKS:
        name = F.task(i, v)
        labels = F.inputs()[0]["labels"][name]
        jobs = list(dict.fromkeys(labels[m] for m in F.METHODS))
        metrics = {j: choices.stage_metrics(screen[j]) for j in jobs}
        mapped = {j: metrics[j]["period_fs"] for j in jobs}
        controls = {labels[k]: mapped[labels[k]] for k in F.BASELINES}
        sparse = labels["sparse"]
        votes = {
            "direct": pick({labels["direct"]: 0}),
            "mapped": pick(mapped),
            "unit": pick({j: metrics[j]["ticks"] for j in jobs}),
            "area": pick({j: Q(screen[j]["area_um2"]) for j in jobs}),
            "controls": pick(controls),
            "plus_sparse": pick({**controls, sparse: mapped[sparse]}),
        }
        inputs = {j: prior.inputs(screen[j]) for j in jobs}
        relative = {}
        for k in ("fitted", "updated"):
            # The relative predictions are exact integers with a common
            # denominator. Replace the earlier study's tie order with this one.
            _, delta, den = prior.predict(inputs, models[k])
            votes[k] = pick(prior.loss(delta))
            relative[k] = {
                j: [round(Q(x, den)) for x in offsets] for j, offsets in delta.items()
            }
            if k == "updated":
                votes["conservative"] = pick(guard(mapped, delta, den))
        need(set(votes) == set(RULES), "incomplete policies")
        samples = choices.panels(i, v, {j.split("-", 1)[1]: metrics[j] for j in jobs})
        tasks[name] = {
            "jobs": jobs,
            "aliases": labels,
            "votes": votes,
            "samples": samples,
            "differences_from_direct_fs": relative,
            "distinct_maps": len({screen[j]["map"] for j in jobs}),
        }
    return tasks


if __name__ == "__main__":
    doc, _ = train()
    print("Training task counts", doc["tasks"], "weight", doc["penalty"])
