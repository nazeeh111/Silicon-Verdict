"""Freeze all nine policies and both pair samples before routing any filter."""

import argparse
import csv
import io
import json
from collections import Counter

from ..accumulate.learn import COLUMNS
from ..program import canonical, need, sha
from . import admit, rig
from . import evidence as E
from . import frame as F
from . import policy as P

TABLE = F.HERE / "choices.csv"
FIT = F.HERE / "fit.json"
SEAL = F.HERE / "freeze.json"
MAP_SHA = "2b95cbee43c6e8e757cb5aa363561b1a9b1db558c9a33aee4d1a8dfe52fd9787"
SOURCE = "c51858dc1b61d8b3ae695e19607f7a091789bc5f"


def table(tasks):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(
        [
            "task",
            "coefficients",
            "sources",
            "maps",
            *P.RULES,
            "reference",
            "stress",
            "eligible",
        ]
    )
    for task, t in sorted(tasks.items()):
        writer.writerow(
            [
                task,
                " ".join(map(str, F.inputs()[0]["coefficients"][task])),
                len(t["jobs"]),
                t["distinct_maps"],
                *(t["votes"][rule]["chosen"].split("-", 1)[1] for rule in P.RULES),
                *(
                    " ".join("/".join(p) for p in t["samples"][group])
                    for group in ("reference", "stress")
                ),
                t["samples"]["eligible"],
            ]
        )
    return stream.getvalue().encode("ascii")


def assemble(folder=E.DEST):
    need(sha(F.HERE / "maps.json") == MAP_SHA, "mapping identity")
    replay = json.loads((folder / "maps-replay.json").read_bytes())
    need(replay["manifest"]["head_sha"] == SOURCE, "wrong replay")
    receipts, screen, report_hashes = {}, {}, {}
    for phase in F.MAPS:
        group = admit.local(E.MAPS, phase, folder=folder)
        receipt = group["receipt"]
        need(
            replay["manifest"]["created_at"] > receipt["manifest"]["updated_at"],
            "time order",
        )
        receipts[phase] = receipt
        report_hashes[phase] = E.digest(canonical(group))
        need(screen.keys().isdisjoint(group["results"]), "duplicate source")
        screen.update(group["results"])
    bad = {k for k, row in screen.items() if row.get("issues")}
    need(not bad, "incomplete maps: " + str(sorted(bad)))
    models, weights = P.train()
    tasks = P.decide(screen, weights)
    fit = canonical(models)
    prediction = {
        "schema": "sv-four-tap-prediction-v1",
        "physical": False,
        "approved": False,
        "plan": F.PLAN,
        "frame": rig.FRAME_SHA,
        "fit": E.digest(fit),
        "contexts": list(COLUMNS),
        "tasks": tasks,
        "map_records": report_hashes,
        "replay": replay["pin"],
        "map_index": MAP_SHA,
    }
    products = {FIT: fit, F.PREDICTION: canonical(prediction), TABLE: table(tasks)}
    code = (
        "policy.py",
        "evidence.py",
        "admit.py",
        "forecast.py",
        "../accumulate/learn.py",
        "../choices.py",
        *rig.CODE,
    )
    seal = {
        "schema": "sv-filter-freeze-v1",
        "physical": False,
        "approved": False,
        "plan": F.PLAN,
        "files": {k.name: E.digest(data) for k, data in products.items()},
        "code": {path: sha(F.HERE / path) for path in code},
    }
    return {**prediction, "screen": screen, "receipts": receipts}, {
        **products,
        SEAL: canonical(seal),
    }


def check(record=False):
    doc, files = assemble()
    for f, data in files.items():
        need((record and not f.exists()) or f.read_bytes() == data, "changed " + f.name)
    for f, data in files.items():
        if record and not f.exists():
            with f.open("xb") as stream:
                stream.write(data)
        need(f.read_bytes() == data, "files differ")
    return doc


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    opt = cli.parse_args()
    doc = check(opt.record)
    tasks = doc["tasks"]
    print(
        "Tasks",
        len(tasks),
        "sources",
        len(doc["screen"]),
        "maps",
        sum(t["distinct_maps"] for t in tasks.values()),
    )
    for k in P.RULES:
        by = Counter(t["votes"][k]["chosen"].split("-", 1)[1] for t in tasks.values())
        changed = sum(
            t["votes"][k]["chosen"] != t["votes"]["mapped"]["chosen"]
            for t in tasks.values()
        )
        print(k, changed, "vs mapped", dict(sorted(by.items())))
    print(
        "Pairs",
        *(
            sum(len(t["samples"][k]) for t in tasks.values())
            for k in ("reference", "stress")
        ),
    )
    print("Prediction", sha(F.PREDICTION), "freeze", sha(SEAL))
