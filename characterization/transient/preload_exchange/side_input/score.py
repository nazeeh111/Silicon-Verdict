"""Score the registered paired bit-29 interventions. All arithmetic uses integer fs."""

import argparse
from fractions import Fraction
from itertools import pairwise

from manufacturing.records import digest, formatted, require

from .. import circuit, evidence, followup
from . import forecast as f

REPORT = f.HERE / "scores.json"
UNSEEN = ("typical", "fast", "slow")


def point(item, key):
    if type(key) is int:
        v = item["summary"]["endpoints"][str(key)]
        brackets = item["brackets_fs"][str(key)]
        recorded = v["crossings_fs"][-1]
    else:
        brackets = item["internal"]["edges"][key]
        recorded = brackets[-1][0]
    lo, hi = brackets[-1][-2:]
    return recorded, lo, hi, len(brackets) == 1


def subtract(a, b):
    return a[0] - b[0], a[1] - b[2], a[2] - b[1], a[3] and b[3]


def differences(left, right):
    # A1 low minus A1 high, including all five other destinations.
    nodes = ("B1", "Y", "nor_B", "nor_Y", 29)
    out = {
        k: subtract(point(left, k), point(right, k))
        for k in (*nodes[:-1], *circuit.BITS)
    }
    parts = ("B1_Y", "wire_Y", "nor", "wire_D")
    for key, (a, b) in zip(parts, pairwise(nodes), strict=True):
        dx = subtract(out[b], out[a])
        require(
            dx[0]
            == left["internal"]["segment_fs"][key]
            - right["internal"]["segment_fs"][key],
            "intermediate shift",
        )
        out[key] = dx
    require(
        out["B1"][0] + sum(out[p][0] for p in parts) == out[29][0], "delay accounting"
    )
    return {
        str(k): {"shift_fs": v, "sample_range_fs": [lo, hi], "single": single}
        for k, (v, lo, hi, single) in out.items()
    }


def evaluate(coarse, fine, threshold, *, stable=False, segment=False):
    """Pass only a strict inequality with the registered rounding allowance."""
    a, b = coarse["shift_fs"], fine["shift_fs"]
    change = abs(b - a)
    allowance = 2 * change + (10 if segment else 5)
    low, high = b - allowance, b + allowance
    if not (coarse["single"] and fine["single"]):
        grade = "multiple_crossings"
    elif stable:
        grade = (
            "pass"
            if abs(b) + allowance < threshold
            else "miss"
            if abs(b) - allowance >= threshold
            else "unresolved"
        )
    elif a < 0 and b < 0 and high < -threshold:
        grade = "pass"
    elif low >= -threshold:
        grade = "miss"
    else:
        grade = "unresolved"
    return {
        "decision": grade,
        "limit_fs": threshold,
        "refinement_fs": change,
        "allowance_fs": allowance,
    }


def reader(waves, group, name):
    paired = {}
    for grid in ("coarse", "fine"):
        low, high = [waves[f"side-{group}-{name}-{bit}-{grid}"] for bit in (0, 1)]
        paired[grid] = differences(low, high)
    tests = {}
    expected = {"29": 0} if group in UNSEEN else {"29": 5000, "B1": 1000, "B1_Y": 5000}
    for metric, t in expected.items():
        tests[metric] = evaluate(
            paired["coarse"][metric],
            paired["fine"][metric],
            t,
            stable=metric == "B1",
            segment=metric == "B1_Y",
        )
    return {"changes": paired, "tests": tests}


def audit_group(group, record):
    require(group in f.JOBS and record["set"] == group, "wrong condition")
    obs = record["observations"]
    names = sorted({v["class"] for v in f.entries(group).values()})
    readings = {name: reader(obs, group, name) for name in names}
    require(len(readings) == 2 and len(obs) == 8, "incomplete group")
    return {
        "cases": readings,
        "source": digest(formatted(record)),
        "rows": sum(i["summary"]["rows"] for i in obs.values()),
        "fallback": sum(bool(i["solver_messages"]) for i in obs.values()),
    }


def comparison(known, observed):
    return {
        "identical_samples": known["printed_sha256"] == observed["printed_sha256"],
        "same_row_count": known["summary"]["rows"] == observed["summary"]["rows"],
        "same_recovery": known["solver_messages"] == observed["solver_messages"],
        "delay_shift_fs": {
            k: r["last_delay_fs"] - known["summary"]["endpoints"][k]["last_delay_fs"]
            for k, r in observed["summary"]["endpoints"].items()
        },
    }


def error_forecast(rows):
    # A negative error predicts an earlier crossing than the paired observation.
    forecast = f.load()["predictions"]
    scored = {}
    totals = {model: [] for model in ("constant", "prior", "liberty")}
    for group in UNSEEN:
        view = f.JOBS[group]
        for k in ("31", "32"):
            data = rows[group]["cases"][k]["changes"]["fine"]["29"]
            actual = data["shift_fs"]
            signed = {}
            for key, prediction in forecast[view]["delta_fs"].items():
                if prediction is None:
                    signed[key] = None
                else:
                    err = prediction - actual
                    signed[key] = {
                        "predicted_fs": prediction,
                        "signed_error_fs": err,
                        "absolute_error_fs": abs(err),
                    }
                    totals[key].append(Fraction(str(abs(err))))
            scored[view + "-" + k] = {
                "observed_fs": actual,
                "single": data["single"],
                "errors": signed,
            }
    require(len(scored) == 6, "planned tests")
    summary = {}
    for key, items in totals.items():
        avg = sum(items, Fraction(0)) / len(items) if items else None
        summary[key] = {
            "covered": len(items),
            "mean_absolute_error_fs": str(avg) if avg is not None else None,
        }
    return {"pairs": scored, "predictors": summary}


def score(records):
    require(set(records) == set(f.JOBS), "missing condition")
    parents = f.parent()
    control = {}
    matched = {}
    for (name, grid), parent in parents.items():
        level = (f.DIAG[name] >> 29 & 1) ^ 1
        natural = records["natural"]["observations"][
            f"side-natural-{name}-{level}-{grid}"
        ]
        forced = records["clamp"]["observations"][f"side-clamp-{name}-{level}-{grid}"]
        control[f"{name}-{grid}"] = comparison(parent, natural)
        matched[f"{name}-{grid}"] = comparison(natural, forced)
    combined = {group: audit_group(group, rec) for group, rec in records.items()}
    background = {}
    for group in ("natural", "clamp"):
        group_data = combined[group]["cases"]
        background[group] = {}
        for key in group_data["byte"]["changes"]["fine"]:
            x, y = [
                group_data[layout]["changes"]["fine"][key]["shift_fs"]
                for layout in ("byte", "modular")
            ]
            background[group][key] = y - x
    return {
        "schema": "sv-conditional-contrast-1",
        **evidence.FLAGS,
        "registration": f.LOCK,
        "groups": combined,
        "instrumentation": control,
        "same_level_clamp": matched,
        "modular_minus_byte_effect_fs": background,
        "prospective": error_forecast(combined),
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    args = cli.parse_args()
    doc = score({k: followup.read(k, raw=args.raw, fetch=args.fetch) for k in f.JOBS})
    if args.record:
        with REPORT.open("xb") as out:
            out.write(formatted(doc))
    require(REPORT.read_bytes() == formatted(doc), "different comparisons")
    for group, row in doc["groups"].items():
        for name, entry in row["cases"].items():
            print(
                group,
                name,
                "shift fs",
                {
                    k: entry["changes"]["fine"][k]["shift_fs"]
                    for k in ("B1", "B1_Y", "wire_Y", "nor", "wire_D", "29")
                },
                {k: t["decision"] for k, t in entry["tests"].items()},
            )
    print(doc["prospective"]["predictors"])
    print("One simulated endpoint. HOLD", digest(formatted(doc)))


if __name__ == "__main__":
    main()
