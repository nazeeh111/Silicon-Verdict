"""Select a fixed fill and a low-cost interpolation policy using training labels only."""

import argparse
import json
from pathlib import Path

from manufacturing.records import digest, formatted, require

from . import gates, sources
from . import workload as w
from .ranking import Slice

OUTPUT = w.STORE / "training.json"
PIN = "d312b90c02f4221722debe8556be2d0afd801194180958e16e3eb230eb37af66"


def train(mode, folder):
    bank = Slice(mode, "train", folder)
    oracle = bank.full_winners()
    constant = [[k] * len(oracle) for k in range(len(bank.keys))]
    fixed = [bank.regret(p, oracle) for p in constant]
    best_constant = bank.best_policy(constant, fixed, oracle)
    paths = []
    reports = []
    for m in range(17):
        selected = [bank.select(i, m=m) for i in range(len(bank.words))]
        path = [v[0] for v in selected]
        paths.append(path)
        reports.append(
            {
                "numerator": m,
                "ties": sum(len(v) > 1 for v in selected),
                **bank.regret(path, oracle),
            }
        )
    weights = bank.best_policy(paths, reports, oracle)
    print(
        "TRAIN",
        mode,
        "matched",
        len(bank.words),
        "best fixed",
        best_constant,
        "weights",
        weights,
        flush=True,
    )
    return {
        "mode": mode,
        "ordered_keys": list(bank.keys),
        "source": bank.meta,
        "training_words": len(bank.words),
        "full_ties": sum(len(v) > 1 for v in oracle),
        "fixed": fixed,
        "grid": reports,
        "best_numerators": list(weights),
        "best_fixed": [bank.keys[i] for i in best_constant],
        "choice": {
            "fixed": bank.keys[best_constant[0]],
            "numerator": weights[0],
            "denominator": 16,
        },
    }


def verify_seal():
    require(PIN is not None, "training has not been sealed")
    blob = OUTPUT.read_bytes()
    require(digest(blob) == PIN, "unknown training result")
    data = json.loads(blob)
    require(
        data["plan"] == gates.PLAN
        and not data["physical"]
        and not data["fabrication"]
        and data["holdout_labels"] == 0
        and data["scale"] == w.SCALE
        and set(data["assignments"]) == set(sources.FAMILY),
        "protocol mismatch",
    )
    return data


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--out", type=Path, required=True, help="folder with verified training scores"
    )
    cli.add_argument("--record", action="store_true")
    opts = cli.parse_args()
    data = {
        "plan": gates.PLAN,
        "registration": gates.REVISION,
        "scale": w.SCALE,
        "holdout_labels": 0,
        "physical": False,
        "fabrication": False,
        "assignments": {mode: train(mode, opts.out) for mode in sources.FAMILY},
    }
    payload = formatted(data)
    if opts.record:
        require(PIN is None and not OUTPUT.exists(), "training already sealed")
        with OUTPUT.open("xb") as dest:
            dest.write(payload)
    else:
        verify_seal()
    require(OUTPUT.read_bytes() == payload, "model selection differs")
    print("Training SHA-256", digest(payload))


if __name__ == "__main__":
    main()
