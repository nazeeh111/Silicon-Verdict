"""Adaptive two-island placements. Keep the original 420 nm outcome visible."""

import argparse
import json
import subprocess
from pathlib import Path

from asic.accumulator.study import unpack
from manufacturing.density import combine, stream
from manufacturing.records import digest, formatted, require

from . import bounds, diagnostic, repair

ROOT = bounds.BASE / "neighbors"
EDGES = (420, 210, 105)
PIN = "578744ee818068ea74a49d084fb1495d0949ec6be01c4780c8ce0a085e0f93d7"
PINS = {
    "carryflipbase": "2fcd5790e1b2bc6c2b2f95b7a30b56923505d52a7534695ee5070f03f0d8fec5",
    "four": PIN,
    "offset": "f3a6fc1f6932e09433f892f46cb659948eaf9f524e5b03325ee74efe277d648e",
}


ELIGIBLE = ("four", "offset", "carryflipbase")


def check_target(key, fine=None, solver=None):
    require(
        key in {"panel_" + mode for mode in ELIGIBLE} and fine is solver is None,
        "wrong placement group",
    )


def plan(mode):
    require(mode in ELIGIBLE, "unresolved single tile")
    if mode == "carryflipbase":
        return bounds.BASE / "tile-neighbors.md"
    return bounds.BASE / ("pairing.md" if mode == "four" else "filter-pairs.md")


def seed(mode="four"):
    folder = repair.ROOT / mode
    meta = (folder / "manifest.json").read_bytes()
    require(digest(meta) == repair.PINS[mode], "unrecognized previous attempt")

    def load(file):
        data = (folder / (file + ".json")).read_bytes()
        require(
            digest(data) == json.loads(meta)["files"]["audit/" + file + ".json"],
            "changed previous attempt",
        )
        return json.loads(data)

    prior = load("density")["copy"]
    require(prior["rules"]["markers"] == 1, "start from unresolved layout")
    layers = prior["layers"]
    shapes = unpack(load("rectangles"))["M2"]
    require(
        digest(formatted(shapes)) == layers["M2"]["rectangles_sha256"], "initial shapes"
    )
    return layers, shapes


def solve(exe, shapes, w, h, metal, setback):
    body = f"{w} {h} {len(metal)} {len(shapes)} {setback}\n"
    body += "".join(
        " ".join(map(str, box)) + "\n"
        for collection in [metal, shapes]
        for box in collection
    )
    response = subprocess.run(
        [exe], input=body, text=True, capture_output=True, check=True, timeout=2200
    )
    trace = [list(map(int, line.split())) for line in response.stderr.splitlines()]
    result = sorted(
        tuple(map(int, line.split())) for line in response.stdout.splitlines()
    )
    return result, trace


def prepare(mode, work, report):
    report["neighbors"] = digest(plan(mode).read_bytes())
    exe = work / "neighbors"
    subprocess.run(
        [
            "c++",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-O3",
            "-std=c++17",
            str(bounds.BASE / "pair.cpp"),
            "-o",
            str(exe),
        ],
        check=True,
    )

    def pair(raw):
        _, boxes = seed(mode)
        drawn = sorted(stream.boxes(raw))
        w, h = bounds.size(mode)
        fixed = report["original"]["metals_nm2"]["M2"]
        trials = []
        for edge in EDGES:
            boxes, trace = solve(exe, boxes, w, h, drawn, edge)
            combine.verify(boxes, drawn, w, h, setback=edge)
            occupied = fixed + combine.measure(boxes)
            trials.append(
                {
                    "edge_nm": edge,
                    "steps": trace,
                    "rectangles": boxes,
                    "total_nm2": occupied,
                    "reached": occupied * 100 >= 35 * w * h,
                }
            )
            print("PAIRS", edge, trace, round(100 * occupied / (w * h), 6), flush=True)
            if trials[-1]["reached"]:
                break
        return boxes, {
            "policy": "combined",
            "edge_nm": edge,
            "count": len(boxes),
            "rectangles_sha256": digest(formatted(boxes)),
            "total_nm2": occupied,
            "initial": repair.PINS[mode],
            "trials": trials,
        }

    return {"pair": pair}


def check_geometry(mode, doc, groups, raw):
    require(
        doc["neighbors"] == digest(plan(mode).read_bytes()),
        "pairing protocol",
    )
    layers = doc["copy"]["layers"]
    prior, boxes = seed(mode)
    require(
        all(layers[k] == prior[k] for k in ("M3", "M4", "TM1")), "upper layer changed"
    )
    record = layers["M2"]
    trials = record["trials"]
    require(
        record["initial"] == repair.PINS[mode] and 1 <= len(trials) <= len(EDGES),
        "trial count or origin",
    )
    w, h = bounds.size(mode)
    metal = list(stream.boxes(raw))
    drawn = doc["original"]["metals_nm2"]["M2"]
    old = combine.measure(boxes)
    reached = False
    for idx, trial in enumerate(trials):
        edge = EDGES[idx]
        require(
            trial["edge_nm"] == edge and not reached, "missing or post-success trial"
        )
        boxes = trial["rectangles"]
        steps = trial["steps"]
        require(
            1 <= len(steps) <= 4 and (len(steps) == 4 or steps[-1][2] == 0),
            "incomplete search",
        )
        for j, (p, n, improved, size, weight) in enumerate(steps):
            require(
                p == j
                and size > 0
                and 0 <= improved <= n
                and weight >= old
                and (weight > old) == (improved > 0)
                and (improved or j + 1 == len(steps)),
                "invalid changes",
            )
            old = weight
        combine.verify(list(map(tuple, boxes)), metal, w, h, setback=edge)
        require(
            len(boxes) == steps[-1][3]
            and old == combine.measure(boxes)
            and boxes == sorted(boxes)
            and trial["total_nm2"]
            == old + drawn
            <= doc["bounds"]["manual"]["upper_nm2"],
            "pairing geometry",
        )
        reached = 100 * (old + drawn) >= 35 * w * h
        require(trial["reached"] is reached, "incorrect area classification")
        print(
            "PAIRING",
            edge,
            round(100 * (old + drawn) / (w * h), 6),
            len(boxes),
            reached,
        )
    require(
        (reached or len(trials) == len(EDGES))
        and record["edge_nm"] == edge
        and boxes == groups["M2"],
        "selected trial",
    )


def verify(mode="four", fetch=False, admit=False):
    plan(mode)
    folder = ROOT / mode
    blob = (folder / "manifest.json").read_bytes()
    receipt = json.loads(blob)
    require(
        digest(blob) == PINS.get(mode) or (admit and mode not in PINS),
        "unrecognized run",
    )
    require(
        receipt["path"] == ".github/workflows/fill-demo.yml"
        and receipt["conclusion"] == "success"
        and receipt["run_attempt"] == 1
        and len(receipt["artifacts"]) == 1
        and receipt["artifacts"][0]["name"]
        == "audit-dsp-density-" + receipt["head_sha"]
        and receipt["files"]
        == {
            "audit/" + name: digest((folder / name).read_bytes())
            for name in diagnostic.FILES
        },
        "pair manifest",
    )
    repair.verify(mode, fetch)
    data = diagnostic.validate(
        mode, folder, raw=bounds.package(mode)[0][bounds.GDS], paired=True
    )
    print("NEIGHBORS", mode, digest(blob), digest(data))
    return data


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=ELIGIBLE)
    cli.add_argument("--pdk", type=Path)
    cli.add_argument("--admit", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    a = cli.parse_args()
    if a.pdk:
        require(not a.admit, "fresh build only")
        diagnostic.build(a.mode, a.pdk.resolve(), a.fetch, paired=True)
    else:
        verify(a.mode, a.fetch, a.admit)
