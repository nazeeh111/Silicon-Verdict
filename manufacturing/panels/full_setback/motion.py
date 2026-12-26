"""Reconstruct the second series with a separate check of each ordered optimum."""

import argparse
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from asic.carryjoint.trials import put
from manufacturing.density import combine as C
from manufacturing.records import digest, formatted, require

from ..perimeter import propose
from . import check_axis, dual, oracle
from . import inputs as I
from . import series as S

SOURCE = "e47252bea84d22de9f34853dec8d4a774145ab838caa8e800c6beea94ee7d90a"
RECORD = S.HOME / "axis.json"
END = "f2d8a9a546ab92a33969bc2b1a9c6be7f094e09b88b476809104b333f50624c0"
WIDE = [(305, 360, 4, 1), (340, 320, 2, 0), (355, 450, 4, 0)]
MENU = {
    "broad": ("scan", [v for a in WIDE for v in a]),
    "pivot": ("pivot", [85000, 2, 190]),
    "pivot-2": ("pivot", [250000, 6, 320]),
    "line": ("strip", ["edge", 84]),
    "rescue": ("pivot", [245000, 5, 200, "alternate"]),
}
SOURCES = ("axis.cpp", "axis.hpp", "pivot.cpp", "dual.py", "check_axis.py", *S.SOURCES)


def initial(boxes, read):
    trials = {}
    for label, (tool, args) in MENU.items():
        buf = read(label, tool, args, boxes)
        if tool == "strip":
            v = json.loads(buf)
            end = sorted(map(tuple, v["rectangles"]))
            trials[label] = {
                "remove": sorted(set(boxes) - set(end)),
                "add": sorted(set(end) - set(boxes)),
                "passes": v["passes"],
            }
        else:
            rec = S.parse(boxes, buf)
            trials[label] = rec
            lines = iter(buf.decode("ascii").rsplit("final ", 1)[1].splitlines())
            end = S.finish(lines, next(lines).split())
        boxes = end
    for first in ("x", "y"):
        path = []
        now = boxes
        idle = 0
        for i in range(50):
            d = first if i % 2 == 0 else ("x" if first == "y" else "y")
            buf = read("axis", "axis", [d], now)
            rows = iter(buf.decode("ascii").splitlines())
            name, count, area = next(rows).split()
            out = [tuple(map(int, row.split())) for row in rows]
            require(
                name == "final"
                and len(now) == len(out) == int(count)
                and C.measure(out) == int(area),
                "axis output",
            )
            changes = [[i, r] for i, r in enumerate(out) if r != now[i]]
            path.append({"axis": d, "stdout": digest(buf), "updates": changes})
            now = sorted(out)
            idle = 0 if changes else idle + 1
            if idle == 2:
                break
        trials[first] = path
    return trials


def certificate(original, wire, entry):
    out = list(original)
    moved = set()
    for i, box in entry["updates"]:
        require(
            type(i) is int
            and 0 <= i < len(out)
            and i not in moved
            and tuple(box) != out[i],
            "stale change",
        )
        moved.add(i)
        out[i] = tuple(box)
    amount = C.measure(out)
    text = f"final {len(out)} {amount}\n" + "".join(
        " ".join(map(str, r)) + "\n" for r in out
    )
    require(digest(text.encode()) == entry["stdout"], "different axis transcript")
    report = dual.certify(entry["axis"], original, out, wire)
    return sorted(out), {
        **report,
        "moved": len(moved),
        "gain_nm2": amount - C.measure(original),
    }


def check(wires, boxes, trials):
    history = {}
    require(set(trials) == set(MENU) | {"x", "y"}, "incomplete search log")
    for label, (tool, args) in MENU.items():
        op = trials[label]
        if tool == "strip":
            rows = op["passes"]
            require(
                len(rows) == 8
                and all(
                    len(row) == 6
                    and row[:2] == [i // 2, i % 2]
                    and row[-1] == I.AREA + row[-2]
                    and row[-2] >= (rows[i - 1][-2] if i else C.measure(boxes))
                    for i, row in enumerate(rows)
                ),
                "strip log",
            )
            boxes = sorted(
                S.replace(
                    set(boxes), op["remove"], op["add"], rows[-1][-2] - C.measure(boxes)
                )
            )
            require(
                len(boxes) == rows[-1][-3] and C.measure(boxes) == rows[-1][-2],
                "strip accounting",
            )
        else:
            phases = WIDE if tool == "scan" else [(0, args[2], 5, 0)]
            boxes = S.phases(wires, boxes, phases, op)[-1]
        history[label] = S.proof(boxes, wires)
    winners = []
    for start in ("x", "y"):
        branch = boxes
        path = history[start] = []
        idle = 0
        for i, op in enumerate(trials[start]):
            require(
                idle < 2
                and op["axis"] in ("x", "y")
                and (op["axis"] == start) == (i % 2 == 0),
                "wrong order",
            )
            branch, report = certificate(branch, wires, op)
            path.append({**report, "rectangles_sha256": S.key(branch)})
            idle = 0 if report["moved"] else idle + 1
        require(idle == 2, "unfinished axis search")
        winners.append(branch)
    require(winners[0] == winners[1] and S.key(winners[0]) == END, "endpoint")
    return winners[0], history


def regenerate(wires, boxes, cache=None):
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        if cache:
            folder = cache
        else:
            S.compile_tools(folder, ("axis", "pivot", "scan"))
            subprocess.run(
                [
                    *oracle.FLAGS,
                    "-DSMALL_ORACLE",
                    str(I.HERE / "axis.cpp"),
                    "-o",
                    str(folder / "tiny-axis"),
                ],
                check=True,
            )
            check_axis.run(folder / "tiny-axis")
            subprocess.run(
                [
                    *oracle.FLAGS,
                    str(propose.HERE / "strip.cpp"),
                    "-o",
                    str(folder / "strip"),
                ],
                check=True,
            )

        def read(label, tool, args, items):
            print(label, *args, flush=True)
            if cache and tool != "axis":
                return (
                    cache / (label + (".json" if tool == "strip" else ".txt"))
                ).read_bytes()
            if tool == "strip":
                return formatted(
                    propose.line(folder / "strip", items, wires, I.AREA, 420)
                )
            return subprocess.check_output(
                [folder / tool, *map(str, args)],
                input=I.encode(wires, items),
                timeout=7200,
            )

        return initial(boxes, read)


def run(fetch=False, solve=False, cache=None, record=False):
    require(
        digest(S.RECORD.read_bytes()) == SOURCE
        and digest((propose.HERE / "strip.cpp").read_bytes()) == propose.CODE,
        "prior search",
    )
    wires, boxes = S.run(fetch)
    if solve or cache:
        trials = regenerate(wires, boxes, cache)
    else:
        trials = json.loads(RECORD.read_bytes())["trials"]
    result, history = check(wires, boxes, trials)
    body = {
        "schema": "sv-setback-2",
        "registration": I.REV,
        "plan": I.PLAN,
        "physical": False,
        "approved": False,
        "integrated": False,
        "decision": "HOLD",
        "previous": SOURCE,
        "solver": S.bind(SOURCES),
        "strip": propose.CODE,
        "menu": MENU,
        "history": history,
        "trials": trials,
        "result": S.proof(result, wires),
    }
    put(RECORD, formatted(body), record)
    print(body["result"], "HOLD", digest(formatted(body)), flush=True)
    return wires, result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--solve", action="store_true")
    cli.add_argument("--cache", type=Path, help=argparse.SUPPRESS)
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    args = cli.parse_args()
    require(
        not (args.solve and args.cache)
        and (not args.record or args.solve or args.cache),
        "source",
    )
    run(**vars(args))
