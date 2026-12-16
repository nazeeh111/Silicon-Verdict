"""Conservative checks on registered inputs. Preserve every original decision."""

from copy import deepcopy
from statistics import median

from manufacturing.records import require

from . import decision
from . import decks as d

CHANNELS = ("idle_half", "idle_project")
DIRECTIONS = ("rises_fs", "falls_fs")
DISCLOSURE = d.BASE / "attribution.md"


def envelope(x, y):
    # A positive value favors the interpolated command. Negative favors its comparator.
    separation = max(0, y[0] - x[1]) - max(0, x[0] - y[1])
    return {"signed_gap_fs": separation, "opposing_radius_fs": abs(separation) / 2}


def idle(data, cols):
    pos = [cols.index(k) + 1 for k in CHANNELS]
    return {k: max(abs(x[j]) for x in data) for k, j in zip(CHANNELS, pos, strict=True)}


def isolation(peaks):
    require(
        set(peaks) == set(CHANNELS)
        and all(type(v) in (int, float) and 0 <= v < 100 for v in peaks.values()),
        "inactive voltage",
    )
    return max(peaks.values()) <= 0.24


def aligned(terminal):
    if terminal["status"] != "pair":
        return
    u, v = terminal["rises_fs"]
    p, q = terminal["falls_fs"]
    durations = [v - u, p - u, q - v, v - p]
    saved = [terminal["period_fs"], *terminal["highs_fs"], terminal["low_fs"]]
    require(
        u < p < v < q
        and all(
            type(s) is int and abs(s - t) <= 1
            for s, t in zip(saved, durations, strict=True)
        ),
        "reported interval inconsistent with transitions",
    )


def ownership(nets, end):
    require(set(nets) == {"clk", "pad", *map(str, range(124))}, "clocks")
    if not all(len(x[k]) == 5 for x in nets.values() for k in DIRECTIONS):
        return {"errors": ["counts"]}
    pad, port = nets["pad"], nets["clk"]
    errors = []
    offsets = {}
    for k in DIRECTIONS:
        delays = [p - q for p, q in zip(port[k], pad[k], strict=True)]
        center = median(delays[:3])
        residual = max(abs(v - center) for v in delays)
        minimum = min(b - a for a, b in zip(pad[k][:-1], pad[k][1:], strict=True))
        if min(delays) <= 0 or 2 * residual >= minimum:
            errors.append("pad_" + k)
        offsets[k] = {
            "offset_fs": center,
            "max_residual_fs": residual,
            "min_step_fs": minimum,
        }
    clearance = end
    for j in range(124):
        local = nets[str(j)]
        for n, (r, f) in enumerate(
            zip(local["rises_fs"], local["falls_fs"], strict=True)
        ):
            a, b = port["rises_fs"][n], port["falls_fs"][n]
            limit = port["rises_fs"][n + 1] if n < 4 else end
            gap = min(r - a, f - b, f - r, limit - f)
            if gap <= 0:
                errors.append(f"local-{j}-{n}")
            clearance = min(clearance, gap)
    return {
        "errors": errors,
        "local_pulses": 620,
        "min_clearance_fs": clearance,
        "pad": offsets,
    }


def check(item, row, peaks):
    aligned(item["terminal"])
    result = ownership(item["nets"], row["end_ps"] * 1000)
    if not isolation(peaks):
        result["errors"].append("isolation")
    require(
        all(round(1000 * peaks[k] / 1.2) == item["idle"][k] for k in CHANNELS),
        "summary idle disagrees",
    )
    result["max_abs_volts"] = peaks
    return result


def score(panel):
    checked = deepcopy(panel)
    for layouts in checked.values():
        for trials in layouts.values():
            for point in trials.values():
                if any(g["errors"] for g in point["attribution"].values()):
                    point["valid"] = False
    output = decision.assessment(checked, d.policy())
    for cohort in output.values():
        for group in cohort["layouts"].values():
            if group["decision"] == "missing":
                continue
            for k, op in group["comparisons"].items():
                x, y = (group["cases"][rule]["envelope_fs"] for rule in ("c", k))
                updated = envelope(x, y)
                sign = updated["signed_gap_fs"]
                require(
                    op["status"]
                    == ("better" if sign > 0 else "worse" if sign < 0 else "overlap"),
                    "wrong directed margin",
                )
                op.pop("gap_fs")
                op.update(updated)
    return output
