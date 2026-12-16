"""Post hoc sensitivity of a common input-lead threshold to saved time samples."""

import argparse
import csv
import io
import json
from fractions import Fraction as F
from pathlib import Path

from manufacturing.records import digest, formatted, require

from . import assess, extract
from . import protocol as p

SAMPLES = "444f5e6d6a560fb79f9e0d204bdd5dfe619e1626308698a75711157f9d15f86a"
RESULT = "d7bc2c7ec7656c2ff85a5bb8d55903321313c98ef108c502b6811af691582e7e"
OUTPUT = p.HERE / "allowance.json"
DOWNLOAD = Path(__file__).resolve().parents[4] / "docs/headroom/limits.csv"


def edge(points, sign, step):
    """Use exact rational readings. The middle value alone interpolates."""
    (t, a), (u, b) = points
    l, r = F(t) * 10**12, F(u) * 10**12
    low, high, middle = F(a), F(b), F(54, 100)
    require(
        65000 < l < r < 90000
        and r - l <= step + F(1, 1000)
        and min(low, high) < middle < max(low, high)
        and (high > low) == bool(sign),
        "wrong threshold bracket",
    )
    return l, l + (middle - low) * (r - l) / (high - low), r


def differences(end, start):
    return end[0] - start[2], end[1] - start[1], end[2] - start[0]


def same(actual, recorded):
    require(
        type(recorded) in (float, int) and abs(actual - F(str(recorded))) < F(1, 10**6),
        "timing mismatch",
    )


def reduce(samples, result):
    require(
        set(samples["traces"]) == set(p.ALL)
        and samples["physical"] is False
        and samples["input"] == digest(formatted(result)) == RESULT,
        "wrong assessment",
    )
    table = []
    for key, (step, tol) in p.ALL.items():
        part = samples["traces"][key]
        require(set(part) == set(p.PERIODS), "missing input")
        _, _, root = extract.source(key)
        for code in p.PERIODS:
            trace = part[code]
            obj = json.loads((root / (code + ".json")).read_bytes())
            trial = result["outcomes"][code]["observations"][key]
            require(
                trace["raw_sha256"] == obj["uncompressed_sha256"]
                and trace["rows"] == obj["record"]["rows"]
                and trial["qualified"]
                and [q["lane"] for q in trace["lanes"]] == list(assess.LANES),
                "missing or swapped trace",
            )
            new = int(code == "executed")
            for j, row in enumerate(trace["lanes"]):
                bit = row["bit"]
                ref = obj["observations"]["signals"][j]
                tail = F(row["least_favorable_tail_v"])
                require(
                    type(bit) is int
                    and bit == trial["bits"][j] == ref["Q"]
                    and (tail >= F(864, 1000) if bit else tail <= F(216, 1000)),
                    "incorrect final rail",
                )
                clock = edge(row["clock"], 1, step)
                data = edge(row["data"], new, step)
                lead = differences(clock, data)
                same(clock[1], ref["clock_ps"][1])
                same(data[1], ref["D_ps"])
                same(-lead[1], trial["d_minus_local_clock_ps"][j])
                latency = None
                if bit == new:
                    crossed = edge(row["output"], new, step)
                    latency = differences(crossed, clock)
                    changes = ref["Q_rises_ps"] if new else ref["Q_falls_ps"]
                    require(
                        len(changes) == 1 and latency[0] > 0, "ambiguous capture order"
                    )
                    same(crossed[1], changes[0])
                else:
                    require(
                        row["output"] is None
                        and not ref["Q_rises_ps"]
                        and not ref["Q_falls_ps"],
                        "unexpected output change",
                    )
                table.append(
                    {
                        "setting": key,
                        "input": code,
                        "lane": row["lane"],
                        "bit": bit,
                        "changed": bit == new,
                        "lead": lead,
                        "latency": latency,
                    }
                )
    return table


def interval(rows, old, new):
    """An old result needs lead < g. A changed result needs g <= lead."""
    left = max((x for x in rows if not x["changed"]), key=lambda x: x["lead"][old])
    right = min((x for x in rows if x["changed"]), key=lambda x: x["lead"][new])
    a, b = left["lead"][old], right["lead"][new]

    def witness(row):
        return [row[k] for k in ("setting", "input", "lane")]

    return {
        "old": witness(left),
        "new": witness(right),
        "open_lower_ps": str(a),
        "closed_upper_ps": str(b),
        "signed_gap_ps": str(b - a),
        "feasible": a < b,
    }


def resolution(rows):
    """Conditional remeasurement design, with centers held at interpolated leads."""
    fitted = interval(rows, 1, 1)
    lower = F(fitted["open_lower_ps"])
    upper = F(fitted["closed_upper_ps"])
    example = F("175.08")
    require(lower < example < upper, "no example strictly inside the fitted interval")
    uncertain = []
    for row in rows:
        lo, center, hi = row["lead"]
        new = row["changed"]
        require((center >= example) == new, "wrong interpolated decision")
        # Every replacement interval contains its nominal center, so a
        # robust g must still belong to (lower, upper]. Among such g, each
        # untouched row here either excludes them all or admits them all.
        incompatible = lo <= lower if new else hi >= upper
        compatible = lo >= upper if new else hi <= lower
        require(incompatible or compatible, "partial intersection requires a new proof")
        if incompatible:
            uncertain.append([row["setting"], row["input"], row["lane"]])
    require(
        len(uncertain) == 12
        and {(key, code) for key, code, _ in uncertain}
        == {(k, c) for k in p.ALL for c in p.PERIODS},
        "incomplete follow-up",
    )
    return {
        "conditional_on_unchanged_centers_and_bits": True,
        "example_ps": str(example),
        "example_margin_ps": str(min(example - lower, upper - example)),
        "minimum_replacements": len(uncertain),
        "rows": uncertain,
        "midpoint_ps": str((lower + upper) / 2),
        "strict_lead_radius_ps": str((upper - lower) / 2),
        "strict_per_crossing_radius_ps": str((upper - lower) / 4),
    }


def summary(rows):
    require(len(rows) == 48, "incomplete grid")
    return {
        "scope": "retrospective_half_supply_samples",
        "physical": False,
        "decision": "HOLD",
        "approved": False,
        "admitted_for_original_test": False,
        "result": RESULT,
        "samples": SAMPLES,
        "rows": len(rows),
        "new": sum(row["changed"] for row in rows),
        "linear": interval(rows, 1, 1),
        "resolution": resolution(rows),
        "some_in_closed_boxes": interval(rows, 0, 2),
        "all_in_closed_boxes": interval(rows, 2, 0),
    }


def csv_data(rows):
    buf = io.StringIO()
    out = csv.writer(buf, lineterminator="\n")
    out.writerow(
        ["input", "step_ps", "reltol", "new_run", "lane", "bit", "changed"]
        + [
            f"{k}_{j}_ps"
            for k in ("lead", "output_delay")
            for j in ("low", "linear", "high")
        ]
    )
    for x in rows:
        k = x["setting"]
        out.writerow(
            [
                x["input"],
                *p.ALL[k],
                int(k in p.NEW),
                x["lane"],
                x["bit"],
                int(x["changed"]),
            ]
            + [str(n) for n in x["lead"]]
            + ([str(n) for n in x["latency"]] if x["changed"] else [""] * 3)
        )
    return buf.getvalue().encode()


def verify(write=False):
    samples = p.prior.src.check.document(extract.PATH, SAMPLES)
    result = p.prior.src.check.document(assess.TARGET, RESULT)
    require(assess.assess() == result, "stale grid")
    rows = reduce(samples, result)
    report = summary(rows)
    for path, data in ((OUTPUT, formatted(report)), (DOWNLOAD, csv_data(rows))):
        if write:
            with path.open("xb") as sink:
                sink.write(data)
        require(path.read_bytes() == data, "bad export " + path.name)
    for key in ("linear", "some_in_closed_boxes", "all_in_closed_boxes"):
        item = report[key]
        print(
            key,
            *(
                round(float(F(item[s])), 7)
                for s in ("open_lower_ps", "closed_upper_ps")
            ),
            item["feasible"],
        )
    print(digest(formatted(report)), "HOLD")
    return rows


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    verify(cli.parse_args().write)
