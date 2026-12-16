"""Issue the full 88-task complement and a fixed historical timing model."""

import argparse
import itertools
import json
import sys
from pathlib import Path

import policy

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PREVIOUS = HERE.parent / "representation"
sys.path.insert(0, str(PREVIOUS))

import recovery as previous
import repeats as second

f = previous.f
run = previous.run
DATA = HERE / "records"
BUILD = ROOT / "build/cutoff"
OUT = BUILD / "records"
BOOK = DATA / "programs.json"
FIT = DATA / "training.json"
DECISIONS = DATA / "forecast.json"
STAGES = ("map", *policy.CONTEXTS)
FACTS = {"approved": False, "physical": False, "scope": "modeled_ihp"}
require = f.require


def complement(original):
    tasks = [f"k{a}x{b}" for a, b in itertools.combinations(range(97, 128, 2), 2)]
    seen = original["sample"] + original["stress"]
    require(
        len(set(seen)) == len(seen) == 32
        and set(tasks) == set(original["risk"]) > set(seen),
        "training membership",
    )
    remaining = [t for t in tasks if t not in seen]
    require(
        len(remaining) == 88
        and len(set(remaining)) == 88
        and sorted(remaining, key=policy.point) == remaining,
        "test membership",
    )
    return remaining


def training(original):
    attempts = previous.attempts()
    mapped = run.verify(original)
    sources = {"before": previous.route_lock.FORECAST, "attempts": previous.FAILURES}
    observed = {}
    with run.register(original) as jobs:
        for phase in policy.CONTEXTS:
            initial = previous.verify_phase(
                phase, attempts[phase], jobs, mapped["observations"]
            )
            repeated = second.check_stage(phase, jobs, mapped)
            require(
                second.compare(initial, repeated)["exact_parsed_match"],
                "different repeat",
            )
            observed[phase] = initial
            for p in (*previous.paths(phase), *second.targets(phase)):
                sources[p.relative_to(PREVIOUS).as_posix()] = f.hashfile(p)
    cases = {}
    for t in sorted(original["programs"], key=policy.point):
        descriptors = {}
        costs = {}
        for m in policy.METHODS:
            k = t + "_" + m
            descriptors[m] = policy.descriptor(mapped["observations"][k])
            v = [observed[s][k] for s in policy.CONTEXTS]
            require(all(q["issues"] == [] for q in v), "ineligible training case")
            costs[m] = [q["routed"]["views"]["tt"]["period_fs"] for q in v]
        cases[t] = {"descriptors": descriptors, "costs": costs}
    return {
        **FACTS,
        "development_only": True,
        "source": sources,
        "fixed": policy.fit(cases),
        "profiles": policy.profiles(cases),
    }


def roster(original):
    require(
        policy.METHODS == f.METHODS and policy.CONTEXTS == f.STAGES[1:5], "menu order"
    )
    new = complement(original)
    jobs = {}
    for t in new:
        x, y = policy.point(t)
        jobs[t] = {}
        for m in policy.METHODS:
            g = f.program(x, y, m)
            require(f.r.exact(g.ops) == (x, y), "arithmetic identity")
            jobs[t][m] = {
                "source": f.sha(g.render().encode()),
                "ops": [list(k) for k in g.ops],
                "adders": g.adders,
            }
    return {
        **FACTS,
        "plan": f.hashfile(HERE / "plan.md"),
        "prior": f.hashfile(f.BOOK),
        "sample": new,
        "stress": [],
        "programs": jobs,
        "tie_order": list(policy.METHODS),
        "beta_fs": original["beta_fs"],
        "contexts": list(policy.CONTEXTS),
    }


def keep(path, doc, write=False):
    body = f.encoded(doc)
    if write and not path.exists():
        with path.open("xb") as out:
            out.write(body)
    require(path.read_bytes() == body, "changed " + path.name)


def read(issue=False, exhaustive=False):
    original = f.read()
    book = roster(original)
    fit = training(original)
    require(
        {fit["profiles"]["signed"][i]["task"] for i in range(32)}.isdisjoint(
            book["sample"]
        ),
        "leakage",
    )
    if exhaustive:
        for t in book["sample"]:
            for m in policy.METHODS:
                f.program(*policy.point(t), m).exhaustive()
    keep(FIT, fit, issue)
    keep(BOOK, book, issue)
    return book, fit


def costs_for(routes):
    """Require every cell, including cells no policy would query."""
    require(not set(routes) - set(policy.CONTEXTS), "unknown context")
    costs = {m: [] for m in policy.METHODS}
    issues = {}
    for s in policy.CONTEXTS:
        for m in policy.METHODS:
            item = routes.get(s, {}).get(m)
            if item is None or "failure" in item:
                issues[m + "/" + s] = ["missing" if item is None else "failure"]
                continue
            flags = run.judgment.qualify(item["routed"])
            require(flags == item["issues"], "inconsistent eligibility")
            if flags:
                issues[m + "/" + s] = flags
            else:
                costs[m].append(item["routed"]["views"]["tt"]["period_fs"])
    return (None if issues else costs), issues


def issue_choices(book, fit, prepared, receipt):
    keep(BOOK, book)
    keep(FIT, fit)
    source = DATA / "map.json"
    signed = DATA / "map-receipt.json"
    require(
        receipt == f.hashfile(signed)
        and f.encoded(prepared)
        == f.encoded(json.loads(source.read_bytes())["observations"]),
        "unbound preparation",
    )
    manifest = json.loads(signed.read_bytes())["manifest"]
    require(
        manifest["conclusion"] == "success"
        and manifest["run_attempt"] == 1
        and manifest["files"]["audit/cutoff/records/panel.json"] == f.hashfile(source),
        "wrong preparation job",
    )

    require(
        set(prepared) == {t + "_" + m for t in book["sample"] for m in policy.METHODS},
        "missed preparation",
    )
    issued = run.decisions.choices(book, prepared)
    inputs = {
        t: {m: policy.descriptor(prepared[t + "_" + m]) for m in policy.METHODS}
        for t in book["sample"]
    }
    for t in book["sample"]:
        issued[t]["visit"] = policy.rank(inputs[t])
    return {
        **FACTS,
        "book": f.hashfile(BOOK),
        "training": f.hashfile(FIT),
        "before": "layout",
        "map": f.hashfile(DATA / "map.json"),
        "assigned": receipt,
        "frozen": f.hashfile(HERE / "inputs.json"),
        "descriptors": inputs,
        "fixed": fit["fixed"],
        "selected": issued,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--issue", action="store_true")
    cli.add_argument("--exhaustive", action="store_true")
    settings = cli.parse_args()
    catalog, learned = read(settings.issue, settings.exhaustive)
    print(f.hashfile(BOOK), len(catalog["sample"]), "untested functions")
    print(f.hashfile(FIT), learned["fixed"], "training only")
