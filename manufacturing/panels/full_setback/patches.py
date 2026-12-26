"""Reproduce the adaptive finite-cut series without changing any drawn conductor."""

import argparse
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from manufacturing.density import combine as C
from manufacturing.records import digest, formatted, require

from . import check_mesh, motion, oracle
from . import inputs as I
from . import series as S

RECORD = S.HOME / "patches.json"
END = "9bf3dca91c5464b97c97713f3495c5537aa2ee5d8b60dc22bf5c9b144155263f"
SOURCE = "45af0b0307bef23d72652ef10f82ba391c67a52b45acf845021b0d4eec5d620f"
SOLVER = (
    "mesh.hpp",
    "mesh_check.cpp",
    "joint.cpp",
    "check_mesh.py",
    "space.hpp",
    "axis.hpp",
)
MENU = [
    [7, 245, 225, 18, 0],
    [8, 340, 320, 21, 1],
    [8, 380, 290, 20, 2],
    [9, 380, 290, 22, 3],
    [10, 420, 250, 24, 0],
    [7, 245, 190, 24, 1],
    [12, 300, 260, 27, 2],
    [12, 315, 250, 26, 3],
]


def proof(wires, prior, trial, settings):
    n, d, pad, _, style = settings
    require(S.key(prior) == trial["initial"], "initial layout")
    (phase,) = trial["passes"]
    require(
        phase["arguments_nm"] == [5 * d, 5 * pad, n, style]
        and 0 < len(prior)
        and len(phase["moves"]) <= phase["checked"] <= phase["proposed"] <= len(prior),
        "statistics",
    )
    alive = set(prior)
    items = set(prior)
    for amount, removed, inserted in phase["moves"]:
        old = set(map(tuple, removed))
        new = set(map(tuple, inserted))
        require(2 <= len(old) <= n and old <= alive and len(inserted) > 0, "patch")
        x, y, u, v = (
            min(r[0] for r in old),
            min(r[1] for r in old),
            max(r[2] for r in old),
            max(r[3] for r in old),
        )
        require(
            all(
                x - 5 * pad <= a
                and y - 5 * pad <= b
                and c <= u + 5 * pad
                and z <= v + 5 * pad
                for a, b, c, z in new
            ),
            "room",
        )
        alive -= old
        items = S.replace(items, removed, inserted, amount)
        C.verify(list(new), wires, I.WIDTH, I.HEIGHT)
        require(
            next(C.edges(list(new), sorted(items - new)), None) is None,
            "collision with neighbor",
        )
    out = sorted(items)
    require(
        len(items) == phase["islands"]
        and C.measure(out) == phase["fill_nm2"]
        and S.key(out) == trial["final"]
        and digest(S.as_text([phase], out)) == trial["stdout"],
        "endpoint",
    )
    return out


def derive(wires, start, reader):
    require(
        S.key(start) == motion.END and digest(I.encode(wires, start)) == SOURCE,
        "prior geometry",
    )
    path = []
    now = start
    for index, spec in enumerate(MENU, 1):
        entry = reader(index, spec, now)
        now = proof(wires, now, entry, spec)
        path.append(entry)
    result = S.proof(now, wires)
    require(result["rectangles_sha256"] == END, "different last proposal")
    doc = {
        "schema": "sv-setback-3",
        "previous": digest(motion.RECORD.read_bytes()),
        "registration": I.REV,
        "solver": S.bind(SOLVER),
        "plan": I.PLAN,
        "frame_sha256": SOURCE,
        "physical": False,
        "approved": False,
        "integrated": False,
        "decision": "HOLD",
        "menu": MENU,
        "steps": path,
        "result": result,
    }
    return now, doc


def run(fetch=False, solve=False):
    wires, start = motion.run(fetch)
    if solve:
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            subprocess.run(
                [
                    *oracle.FLAGS,
                    "-DSMALL_ORACLE",
                    I.HERE / "mesh_check.cpp",
                    "-o",
                    folder / "tiny",
                ],
                check=True,
            )
            check_mesh.verify(folder / "tiny")
            S.compile_tools(folder, ["joint"])

            def reader(index, spec, now):
                print(index, spec, flush=True)
                body = subprocess.check_output(
                    [folder / "joint", *map(str, spec)],
                    input=I.encode(wires, now),
                    timeout=10800,
                )
                return S.parse(now, body)

            now, doc = derive(wires, start, reader)
    else:
        stored = json.loads(RECORD.read_bytes())["steps"]
        now, doc = derive(wires, start, lambda i, _, state: stored[i - 1])
    require(formatted(doc) == RECORD.read_bytes(), "changed patch history")
    print(doc["result"], "HOLD", digest(formatted(doc)), flush=True)
    return wires, now


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--solve", action="store_true")
    run(**vars(cli.parse_args()))
