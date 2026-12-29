"""Verify the published tables and examples against a complete replay directory."""

import argparse
import csv
import io
import json
import zlib
from fractions import Fraction as Q
from pathlib import Path

from manufacturing.records import digest, formatted, require

from . import bounds, evaluate, forecast, switches

FOLDER = bounds.HERE
OUT = FOLDER.parent / "decisions.md"
LAYOUTS = (("carrytile", "Direct"), ("carryfliptile", "Neural"))
CHECKED = (
    "classes.csv",
    "controls.json",
    "inverted.csv.z",
    "results.json",
    "slots.csv.z",
    "views.json",
    "limits.json",
)


def restore(folder, filename):
    raw = (folder / filename).read_bytes()
    if filename.endswith(".z"):
        archive = zlib.decompressobj()
        raw = archive.decompress(raw, 2_000_000)
        require(archive.eof and not archive.unused_data, "truncated or extra data")
    return raw


def digits(x, n=3):
    # Round ties to even on rationals. No halfway case crosses a float boundary.
    x = Q(x)
    unit = 10**n
    value = round(x * unit)
    return ("−" if value < 0 else "") + f"{abs(value) // unit}.{abs(value) % unit:0{n}}"


def ps(x):
    return digits(Q(x) / 1000)


def percent(x, n=2):
    return digits(Q(x) * 100, n) + "%"


def table(headers, rows):
    return "\n".join(
        "| " + " | ".join(map(str, row)) + " |"
        for row in (headers, ["---"] + ["---:"] * (len(headers) - 1), *rows)
    )


def tables(summary, limits):
    sample = "tt/uniform"
    rows = []
    for source, name in LAYOUTS:
        for size in (0, 8, 32):
            data = summary["layouts"][f"{source}-f{size}/tt"]
            primary = data["uniform"]
            rows.append(
                [
                    name,
                    size,
                    ps(primary["actual_gap_fs"]),
                    ps(data["peak_gap_fs"]),
                    percent(primary["reversed"]),
                    percent(primary["strict_reversed"]),
                    percent(primary["target_changed"]),
                ]
            )
    yield table(
        [
            "First lane",
            "Bits",
            "Mean (ps)",
            "Peak (ps)",
            "Reversed",
            "Both >50 ps",
            "Target moved",
        ],
        rows,
    )
    rows = []
    for key, title in [
        ("matched", "Matched E"),
        ("same", "Same order"),
        ("pool", "All four pooled"),
        ("calibrated", "Calibrated"),
        ("always_direct", "Always Direct"),
        ("always_neural", "Always Neural"),
    ]:
        record = summary["totals"][sample]["rules"][key]
        rows.append(
            [
                title,
                ps(record["mae_fs"]) if "mae_fs" in record else "—",
                percent(record["wrong_mass"]),
                ps(record["selectable_excess_fs"]),
                ps(record["whole_excess_fs"]),
            ]
        )
    yield table(
        [
            "Rule",
            "Gap error (ps)",
            "Wrong input mass",
            "Class excess (ps)",
            "Whole excess (ps)",
        ],
        rows,
    )
    rows = []
    for size in (0, 8, 32):
        data = summary["coverage"][f"{size}/tt"]
        rows.append(
            [
                size,
                *(
                    percent(data[x]["fraction"][-1], 4)
                    for x in ("none", "fitted", "low7", "low8")
                ),
            ]
        )
    yield table(
        ["Target layout width", "No mask", "Fitted 21", "Low 7 each", "Low 8 each"],
        rows,
    )
    rows = []
    for size in (0, 8, 32):
        values = [
            limits["outcomes"][f"{t}/uniform"]["pairs"][str(size)]
            for t in ("ff", "tt", "ss")
        ]
        rows.append(
            [
                size,
                *(ps(v["paired_gap_fs"]) for v in values),
                ps(values[1]["half_difference_fs"]),
                percent(values[1]["class_switch_mass"]),
                percent(values[1]["strict_switch_mass"]),
            ]
        )
    yield table(
        [
            "Bits",
            "Fast (ps)",
            "Typical (ps)",
            "Slow (ps)",
            "Half difference (ps)",
            "Switched",
            "Both >50 ps",
        ],
        rows,
    )
    rows = []
    for name, corner in [("Fast", "ff"), ("Typical", "tt"), ("Slow", "ss")]:
        data = limits["outcomes"][corner + "/uniform"]["minima"]["order_known"]
        rows.append(
            [
                name,
                ps(data["mae_fs"]),
                percent(data["wrong_mass"]),
                ps(data["selectable_excess_fs"]),
                ps(data["whole_excess_fs"]),
            ]
        )
    yield table(
        [
            "Corner",
            "Gap error (ps)",
            "Wrong input mass",
            "Class excess (ps)",
            "Whole excess (ps)",
        ],
        rows,
    )


def witness(raw):
    """At k=1 the old mask for lane 1 in Direct-first omits the new target."""
    rows = list(csv.DictReader(io.StringIO(raw.decode("ascii"))))
    require(not (evaluate.MASKS["fitted"][1] & 2), "mask bit")
    for t in forecast.CORNERS:
        cases = [
            row
            for row in rows
            if row["corner"] == t
            and row["layout"] == "carrytile-f0"
            and row["k"] == "1"
        ]
        require(
            len(cases) == 2
            and {x["carry"] for x in cases} == {"0", "1"}
            and all(x["old_bit1"] == "0" and x["bit1"] == "1" for x in cases)
            and sum(int(x["cases"]) for x in cases) * 4 == 1 << 65,
            "counterexample",
        )


def check(folder):
    # A compressed stream is compared by all its data, independent of platform zlib.
    for filename in CHECKED:
        require(
            restore(folder, filename) == restore(FOLDER, filename),
            "replay mismatch " + filename,
        )
    result, controls, views, limits = (
        json.loads(restore(folder, k + ".json"))
        for k in ("results", "controls", "views", "limits")
    )
    switches.compare(result, controls)
    require(
        formatted(bounds.report(folder)) == restore(folder, "limits.json")
        and digest(restore(folder, "views.json")) == result["timing_summary"]
        and digest(restore(folder, "inverted.csv.z")) == controls["alternatives_sha256"]
        and digest(restore(folder, "slots.csv.z")) == views["endpoint_csv"]
        and result["hypotheses"]
        == {
            "calibrated_lower_mae": True,
            "fitted_fails_on_new_zero_width": True,
            "four_strict_mean_peak_differences": False,
            "no_selector_effect": False,
        },
        "failed or changed registered results",
    )
    witness(restore(folder, "classes.csv"))
    data = list(controls["layouts"].values())
    require(
        len(data) == 18
        and controls["raw_equivalence_checks"] == 4032
        and views["signed_count"] == 4608
        and sum(v["period_changes"] for v in data) == 1131
        and max(v["max_abs_change_fs"] for v in data) == 2558
        and all(not v["path_changes"] for v in data)
        and all(
            not any(s[k] for k in ("different_paths", "unavailable", "new"))
            for item in views["views"].values()
            for s in item["mask_changes"].values()
        ),
        "different encoding outcome",
    )
    for key, info in controls["joint"].items():
        p = info["uniform"]
        require(
            p["consistent"] == p["unique"] == "1"
            and p["planned"] == p["one_step"] == p["best"]
            and p["moved"] == p["order_reversed"] == "0",
            "different policy " + key,
        )
    for t in forecast.CORNERS:
        pair = limits["outcomes"][t + "/uniform"]["pairs"].values()
        require(
            all(x["opposite_means"] and Q(x["paired_gap_fs"]) > 0 for x in pair)
            and sum(x["strict_opposite_means"] for x in pair) == 2,
            "order pairing",
        )
        for population in ("uniform", "equal"):
            s = result["totals"][t + "/" + population]
            r = s["rules"]
            require(
                s["individual_lower_mae"] == 6
                and Q(r["pool"]["mae_fs"]) < Q(r["calibrated"]["mae_fs"]),
                "baseline ordering",
            )
    return list(tables(result, limits))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--folder", type=Path, default=FOLDER)
    cli.add_argument(
        "--tables", action="store_true", help="emit the five Markdown tables"
    )
    args = cli.parse_args()
    texts = check(args.folder)
    if args.tables:
        print("\n\n".join(texts))
    else:
        page = OUT.read_text()
        require(all(page.count(s) == 1 for s in texts), "table drift")
        print(
            "Verified seven replay outputs, five tables, the omitted-bit example and all nine order comparisons."
        )
