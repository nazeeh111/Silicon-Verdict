"""Discover candidate bases and certify both uniform error optima."""

import argparse
import json
import zlib
from math import ceil
from pathlib import Path

from .. import audit
from ..audit import must
from ..bounds import HOLD
from .replay import ROOT, SCALE, SCHEMA, checked, label, problems, screen, table
from .solve import solve


def new_record(problem):
    proofs = {}
    achieved = {}
    for keys in sorted(problem.minimal):
        e, p = solve(*problem.arguments(keys))
        proofs[label(keys)] = p
        achieved[keys] = e
    selected = max(achieved, key=achieved.get)

    # Propose one extension using unit weights. This sets a starting
    # cutoff only. No extension property is assumed in the global search.
    residual = problem.target.copy()
    for key in selected:
        residual.subtract(problem.rows[key])

    def gain(k):
        return sum(
            abs(residual[j]) - abs(residual[j] - v) for j, v in problem.rows[k].items()
        )

    next_wire = min(problem.rows.keys() - set(selected), key=lambda k: (-gain(k), k))
    seed = tuple(sorted((*selected, next_wire)))
    cache = {seed: solve(*problem.arguments(seed))}
    best = cache[seed][0]
    while True:
        cutoff = ceil(best * SCALE) - 1
        first, contenders = screen(problem, len(seed), cutoff)
        must(contenders, "no contenders")
        for keys in sorted(contenders):
            if keys not in cache:
                cache[keys] = solve(*problem.arguments(keys))
        new = max(cache[k][0] for k in contenders)
        must(new >= best, "lost incumbent")
        if ceil(new * SCALE) - 1 == cutoff:
            break
        best = new
    print(
        problem.name,
        len(proofs),
        "minimum sets,",
        first,
        "then",
        len(contenders),
        "extra-wire candidates",
        flush=True,
    )
    return {
        "minimum": proofs,
        "extra": {label(k): cache[k][1] for k in contenders},
        "cutoff": cutoff,
    }


def generate():
    return {
        "schema": SCHEMA,
        **HOLD,
        "evidence": "isolated_capacitor_model",
        "observer_sha256": audit.read(ROOT / "observers.json")[1],
        "results": {p.name: new_record(p) for p in problems()},
    }


def run(create=False):
    here = Path(__file__).parent
    archive = here / "thresholds.json.z"
    csv = here / "thresholds.csv"
    if create:
        must(
            all(not f.exists() and not f.is_symlink() for f in (archive, csv)),
            "preserve records",
        )
    generated = generate()
    actual = checked(generated)
    if create:
        raw = (
            json.dumps(generated, sort_keys=True, separators=(",", ":")).encode()
            + b"\n"
        )
        outputs = [(archive, zlib.compress(raw, 9)), (csv, table(actual))]
        for path, blob in outputs:
            with path.open("xb") as f:
                f.write(blob)
    # Degenerate bases may differ across platforms. The exact fractions,
    # counts and named wire sets must agree, even for the losing choices.
    must(
        checked() == actual and table(actual) == csv.read_bytes(),
        "different exact limits",
    )
    print("Reproduced all error limits. Isolated models only. HOLD.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--create", action="store_true", help="create missing pair of records once"
    )
    run(ap.parse_args().create)
