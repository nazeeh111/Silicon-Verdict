"""Export a bounded range of sampling counts. The page solves individual requests."""

import argparse
import csv
import io
import json
from fractions import Fraction

from manufacturing.records import digest, require

from . import band, check, screen
from .bounds import PS, Reader

OUT = screen.ROOT.parents[2] / "docs" / "sampling"
COLUMNS = (
    "executed/ff",
    "executed/tt",
    "executed/ss",
    "stored/ff",
    "stored/tt",
    "stored/ss",
)
SCENARIOS = ("fixed15", "integer17", "both25", "integer25")
HIGH = 401


def series(key, windows, width, ppm, old, stress):
    _, radius, grid = screen.TESTS[key]
    choices = {k: interval.candidates(radius, grid) for k, interval in windows.items()}
    vector = []
    ch = old["scenarios"][key]["reader"][width]
    exact = ch["counts_from_one_gsa"]
    case = stress["cases"].get(key + "/" + width)
    for rate in range(1, HIGH + 1):
        r = Reader(rate * 1000, *screen.WIDTHS[width])
        found = band.choose(choices, r, radius, ppm)
        if not ppm:
            require(
                found
                == check.selected(
                    old["windows"]["both"], r.rate, radius, grid, r.first + r.second
                ),
                "exact timing grid",
            )
            if rate <= len(exact):
                require(len(found) == exact[rate - 1], "different sample count")
        elif case and rate <= len(case["counts_from_one_gsa"]):
            require(
                len(found) == case["counts_from_one_gsa"][rate - 1],
                "different band count",
            )
        vector.append(len(found))
    require(
        vector[-1] == sum(bool(x) for x in choices.values()),
        "incomplete sampling range",
    )
    return "".join(map(str, vector))


def export():
    def read(path, sha):
        data = path.read_bytes()
        require(digest(data) == sha, "changed evidence")
        return json.loads(data)

    point = read(screen.OUTPUT, screen.EXPECTED)
    stress = read(band.REPORT, band.HASH)
    windows = screen.limits()["both"]
    require(
        screen.index(windows) == point["windows"]["both"]
        and stress["source_sha256"] == point["source"]["both"]
        and stress["jitter"] == point["jitter"] == 2 * PS
        and stress["u"] == point["u"] == 3 * PS,
        "different clock inputs",
    )
    values = {}
    f = io.StringIO()
    w = csv.writer(f, lineterminator="\n")
    w.writerow(
        [
            "timing_budget_ps",
            "command_grid",
            "uncertain_edges",
            "rate_ppm",
            "rate_GSa_s",
            "conditional_cases_of_six",
            "physical",
            "decision",
        ]
    )
    for key in SCENARIOS:
        _, radius, step = screen.TESTS[key]
        for count, width in enumerate(screen.WIDTHS):
            for ppm in (0, 50):
                path = f"{key}/{count}/{ppm}"
                values[path] = series(key, windows, width, ppm, point, stress)
                for i, n in enumerate(values[path], 1):
                    w.writerow(
                        [
                            int(Fraction(radius, PS)),
                            "whole_ps" if step else "original",
                            count,
                            ppm,
                            i,
                            n,
                            "false",
                            "HOLD",
                        ]
                    )
    result = {
        "rate_limit": HIGH,
        "physical": False,
        "decision": "HOLD",
        "evidence": "sampling_assumptions_only",
        "point": screen.EXPECTED,
        "band": band.HASH,
        "digital": screen.transfer.HASH,
        "inputs": [
            [
                key,
                windows[key].original,
                windows[key].start,
                windows[key].stop,
                windows[key].hold,
            ]
            for key in COLUMNS
        ],
        "counts": values,
    }
    js = (
        "window.svRateScreen = "
        + json.dumps(result, sort_keys=True, allow_nan=False, separators=(",", ":"))
        + ";\n"
    )
    return {"rates.csv": f.getvalue().encode(), "counts.js": js.encode()}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    args = cli.parse_args()
    for name, values in export().items():
        target = OUT / name
        if args.write:
            OUT.mkdir(parents=True, exist_ok=True)
            target.write_bytes(values)
        require(target.read_bytes() == values, "different published data")
        print(name, digest(values))
