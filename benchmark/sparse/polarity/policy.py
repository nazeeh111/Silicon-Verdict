"""Exact choice rules. No target placements are inputs to any calculation."""

import csv
import json
from collections import defaultdict
from fractions import Fraction as Q

from .. import choices
from ..accumulate import learn
from ..fir import forecast as old
from ..fir import policy as selection
from ..program import need, sha
from . import frame as F

PENALTY = "1/256"
RULES = (
    "mapped",
    "agreement",
    "arithmetic",
    "filter",
    "pooled",
    "parent",
    "direct",
    "controls",
    "area",
    "ticks",
)
FITS = ("arithmetic", "filter", "pooled")
HISTORY = {
    "predictions.json": "1ae9f89119cb75fe74d57514ba963819444fc02c6850d07072d33f332314caa4",
    "records/timing.csv": "78601c8c9d43edb9d7d8755e47fc198ca168ff6892c10cc02ee62cd23592c1f2",
    "fit.json": "708437d0e498f65850feefafbeb5d8a994a8b35ae243911e8efcc6e47d7142dc",
    "freeze.json": "c49bf6db51a23c71b87a44ad0e760de58932548ee1bdf9bc4fed626b87fb3f45",
}


def filters():
    home = F.parent.HERE
    need(all(sha(home / k) == v for k, v in HISTORY.items()), "parent changed")
    history = old.check()
    points = defaultdict(dict)
    with (home / "records/timing.csv").open(newline="") as file:
        for row in csv.DictReader(file):
            task, label = row["task"], row["job"]
            rec = history["screen"][label]
            need(
                label in history["tasks"][task]["jobs"]
                and label not in points[task]
                and row["status"] == "complete"
                and not row["issues"]
                and row["map"] == rec["map"]
                and row["area_um2"] == rec["area_um2"]
                and int(row["ticks"]) == rec["logic"]["ticks"]
                and int(row["mapped_fs"]) == rec["ideal"]["period_fs"],
                "mismatched training row",
            )
            points[task][label] = (
                learn.inputs(rec),
                tuple(int(row[k]) for k in learn.COLUMNS),
            )
    need(
        len(points) == 64
        and sum(map(len, points.values())) == 640
        and all(set(history["tasks"][k]["jobs"]) == set(v) for k, v in points.items()),
        "parent training population",
    )
    return dict(points)


def train():
    sums = learn.training()
    prior = filters()
    need(
        len(sums) == 32
        and sum(map(len, sums.values())) == 198
        and sums.keys().isdisjoint(prior),
        "arithmetic training population",
    )
    a = [learn.moment(rows) for rows in sums.values()]
    b = [learn.moment(rows) for rows in prior.values()]
    models = {
        key: learn.fit(rows, PENALTY)
        for key, rows in zip(FITS, (a, b, a + b), strict=True)
    }
    saved = json.loads((F.parent.HERE / "fit.json").read_bytes())
    need(
        models["arithmetic"] == [list(map(Q, r)) for r in saved["beta"]["fitted"]],
        "arithmetic weights changed",
    )
    record = {
        "schema": "sv-polarity-fit-1",
        "physical": False,
        "approved": False,
        "columns": learn.COLUMNS,
        "features": learn.NAMES,
        "penalty": PENALTY,
        "parents": HISTORY,
        "sum_maps": choices.PIN,
        "sum_time": learn.TRAIN_PIN,
        "tasks": [32, 64, 96],
        "sources": [198, 640, 838],
        "weights": {
            k: [[str(z) for z in row] for row in fit] for k, fit in models.items()
        },
    }
    return record, models, prior


def predictions(features, matrix):
    """Return exact differences in fs. Within-task centering cancels."""
    raw = {
        j: [
            (x[0] + sum(v * b for v, b in zip(x, w, strict=True))) / learn.FS
            for w in zip(*matrix, strict=True)
        ]
        for j, x in features.items()
    }
    (reference,) = [y for k, y in raw.items() if k.endswith("-direct")]
    return {
        j: [v - base for v, base in zip(values, reference, strict=True)]
        for j, values in raw.items()
    }


def agreement(votes, maps):
    arithmetic, filters = (votes[k]["chosen"] for k in FITS[:2])
    agreed = maps[arithmetic] == maps[filters]
    choice = filters if agreed else votes["mapped"]["chosen"]
    return {"chosen": choice, "same_map": agreed, "fallback": not agreed}


def decide(i, v, rows, models, history):
    name = F.name(i, v)
    labels = F.frozen()[0]["aliases"][name]
    jobs = list(dict.fromkeys(labels[m] for m in F.LABELS))
    metrics = {j: choices.stage_metrics(rows[j]) for j in jobs}
    maps = {j: rows[j]["map"] for j in jobs}
    mapped = {j: metrics[j]["period_fs"] for j in jobs}
    fit_inputs = {j: learn.inputs(rows[j]) for j in jobs}
    parent_rows = history[F.parent.task(i, v)]
    previous = learn.loss({j: y for j, (_, y) in parent_rows.items()})
    # Carry the old method across to its new representative, never its timing.
    parents = {labels[j.split("-", 1)[1]]: cost for j, cost in previous.items()}
    need(parents.keys() == maps.keys(), "mismatched parent menu")
    votes = {
        "direct": selection.pick({labels["direct"]: 0}),
        "mapped": selection.pick(mapped),
        "parent": selection.pick(parents),
        "controls": selection.pick(
            {labels[m]: mapped[labels[m]] for m in F.parent.BASELINES}
        ),
        "area": selection.pick({j: Q(rows[j]["area_um2"]) for j in jobs}),
        "ticks": selection.pick({j: metrics[j]["ticks"] for j in jobs}),
    }
    contrasts = {}
    for key in FITS:
        periods = predictions(fit_inputs, models[key])
        votes[key] = selection.pick(learn.loss(periods))
        contrasts[key] = {j: list(map(round, values)) for j, values in periods.items()}
    votes["agreement"] = agreement(votes, maps)
    need(votes.keys() == set(RULES), "missing choices")
    subset = choices.panels(i, v, {j.split("-", 1)[1]: metrics[j] for j in jobs})
    return {
        "jobs": jobs,
        "maps": maps,
        "votes": votes,
        "samples": subset,
        "coefficients": F.coefficients(i, v),
        "source_aliases": labels,
        "from_direct_fs": contrasts,
        "parent_losses_fs": parents,
    }


def select(rows):
    need(rows.keys() == F.frozen()[1].keys(), "incomplete screen")
    record, models, history = train()
    tasks = {F.name(i, v): decide(i, v, rows, models, history) for i, v in F.TASKS}
    return record, tasks


if __name__ == "__main__":
    r, _, _ = train()
    print("Training tasks", r["tasks"], "sources", r["sources"], r["penalty"])
