"""Post hoc pad-only sensitivity to the two independent allowances."""

import argparse
from itertools import pairwise

from . import certificate as c

RESULT = c.ROOT / "sensitivity.json"


def adjusted(lookup, margin):
    delta = margin - 2000
    return {
        k: {j: (a - delta, b + delta) for j, (a, b) in bins.items()}
        for k, bins in lookup.items()
    }


def audit():
    rows = c.inventory()
    tables, _ = c.offsets(rows)
    records, sha = c.read(c.ROOT / "study.json.gz")
    pad = tables["pad"]
    out = {}
    for rate in c.RATES:
        original = {
            name: r
            for name, r in records["details"].items()
            if r["channel"] == "pad" and r["rate"] == rate
        }
        c.require(
            len(original) == 24
            and all(v["status"] == "pass" for v in original.values()),
            "unknown support",
        )
        worst = max(v["max_error_fs"] for v in original.values())
        constant = worst - 6000
        budget = 25000 - constant
        limit = (budget - 2000) // 2
        checks = []
        for margin in (limit, limit + 1):
            tables_new = adjusted(pad, margin)
            width = max(b - a for bins in tables_new.values() for a, b in bins.values())
            losses = []
            for index, item in sorted(original.items()):
                mode, stim, level, setting, _, _ = index.split("/")
                src = rows[mode, stim, level, setting, "pad"]
                edges = src["edges"]
                c.require(c.slack(edges, pad) <= margin, "shape assumption violated")
                c.require(
                    all(b[50] - a[50] > 2 * width for a, b in pairwise(edges)),
                    "crossing overlap",
                )
                actual, _ = c.continuous(edges, tables_new["rise"], 1000000 // rate)
                x = 2 * (margin - 2000)
                lo, hi = item["period_fs"]
                c.require(actual == [lo - x, hi + x], "wrong widening")
                losses.append(max(abs(src["target_fs"] - t) for t in actual))
            checks.append(max(losses))
        c.require(checks[0] <= 25000 < checks[1], "missing boundary witness")
        out[str(rate)] = {
            "baseline_error_fs": worst,
            "constant_fs": constant,
            "total_allowance_fs": budget,
            "maximum_whole_fs_per_edge_at_2ps": limit,
            "at_limit_fs": checks[0],
            "next_fs": checks[1],
        }
    return c.canonical(
        {
            "schema": "sv-shape-budget-1",
            "evidence": "post_hoc_simulation",
            "physical": False,
            "approved": False,
            "study": sha,
            "rates": out,
        }
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    answer = audit()
    if args.record:
        with RESULT.open("xb") as f:
            f.write(answer)
    c.require(RESULT.read_bytes() == answer, "clock budget changed")
    print(answer.decode())
