"""The locked first-pass comparison. A reproducibly incorrect word is an observation."""

from characterization.carrier import audit
from manufacturing.records import require

from . import experiment, prior

METHODS = ("binary", "skew")
COPIES = {"binary": ("10", "13"), "skew": ("11", "12")}
NEIGHBORS = (("10", "11"), ("13", "12"))


def failed_words(values):
    """Suppress a decision whenever either read of any compared bit is unavailable."""
    require(set(values) == set(map(str, prior.LANES)), "lane inventory")
    for v in values.values():
        require(
            type(v) is list
            and len(v) == 2
            and all(y is None or type(y) is int and 0 <= y < 256 for y in v),
            "corrupt state byte",
        )
    return any(v[0] is None or v[0] != v[1] for v in values.values())


def verdict(bits):
    first, other = bits
    return (
        "both"
        if first and other
        else "binary"
        if first
        else "skew"
        if other
        else "neither"
    )


def observation(reads):
    require(not failed_words(reads), "uncertain byte")
    words = {k: v[0] for k, v in reads.items()}
    passed = {k: v == 28 for k, v in words.items()}
    low = {k: v % 4 == 0 for k, v in words.items()}
    eligible = {k: all(passed[j] for j in lanes) for k, lanes in COPIES.items()}
    status = verdict([eligible[x] for x in METHODS])
    return {
        "bytes": words,
        "pass": eligible,
        "low": low,
        "word_order": status,
        "witness": status if status in METHODS and all(low.values()) else None,
        "neighbors": [verdict([passed[j] for j in p]) for p in NEIGHBORS],
    }


def point(outcomes):
    require(set(outcomes) == set(experiment.MODES), "both settings required")
    flags = []
    for k in experiment.MODES:
        row = outcomes[k]
        if not row["decision"]["qualified"] or row["clock_errors"]:
            flags.append(k + "_control")
        grid = row["sensitivity"]
        if not grid["stable"] or grid["checked"] != 496:
            flags.append(k + "_sampling")
        if failed_words(row["bytes"]):
            flags.append(k + "_indeterminate")
    coarse, fine = (outcomes[k] for k in experiment.MODES)
    a, b = (z["checkpoints"] for z in (coarse, fine))
    changed = [int(k) for k, w in a["states"].items() if w != b["states"][k]]
    if any(v in prior.BYTES for v in changed) or coarse["bytes"] != fine["bytes"]:
        flags.append("target_shift")
    delta = None
    if all(t["terminal"]["status"] == "pair" for t in (a, b)):
        u, v = (audit.measurements(x["terminal"]) for x in (a, b))
        delta = max(abs(x - y) for x, y in zip(u, v, strict=True))
        if delta > 10_000:
            flags.append("shift_over_10_ps")
    else:
        flags.append("incomplete_pair")
    return {
        "flags": flags,
        "change_fs": delta,
        "changed_bits": sorted(changed),
        "measurements": {
            k: {
                "pin": r["checkpoints"]["terminal"],
                "reads": r["bytes"],
                "wrong": r["decision"]["wrong"],
                "ambiguous": r["decision"]["ambiguous"],
                "rows": r["rows"],
            }
            for k, r in outcomes.items()
        },
        "score": None if flags else observation(coarse["bytes"]),
    }


def compare(corner, observed):
    """Compute the prespecified policy comparison and keep its sensitivity separate."""
    old = experiment.prior_controls()["comparisons"][corner]
    levels = experiment.LEVELS[corner]
    keys = tuple(experiment.CASES)
    require(set(observed) <= set(keys), "unknown level")
    unavailable = [k for k in keys if not observed.get(k)]
    result = {
        "corner": corner,
        "missing": unavailable,
        "thresholds_ps": None,
        "delta_ps": None,
        "regret_ps": None,
        "finite_extra_ps": None,
        "residual_ps": None,
        "robust": None,
        "first_ps": None,
        "witness_ps": {
            m: [
                p
                for k, p in zip(keys, levels, strict=True)
                if observed.get(k) and observed[k]["witness"] == m
            ]
            for m in METHODS
        },
    }
    if unavailable:
        return dict(result, decision="withheld")
    measurements = [
        observation(old["coupled"]["probe"]["values"]),
        *(observed[k] for k in keys),
        observation(old["coupled"]["guard"]["values"]),
    ]
    grid = [old["old_short_ps"], *levels, 5000]
    bounds = {}
    errors = []
    for method in METHODS:
        series = [z["pass"][method] for z in measurements]
        require(
            not series[0] and series[-1] and grid == sorted(set(grid)), "old anchors"
        )
        if sorted(series) != series:
            errors.append(method)
        j = series.index(True)
        bounds[method] = grid[j - 1 : j + 1]
    if errors:
        return dict(result, decision="nonmonotone", nonmonotone=errors)
    binary, skew = (bounds[k] for k in METHODS)
    delta = [skew[0] - binary[1], skew[1] - binary[0]]
    result.update(
        thresholds_ps=bounds,
        first_ps={k: v[1] for k, v in bounds.items()},
        finite_extra_ps=max(0, skew[1] - binary[1]),
        delta_ps=delta,
        regret_ps=[max(0, x) for x in delta],
    )
    if skew[1] == binary[1]:
        return dict(result, decision="tie")
    method = "binary" if binary[1] < skew[1] else "skew"
    gap = delta[0] if method == "binary" else -delta[1]
    result.update(residual_ps=gap - 50, robust=gap > 50)
    if all(result["witness_ps"].values()):
        return dict(result, decision="conflict")
    if bounds[method][1] not in result["witness_ps"][method]:
        return dict(result, decision="no_first_witness")
    return dict(result, decision=method)
