"""Rebuild the fixed-workload certificate from the projections and pin traces."""

import argparse
import gzip
import json
from pathlib import Path

from . import decision, gradients
from .screen import (
    COMMON,
    DIFFERENTIAL,
    FREEZE,
    HERE,
    PINS,
    PLAN,
    SCALE,
    N,
    digest,
    require,
    signal,
)


def serialize(data, display=False):
    if display:
        return (json.dumps(data, indent=2, sort_keys=True) + "\n").encode()
    return json.dumps(data, sort_keys=True, separators=(",", ":")).encode()


def project(mode, model):
    labels, _, planes = model
    total, rows = signal(mode)
    cache = {}

    def vector(word):
        key = "sum" if word is None else str(word)
        if key not in cache:
            computed = gradients.evaluate(model, word)
            decision.check_rows(total if word is None else rows[word], computed)
            cache[key] = computed
        return cache[key]

    records = []
    for d in DIFFERENTIAL:
        for r in COMMON:
            row = decision.analyze(total, rows, vector, r, d)
            print(
                mode,
                r,
                d,
                row["strict_through"],
                row["reversed_at"],
                row["repeated_word"],
                row["open_integers"],
                len(row["retained"]),
                flush=True,
            )
            records.append(row)
    data = serialize({"edges": labels, "terms": cache})
    a = next(
        x for x in records if x["common_ppm"] == 10000 and x["differential_ppm"] == 25
    )
    summary = {
        "model": mode,
        "freeze": FREEZE,
        "plan_sha256": PLAN,
        "source_sha256": list(PINS[mode]),
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "score_scale": SCALE,
        "population": N,
        "keys": len(labels),
        "terms": len(cache),
        "endpoints_sha256": digest(data),
        "states_sha256": digest(
            b"".join(k.to_bytes(N // 8, "little") for pair in planes for k in pair)
        ),
        "tests": {
            "strict_at_20_percent": a["strict_through"] is not None
            and a["strict_through"] >= 16384,
            "nominal_reversal_by_262144": records[0]["reversed_at"] <= 262144,
        },
        "conditions": records,
    }
    return serialize(summary, True), data


def record(mode, out, model):
    summary, endpoint = project(mode, model)
    report = out / (mode + ".json")
    raw = out / (mode + "-edges.json.gz")
    if out.resolve() != HERE:
        out.mkdir(exist_ok=True, parents=True)
        if not report.exists():
            with report.open("xb") as f:
                f.write(summary)
        if not raw.exists():
            with raw.open("xb") as f:
                f.write(gzip.compress(endpoint, compresslevel=4, mtime=0))
    require(
        summary == report.read_bytes()
        and gzip.decompress(raw.read_bytes()) == endpoint,
        "different evidence",
    )
    print(mode, digest(summary), len(endpoint), "verified HOLD", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=PINS)
    parser.add_argument("--out", type=Path, default=HERE)
    args = parser.parse_args()
    record(args.mode, args.out, gradients.represent(args.mode))
