"""Reconstruct the union without importing the selectors or any routing results.

Run as a module. The earlier independent audit checks all three fitted
coefficient matrices from unordered pairs of training observations.
"""

import csv
import json
from fractions import Fraction as Q
from pathlib import Path

from .. import audit as prior
from ..audit import digest, features, need, regret

ROOT = Path(__file__).resolve().parent
LOCK = "c8af46b0cc7771fdac56084c132a3f4d195e4a2ddec508c3f1732a4163fc644d"
METHODS = ("arithmetic", "filter", "pooled", "agreement")


def verify_case(name, t, rows, fit):
    jobs = [name + "-" + k for k in prior.METHODS[:10]]
    mapping = {j: rows[j]["map"] for j in jobs}
    need(t["jobs"] == jobs and mapping == t["maps"], "ordered menu")
    vectors = {j: features(rows[j]) for j in jobs}
    selected = {}

    def ballot(rule, values):
        low = min(values.values())
        tied = [j for j in jobs if values[j] == low]
        need(
            t["votes"][rule] == {"chosen": tied[0], "ties": tied},
            "choice or ties " + rule,
        )
        selected[rule] = tied[0]

    ballot("mapped", {j: a[0] for j, a in vectors.items()})
    for rule, columns in fit.items():
        residuals = {}
        for j, x in vectors.items():
            diff = [a - b for a, b in zip(x, vectors[jobs[0]], strict=True)]
            residuals[j] = [
                (diff[0] + sum(a * b for a, b in zip(diff, col, strict=True))) / 1000
                for col in columns
            ]
        need(
            t["offsets_fs"][rule]
            == {j: list(map(round, d)) for j, d in residuals.items()},
            "forecast offsets",
        )
        ballot(rule, regret(residuals))

    a, b = selected["arithmetic"], selected["filter"]
    same = mapping[a] == mapping[b]
    winner = b if same else selected["mapped"]
    need(
        t["votes"]["agreement"]
        == {"chosen": winner, "same_map": same, "fallback": not same},
        "agreement fallback",
    )
    selected["agreement"] = winner
    need(selected.keys() == t["votes"].keys(), "extra vote")
    changes = [r for r in METHODS if selected[r] != selected["mapped"]]
    need(changes == t["changed"], "wrong change set")
    return selected, changes


def reconstruct(pred, screen, cases, fit):
    pilot = set(json.loads((ROOT.parent / "predictions.json").read_bytes())["tasks"])
    every = {f"p{i}v{v}" for i in range(8) for v in range(8)}
    need(
        len(pilot) == 16 and pred["cases"].keys() == cases.keys() == every - pilot,
        "complement",
    )
    columns = {
        rule: list(zip(*[list(map(Q, line)) for line in fit[rule]], strict=True))
        for rule in METHODS[:-1]
    }
    expected = {r: [] for r in METHODS}
    required = []
    public = []
    for key in sorted(cases):
        selected, changes = verify_case(key, pred["cases"][key], screen, columns)
        if changes:
            required.append(key)
        for rule in changes:
            expected[rule].append(key)
        public.append(
            [
                key,
                " ".join(map(str, cases[key]["coefficients"])),
                *(selected[r].split("-")[1] for r in ("mapped", *METHODS)),
                " ".join(changes),
                str(int(bool(changes))),
            ]
        )
    need(
        expected == pred["changed"] and required == pred["required"],
        "placement selection",
    )
    return public


def check():
    body = (ROOT / "freeze.json").read_bytes()
    need(digest(body) == LOCK, "forecast seal")
    seal = json.loads(body)
    for rel, pin in {
        **seal["files"],
        **seal["source"],
        "tasks.json": seal["population"],
    }.items():
        need(digest((ROOT / rel).read_bytes()) == pin, rel)
    prior.run()
    pred = json.loads((ROOT / "decisions.json").read_bytes())
    doc = json.loads((ROOT / "tasks.json").read_bytes())
    report = prior.report(ROOT, "abc")
    need(
        len(report) == 480
        and {j: x["source"] for j, x in report.items()} == doc["source"],
        "map identity",
    )
    canonical = (
        json.dumps(report, sort_keys=True, separators=(",", ":"), allow_nan=False)
        + "\n"
    ).encode()
    fit = (ROOT.parent / "fit.json").read_bytes()
    need(
        digest(canonical) == pred["mapping"]
        and digest(fit) == pred["fit"]
        and pred["status"] == "pre_route"
        and pred["physical"] is pred["approved"] is False,
        "evidence scope",
    )
    public = reconstruct(pred, report, doc["cases"], json.loads(fit)["weights"])
    with (ROOT / "choices.csv").open(newline="") as f:
        need(
            list(csv.reader(f))
            == [
                ["task", "coefficients", "mapped", *METHODS, "changed", "route"],
                *public,
            ],
            "vote table",
        )
    print("Rebuilt", len(public), "decisions. Required", pred["required"])


if __name__ == "__main__":
    check()
