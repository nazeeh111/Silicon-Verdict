"""Replay the perimeter moves against the original wires and independent row limits."""

import argparse
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from manufacturing.density import combine as metal
from manufacturing.records import digest, formatted, require

from ... import inputs as tile
from ... import oracle, patches, series
from .. import audit as earlier
from . import miniature

ROOT = Path(__file__).resolve().parent
BIND = ROOT / "record.json"
PLAN = "f984468b8caddd3e9a17862e2f98fe61ae4b77ee6c580961ad023c1f31c54864"
REGISTRATION = "e91426be1e19854090335c8e8f3fbb6f05fa06f1"
ORIGINAL = "df8bd1a265d6ee6c9b8c2a689018758331252714bae417ed81998beb0e14595b"
START = "a646b6f0a463030c167a8d71ae080994e2c3b93590864ca32e5f66dcb9a795a0"
IMPROVED = "40da525e216fd679a59fbf49d71b6434f8b006ca167f5388351a99a646669972"
# Each setting gives side, neighbor selection, spacing of perimeter cuts
# and spacing of lower faces. Distances are in units of 5 nm.
PASSES = [
    [[i, 0, 1, 0] for i in range(4)] + [[i, 1, 25, 64] for i in range(4)],
    [[i, j, 5, 48] for j in range(1, 5) for i in range(4)]
    + [[i, 1, 1, 0] for i in range(4)],
    [
        [0, 1, 1, 64],
        [2, 1, 1, 64],
        [1, 2, 1, 80],
        [3, 2, 1, 80],
        [2, 3, 1, 56],
        [0, 1, 1, 36],
        [2, 4, 1, 48],
    ],
]
TARGET_SLACK = 8650000
SOURCES = ["row.hpp", "sweep.cpp", "tiny.cpp", "miniature.py", "reverse.cpp"]


def coordinates(r, side):
    x, y, u, v = r
    h = tile.HEIGHT
    if side % 2:
        x, y, u, v, h = y, x, v, u, tile.WIDTH
    if side >= 2:
        y, v = h - v, h - y
    return x, y, u, v


def selection(boxes, side, order):
    coords = [coordinates(r, side) for r in boxes]
    base = sorted(r for r in coords if r[1] == 420)
    pool = [r for r in coords if 420 < r[1] < 5840]

    def rank(r):
        key = r[1] if order == 1 else -r[1] if order == 2 else 0
        return key, r

    flexible = []
    if order:
        for x in sorted(pool, key=rank, reverse=order == 4):
            if all(max(x[0] - u, a - x[2]) >= 420 for a, _, u, _ in flexible):
                flexible.append(x)
    return base, sorted(flexible)


def challenges(boxes):
    seen = set()
    for side in range(4):
        for j in range(1, 5):
            _, loose = selection(boxes, side, j)
            spans = side, tuple(loose)
            if spans in seen:
                continue
            seen.add(spans)
            width = sum(u - x for x, _, u, _ in loose)
            yield [side, j, 1, 1 + TARGET_SLACK // (width * 5)]


def delta(raw, params, current, wires):
    """Decode a forward step and independently check the proposed geometry."""
    start = next(raw).split()
    require(start[0] == b"step" and len(start) == 15, "step fields")
    values = list(map(int, start[1:]))
    side, order, stride, pitch = params
    require(
        values[:4] == params
        and side in range(4)
        and order in range(5)
        and stride > 0
        and pitch >= 0,
        "changed search order",
    )
    n, k, nopt, attempts, before, after, old, new, ndrop, nadd = values[4:]
    row, movable = selection(current, side, order)
    require(
        (n, k) == (len(row), len(movable))
        and nopt >= 2 * k
        and (nopt > 0) == bool(k)
        and before == metal.measure(row + movable)
        and attempts > 0
        and 0 <= ndrop <= n + k
        and 0 <= nadd <= 2000,
        "wrong selection",
    )

    def members(count):
        items = [tuple(map(int, next(raw).split())) for _ in range(count)]
        require(
            all(len(r) == 4 for r in items) and items == sorted(set(items)),
            "move ordering",
        )
        return items

    cut, add = members(ndrop), members(nadd)
    avail = set(row + movable)
    require(
        not set(cut) & set(add) and all(coordinates(r, side) in avail for r in cut),
        "frozen edit",
    )
    spans = {(x, u) for x, _, u, _ in movable}
    require(
        all(
            y == 420 or (x, u) in spans
            for x, y, u, v in (coordinates(r, side) for r in add)
        ),
        "extra span",
    )
    candidate = sorted(series.replace(set(current), cut, add))
    gain = new - old
    require(
        old == metal.measure(current)
        and new == metal.measure(candidate)
        and after - before == gain >= 0,
        "gross area",
    )
    # Check every proposed edit, including ties. The untouched set is
    # already known feasible. Changes must also clear it and each other.
    if add:
        metal.verify(add, wires, tile.WIDTH, tile.HEIGHT)
        require(
            next(metal.edges(add, sorted(set(current) - set(cut))), None) is None,
            "collision with frozen island",
        )
    log = {
        "parameters": params,
        "row": n,
        "neighbors": k,
        "options": nopt,
        "intervals": attempts,
        "initial_nm2": old,
        "candidate_nm2": new,
        "movable_nm2": before,
        "changed": [ndrop, nadd],
        "edits": digest(formatted([cut, add])),
    }
    if gain:
        log["remove"] = cut
        log["insert"] = add
    return log, candidate if gain else current


def transcript(raw, params, start, wires):
    lines = iter(raw.splitlines())
    current = start
    log = []
    for args in params:
        record, current = delta(lines, args, current, wires)
        log.append(record)
        if tile.AREA + metal.measure(current) >= tile.TARGET:
            break
    require(
        next(lines).split()
        == [b"final", str(len(current)).encode(), str(metal.measure(current)).encode()],
        "terminal size",
    )
    require([tuple(map(int, t.split())) for t in lines] == current, "terminal geometry")
    return {
        "input": digest(tile.encode(wires, start)),
        "output": digest(tile.encode(wires, current)),
        "stdout": digest(raw),
        "steps": log,
    }, current


def check_limit(row, test, boxes):
    """Check the arithmetic again even on the quick coordinate replay."""
    side, order, stride, pitch = test["parameters"]
    base, loose = selection(boxes, side, order)
    width = sum(b - a for a, _, b, _ in loose)
    achieved, upper = row["optimal_fill_nm2"], row["relaxation_nm2"]
    loss = row["max_rounding_nm2"]
    require(
        stride == 1
        and (row["side"], row["order"], row["pitch"]) == (side, order, pitch)
        and len(base) == test["row"]
        and len(loose) == test["neighbors"]
        and row["width_nm"] == width
        and test["initial_nm2"] == metal.measure(boxes)
        and achieved == test["candidate_nm2"]
        and test["initial_nm2"] <= achieved <= upper <= achieved + loss
        and row["minimum_deficit_nm2"] == tile.TARGET - tile.AREA - upper,
        "invalid stored comparison",
    )
    if pitch:
        require(loss <= 5 * width * (pitch - 1) <= TARGET_SLACK, "rounding budget")
    elif not loose:
        require(loss == 0, "fixed edge relaxation")


def reverse_lines(data, experiments, boxes):
    result = []
    require(len(data.splitlines()) == len(experiments), "missing or duplicated bounds")
    for line, test in zip(data.splitlines(), experiments, strict=True):
        fields = line.split()
        require(fields[0] == b"bracket" and len(fields) == 12, "reader fields")
        i, j, pitch, n, k, width, options, prior, achieved, ceil, loss = map(
            int, fields[1:]
        )
        anchor, loose = selection(boxes, i, j)
        require(
            test["parameters"] == [i, j, 1, pitch]
            and len(anchor) == n == test["row"]
            and len(loose) == k == test["neighbors"]
            and options == test["options"]
            and width == sum(u - x for x, _, u, _ in loose),
            "independent scope",
        )
        require(
            test["initial_nm2"] == prior == metal.measure(boxes)
            and test["candidate_nm2"] == achieved
            and prior <= achieved <= ceil <= achieved + loss,
            "opposite sweeps disagree",
        )
        result.append(
            {
                "side": i,
                "order": j,
                "pitch": pitch,
                "width_nm": width,
                "optimal_fill_nm2": achieved,
                "relaxation_nm2": ceil,
                "max_rounding_nm2": loss,
                "minimum_deficit_nm2": tile.TARGET - tile.AREA - ceil,
            }
        )
        check_limit(result[-1], test, boxes)
    return result


def tiny(forward, reverse):
    report = miniature.run(forward)
    cases = list(miniature.test_set())
    source = "".join(miniature.encode(x) for x in cases).encode()
    scores = subprocess.check_output([reverse], input=source, timeout=900)
    values = list(map(int, scores.splitlines()))
    require(
        digest(source) == report["inputs"]
        and len(values) == len(cases)
        and all(
            v == miniature.enumerate_cases(case)[0]
            for v, case in zip(values, cases, strict=True)
        ),
        "small suffix optimum",
    )
    report["independent_scores"] = digest(scores)
    return report


def compute(wires, initial, small, forward, reverse):
    f, first = earlier.prepare(wires, initial)
    require(
        digest(f) == START and digest((ROOT / "plan.md").read_bytes()) == PLAN, "inputs"
    )
    history = []
    boxes = initial
    for index, params in enumerate(PASSES):
        raw = forward(index, params, tile.encode(wires, boxes))
        run, boxes = transcript(raw, params, boxes, wires)
        history.append(run)
    require(
        history[1]["stdout"] == ORIGINAL
        and history[-1]["output"] == IMPROVED
        and sum("remove" in r for h in history for r in h["steps"]) == 1,
        "different baseline or accepted path",
    )
    # The fixed row controls and the single accepted edit all started
    # at the original frame. Replay them independently on those same wires.
    trial = [*history[0]["steps"][:4], history[1]["steps"][16]]
    primary = reverse_lines(reverse("control", trial, f), trial, initial)
    state = series.proof(boxes, wires)
    src = tile.encode(wires, boxes)
    single = []
    for token in challenges(boxes):
        report, _ = transcript(forward(None, [token], src), [token], boxes, wires)
        single.append(report)
    picks = [g["steps"][0] for g in single]
    limits = reverse_lines(reverse("vertical", picks, src), picks, boxes)
    require(
        len(limits) == 12 and min(g["minimum_deficit_nm2"] for g in limits) > 0,
        "no obstruction proved for at least one class",
    )
    return {
        "schema": "sv-metal2-perimeter-1",
        "decision": "HOLD",
        "physical": False,
        "integrated": False,
        "approved": False,
        "registration": REGISTRATION,
        "plan": PLAN,
        "sources": {k: digest((ROOT / k).read_bytes()) for k in SOURCES}
        | {"../../space.hpp": digest((tile.HERE / "space.hpp").read_bytes())},
        "target_nm2": tile.TARGET,
        "original_metal_nm2": tile.AREA,
        "small": small,
        "initial": first,
        "history": history,
        "controls": primary,
        "best": state,
        "independent_trials": single,
        "bounds": limits,
    }


def program(folder, src, name, small=False):
    flags = ["-DSMALL_ORACLE"] if small else []
    out = folder / name
    subprocess.run(
        [*oracle.FLAGS, *flags, ROOT / src, "-o", out], check=True, timeout=1200
    )
    return out


def original_control(wires, initial, evidence, forward=None, reverse=None):
    """Run the finer bottom trial on the original 37 neighbors, independently."""
    path = ROOT / "original.json"
    raw = path.read_bytes()
    require(digest(raw) == FINE, "original control digest")
    doc = json.loads(raw)
    row = doc["step"]
    ref = evidence["history"][1]["steps"][16]
    bounds = doc["reverse"]
    check_limit(bounds, row, initial)
    pitch = 1 + TARGET_SLACK // (bounds["width_nm"] * 5)
    target = {k: v for k, v in ref.items() if k not in ("remove", "insert")}
    target.update(parameters=[0, 1, 1, pitch], options=row["options"])
    require(
        row == target
        and row["neighbors"] == 37
        and row["options"] > ref["options"]
        and bounds["minimum_deficit_nm2"] > 0,
        "original control changed",
    )
    if forward is not None:
        data = tile.encode(wires, initial)
        require(digest(data) == START, "original frame")
        experiment = [row["parameters"]]
        trial, _ = transcript(
            forward(None, experiment, data), experiment, initial, wires
        )
        require(
            trial["output"] == IMPROVED and trial["stdout"] == doc["trace"],
            "fine trial changed",
        )
        (observed,) = trial["steps"]
        require(
            row == {k: v for k, v in observed.items() if k not in ("remove", "insert")},
            "finer step",
        )
        actual = reverse_lines(reverse("original", [row], data), [row], initial)
        require(actual == [bounds], "original bound")
    return bounds["minimum_deficit_nm2"]


def repeat(wires, initial, folder):
    tiny1 = program(folder, "tiny.cpp", "small")
    tiny2 = program(folder, "reverse.cpp", "small-other", True)
    small = tiny(tiny1, tiny2)
    solver = program(folder, "sweep.cpp", "scan")
    reader = program(folder, "reverse.cpp", "reverse")

    def run(exe, params, data):
        return subprocess.check_output(
            [exe, *[str(z) for args in params for z in args]], input=data, timeout=14400
        )

    def forwards(index, params, data):
        print("Edge search", index, params[:2], flush=True)
        return run(solver, params, data)

    def backwards(key, records, data):
        print("Reverse check", key, len(records), flush=True)
        args = [
            (t["parameters"][0], t["parameters"][1], t["parameters"][3])
            for t in records
        ]
        return run(reader, args, data)

    doc = compute(wires, initial, small, forwards, backwards)
    original_control(wires, initial, doc, forwards, backwards)
    return doc


def compact(doc, wires, initial):
    _, first = earlier.prepare(wires, initial)
    require(
        doc["initial"] == first
        and doc["decision"] == "HOLD"
        and not any(doc[k] for k in ("integrated", "physical", "approved")),
        "wrong scope",
    )
    require(
        doc["registration"] == REGISTRATION
        and digest((ROOT / "plan.md").read_bytes()) == doc["plan"] == PLAN,
        "registration",
    )
    require(
        doc["schema"] == "sv-metal2-perimeter-1"
        and doc["target_nm2"] == tile.TARGET
        and doc["original_metal_nm2"] == tile.AREA
        and doc["history"][1]["stdout"] == ORIGINAL,
        "problem changed",
    )
    control = [*doc["history"][0]["steps"][:4], doc["history"][1]["steps"][16]]
    for bound, test in zip(doc["controls"], control, strict=True):
        check_limit(bound, test, initial)
    current = initial
    for run, plans in zip(doc["history"], PASSES, strict=True):
        require(digest(tile.encode(wires, current)) == run["input"], "input mismatch")
        for step, params in zip(run["steps"], plans, strict=True):
            require(
                step["parameters"] == params
                and step["initial_nm2"] == metal.measure(current),
                "step",
            )
            amount = step["candidate_nm2"] - step["initial_nm2"]
            if amount:
                cut = step["remove"]
                add = step["insert"]
                require(
                    step["edits"] == digest(formatted([cut, add])), "replacement digest"
                )
                current = sorted(series.replace(set(current), cut, add, amount))
            else:
                require("remove" not in step and "insert" not in step, "changed tie")
        require(digest(tile.encode(wires, current)) == run["output"], "result mismatch")
    require(
        series.proof(current, wires) == doc["best"]
        and doc["history"][-1]["output"] == IMPROVED,
        "final coordinate audit",
    )
    require(len(doc["bounds"]) == 12, "missing comparison")
    for row, params, bound in zip(
        doc["independent_trials"], challenges(current), doc["bounds"], strict=True
    ):
        require(
            row["input"] == row["output"] == IMPROVED
            and len(row["steps"]) == 1
            and row["steps"][0]["parameters"] == params
            and "remove" not in row["steps"][0]
            and "insert" not in row["steps"][0]
            and row["steps"][0]["candidate_nm2"] == metal.measure(current),
            "unexpected extra move",
        )
        check_limit(bound, row["steps"][0], current)
        require(bound["minimum_deficit_nm2"] > 0, "insufficient upper bound")
    return current


def published():
    data = BIND.read_bytes()
    require(digest(data) == EXPECTED, "record digest")
    result = json.loads(data)
    require(
        all(digest((ROOT / k).read_bytes()) == v for k, v in result["sources"].items()),
        "changed algorithms",
    )
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--fetch", action="store_true", help="recover pinned upstream layout evidence"
    )
    cli.add_argument(
        "--solve", action="store_true", help="also rebuild and run both C++ programs"
    )
    opt = cli.parse_args()
    doc = published()
    wires, initial = patches.run(opt.fetch)
    compact(doc, wires, initial)
    finer = original_control(wires, initial, doc)
    if opt.solve:
        with TemporaryDirectory() as root:
            actual = repeat(wires, initial, Path(root))
            require(formatted(actual) == BIND.read_bytes(), "solver replay changed")
    print(
        doc["best"],
        "Minimum deficit for the twelve improved-frame trials",
        min(r["minimum_deficit_nm2"] for r in doc["bounds"]),
        "nm2. Original frame, 37 neighbors",
        finer,
        "nm2. HOLD.",
    )


EXPECTED = "3f2175ef94fec1c8d591fe1864d18ae126afb100321d1e44c1b55bf9ca082e1b"
FINE = "9acb588151a8bd724578d2e2f5996723de9111ce2eebf795fa9ed78b2faba885"


if __name__ == "__main__":
    main()
