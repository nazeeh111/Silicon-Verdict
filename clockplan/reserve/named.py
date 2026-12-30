"""Reproduce the four named calibration budgets on one fixed adder roster."""

import argparse
from fractions import Fraction
from zipfile import ZipFile

from .. import records, sheets
from . import certificate, cohort, reserve, study

ROOT = study.HERE
LABELS = ROOT / "fourteen.txt"
TARGET = ROOT / "named.json"


def reference():
    reserve.check(
        reserve.sha(study.APP.read_bytes()) == study.APP_ID, "planner identity"
    )
    with ZipFile(study.APP) as z:
        raw = z.read("clockplan/adder.csv")
    files = sheets.files(raw, records.Protocol(records.Grid(), reversal=True), 2)
    data = reserve.panel(files)
    cases = LABELS.read_text().splitlines()
    # Retrospective selection for a controlled budget comparison only.
    enough = sorted(
        k for k, (seq, _) in data.jobs.items() if all(b - a > 50000 for a, b in seq)
    )
    reserve.check(
        enough == cases and len(enough) == 14 and len(data.jobs) == 29, "roster drift"
    )
    return files, data, cases


def build():
    files, data, cases = reference()
    share = Fraction(
        sum(data.jobs[t][1] for t in cases), int(data.source["total_weight"])
    )
    print("Same", len(cases), "of", len(data.jobs), "eligible cases, weight", share)
    examples = {}
    for k, w, after in [
        (23, None, 24),
        (24, 30999, 25),
        (25, 40999, 26),
        (26, 59999, None),
    ]:
        report = cohort.tolerance(data, cases, k)
        verified = certificate.verify_tolerance(files, report, cases, k)
        reserve.check(
            verified == w and report["first_failure"].get("minimum") == after,
            "boundary changed",
        )
        examples[str(k)] = report
        print(
            k,
            "last fs",
            verified,
            "next minimum",
            after,
            reserve.sha(reserve.packed(report)),
        )
    return reserve.packed(examples)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true")
    result = parser.parse_args()
    blob = build()
    if result.save:
        with TARGET.open("xb") as dest:
            dest.write(blob)
    reserve.check(TARGET.read_bytes() == blob, "changed certificates")
    print("Verified named certificates", reserve.sha(blob))


if __name__ == "__main__":
    main()
