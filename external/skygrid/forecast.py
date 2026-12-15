"""Choose two fixed synthesis strategies using the published training partition only."""

import argparse
from collections import Counter, defaultdict
from fractions import Fraction as F
from itertools import combinations
from pathlib import Path

from manufacturing.records import digest, formatted, require

from . import frame

FROZEN = frame.ROOT / "forecast.json"
PLAN = "d0d7147553ff94e058446a6d54da18225fe690ca9b7199312da47123abd5a070"
LOCK = "df913734beab13b0b04009685763e5a9b9adc79bd998efe1f8fb57e86bfb6067"
ALL = (0, 1, 2, 3)
PAIRS = tuple(combinations(ALL, 2))
DEV = "spm"
REPLICA = "retrospective_sky130a_flow_records"


def value(v, sentinel=True):
    if v.strip().lower() in {"", "n/a", "na", "nan", "null", "none"}:
        return None
    if "/" in v or "_" in v:
        raise ValueError("unrecognized numeric token")
    x = F(v)
    return None if sentinel and x == -1 else x


def fields(row):
    require(row["status"] in ("PASS", "FAIL"), "unexpected status")
    cells = value(row["cell_count"])
    require(cells is None or (cells.denominator == 1 and cells > 0), "cell report")
    t = value(row["critical_path_ns"])
    w = value(row["spef_wns"])
    n = value(row["spef_tns"])
    usable = (
        row["status"] == "PASS"
        and t is not None
        and t > 0
        and w is not None
        and n is not None
    )
    return (int(cells) if cells is not None else None, usable, t if usable else None)


def ratio(delays, indices):
    available = [delays[i] for i in indices if delays[i] is not None]
    if not available:
        return F(1)
    best = min(x for x in delays if x is not None)
    return 1 - best / min(available)


def fit(rows):
    data = defaultdict(dict)
    for r in rows:
        block, suffix = r["tag"].rsplit("_s", 1)
        i = int(suffix)
        require(
            r["design"] == DEV
            and i in ALL
            and i not in data[block]
            and str(i) == r["synth_strategy"],
            "not the training inventory",
        )
        data[block][i] = fields(r)
    keys = sorted(data)
    require(
        len(keys) == 80 and all(set(v) == set(ALL) for v in data.values()),
        "incomplete development grid",
    )
    delays = [[data[b][i][2] for i in ALL] for b in keys]
    signature = {
        i: [(data[b][i][0], data[b][i][1], str(data[b][i][2])) for b in keys]
        for i in ALL
    }
    candidates = tuple((i,) for i in ALL) + PAIRS
    risk = {q: sum(ratio(x, q) for x in delays) / len(delays) for q in candidates}

    def rank(pairs):
        return min(pairs, key=lambda t: (risk[t], t))

    empirical = rank(PAIRS)
    options = [(a, b) for a, b in PAIRS if signature[a] != signature[b]]
    distinct = rank(options) if options else empirical
    singles = tuple(sorted(sorted(ALL, key=lambda i: (risk[(i,)], i))[:2]))
    coverage = Counter(sum(v is not None for v in x) for x in delays)
    return {
        "empirical": list(empirical),
        "distinct": list(distinct),
        "single_leaders": list(singles),
        "risk": {"".join(map(str, k)): str(v) for k, v in risk.items()},
        "training_signature": {
            str(k): digest(formatted(v)) for k, v in signature.items()
        },
        "availability": {str(k): v for k, v in coverage.items()},
        "strata": len(keys),
        "identical": [list(p) for p in PAIRS if p not in options],
    }


def eligibility(group):
    _, u, d = group["coordinates"]
    return 10 * d > u


def forecast(raw):
    plan = frame.ROOT / "selection.md"
    require(digest(plan.read_bytes()) == PLAN, "comparison changed")
    groups = frame.verify(raw)
    chosen = fit(frame.development(raw))
    require(
        chosen["empirical"] == chosen["single_leaders"] == [0, 1]
        and chosen["distinct"] == [0, 3]
        and chosen["availability"] == {"0": 38, "4": 42}
        and len(chosen["identical"]) == 3,
        "different training results",
    )
    predictions = {
        k: {
            "role": v["role"],
            "any": eligibility(v),
            "distinct": chosen["distinct"],
            "empirical": chosen["empirical"],
        }
        for k, v in groups.items()
        if v["role"] != "development"
    }
    require(len(predictions) == 280, "missing predictions")
    return {
        "decision": "HOLD",
        "approved": False,
        "physical": False,
        "plan": PLAN,
        "frame": frame.LOCK,
        "source_sha256": frame.RAW,
        "training": chosen,
        "predictions": predictions,
        "endpoint": "reported_arrival",
        "evidence": REPLICA,
    }


def freeze(raw, write=False):
    expected = forecast(raw)
    content = formatted(expected)
    if write:
        with FROZEN.open("xb") as file:
            file.write(content)
    require(
        (write or digest(content) == LOCK) and FROZEN.read_bytes() == content,
        "unmatched forecast",
    )
    return expected


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--input", type=Path, default=frame.SOURCE)
    cli.add_argument("--write", action="store_true")
    opts = cli.parse_args()
    result = freeze(opts.input.read_bytes(), opts.write)
    print(digest(formatted(result)))
    print(
        result["training"]["empirical"],
        result["training"]["distinct"],
        result["training"]["availability"],
    )
    print(len(result["predictions"]), "decisions. No test outcomes. HOLD.")
