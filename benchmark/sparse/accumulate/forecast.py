"""Freeze estimates for the four-term tasks using no new placed results."""

import argparse
import csv
import hashlib
import io
import json
from collections import Counter
from fractions import Fraction

from asic.recurrence import archives
from benchmark.product import io as archive

from .. import choices, lock
from ..fanout import recipe
from ..program import HERE as PARENT
from ..program import canonical, need, sha
from . import frame as F
from . import learn as L
from . import rig

STAGE = "sum-map"
MAP_REV = "29fd01b2cedae37a3b9b44f7fb33c7387ce81b65"
MAP_PIN = {
    "run": "51926078949",
    "commit": "0622bbb50bcdb6693904bea7a3424d7343156dd7",
    "manifest_sha256": "e152b067ba8ee26da1c5efde54a9325f00990dba000afcaf39507be80dff85aa",
}
CODE = ("frame.py", "rig.py", "../reports.py", "../vectors.py", "run.sh")
TABLE = F.HERE / "choices.csv"
FIT = F.HERE / "fit.json"
PINNED = F.HERE / "freeze.json"


def expected_tools(phase):
    historical = json.loads(choices.PREDICTION.read_bytes())["tools"]
    return {
        **historical,
        "engine": sha(PARENT / "engine.py"),
        "phase": phase,
        "study": F.PLAN,
        "accumulators": rig.FRAME_SHA,
        "clock": lock.digest(recipe.script()),
        "code": {name: sha(F.HERE / name) for name in CODE},
        "predictions": None if phase == "map" else sha(F.PREDICTION),
    }


def review(receipt, tools, phase, stage):
    m = archives.check(receipt, stage)
    prefix = choices.PREFIX
    need(
        set(m["files"]) == {prefix + s + ".json" for s in ("tools", *F.jobs(phase))},
        "archive members",
    )
    need(
        sha(F.FRAME) == rig.FRAME_SHA
        and tools == expected_tools(phase)
        and hashlib.sha256(canonical(tools)).hexdigest()
        == m["files"][prefix + "tools.json"],
        "input or tool version",
    )
    if phase == "map":
        need(m["head_sha"] == MAP_REV and receipt["pin"] == MAP_PIN, "mapping source")
    return m


def decode(receipt):
    files = archives.raw(receipt, STAGE)
    tools = json.loads(files[choices.PREFIX + "tools.json"])
    review(receipt, tools, "map", STAGE)
    screen = {}
    for j, job in enumerate(F.jobs("map")):
        meta, items = archive.decode("map", job, files[choices.PREFIX + job + ".json"])
        need(
            meta == {"input": F.inputs()[0]["sources"][job], "error": None},
            "failed or foreign map",
        )
        screen[job] = rig.inspect("map", job, items)
        if (j + 1) % 25 == 0:
            print("Verified", j + 1, "maps and simulation records", flush=True)
    return tools, screen


def apply(screen, weights, selected):
    tasks = {}
    for p, m in F.TASKS:
        task = F.task(p, m)
        aliases = F.inputs()[0]["labels"][task]
        jobs = sorted(set(filter(None, aliases.values())))
        metrics = {job: choices.stage_metrics(screen[job]) for job in jobs}
        vectors = {j: L.inputs(screen[j]) for j in jobs}
        conventional = {aliases[k] for k in F.BASELINES}
        sparse = conventional | ({aliases["sparse"]} if aliases["sparse"] else set())

        def fastest(keys, metrics=metrics):
            return L.pick({j: metrics[j]["period_fs"] for j in keys})

        votes = {
            "direct": L.pick({aliases["direct"]: 0}),
            "mapped": fastest(jobs),
            "controls": fastest(conventional),
            "plus_sparse": fastest(sparse),
            "unit": L.pick({j: metrics[j]["ticks"] for j in jobs}),
            "area": L.pick({j: Fraction(screen[j]["area_um2"]) for j in jobs}),
        }
        estimates = {}
        for key, penalty in (("fitted", selected), ("fixed", L.FIXED)):
            vote, relative, den = L.predict(vectors, weights[penalty])
            votes[key] = vote
            # The full fit is stored as fractions. These rounded display
            # differences are never used to select an implementation.
            estimates[key] = {
                j: [round(Fraction(v, den)) for v in row] for j, row in relative.items()
            }
        canonical_labels = {j.split("-", 1)[1]: metrics[j] for j in jobs}
        samples = choices.panels(p, m, canonical_labels)
        tasks[task] = {
            "jobs": jobs,
            "aliases": aliases,
            "votes": votes,
            "differences_from_direct_fs": estimates,
            "samples": samples,
            "distinct_maps": len({screen[j]["map"] for j in jobs}),
        }
    return tasks


def spreadsheet(tasks):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    keys = (
        "mapped",
        "fitted",
        "fixed",
        "direct",
        "unit",
        "area",
        "controls",
        "plus_sparse",
    )
    writer.writerow(
        ["task", "sources", "maps", *keys, "reference", "stress", "eligible"]
    )
    for task, d in sorted(tasks.items()):

        def table(name, study=d):
            return " ".join(a + "/" + b for a, b in study["samples"][name])

        writer.writerow(
            [
                task,
                len(d["jobs"]),
                d["distinct_maps"],
                *[d["votes"][k]["chosen"] for k in keys],
                table("reference"),
                table("stress"),
                d["samples"]["eligible"],
            ]
        )
    return stream.getvalue().encode("ascii")


def assemble(receipt, tools, screen):
    review(receipt, tools, "map", STAGE)
    need(set(screen) == set(F.jobs("map")), "incomplete results")
    for name, (p, m, text) in F.jobs("map").items():
        row = screen[name]
        need(
            row["p"] == p
            and row["mask"] == m
            and row["source"] == lock.digest(text)
            and row["logic"]["frame"] == F.inputs()[0]["inputs"][str(p + 1)]["frame"]
            and len(row["map"]) == 64
            and row["proof"] is True,
            "wrong source or frame",
        )
    doc, weights = L.train()
    tasks = apply(screen, weights, doc["selected"])
    fit = canonical(doc)
    prediction = {
        "schema": "sv-four-term-prediction-v1",
        "plan": F.PLAN,
        "frame": rig.FRAME_SHA,
        "physical": False,
        "approved": False,
        "fit": hashlib.sha256(fit).hexdigest(),
        "contexts": L.COLUMNS,
        "tools": tools,
        "screen": screen,
        "receipt": receipt,
        "tasks": tasks,
    }
    package = {FIT: fit, F.PREDICTION: canonical(prediction), TABLE: spreadsheet(tasks)}
    seal = {
        "schema": "sv-four-term-freeze-v1",
        "physical": False,
        "approved": False,
        "plan": F.PLAN,
        "files": {
            f.name: hashlib.sha256(body).hexdigest() for f, body in package.items()
        },
        "code": {
            k: sha(F.HERE / k)
            for k in ("learn.py", "forecast.py", "frame.py", "rig.py", "run.sh")
        },
    }
    return prediction, {**package, PINNED: canonical(seal)}


def check(*, record=False, raw=False, fetch=False):
    need(not fetch or raw, "--fetch needs --raw")
    if record:
        need(
            raw and all(not p.exists() for p in (TABLE, FIT, PINNED, F.PREDICTION)),
            "forecast already exists or missing raw evidence",
        )
        if fetch:
            from manufacturing.records import tree

            tree(MAP_PIN["commit"], True)
        receipt, _ = archives.seal(MAP_PIN["run"], MAP_PIN["commit"], STAGE)
    else:
        prior = json.loads(F.PREDICTION.read_bytes())
        receipt = prior["receipt"]
        need(receipt["pin"] == MAP_PIN, "wrong mapping evidence")
    if raw:
        if fetch and not record:
            archives.raw(receipt, STAGE, True)
        tools, screen = decode(receipt)
    else:
        tools, screen = prior["tools"], prior["screen"]
    prediction, products = assemble(receipt, tools, screen)
    for path, data in products.items():
        if record:
            with path.open("xb") as f:
                f.write(data)
        need(path.read_bytes() == data, "stale " + path.name)
    return prediction


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    data = check(**vars(cli.parse_args()))
    rows = data["tasks"]
    print(
        "Tasks",
        len(rows),
        "verified programs",
        len(data["screen"]),
        "distinct maps",
        sum(t["distinct_maps"] for t in rows.values()),
    )
    print(
        "Fitted vs mapped changes",
        sum(
            t["votes"]["mapped"]["chosen"] != t["votes"]["fitted"]["chosen"]
            for t in rows.values()
        ),
    )
    print(
        "Fitted choices",
        dict(
            Counter(
                t["votes"]["fitted"]["chosen"].split("-", 1)[1] for t in rows.values()
            )
        ),
    )
    print(
        "Reference and stress",
        *(
            sum(len(t["samples"][k]) for t in rows.values())
            for k in ("reference", "stress")
        ),
    )
    print("Forecast", sha(F.PREDICTION), "freeze", sha(PINNED))
