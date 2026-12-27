"""Freeze a joint residual experiment before routing the held-out menus."""

import argparse
import csv
import io
from fractions import Fraction
from pathlib import Path

from benchmark.product.sources import put

from ...accumulate import learn
from ...program import canonical, need, sha
from .. import policy
from ..remaining import place
from .decision import (
    METHODS,
    SELECTORS,
    adjusted,
    evaluate,
    rank,
    transfer,
    trials,
)

HERE = Path(__file__).resolve().parent
BRIEF = HERE / "plan.md"
LEDGER = HERE.parent / "remaining/records/tasks.csv"
TARGET = HERE / "decisions.json"
LOCK = HERE / "freeze.json"
SOURCE = "77e4a2e154e4fc6432d9868deb19fec0de416826"
STATE = "5fecae3c78be66e3c52d1aa68630ae778464d6e37ec8bfa9f47b8e60e5c6f4a1"
PLAN = "5101bbc201d1ad0570fe07c720c14d2843d3d23dbf9a3c3911998ca10f1edc57"
PROTOCOL = "ebf60a3d72b36ae0a7e6f29bf323d65a39060d8b"


def tasks(ballot):
    need(sha(LEDGER) == STATE, "ledger changed")
    with LEDGER.open(newline="") as f:
        records = list(csv.DictReader(f))
    selected = sorted(r["task"] for r in records if r["state"] == "skipped")
    need(
        len(records) == len({r["task"] for r in records}) == 48
        and len(selected) == 37
        and selected == sorted(ballot["cases"].keys() - set(ballot["required"]))
        and all(not ballot["cases"][n]["changed"] for n in selected),
        "unexpected held-out population",
    )
    return selected


def by_method(table):
    return {k.split("-")[1]: v for k, v in table.items()}


def calibrate(parents):
    need(
        set(parents) == {f"f{i}v{j}" for i in range(8) for j in range(8)},
        "parent roster",
    )
    models = {}
    bank = {}
    losses = {}
    moments = {name: learn.moment(rows) for name, rows in parents.items()}
    for group in "01234567":
        training = sorted(k for k in parents if k[1] != group)
        beta = learn.fit([moments[k] for k in training], policy.PENALTY)
        models[group] = [[str(x) for x in line] for line in beta]
        for name in sorted(parents.keys() - set(training)):
            rows = parents[name]
            real = by_method({j: y for j, (_, y) in rows.items()})
            rel = policy.predictions({j: x for j, (x, _) in rows.items()}, beta)
            base = {j: tuple(map(round, values)) for j, values in rel.items()}
            bank[name] = adjusted(real, by_method(base))
            losses[name] = learn.loss(real)
    need(len(bank) == 64, "incomplete residual bank")
    return models, bank, losses


def decide(task, old, mapping, bank, parent):
    jobs = old["jobs"]
    need(jobs == [task + "-" + j for j in METHODS], "menu changed")
    maps = by_method(old["maps"])
    rows = by_method({j: mapping[j] for j in jobs})
    mapped = {j: v["ideal"]["period_fs"] for j, v in rows.items()}
    ticks = {j: v["logic"]["ticks"] for j, v in rows.items()}
    area = {j: Fraction(v["area_um2"]) for j, v in rows.items()}
    fitted = by_method(old["offsets_fs"]["filter"])
    examples = list(transfer(fitted, bank.values(), maps))
    costs, votes = evaluate(examples)
    votes.update(
        mapped=rank(mapped, METHODS),
        controls=rank({k: mapped[k] for k in METHODS[:6]}, METHODS[:6]),
        alphabetical=rank(mapped, sorted(METHODS)),
        parent=rank(parent, METHODS),
        area=rank(area, METHODS),
        ticks=rank(ticks, METHODS),
        direct=rank({"direct": 0}, ("direct",)),
    )
    # An inherited fallback is a deterministic decision with no score tie.
    for name, vote in old["votes"].items():
        chosen = vote["chosen"].split("-")[1]
        ties = [x.split("-")[1] for x in vote.get("ties", [vote["chosen"]])]
        copied = {"chosen": chosen, "ties": ties}
        need(votes.setdefault(name, copied) == copied, "mapped baseline")
    need(
        votes.keys() == set(SELECTORS)
        and all(
            old["votes"][k]["chosen"] == old["votes"]["mapped"]["chosen"]
            for k in old["votes"]
        ),
        "nonconsensus task",
    )
    return {
        "jobs": jobs,
        "maps": maps,
        "votes": votes,
        "costs": costs,
        "scenario_sha256": sha(canonical(examples)),
    }, trials(task, mapped, ticks, examples)


def as_csv(records):
    buf = io.StringIO(newline="")
    table = csv.DictWriter(buf, fieldnames=list(records[0]), lineterminator="\n")
    table.writeheader()
    table.writerows(records)
    return buf.getvalue().encode("ascii")


def products():
    need(sha(BRIEF) == PLAN, "protocol changed")
    prior, screen = place.load()
    selected = tasks(prior)
    parents = policy.filters()
    fits, bank, losses = calibrate(parents)
    cases = {}
    pairs = []
    ledger = []
    for task in selected:
        doc, rows = decide(
            task, prior["cases"][task], screen, bank, losses["f" + task[1:]]
        )
        pairs.extend(rows)
        cases[task] = doc
        picks = {k: doc["votes"][k]["chosen"] for k in SELECTORS}
        winner = picks["scenarios"]
        base = picks["mapped"]
        ledger.append(
            {
                "task": task,
                **picks,
                "mapped_ties": " ".join(doc["votes"]["mapped"]["ties"]),
                "scenario_ties": " ".join(doc["votes"]["scenarios"]["ties"]),
                "map_switch": int(doc["maps"][base] != doc["maps"][winner]),
                "predicted_saving_64_fs": (
                    doc["costs"]["scenarios"][base] - doc["costs"]["scenarios"][winner]
                ),
            }
        )
    maps = {m for d in cases.values() for m in d["maps"].values()}
    need(len(maps) == 361 and len(pairs) == 37 * 45, "held-out inventory")
    choices = {
        "schema": "sv-scenarios-1",
        "approved": False,
        "physical": False,
        "status": "pre_route",
        "ledger_revision": SOURCE,
        "ledger": STATE,
        "protocol": PROTOCOL,
        "plan": PLAN,
        "choices": place.BALLOTS,
        "previous": place.SEAL,
        "parent_inputs": policy.HISTORY,
        "method_order": METHODS,
        "penalty": policy.PENALTY,
        "columns": learn.COLUMNS,
        "weights": fits,
        "bank": sha(canonical(bank)),
        "cases": cases,
        "primary": "strictly positive summed mapped minus scenarios loss on 37 menus",
    }
    out = {
        TARGET: canonical(choices),
        HERE / "choices.csv": as_csv(ledger),
        HERE / "pairs.csv": as_csv(pairs),
    }
    code = (
        "decision.py",
        "predict.py",
        "audit.py",
        "../remaining/place.py",
        "../remaining/predict.py",
        "../policy.py",
        "../../accumulate/learn.py",
        "../audit.py",
        "../remaining/audit.py",
    )
    out[LOCK] = canonical(
        {
            "files": {k.name: sha(raw) for k, raw in out.items()},
            "code": {k: sha(HERE / k) for k in code},
            "plan": PLAN,
            "prior": place.SEAL,
            "approved": False,
            "physical": False,
        }
    )
    return choices, screen, out


def checked(record=False):
    choices, screen, out = products()
    for path, data in out.items():
        need(
            (record and not path.exists()) or path.read_bytes() == data,
            "changed forecast " + path.name,
        )
    for path, data in out.items():
        if record and not path.exists():
            put(path, data)
        need(path.read_bytes() == data, "forecast readback")
    return choices, screen


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    forecast, _ = checked(cli.parse_args().record)
    print("Sources", 10 * len(forecast["cases"]), "no device outcomes")
    print("Choices", sha(TARGET), "seal", sha(LOCK))
