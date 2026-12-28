"""Check selector separability byte for byte and recompute targets with inversion enabled."""

import argparse
import csv
import io
import json
import zlib
from fractions import Fraction
from itertools import product
from pathlib import Path

from manufacturing.records import digest, formatted, require

from ...bypass.design import write
from . import analyze, capture, consistency, delivery, evaluate, stage
from . import forecast as f


def verify_separable(reports):
    # The mask stores bypass polarity in bits 0 and 1 and the choice
    # to complement each lane in bits 2 and 3. Include unsplit reports.
    count = 0
    for mask in range(16):
        for key, raw in reports["arithmetic", mask].items():
            ref = mask & (4 << int(key[5])) if key.startswith("lane_") else 0
            require(
                raw == reports["arithmetic", ref][key],
                "cross-lane or polarity effect " + key,
            )
            count += 1
    require(count == 224, "wrong selector panel")
    return count


def pairs(doc, reports):
    not_inverted = reports["arithmetic", 0]
    inverted = reports["arithmetic", 12]
    _, base = analyze.direction(doc, not_inverted)
    if not_inverted == inverted:
        alt = base
    else:
        _, alt = analyze.direction(doc, inverted)
    require(base.keys() == alt.keys() == evaluate.PINS, "missing endpoint")
    indices = tuple(product(range(2), range(32), range(2)))
    return (
        base,
        alt,
        [
            [
                {(c, j, e): p[c, lane, j, e].period for c, j, e in indices}
                for p in (base, alt)
            ]
            for lane in (0, 1)
        ],
    )


def compute(root):
    rows = {}
    lanes = {}
    csvtext = io.StringIO()
    csvwriter = csv.writer(csvtext, lineterminator="\n")
    csvwriter.writerow(analyze.SLOT_FIELDS)
    total = 0
    for m in stage.MODES:
        doc = json.loads((delivery.BASE / m / "delivery.json").read_bytes())
        require(doc["run_data"]["mode"] == m, "different geometry")
        w = stage.split(m)[1]
        for t in f.CORNERS:
            raw = capture.read(m, t, doc, root)
            total += verify_separable(raw)
            base, alt, states = pairs(doc, raw)
            periods = sum(p.period != alt[k].period for k, p in base.items())
            paths = sum(p.path != alt[k].path for k, p in base.items())
            max_delta = max(abs(p.period - alt[k].period) for k, p in base.items())
            for k in sorted(base):
                csvwriter.writerow([m, t, *k, *alt[k]])
            lanes[m, t] = states
            summary = consistency.evaluate(states, w)
            rows[m + "/" + t] = {
                "period_changes": periods,
                "path_changes": paths,
                "max_abs_change_fs": max_delta,
                "policy": summary,
            }
            print(
                m,
                t,
                "changed periods",
                periods,
                "paths",
                paths,
                "max |fs|",
                max_delta,
                "eligibility changes",
                summary["uniform"]["moved"],
                summary["uniform"]["cycle"],
                flush=True,
            )
    both = {}
    for w, t in product(f.WIDTHS, f.CORNERS):
        values = []
        for m in f.ORDERS:
            values.extend(lanes[f"{m}-f{w}", t])
        both[f"{w}/{t}"] = consistency.evaluate(values, w)
    raw = csvtext.getvalue().encode("ascii")
    result = {
        "schema": "sv-f-control-consistency-1",
        "evidence": "extracted_static_timing",
        "decision": "HOLD",
        "physical": False,
        "approved": False,
        "prospective": False,
        "reports": analyze.TIMING_DIGEST,
        "raw_equivalence_checks": total,
        "alternatives_sha256": digest(raw),
        "layouts": rows,
        "joint": both,
    }
    return {"controls.json": formatted(result), "inverted.csv.z": zlib.compress(raw, 9)}


def compare(primary, control):
    require(
        control["reports"] == analyze.TIMING_DIGEST
        and primary["physical"] is control["physical"] is False,
        "physical status",
    )
    for key, record in control["joint"].items():
        w = int(key.split("/")[0])
        actual = Fraction(record["uniform"]["planned"])
        ref = (
            1
            if w == 32
            else Fraction(
                primary["coverage"][key]["none" if w == 0 else "low8"]["fraction"][-1]
            )
        )
        require(actual == ref, "primary coverage mismatch")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path)
    args = cli.parse_args()
    with analyze.restore() as root:
        result = compute(root)
    if args.out:
        write(args.out, result)
    analyze.verify(result, args.out or analyze.HERE)
    check = (args.out or analyze.HERE) / "results.json"
    if check.is_file():
        compare(json.loads(check.read_bytes()), json.loads(result["controls.json"]))
