"""Repeat the device-level experiment in a new directory or verify a partial replay."""

import argparse
from pathlib import Path

from .challenge import VIEWS
from .challenge import run as variants
from .electrical import RUNS
from .electrical import run as electrical
from .inputs import ROOT, check
from .results import collect, compare, read, summarize


def replay(out, views):
    check(
        out.resolve() != ROOT and out.resolve() != Path(__file__).resolve().parent,
        "Choose a separate output folder",
    )
    out.mkdir(parents=True, exist_ok=True)
    for view in views:
        if view == "carry":
            electrical(out, "base", RUNS[:4])
            for method in ("resolved", "fine"):
                electrical(out, method, RUNS)
            electrical(
                out,
                "tight",
                [(a, b) for a, b in RUNS if max(a, b) in (1000, 1180)],
                full=True,
            )
        else:
            for method in ("resolved", "fine"):
                variants(out, method, [view])
        new = collect(out, view, True)
        original = read(view, True)
        residual = compare(original, new)
        actual = summarize(new, view)
        for gap, ref in summarize(original, view).items():
            check(
                [r["choice"] for r in actual[gap]["rows"]]
                == [r["choice"] for r in ref["rows"]]
                and ref["eligible"] == actual[gap]["eligible"],
                "Different recommendation",
            )
        print(
            "Reproduced",
            view,
            len(new),
            "records, maximum absolute residual",
            residual,
            "aJ",
            flush=True,
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    p.add_argument("--view", choices=("carry", *VIEWS))
    args = p.parse_args()
    replay(args.output, [args.view] if args.view else ["carry", *VIEWS])
