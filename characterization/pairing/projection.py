"""Use a public directed workload as a frequency input, never as timing evidence."""

import json
from collections import Counter

from .decision import assess, margins, number
from .inputs import HERE, ROOT, check, digest
from .results import BUDGET, box, dump, read, write_new

SOURCE = ROOT / "manufacturing/predictions/workload.json"
ID = "150c74f3d438824861d8437394bf37db71af945f874eb1e98760a2c0e1eb0074"


def rows(source=SOURCE):
    raw = source.read_bytes()
    check(digest(raw) == ID, "Changed public transition frame")
    data = json.loads(raw)
    check(
        len(data) == len(set(map(tuple, data))) == 383
        and all(
            len(row) == 4 and all(type(x) is int and 0 <= x < 256 for x in row)
            for row in data
        ),
        "Transition shape",
    )
    return data


def project(width, mac=False):
    # Only selected BIT patterns enter. X and Y are synthetic stress labels
    # equal to activity on any lower bit of that operand. They are not delays.
    check(1 <= width <= 7 and (not mac or width >= 2), "Input width")
    mask = (1 << width) - 1
    n = 4 if mac else 3
    hist = {f"{i:0{n}b}": 0 for i in range(1 << n)}
    ids = []
    falls = 0
    for row, (a, b, c, d) in enumerate(rows()):
        if ((a >> width) & 1, (b >> width) & 1, (c >> width) & 1, (d >> width) & 1) != (
            0,
            1,
            1,
            0,
        ):
            continue
        falls += 1

        def control(x, y):
            if mac:
                # A column-aligned partial product, with the two source
                # indices summing to the column. Both inputs must be stable.
                i = width // 2
                return str((x >> i) & 1) + str((y >> (width - i)) & 1)
            return str(int((x & mask) + (y & mask) > mask))

        if control(a, b) != control(c, d):
            continue
        k = control(a, b)
        x = int(bool((a ^ c) & mask))
        y = int(bool((b ^ d) & mask))
        hist[k + str(x) + str(y)] += 1
        ids.append([row, k + str(x) + str(y)])
    return {"histogram": hist, "eligible": len(ids), "opposite": falls, "selected": ids}


def example():
    records = read("carry")
    result = {}
    for column in range(1, 8):
        sample = project(column)
        histogram = sample["histogram"]
        decisions = {}
        for gap in [720, 360, 180, 90, 45, 15]:
            methods = ("resolved", "fine")
            if gap == 720:
                methods = (*methods, "base")
            if gap == 180:
                methods = (*methods, "tight")
            rect = box(records, gap, methods)
            r = assess(margins(histogram), rect, BUDGET)
            known = assess(
                margins(histogram),
                rect,
                BUDGET,
                reading={"events": ["000"], "count": histogram["000"], "error": 0},
            )
            check(
                known["alternatives"] == 1
                and set(r["eligible"]) <= set(known["eligible"]),
                "Exact completion",
            )
            decisions[str(gap)] = {
                "status": r["status"],
                "alternatives": r["alternatives"],
                "eligible": r["eligible"],
                "after": known["eligible"],
                "best_loss": min(float(number(x)) for x in r["regret"].values()),
            }
        result[str(column)] = dict(**sample, gaps=decisions)
    return {
        "source_sha256": ID,
        "derived_stress": True,
        "measurements": 0,
        "columns": result,
    }


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--save", action="store_true")
    opt = p.parse_args()
    ex = example()
    out = HERE / "records/projection.json"
    if opt.save:
        write_new(out, dump(ex))
    check(out.read_text() == dump(ex), "Different projection")
    print("Projected stress cases. Timing slots are assigned, never observed.")
    for col, s in ex["columns"].items():
        print(
            col,
            s["eligible"],
            "of",
            s["opposite"],
            "opposing transitions",
            s["gaps"]["720"],
        )
    print(
        "Outcomes",
        Counter(
            r["status"] for d in ex["columns"].values() for r in d["gaps"].values()
        ),
    )
