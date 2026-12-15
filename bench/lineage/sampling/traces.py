"""Exercise the application's CSV pulse reader at attainable sampling extremes."""

import argparse
import json
import tempfile
from collections import Counter
from pathlib import Path

from bench.trace import pair
from manufacturing.records import digest, formatted, require

from . import screen
from .bounds import PS, UNIT, Reader, enumerate_spans, witness

OUTPUT = screen.ROOT / "reader.json"
HASH = "78a87ed7d20e3c835d51e772530e8e661be2bab367d97d93772e9847033b70cc"


def settings(reader, radius):
    return {
        "u_clock_mv": 10,
        "threshold_mv": 500,
        "low_max_mv": 200,
        "high_min_mv": 800,
        "min_clock_mv": -100,
        "max_clock_mv": 1100,
        "max_sample_ps": UNIT / (reader.rate * PS) + 1e-7,
        "u_ps": reader.u / PS,
        "min_high_ps": 130,
        "min_low_ps": 130,
        "min_period_ps": 300,
        "tolerance_ps": radius / PS,
    }


def samples(reader, k):
    """Two pulse periods fit comfortably around both high and low plateaus."""
    require(k >= 15 and reader.rate >= 16000, "short artificial plateau")
    edge = k // 2

    def level(i):
        if i <= 0 or edge <= i <= k or i >= k + edge:
            return 0
        if i < reader.first or k < i < k + reader.second:
            return 500
        return 1000

    return (
        "time_ps,clk_mv\n"
        + "".join(
            f"{i * 1_000_000 / reader.rate:.9f},{level(i)}\n"
            for i in range(-edge, 2 * k + 1)
        )
    ).encode()


def exercise(file, reader, k, period, radius):
    witness(reader, k, period)
    raw = samples(reader, k)
    file.write_bytes(raw)
    actual = settings(reader, radius)
    a, b = reader.bracket(k)
    lo = (period - radius) * reader.rate
    hi = (period + radius) * reader.rate
    residual = min(a - lo, hi - b)
    try:
        data = pair(file, actual, period / PS)
    except ValueError as error:
        if str(error) != "period outside qualified envelope":
            raise
        ok = False
    else:
        require(
            abs(data.lower_ps - a / (reader.rate * PS)) < 2e-9
            and abs(data.upper_ps - b / (reader.rate * PS)) < 2e-9
            and data.rail_pj is None,
            "digitized bounds differ",
        )
        ok = True
    # Near equality, decimal timestamp quantization and binary arithmetic
    # can change a weak <= comparison. The reader's actual result stands.
    require(ok == (residual >= 0) or residual == 0, "interior sampling disagreement")
    return (("interior" if residual > 0 else "outside") if residual else "equality") + (
        "_pass" if ok else "_refused"
    ), digest(raw)


def generate():
    data = screen.OUTPUT.read_bytes()
    require(digest(data) == screen.EXPECTED, "different screen")
    report = json.loads(data)
    chosen = {}
    for scenario in ("original25", "fixed15", "integer17"):
        row = report["scenarios"][scenario]
        for width, (a, b) in screen.WIDTHS.items():
            # Both orientations of the single uncertain sample.
            source = row["reader"][width]
            first = source["minimum_witness"]
            for test in [first, source["illustrations"]["16000"]]:
                for i, j in sorted({(a, b), (b, a)}):
                    rate = test["rate_msa"]
                    r = Reader(rate, i, j)
                    points = test["choices"]
                    if rate == 16000:
                        require(not points, "unexpected 16 GSa/s result")
                        group = report["windows"][row["models"]]
                        key = "fixed" if row["step"] == 0 else "best_grid"
                        points = {k: v[key] for k, v in group.items()}
                    require(len(points) == 6, "incomplete example clocks")
                    for task, period in points.items():
                        require(
                            r.fits(period, row["radius"]) == (rate != 16000),
                            "incorrect selected rate",
                        )
                        yield scenario, task, r, period, row["radius"]
            chosen[scenario, width] = first["rate_msa"]
    require(len(chosen) == 9, "missing rate")


def record():
    rows, counts, hashes = [], Counter(), set()
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "pulse.csv"
        for scenario, task, r, period, radius in generate():
            indices = enumerate_spans(r, period)
            require(r.spans(period) == (indices[0], indices[-1]), "gap mismatch")
            terms = []
            for k in sorted({indices[0], indices[-1]}):
                state, sha = exercise(path, r, k, period, radius)
                counts[state] += 1
                hashes.add(sha)
                terms.append({"k": k, "sample_sha256": sha, "decision": state})
            rows.append(
                {
                    "scope": scenario,
                    "task": task,
                    "rate_msa": r.rate,
                    "widths": [r.first, r.second],
                    "period_twice_fs": period,
                    "radius_twice_fs": radius,
                    "samples": terms,
                }
            )
    require(
        len(rows) == 144 and counts["interior_pass"] and counts["outside_refused"],
        "incomplete pulse checks",
    )
    return {
        "evidence": "synthetic_threshold_samples",
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "information": "Only the threshold pair reader was called. No acquisition or device.",
        "screen": screen.EXPECTED,
        "cases": rows,
        "distinct_files": len(hashes),
        "results": dict(counts),
    }


def replay(write=False):
    result = record()
    body = formatted(result)
    if write:
        with OUTPUT.open("xb") as handle:
            handle.write(body)
    require(
        (write or digest(body) == HASH) and body == OUTPUT.read_bytes(), "reader drift"
    )
    print(len(result["cases"]), result["results"], result["distinct_files"])
    print(digest(body), "HOLD")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    replay(**vars(parser.parse_args()))
