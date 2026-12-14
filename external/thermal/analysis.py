"""Score externally measured choices only after the complete forecast has been sealed."""

import hashlib
from fractions import Fraction
from functools import cache

from manufacturing.records import digest, formatted, require

from . import issue as i
from . import rule as r

COLUMNS = (
    "regret_units",
    "errors",
    "forecast_ties",
    "strict",
    "reversals",
    "changes",
    "wins",
    "losses",
)
DRAWS = 20_000
NORMAL = r.SCALE * len(r.WIDTHS) * r.LCM


def methods(t):
    return (*r.METHODS, "nearer") if t == r.PRIMARY else r.METHODS


def summarize_one(predictions, actual, groups, nearer=None):
    cols = len(r.METHODS) + int(nearer is not None)
    out = [[0] * len(COLUMNS) for _ in range(cols)]
    ties = 0
    for signs, group in zip(predictions, groups, strict=True):
        require(len(signs) == len(r.METHODS), "omitted method")
        if nearer is not None:
            signs = (*signs, r.compare(*r.slower(nearer, group)))
        a, b = r.slower(actual, group)
        ties += int(a == b)
        for dst, row in zip(out, r.observe(signs, a, b), strict=True):
            for j, v in enumerate(row):
                dst[j] += v
    return [ties, out]


@cache
def samples():
    # Fixed stream with rejection of bytes that would bias reduction mod 25.
    stream = hashlib.shake_256(b"sv-temperature-v1/paired/55").digest(DRAWS * r.N * 2)
    ids = bytes(x % r.N for x in stream if x < 250)
    require(len(ids) >= DRAWS * r.N and r.N == 25, "insufficient stream")
    return [ids[j : j + r.N] for j in range(0, DRAWS * r.N, r.N)]


def pp(m, denom):
    """Exact rational reduction and round-to-even in units of percentage points."""
    v = round(Fraction(m * r.SCALE, denom))
    integral, part = divmod(abs(v), r.SCALE)
    return ("-" if v < 0 else "") + f"{integral}.{part:09d}"


def paired(delta, norm=NORMAL):
    require(len(delta) == r.N, "receiver count")
    total = sum(delta)
    boot = sorted(sum(delta[k] for k in block) for block in samples())
    return {
        "mean_pp": pp(total, r.N * norm),
        "omit_one_pp": [
            pp(total - edge, (r.N - 1) * norm) for edge in (max(delta), min(delta))
        ],
        "paired_95_pp": [pp(boot[k], r.N * norm) for k in (499, 19500)],
        "board_better_equal_worse": [
            sum(r.compare(0, d) == k for d in delta) for k in (-1, 0, 1)
        ],
    }


def summary(records, t):
    rules = methods(t)
    require(set(records) == set(r.WIDTHS), "missing layout")
    counts = {rule: [0] * len(COLUMNS) for rule in rules}
    regrets = {rule: [0] * r.N for rule in rules}
    layout_regret = {}
    total_ties = 0
    for name, blocks in records.items():
        size = r.WIDTHS[name] // 4
        require(len(blocks) == r.N and r.LCM % size == 0, "receiver roster")
        subset = dict.fromkeys(rules, 0)
        for b, (tied, rows) in enumerate(blocks):
            require(type(tied) is int and 0 <= tied <= size, "tie count")
            total_ties += tied
            base_errors = rows[1][1]
            for rule, row in zip(rules, rows, strict=True):
                require(all(type(x) is int and x >= 0 for x in row), "invalid tally")
                cost, errors, predicted_ties, strict, flips, changes, wins, losses = row
                require(
                    flips <= strict <= size - max(tied, predicted_ties)
                    and strict >= size - tied - predicted_ties
                    and flips <= errors <= min(flips + predicted_ties, size - tied)
                    and (cost == 0) == (errors == 0)
                    and wins + losses <= changes <= min(size, wins + losses + tied)
                    and base_errors + losses == errors + wins
                    and (rule != "local" or changes == 0)
                    and (rule != "always_a" or predicted_ties == 0),
                    "invalid history",
                )
                regrets[rule][b] += cost * (r.LCM // size)
                subset[rule] += cost
                for col, item in enumerate(row):
                    counts[rule][col] += item
        layout_regret[name] = {
            rule: pp(q, r.SCALE * size * r.N) for rule, q in subset.items()
        }
    result = {}
    for rule in rules:
        row = dict(zip(COLUMNS[1:], counts[rule][1:], strict=True))
        row["regret_pct"] = pp(sum(regrets[rule]), NORMAL * r.N)
        row["versus_local"] = paired(
            [q - x for q, x in zip(regrets[rule], regrets["local"])]
        )
        result[rule] = row
    return {
        "observed_ties": total_ties,
        "rules": result,
        "layout_regret_pct": layout_regret,
        "comparisons": r.bounds()["number_per_target"],
    }


def score(paths, frozen, forecasts):
    i.audit(frozen)
    require(frozen["commitments"] == i.commitments(forecasts), "forecasts changed")
    stats = r.quality()
    tables = {str(t): {} for t in r.TARGETS}
    for name, path in paths.items():
        # No receiver temperature beyond 25 until all commitment checks have passed.
        donors, obs = i.panel(path, "observed", stats)
        require(not donors and set(obs) == set(r.TARGETS), "invalid observations")
        if not r.valid(stats):
            continue
        groups = r.quartets(name)
        for t in r.TARGETS:
            tables[str(t)][name] = [
                summarize_one(
                    forecasts[name][t][b],
                    obs[t][b],
                    groups,
                    obs[r.HIGH][b] if t == r.PRIMARY else None,
                )
                for b in range(r.N)
            ]
    require(
        stats["read"] == sum(r.WIDTHS.values()) * r.N * 5 * 101, "assessment counts"
    )
    result = {}
    if r.valid(stats):
        result = {t: summary(blocks, int(t)) for t, blocks in tables.items()}
    return {
        **r.bounds(),
        "schema": "sv-temperature-assessment-1",
        "held_out_quality": dict(stats),
        "forecast_receipt": digest(formatted(frozen)),
        "complete": r.valid(stats),
        "counts_order": list(COLUMNS),
        "method_order": {str(t): list(methods(t)) for t in r.TARGETS},
        "regret_scale": r.SCALE,
        "records": tables if result else {},
        "summary": result,
    }


def evaluate(folder, fetch):
    from .receipt import issued

    fixed = issued()
    paths = i.verify(folder, fetch)
    doc, forecasts = i.generate(paths)
    require(formatted(fixed) == formatted(doc), "forecast no longer replicates")
    return score(paths, fixed, forecasts)


if __name__ == "__main__":
    options = i.arguments()
    result = evaluate(options.data, options.fetch)
    print("complete", result["complete"], "target", r.PRIMARY)
    i.output("assessment.json", result, options.save)
