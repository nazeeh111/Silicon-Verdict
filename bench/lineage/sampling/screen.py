"""Search integer sampling rates and independently adjustable clock setpoints."""

import argparse
import json
from pathlib import Path

from manufacturing.records import digest, formatted, require

from ..outline.response import study
from ..outline.response.history import transfer
from .bounds import PS, UNIT, Limits, Reader, ceildiv, enumerate_spans, witness

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "result.json"
EXPECTED = "8f6c7c78523a41fa42c0351d9f420a13c560cd3d1047185d8a6eb39270bdc1db"
TESTS = {
    "original25": ("earlier", 25 * PS, 0),
    "both25": ("both", 25 * PS, 0),
    "fixed15": ("both", 15 * PS, 0),
    "integer25": ("both", 25 * PS, PS),
    "integer17": ("both", 17 * PS, PS),
}
WIDTHS = {"clear": (1, 1), "single": (1, 2), "both": (2, 2)}
DISPLAY = (
    16000,
    40000,
    50000,
    62500,
    80000,
    100000,
    125000,
    160000,
    200000,
    250000,
    320000,
    400000,
)


def source(path, pin):
    raw = path.read_bytes()
    require(digest(raw) == pin, "changed timing evidence")
    doc = json.loads(raw)
    require(
        doc["physical"] is doc["approved"] is False and doc["decision"] == "HOLD",
        "wrong evidence class",
    )
    return doc["decisions"]["common"]


def limits():
    before = source(study.RESULT, study.SHA)
    both = source(transfer.OUTPUT, transfer.HASH)
    require(
        before["fixed"].keys() == both["fixed"].keys() and len(both["fixed"]) == 6,
        "different settings",
    )
    output = {"earlier": {}, "both": {}}
    for key, point in both["fixed"].items():
        arm, corner = key.split("/")
        label = "sub_conventional/" + arm
        initial = before["selections"][label]["interval"][corner]
        fixed = before["fixed"][key]
        require(point["period_twice_fs"] == fixed["period_twice_fs"], "period drift")
        for method, edge, decision in (
            ("earlier", initial, fixed),
            ("both", point, point),
        ):
            interval = Limits(
                2 * edge["lower_fs"] - 25 * PS,
                2 * edge["upper_fs"] + 25 * PS,
                2 * edge["hold_fs"] + 25 * PS,
                decision["period_twice_fs"],
            )
            margin = interval.capacity(interval.original) - 25 * PS
            require(
                margin == decision["margin_twice_fs"]
                and (margin > 0) == decision["pass"],
                "different fixed margin",
            )
            output[method][key] = interval
    return output


def index(intervals):
    return {
        k: {
            "start": v.start,
            "stop": v.stop,
            "hold": v.hold,
            "fixed": v.original,
            "capacity_fixed": v.capacity(v.original),
            "best_grid": v.best(PS),
            "capacity_grid": v.capacity(v.best(PS)),
            "capacity_continuous": min(v.hold, (v.stop - v.start) // 2),
        }
        for k, v in intervals.items()
    }


def outcome(targets, radius, reader, verify=False):
    """First acceptable target by predeclared distance then earlier period."""
    chosen = {}
    for key, candidates in targets.items():
        for period in candidates:
            if reader.fits(period, radius):
                chosen[key] = period
                break
        if verify:
            # A second implementation tests open intersections and both
            # extreme timestamps rather than the closed-form radius.
            for period in candidates:
                indices = enumerate_spans(reader, period)
                require(
                    indices and reader.spans(period) == (indices[0], indices[-1]),
                    "attainable sample gaps differ",
                )
                for k in (indices[0], indices[-1]):
                    witness(reader, k, period)
                ok = all(
                    (period - radius + reader.u) * reader.rate
                    <= (k - reader.first) * UNIT
                    and (k + reader.second) * UNIT
                    <= (period + radius - reader.u) * reader.rate
                    for k in indices
                )
                if ok:
                    require(
                        chosen.get(key) == period, "different first accepted target"
                    )
                    break
            else:
                require(key not in chosen, "spurious episode")
    return chosen


def register(selected, reader, targets):
    # Preserve failed setpoints: the nearest digital candidate can fail
    # when another candidate, farther from the historical period, works.
    return {
        "rate_msa": reader.rate,
        "count": len(selected),
        "choices": selected,
        "radius_fraction_ps": {
            key: str(reader.ps(period)) for key, period in selected.items()
        },
        "nearest_fraction_ps": {
            key: str(reader.ps(v[0])) for key, v in targets.items() if v
        },
    }


def summarize(targets, radius, first, second):
    guaranteed = Reader(1000, first, second).guaranteed_msa(radius)
    stop = ceildiv(guaranteed, 1000)
    passed, counts, first_six = [], [], None
    for rate in range(1, stop + 1):
        tester = Reader(rate * 1000, first, second)
        selected = outcome(targets, radius, tester)
        counts.append(len(selected))
        if len(selected) == 6:
            passed.append(rate)
            if first_six is None:
                first_six = register(selected, tester, targets)
                require(
                    outcome(targets, radius, tester, True) == selected,
                    "minimum reproduction",
                )
    if not all(targets.values()):
        require(not passed, "digital obstruction ignored")
    else:
        require(passed and passed[-1] == stop, "sufficient rate failed")
    missing = [k for k, c in enumerate(counts, 1) if c < 6]
    examples = {}
    for rate in DISPLAY:
        tester = Reader(rate, first, second)
        examples[str(rate)] = register(
            outcome(targets, radius, tester, True), tester, targets
        )
    return {
        "period_independent_sufficient_msa": guaranteed,
        "min_integer_gsa": min(passed, default=None),
        "all_integers_from_gsa": max(missing, default=0) + 1 if passed else None,
        "missed_after_first": [g for g in missing if passed and g > passed[0]],
        "counts_from_one_gsa": counts,
        "minimum_witness": first_six,
        "illustrations": examples,
    }


def report():
    groups = limits()
    experiments = {}
    for key, (which, radius, step) in TESTS.items():
        windows = groups[which]
        targets = {k: v.candidates(radius, step) for k, v in windows.items()}
        tests = {
            name: summarize(targets, radius, *pair) for name, pair in WIDTHS.items()
        }
        experiments[key] = {
            "models": which,
            "radius": radius,
            "step": step,
            "blocked": sorted(k for k, t in targets.items() if not t),
            "candidates": {k: len(v) for k, v in targets.items()},
            "reader": tests,
        }
    return {
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "evidence": "analytical_sample_grid",
        "units": "half_femtoseconds_unless_labelled",
        "jitter": Reader(1000).jitter,
        "u": Reader(1000).u,
        "source": {"earlier": study.SHA, "both": transfer.HASH},
        "windows": {k: index(v) for k, v in groups.items()},
        "scenarios": experiments,
    }


def replay(write=False):
    results = report()
    data = formatted(results)
    if write:
        with OUTPUT.open("xb") as file:
            file.write(data)
    require(
        (write or digest(data) == EXPECTED) and OUTPUT.read_bytes() == data,
        "unmatched timing calculation",
    )
    for key, item in results["scenarios"].items():
        print(
            key,
            "blocked",
            item["blocked"],
            "minimum / all higher integer rates (GSa/s)",
            {
                k: (v["min_integer_gsa"], v["all_integers_from_gsa"])
                for k, v in item["reader"].items()
            },
        )
    print(digest(data), "HOLD")
    return results


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    replay(**vars(cli.parse_args()))
