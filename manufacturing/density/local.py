"""Repack neighborhoods of the two layouts still below the manual screen."""

import json
import subprocess

from manufacturing.records import digest, formatted, require

from .combine import measure, verify
from .compute import HERE

OPEN = ("phase_two", "dual")
SCHEDULE = ((4, 1250), (2, 2200))


def build(exe, tiny=False):
    cmd = ["c++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-O3"]
    if tiny:
        cmd.append("-DSV_TINY_TEST")
    subprocess.run([*cmd, str(HERE / "relax.cpp"), "-o", str(exe)], check=True)


def solve(exe, w, h, metal, start, passes, pad):
    body = "".join(
        " ".join(map(str, r)) + "\n" for items in (metal, start) for r in items
    )
    task = f"{w} {h} {len(metal)} {len(start)} {passes} {pad}\n" + body
    job = subprocess.run(
        [exe], input=task, text=True, capture_output=True, check=True, timeout=1500
    )
    updates = [tuple(map(int, line.split())) for line in job.stderr.splitlines()]
    result = sorted(tuple(map(int, line.split())) for line in job.stdout.splitlines())
    require(
        [r[0] for r in updates] == list(range(passes))
        and all(len(r) == 4 for r in updates)
        and updates[-1][2] == len(result)
        and updates[-1][3] == measure(metal) + measure(result),
        "incomplete relaxation",
    )
    return result, updates


def improve(exe, key, rectangle, w, h, initial, stats, greedy):
    live = key.startswith("panel_")
    if live:
        from manufacturing.panels.repair import ELIGIBLE, check_scan

        mode = key.removeprefix("panel_")
        require(mode in ELIGIBLE, "wrong target")
        check_scan(mode, stats)
    else:
        require(key in OPEN, "wrong target")
        prior = json.loads((HERE / "refined" / (key + ".json")).read_bytes())
        require(prior["layers"]["M2"] == stats, "different seed")
    require(stats["rectangles_sha256"] == digest(formatted(initial)), "seed shapes")
    solid = measure(rectangle)
    previous = stats["total_nm2"]
    boxes = initial
    trace = []
    for passes, pad in SCHEDULE:
        boxes, steps = solve(exe, w, h, rectangle, boxes, passes, pad)
        verify(boxes, rectangle, w, h)
        for p, changes, count, score in steps:
            require(
                score >= previous and (score > previous) == (changes > 0),
                "nonmonotone result",
            )
            trace.append([pad, p, changes, count, score])
            previous = score
    # The cut can leave holes. Attempt a fresh insertion pass without moving
    # any current island. Treat them as additional blockers and check again.
    items = rectangle + boxes
    body = "".join(" ".join(map(str, r)) + "\n" for r in items)
    lines = subprocess.check_output(
        [greedy], input=f"{w} {h} {len(items)}\n0 5000\n" + body, text=True, timeout=720
    ).splitlines()
    full, count = map(int, lines[0].split())
    require(count == len(lines) - 1, "missing insertion")
    final = sorted(boxes + [tuple(map(int, r.split())) for r in lines[1:]])
    require(
        full == solid + measure(final)
        and previous <= full
        and full * 100 <= 60 * w * h,
        "final area",
    )
    verify(final, rectangle, w, h)
    record = {
        "policy": "combined",
        "seed": digest(formatted(stats)),
        "count": len(final),
        "total_nm2": full,
        "rectangles_sha256": digest(formatted(final)),
        "updates": trace,
        "extra": count,
    }
    if live:
        record["scan"] = stats
        record["seed_rectangles"] = initial
    return final, record


def verify_set(key, checks):
    prior = json.loads((HERE / "refined" / (key + ".json")).read_bytes())
    require(
        all(checks[k] == prior["layers"][k] for k in ("M3", "M4", "TM1")),
        "upper layers changed",
    )
