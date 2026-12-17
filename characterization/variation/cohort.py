"""Freeze the candidate draw before any new transistor results are revealed."""

import json
from decimal import Decimal as D
from functools import lru_cache
from itertools import batched

from asic.accumulator.study import unpack
from asic.fourway import queries, support
from asic.recurrence import archives
from bench.fourpair import certificate
from bench.fourway.catalog import LAYOUTS, NAMES
from firmware.fourway import POSITIONS
from manufacturing.records import digest, formatted, require

from . import audit, spice

LEVELS = {"a": "reference", "b": "largest", "c": "closest"}
MODES = ("nominal", "global", "local")
QUALITY = {"base": ("1e-4", "5"), "fine": ("2e-5", "2.5")}
CORNERS = ("ff", "tt", "ss")
LANES = tuple(range(6, 14))
COUNT = 24
PLAN = spice.HERE / "paths.md"
SCHEDULE = spice.HERE / "schedule.json"
PIN = "ef8a2a84af917eddb5d9fd20c4abd607df083e7615fe37f04edda5388425ca83"
STAGE = "transient-slices"


def path_draws():
    unique = [
        1 + int(digest(f"sv-variation-paths-v1/{k}".encode())[:12], 16) % 2000000000
        for k in range(COUNT)
    ]
    require(
        len(set(unique)) == COUNT and not set(unique).intersection((1013, 6719, 8273)),
        "duplicate seed",
    )
    return unique


def tags():
    for mode in MODES:
        samples = [1013] if mode == "nominal" else path_draws() + [path_draws()[0]]
        for j, s in enumerate(samples):
            for quality in QUALITY:
                yield mode, j, s, quality


def tag(row):
    return f"w{row['word']:05d}-{row['bit']}"


@lru_cache(maxsize=1)
def select():
    audit.read()
    book = support.read()
    _, scores = certificate.inputs()
    ids = {tag(r): r for r in book["rows"]}
    require(len(scores) == 818 and ids.keys() == scores.keys(), "selection frame")
    candidates = {}
    for k, row in ids.items():
        differences = {
            m: [scores[k][m, c, "binary"] - scores[k][m, c, "skew"] for c in CORNERS]
            for m in LAYOUTS
        }
        lo, hi = (differences[m] for m in LAYOUTS)
        lead = max(min(*lo, *[-v for v in hi]), min(*hi, *[-v for v in lo]))
        candidates[k] = {
            "name": k,
            "digest": row["draw"],
            "minimum_flip_fs": lead,
            "binary_minus_skew_fs": differences,
        }

    def choice(x):
        return x["digest"], x["name"]

    reference = min(candidates.values(), key=choice)
    rivals = [
        v
        for v in candidates.values()
        if v["minimum_flip_fs"] > 0 and v["name"][:6] != reference["name"][:6]
    ]
    directed = min(rivals, key=lambda v: (-v["minimum_flip_fs"], *choice(v)))
    remaining = [v for v in rivals if v["name"][:6] != directed["name"][:6]]
    edge = min(remaining, key=lambda v: (v["minimum_flip_fs"], *choice(v)))
    selected = {
        t: v["name"] for t, v in zip(LEVELS, (reference, directed, edge), strict=True)
    }
    require(
        len(set(selected.values())) == 3
        and selected["a"] == "w47102-4"
        and selected["b"] == "w12610-4",
        "unknown pilot",
    )
    return (
        {
            "frame": len(ids),
            "population": digest(formatted(candidates)),
            "opposite_at_every_corner": sum(
                v["minimum_flip_fs"] > 0 for v in candidates.values()
            ),
            "profiles": {level: candidates[k] for level, k in selected.items()},
        },
        book,
        {t: ids[k] for t, k in selected.items()},
    )


def paths(mode, level):
    _, book, draw = select()
    row = draw[level]
    selected = [book["paths"][mode][key] for key in row["links"][mode]]
    require([p["lane"] for p in selected] == list(LANES), "wrong lanes")
    return selected


def time_fs(v):
    return round(v * D(10) ** 15)


@lru_cache(maxsize=4)
def arrivals(mode, fetch=False):
    _, book, draw = select()
    report = queries.audit(mode, book)
    job = queries.JOBS[mode]
    record = json.loads((queries.ROOT / mode / (job + ".json")).read_bytes())
    files = archives.raw(record, job, fetch)
    required = {p["scripts"]["tt"] for k in LEVELS for p in paths(mode, k)}
    results = {}
    for j, group in enumerate(batched(sorted(report["answers"]), queries.BATCH)):
        if not set(group) & required:
            continue
        raw = files[queries.PREFIX + f"{mode}-batch-{j:03d}.json"]
        rows = unpack(json.loads(raw))
        require(set(rows) == set(group), "batch binding")
        for key in set(group) & required:
            body = rows[key]
            require(
                digest(body.encode()) == report["answers"][key]["reply"], "STA source"
            )
            (item,) = json.loads(body, parse_float=D)["checks"]
            results[key] = item["source_path"]
    output = {}
    for level in LEVELS:
        records = []
        for j, p in enumerate(paths(mode, level)):
            query = p["scripts"]["tt"]
            answer = results[query]
            arc = []
            for name, v, a, b in p["path"]:
                arc.extend((pin, name, "v" if v else "^") for pin in (a, b))
            actual = [(s["pin"], s["net"], s["sv_transition"]) for s in answer]
            require(arc == actual and len(answer) >= 4, "path or sense")
            slew = time_fs(answer[0]["slew"])
            delay = time_fs(answer[-1]["arrival"] - answer[0]["arrival"])
            require(0 < slew < 600000 and 0 < delay < 3200000, "Q slew or path length")
            records.append(
                {
                    "query": query,
                    "report": report["answers"][query]["reply"],
                    "lane": j + 6,
                    "method": NAMES[POSITIONS[mode][j]],
                    "path": draw[level]["links"][mode][j],
                    "input_slew_fs": slew,
                    "propagation_fs": delay,
                    "setup_period_fs": report["answers"][query]["period_fs"],
                }
            )
        output[level] = records
    return output
