"""Freeze a routing list determined only by the new mapping reports."""

import argparse
import csv
import io
import json
from fractions import Fraction as Q

from benchmark.product.sources import put

from ...accumulate import learn
from ...fir.policy import pick
from ...program import canonical, need, sha
from .. import forecast as sample
from .. import frame as original
from .. import policy, route
from . import maps
from . import population as P

ROOT = P.HOME
PRED = ROOT / "decisions.json"
PICKS = ROOT / "choices.csv"
LOCK = ROOT / "freeze.json"
RULES = ("arithmetic", "filter", "pooled", "agreement")


def decide(name, labels, screen, weights):
    menu = list(dict.fromkeys(labels[k] for k in original.LABELS))
    features = {j: learn.inputs(screen[j]) for j in menu}
    netlists = {j: screen[j]["map"] for j in menu}
    votes = {"mapped": pick({j: x[0] for j, x in features.items()})}
    offsets = {}
    for key, coeff in weights.items():
        diffs = policy.predictions(features, coeff)
        votes[key] = pick(learn.loss(diffs))
        offsets[key] = {j: list(map(round, y)) for j, y in diffs.items()}
    votes["agreement"] = policy.agreement(votes, netlists)
    baseline = votes["mapped"]["chosen"]
    changed = [key for key in RULES if votes[key]["chosen"] != baseline]
    need(len(menu) == 10 and all(j.startswith(name + "-") for j in menu), "source menu")
    return {
        "jobs": menu,
        "votes": votes,
        "maps": netlists,
        "changed": changed,
        "offsets_fs": offsets,
    }


def products():
    # The pilot seal covers fitted coefficients. No post-route outcome
    # or summary from the new study participates.
    need(sha(sample.LOCK) == route.FORECAST, "original freeze")
    seal = json.loads(sample.LOCK.read_bytes())
    need(
        sha(sample.FIT) == seal["products"]["fit.json"]
        and sha(original.HOME / "policy.py") == seal["code"]["policy.py"],
        "fit changed",
    )
    f = json.loads(sample.FIT.read_bytes())
    models = {k: [list(map(Q, line)) for line in f["weights"][k]] for k in RULES[:3]}
    screen = maps.read()
    cases = P.tasks()[0]["cases"]
    policy_table = {
        k: decide(k, v["labels"], screen, models) for k, v in sorted(cases.items())
    }
    changed = {
        rule: [k for k, t in policy_table.items() if rule in t["changed"]]
        for rule in RULES
    }
    union = [k for k, t in policy_table.items() if t["changed"]]
    target = {
        "schema": "sv-selective-1",
        "approved": False,
        "physical": False,
        "plan": P.PLAN,
        "registration": P.REG,
        "frame": sha(P.FRAME),
        "fit": sha(sample.FIT),
        "prior": route.FORECAST,
        "map_source": maps.REVISION,
        "map_commits": maps.PINS,
        "mapping": sha(canonical(screen)),
        "rules": RULES,
        "cases": policy_table,
        "changed": changed,
        "required": union,
        "status": "pre_route",
        "hypothesis": "agreement changes at least one source and has smaller total loss",
    }
    s = io.StringIO(newline="")
    w = csv.writer(s, lineterminator="\n")
    w.writerow(["task", "coefficients", "mapped", *RULES, "changed", "route"])
    for k, t in policy_table.items():
        w.writerow(
            [
                k,
                " ".join(map(str, cases[k]["coefficients"])),
                *(t["votes"][r]["chosen"].split("-")[1] for r in ("mapped", *RULES)),
                " ".join(t["changed"]),
                int(k in union),
            ]
        )
    files = {PRED: canonical(target), PICKS: s.getvalue().encode("ascii")}
    code = (
        "map.py",
        "map.sh",
        "population.py",
        "archive.py",
        "maps.py",
        "predict.py",
        "../policy.py",
        "../forecast.py",
        "../frame.py",
        "../route.py",
        "../../accumulate/learn.py",
        "../../fir/policy.py",
    )
    files[LOCK] = canonical(
        {
            "source": {x: sha(ROOT / x) for x in code},
            "files": {p.name: sha(data) for p, data in files.items()},
            "population": sha(P.FRAME),
            "approved": False,
            "physical": False,
        }
    )
    return target, screen, files


def check(record=False):
    target, screen, files = products()
    for p, b in files.items():
        need((record and not p.exists()) or p.read_bytes() == b, "different " + p.name)
    for p, b in files.items():
        if record and not p.exists():
            put(p, b)
        need(p.read_bytes() == b, "publication mismatch")
    return target, screen


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    d, m = check(cli.parse_args().record)
    print(d["changed"])
    print(
        "Mapped",
        len(m),
        "unique maps",
        sum(len(set(t["maps"].values())) for t in d["cases"].values()),
    )
    print(
        "Required",
        d["required"],
        "tasks",
        len(d["required"]),
        "layouts",
        20 * len(d["required"]),
    )
    print("Forecast", sha(PRED), "freeze", sha(LOCK))
