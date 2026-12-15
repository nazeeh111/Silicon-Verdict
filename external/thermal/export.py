"""Publish equal-weight effects and a downloadable, anonymous table."""

import argparse
import csv
import io
import json
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

from manufacturing.records import digest, require

from . import analysis as a
from . import receipt
from . import rule as r

DEST = Path(__file__).resolve().parents[2] / "docs/temperature"


def ppm(value):
    return float(round(value * 10000, 8))


def position(rows, method, chip):
    j = rows[chip][1][method]
    return j[0], j[1], j[5], j[6], j[7], j[4], j[3]


def collect(doc):
    target = io.StringIO()
    write = csv.writer(target, lineterminator="\n")
    write.writerow(
        [
            "target_C",
            "rule",
            "configuration",
            "receiver_index",
            "choices",
            "excess_period_ppm",
            "local_ppm",
            "change_ppm",
            "wrong",
            "changed",
            "fixed",
            "worsened",
            "strict_reversals",
            "strict",
        ]
    )
    tables = {}
    for t in r.TARGETS:
        k = str(t)
        layouts = doc["records"][k]
        summary = doc["summary"][k]
        methods = {}
        for j, method in enumerate(a.methods(t)):
            ref = summary["rules"][method]
            item = {}
            for key in ("all", *layouts):
                shape = layouts if key == "all" else {key: layouts[key]}
                numbers = []
                for chip in range(r.N):
                    loss = Fraction()
                    base = Fraction()
                    counts = [0] * 6
                    n = 0
                    for name, rows in shape.items():
                        q = r.WIDTHS[name] // 4
                        n += q
                        y = position(rows, j, chip)
                        loss += Fraction(y[0], q * r.SCALE * len(shape))
                        base += Fraction(
                            position(rows, 1, chip)[0], q * r.SCALE * len(shape)
                        )
                        for index, v in enumerate(y[1:]):
                            counts[index] += v
                    values = [
                        chip + 1,
                        n,
                        ppm(loss),
                        ppm(base),
                        ppm(loss - base),
                        *counts,
                    ]
                    numbers.append(values)
                    write.writerow([t, method, key, *values])
                if key == "all":
                    for index, code in enumerate(
                        ("errors", "changes", "wins", "losses", "reversals", "strict"),
                        5,
                    ):
                        require(
                            sum(p[index] for p in numbers) == ref[code],
                            "headline counts",
                        )
                    require(
                        abs(
                            sum(p[2] for p in numbers) / r.N
                            - ppm(Decimal(ref["regret_pct"]))
                        )
                        < 0.000006,
                        "unit scale",
                    )
                item[key] = numbers
            methods[method] = {
                "boards": item,
                "limits": [
                    ppm(Decimal(x)) for x in ref["versus_local"]["paired_95_pp"]
                ],
            }
        tables[k] = methods
    browser = {
        "source": receipt.ASSESSMENT[-1],
        "measured_project_boards": 0,
        "experiments": tables,
    }
    return {
        "panel.js": (
            "const TEMPERATURE = "
            + json.dumps(browser, sort_keys=True, separators=(",", ":"))
            + ";\n"
        ).encode(),
        "boards.csv": target.getvalue().encode("ascii"),
    }


def export(write=False):
    data = collect(receipt.verify())
    if write:
        DEST.mkdir(parents=True, exist_ok=True)
    for filename, contents in data.items():
        path = DEST / filename
        if write:
            path.write_bytes(contents)
        require(path.read_bytes() == contents, "stale " + filename)
        print(filename, len(contents), digest(contents))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    export(cli.parse_args().write)
