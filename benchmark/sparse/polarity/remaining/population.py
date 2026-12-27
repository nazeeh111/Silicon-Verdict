"""Fix all 48 unsampled polarities and the original pre-route estimator inputs."""

import argparse
from functools import lru_cache
from pathlib import Path

from ... import lock
from ...program import canonical, need, sha
from .. import frame as sample
from .. import route

HOME = Path(__file__).resolve().parent
FRAME = HOME / "tasks.json"
REG = "27b23997fa45e7d86f66887c7f768f8d9cf01e79"
PLAN = "99847c4ca4c3722cafc4d1385cb3280e0d015197e0f54744e06407b015b0830d"
PARTS = ("map-a", "map-b", "map-c")


def groups():
    first = set(sample.TASKS)
    batches = {tag: [] for tag in PARTS}
    for i in range(8):
        eligible = [v for v in range(8) if (i, v) not in first]
        need(len(eligible) == 6, "wrong number of untouched tasks")
        for k, v in enumerate(eligible):
            batches[PARTS[k // 2]].append((i, v))
    return batches


def build():
    need(sha(HOME / "plan.md") == PLAN, "unregistered task definition")
    prior = sample.frozen()[0]
    names = {}
    assays = {}
    sources = {}
    for phase, subset in groups().items():
        for i, v in subset:
            task = f"p{i}v{v}"
            need(task not in prior["coefficients"] and task not in names, "reused case")
            coeff = sample.coefficients(i, v)
            labels = {}
            distinct = {}
            for tag in sample.LABELS:
                code = sample.source(i, v, tag)
                key = distinct.setdefault(code, task + "-" + tag)
                labels[tag] = key
                sources[key] = lock.digest(code)
                assays[key] = (i, v, code)
            names[task] = {
                "phase": phase,
                "coefficients": list(coeff),
                "labels": labels,
                "vectors": lock.digest(sample.mixed(i, v)),
            }
    new_signs = {tuple(s["coefficients"]) for s in names.values()}
    old_signs = {tuple(x) for x in prior["coefficients"].values()}
    need(
        len(names) == len(new_signs) == 48
        and not old_signs & new_signs
        and len(sources) == len(set(sources.values())) == 480
        and not set(sources.values()) & set(prior["sources"].values()),
        "case, alias or source collision",
    )
    doc = {
        "schema": "sv-polarity-remainder-1",
        "plan": PLAN,
        "registration": REG,
        "sample": route.FORECAST,
        "physical": False,
        "approved": False,
        "cases": names,
        "source": sources,
    }
    return doc, assays


@lru_cache(None)
def tasks():
    meta, entries = build()
    need(FRAME.read_bytes() == canonical(meta), "population changed")
    return meta, entries


def mappings(phase):
    need(phase in PARTS, "no mapping partition")
    doc, rows = tasks()
    return {
        k: v for k, v in rows.items() if doc["cases"][k.split("-")[0]]["phase"] == phase
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    if parser.parse_args().record:
        doc, _ = build()
        with FRAME.open("xb") as d:
            d.write(canonical(doc))
    fixed, entries = tasks()
    print(
        sha(FRAME),
        len(fixed["cases"]),
        len(entries),
        {p: len(mappings(p)) for p in PARTS},
    )
