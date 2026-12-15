"""Only independently bound public observations can enter the empirical comparison."""

import argparse

from manufacturing.records import formatted, require

from . import protocol as p
from . import records, score

DEST = p.HERE / "results.json"


def assess(raw=False, fetch=False):
    frozen = p.fixed()
    calls = records.replay(frozen, raw, fetch)
    _, previous = p.calibration()
    report = score.score(calls, frozen, previous)
    require(
        report["complete"]
        and report["evidence"] == "unauthenticated_scoring_input"
        and records.INDEX
        and records.JOBS,
        "missing experiment",
    )
    report.update(
        evidence="reduced_circuit_simulation",
        records=records.INDEX,
        assignments=records.JOBS,
    )
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for flag in ("fetch", "raw", "write"):
        cli.add_argument("--" + flag, action="store_true")
    opts = cli.parse_args()
    require(not opts.write or opts.raw or opts.fetch, "only issue from raw data")
    result = assess(opts.raw, opts.fetch)
    buf = formatted(result)
    if opts.write:
        with DEST.open("xb") as f:
            f.write(buf)
    require(buf == DEST.read_bytes(), "different decisions")
    scores = result["scores"]
    print("eligible", scores["qualified_of_18"], "of 18. Splits", scores["split_cases"])
    for k, q in scores["forecast"].items():
        print(k, q["correct_vectors"], "of 18,", q["correct_bits"], "of 72")
    print(scores["scaled_against_common"])
