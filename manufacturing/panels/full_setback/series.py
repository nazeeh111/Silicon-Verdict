"""Reconstruct every accepted island change on a detached Metal2 diagnostic.

The compact log retains accepted replacements and rejected strip proposals.
Use --solve to repeat the full neighborhood enumeration in a temporary directory.
"""

import argparse
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from asic.carryjoint.trials import put
from manufacturing.density import combine as C
from manufacturing.records import digest, formatted, require

from . import inputs as I
from . import oracle

HOME = I.HERE / "records"
SOURCES = (
    "space.hpp",
    "split.hpp",
    "diagonal.hpp",
    "band.hpp",
    "scan.cpp",
    "band.cpp",
    "openings.cpp",
)
WAVES = {
    "first": [(200, 160, 4, 0), (260, 300, 4, 1)],
    "pairs": [(230, 200, 2, 0)],
    "widen": [(310, 260, 2, 1), (320, 220, 3, 1), (250, 300, 2, 0)],
}
STRIPS = {
    "q": [(0, 1040, 44, 1400), (2, 1040, 44, 1400)],
    "w": [
        [0, 780, 22, 1600],
        [2, 780, 22, 1600],
        [1, 650, 22, 1650],
        [3, 650, 22, 1650],
        [0, 1000, 18, 1500],
        [2, 1000, 18, 1500],
        [1, 850, 18, 1500],
        [3, 850, 18, 1500],
        [0, 1160, 24, 1750],
        [2, 1160, 24, 1750],
    ],
}
RECORD = HOME / "strip_trials.json"
INITIAL = "009da5a073c063bc144985a608f553972655e0d6c87c765cb35d615845edd8d8"
BEST = "65eb414d716a34344473ded3fcbd2cbf5e8c0977adfd39a5078b239bdad94e74"


def bind(paths):
    return {p: digest((I.HERE / p).read_bytes()) for p in paths}


def key(items):
    return digest(formatted(sorted(items)))


def proof(boxes, wires):
    require(len(set(boxes)) == len(boxes), "duplicate island")
    C.verify(boxes, wires, I.WIDTH, I.HEIGHT)
    amount = I.AREA + C.measure(boxes)
    return {
        "rectangles_sha256": key(boxes),
        "islands": len(boxes),
        "coverage_nm2": amount,
        "deficit_nm2": I.TARGET - amount,
        "meets": amount >= I.TARGET,
    }


def coord(stream):
    r = tuple(map(int, next(stream).split()))
    require(len(r) == 4, "rectangle encoding")
    return r


def finish(stream, header):
    count, expected = map(int, header)
    output = [coord(stream) for _ in range(count)]
    require(
        next(stream, None) is None
        and output == sorted(output)
        and C.measure(output) == expected,
        "solver output census",
    )
    return output


def replace(items, before, after, gain=None):
    drop = set(map(tuple, before))
    add = set(map(tuple, after))
    require(
        len(drop) == len(before) and len(add) == len(after) and drop <= items,
        "unavailable input or duplicate output",
    )
    remain = items - drop
    require(not remain.intersection(add), "surviving island repeated")
    if gain is not None:
        require(gain == C.measure(add) - C.measure(drop) > 0, "non-improving move")
    return remain | add


def parse(initial, buf):
    stream = iter(buf.decode("ascii").splitlines())
    moves = []
    stages = []
    for line in stream:
        name, *v = line.split()
        if name == "move":
            j, n, k, g = map(int, v)
            require(j == len(stages), "move number")
            moves.append(
                [
                    g,
                    [coord(stream) for _ in range(n)],
                    [coord(stream) for _ in range(k)],
                ]
            )
        elif name == "round":
            j, x, y, k, d, all_, attempts, count, size, total = map(int, v)
            require(j == len(stages) and len(moves) == count, "round count")
            stages.append(
                {
                    "arguments_nm": [x, y, k, d],
                    "proposed": all_,
                    "checked": attempts,
                    "islands": size,
                    "fill_nm2": total,
                    "moves": moves,
                }
            )
            moves = []
        else:
            require(name == "final" and not moves, "unfinished round")
            result = finish(stream, v)
            return {
                "initial": key(initial),
                "passes": stages,
                "final": key(result),
                "stdout": digest(buf),
            }
    raise ValueError("missing final state")


def as_text(rows, output):
    def box(r):
        return " ".join(map(str, r))

    lines = []
    for i, r in enumerate(rows):
        for g, old, new in r["moves"]:
            lines.append(f"move {i} {len(old)} {len(new)} {g}")
            lines.extend(map(box, old + new))
        lines.append(
            box(
                [
                    "round",
                    i,
                    *r["arguments_nm"],
                    r["proposed"],
                    r["checked"],
                    len(r["moves"]),
                    r["islands"],
                    r["fill_nm2"],
                ]
            )
        )
    lines.append(box(["final", len(output), C.measure(output)]))
    return ("\n".join(lines + list(map(box, output))) + "\n").encode("ascii")


def phases(wires, initial, requests, rec):
    require(key(initial) == rec["initial"], "unexpected initial shape")
    items = set(initial)
    groups = []
    for (distance, pad, limit, reverse), phase in zip(
        requests, rec["passes"], strict=True
    ):
        require(
            phase["arguments_nm"] == [distance * 5, pad * 5, limit, reverse]
            and len(phase["moves"]) <= phase["checked"] <= phase["proposed"],
            "wrong neighborhood",
        )
        alive = set(items)
        for gain, before, after in phase["moves"]:
            old = set(map(tuple, before))
            require(
                1 <= len(old) <= limit
                and old <= alive
                and 1 <= len(after) <= (2 if limit <= 2 else 4),
                "stale neighborhood or invalid move",
            )
            alive.difference_update(old)
            items = replace(items, before, after, gain)
            current = list(map(tuple, after))
            rest = sorted(items - set(current))
            require(
                next(C.edges(current, rest), None) is None,
                "conflict with another island",
            )
            C.verify(current, wires, I.WIDTH, I.HEIGHT)
        require(
            phase["islands"] == len(items) and C.measure(items) == phase["fill_nm2"],
            "area or count at end of round",
        )
        groups.append(sorted(items))
    final = groups[-1]
    require(
        key(final) == rec["final"]
        and digest(as_text(rec["passes"], final)) == rec["stdout"],
        "different scan record",
    )
    return groups


def compact_strip(initial, body):
    lines = iter(body.decode("ascii").splitlines())
    label, *header = next(lines).split()
    require(label == "final", "no strip result")
    result = finish(lines, header)
    return {
        "remove": sorted(set(initial) - set(result)),
        "add": sorted(set(result) - set(initial)),
        "stdout": digest(body),
    }


def compile_tools(folder, names):
    for name in names:
        subprocess.run(
            [*oracle.FLAGS, str(I.HERE / (name + ".cpp")), "-o", str(folder / name)],
            check=True,
            timeout=600,
        )


def build(wires, initial, read):
    trials = {}

    def scan(name, arr):
        args = [v for request in WAVES[name] for v in request]
        obj = parse(arr, read(name, "scan", args, arr))
        trials[name] = obj
        return phases(wires, arr, WAVES[name], obj)

    first = scan("first", initial)
    pairs = scan("pairs", first[0])
    combined = C.merge(first[-1], pairs[-1])
    now = scan("widen", combined)[-1]
    for symbol, params in STRIPS.items():
        start = now
        for item in params:
            name = symbol + "_".join(map(str, item))
            trials[name] = compact_strip(start, read(name, "band", item, start))
            trial = trials[name]
            option = sorted(replace(set(start), trial["remove"], trial["add"]))
            now = C.merge(now, option)
    for label, arr in [("joined", combined), ("end", now)]:
        require(
            read(label + "-holes", "openings", [], arr) == b"0\n", "additional opening"
        )
    return trials


def replay(wires, initial, trials):
    start = proof(initial, wires)
    require(
        digest(I.encode(wires, initial)) == INITIAL
        and start["rectangles_sha256"] == I.PRIOR,
        "wrong layout",
    )
    record = {"start": start}

    def one(label, arr):
        out = phases(wires, arr, WAVES[label], trials[label])
        for i, row in enumerate(out):
            record[f"{label}-{i}"] = proof(row, wires)
        return out

    first = one("first", initial)
    pairs = one("pairs", first[0])
    merged = C.merge(first[-1], pairs[-1])
    record["merged"] = proof(merged, wires)
    now = one("widen", merged)[-1]
    expected = set(WAVES)
    for prefix, menu in STRIPS.items():
        start = now
        for args in menu:
            label = prefix + "_".join(map(str, args))
            expected.add(label)
            trial = trials[label]
            option = sorted(replace(set(start), trial["remove"], trial["add"]))
            require(digest(as_text([], option)) == trial["stdout"], "different band")
            record[label] = proof(option, wires)
            chosen = C.merge(now, option)
            require(C.measure(chosen) >= C.measure(now), "lost area")
            now = chosen
            record[label + "-merged"] = proof(now, wires)
    require(set(trials) == expected and key(now) == BEST, "trial list or final result")
    return now, record


def run(fetch=False, solve=False, record=False, cache=None):
    _, wires, initial = I.recover(fetch)
    if solve:
        with TemporaryDirectory() as tmp:
            d = Path(tmp)
            compile_tools(d, ("scan", "band", "openings"))

            def reader(label, program, args, items):
                print("Recompute", label, flush=True)
                return subprocess.check_output(
                    [d / program, *map(str, args)],
                    input=I.encode(wires, items),
                    timeout=7200,
                )

            trials = build(wires, initial, reader)
    elif cache:

        def cached(label, program, args, items):
            return (cache / (label + ".txt")).read_bytes()

        trials = build(wires, initial, cached)
    else:
        trials = json.loads(RECORD.read_bytes())["trials"]
    output, history = replay(wires, initial, trials)
    doc = {
        "schema": "sv-setback-search-1",
        "solver": bind(SOURCES),
        "registration": I.REV,
        "plan": I.PLAN,
        "physical": False,
        "approved": False,
        "integrated": False,
        "decision": "HOLD",
        "trials": trials,
        "history": history,
        "result": proof(output, wires),
    }
    put(RECORD, formatted(doc), record)
    print(
        "Verified",
        len(history),
        "states",
        doc["result"],
        "HOLD",
        digest(formatted(doc)),
        flush=True,
    )
    return wires, output


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--solve", action="store_true")
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    cli.add_argument("--cache", type=Path, help=argparse.SUPPRESS)
    args = cli.parse_args()
    require(
        not (args.record and not (args.cache or args.solve))
        and not (args.cache and args.solve),
        "choose a source",
    )
    run(**vars(args))
