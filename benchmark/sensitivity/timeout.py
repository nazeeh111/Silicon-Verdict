"""Post-timeout partial identification. Never completes a missing timing cell."""

import argparse
import csv
import io
import json
import re
from fractions import Fraction

from . import envelope as box
from . import panel as p
from . import study
from .envelope import require

SUPPLEMENT = "c5647a6c12dea08d5263c7e3602117045ac85084dd78334a2dd0e3610055611e"
OBSERVED = "4de1966cf14589939a4b722d20b6045cf272b5c220dc39fb1c4b07ef5ebda245"
TABLE = "282a13e10e9108b0f16eec7aa813b03142cc786a2813d004c8924d2b5ab6dbc8"
CASE, METHOD = "k33x49", "digits"
ANSWER = p.HERE / "partial.json"


def split(raw, roster, issued):
    """Partition at the one disclosed task, retaining all nine candidates there."""
    try:
        p.recover(raw, sorted(roster), issued)
    except ValueError as exc:
        require(str(exc) == "unqualified orientation", "unexpected panel failure")
    else:
        raise ValueError("panel did not withhold")

    rows = csv.DictReader(io.StringIO(raw.decode("utf-8")))
    body = io.StringIO()
    writer = csv.DictWriter(body, fieldnames=rows.fieldnames)
    writer.writeheader()
    case = {}
    for row in rows:
        if row["task"] != CASE:
            writer.writerow(row)
            continue
        m = row["method"]
        require(
            m in p.METHODS
            and m not in case
            and None not in row
            and None not in row.values()
            and row["rtl"] == issued[CASE][m]["source"]
            and all(re.fullmatch("[a-f0-9]{64}", row[k]) for k in ("rtl", "mapped"))
            and int(row["mapped_fs"]) > 0,
            "unexpected label or source",
        )
        case[m] = row
    require(set(case) == set(p.METHODS), "partial task labels")
    population = roster - {CASE}
    panels = p.recover(
        body.getvalue().encode(), sorted(population), {t: issued[t] for t in population}
    )
    return panels, case


def inspect(case):
    aliases = {}
    for m, row in case.items():
        signature = tuple(row[k] for k in ("mapped", "mapped_fs", "left", "right"))
        for k in ("rtl", "mapped"):
            require(
                aliases.setdefault((k, row[k]), signature) == signature,
                "aliased missing or inconsistent outcome",
            )
        require(
            row["left_issues"] == "[]"
            and row["left_tt"] == row["left"]
            and int(row["left"]) > 0,
            "invalid left period",
        )
        if m != METHOD:
            require(
                row["right_issues"] == "[]"
                and not row["right_failure"]
                and row["right_tt"] == row["right"]
                and int(row["right"]) > 0
                and int(row["target"]) == max(int(row["left"]), int(row["right"])),
                "additional loss",
            )
            continue
        failure = json.loads(row["right_failure"])
        require(
            not row["target"]
            and not row["right"]
            and all(
                not v
                for k, v in row.items()
                if k.startswith("right_") and k not in ("right_issues", "right_failure")
            )
            and row["right_issues"] == '["failed"]'
            and failure["missing"] is True
            and "subprocess.TimeoutExpired" in failure["reason"]
            and "openroad" in failure["reason"]
            and "timed out after 600" in failure["reason"],
            "different failure",
        )


def load():
    require(
        p.hashed(p.HERE / "plan.md") == p.PLAN
        and p.hashed(p.HERE / "timeout.md") == SUPPLEMENT,
        "protocol drift",
    )
    frame = p.load(p.FIRST / "frame.json", p.FRAME)
    remaining = set(frame["eligibility"]) - set(frame["sample"] + frame["stress"])
    observed = p.load(p.SECOND / "holdout.json", OBSERVED)
    ledger = p.load(p.SECOND / "programs.json", study.ISSUED)
    prior = p.load(p.SECOND / "conventional.json", p.PRIOR)
    source = p.SECOND / "outcomes.csv"
    res = observed["results"]
    require(
        len(remaining) == res["n"] == len(res["tasks"]) == 88
        and res["complete"] == 87
        and observed["physical"] is observed["approved"] is False
        and observed["programs"] == study.ISSUED
        and observed["protocol"] == ledger["protocol"]
        and observed["aliases"]["blue"]["unobserved"] == [[CASE, METHOD, "right"]]
        and observed["aliases"]["amber"]["unobserved"] == []
        and tuple(prior["priority"]) == p.ORDER
        and tuple(ledger["method_order"]) == p.METHODS
        and p.hashed(source) == observed["csv"] == TABLE,
        "panel drift",
    )
    panels, case = split(source.read_bytes(), remaining, ledger["programs"])
    inspect(case)
    choices = {}
    for entry in res["tasks"]:
        name = entry["task"]
        require(
            name in remaining
            and name not in choices
            and entry["complete"] == (name != CASE),
            "assignment drift",
        )
        rows = case if name == CASE else panels[name]
        labels = p.choices(rows, ledger["strategies"][name])
        for rule, m in labels.items():
            d = entry["decisions"][rule]
            require(
                m == d["selected"]
                and d["rtl"] == rows[m]["rtl"]
                and d["target_fs"]
                == (int(rows[m]["target"]) if rows[m]["target"] else None),
                "decision drift",
            )
        choices[name] = labels
    require(
        set(res["contrasts"]) == {p.key(*pair) for pair in p.PAIRS}
        and all(v["full_mean_delta_pp"] is None for v in res["contrasts"].values()),
        "unwithheld score",
    )
    return panels, case, choices, res["contrasts"]


def certificate(case, decisions):
    """Cost max(left, right) is bounded below by the observed left alone."""
    require(
        all(decisions[rule] != METHOD for pair in p.PAIRS for rule in pair),
        "unknown selected",
    )
    ids = {k: case[m]["mapped"] for k, m in decisions.items()}
    equal = [p.key(a, b) for a, b in p.PAIRS if ids[a] == ids[b]]
    require(
        equal == [p.key(*pair) for pair in p.PAIRS[:2]]
        and decisions["pair_conventional"] == decisions["pair_learned"] == "signed",
        "shared graph choices",
    )
    best = min(
        (m for m in p.METHODS if m != METHOD), key=lambda m: int(case[m]["target"])
    )
    bound, observed = int(case[METHOD]["left"]), int(case[best]["target"])
    require(bound > observed > 0, "no strict dominance")
    e = Fraction(bound - observed, bound + observed)
    limit = int(e * box.PPM)

    # The smallest possible gap between the unobserved cost and the best
    # known one is attained when 0 < right <= left and all other costs rise.
    def gap(r):
        return bound * (box.PPM - r) - observed * (box.PPM + r)

    require(gap(limit) >= 0 > gap(limit + 1), "invalid bound")
    return {
        "task": CASE,
        "missing": [METHOD, "right"],
        "observed_left_fs": bound,
        "best_observed": best,
        "best_observed_fs": observed,
        "decisions": {k: decisions[k] for pair in p.PAIRS for k in pair},
        "zero_for_every_completion": equal,
        "radius": box.rational(e),
        "last_safe_ppm": limit,
        "gap_fs_times_million": [gap(limit), gap(limit + 1)],
        "first_unsafe_witness": "0 < right <= left; digits low, all observed graphs high",
    }


def compute(panels, case, decisions, recorded, audit=False):
    proof = certificate(case, decisions[CASE])
    detail, trials = p.design(panels, decisions, p.PAIRS)
    report = {
        "evidence": "post_timeout_sensitivity_of_simulated_layout_costs",
        "physical": False,
        "approved": False,
        "full_contrast_withheld": True,
        "original_protocol": p.PLAN,
        "supplement": SUPPLEMENT,
        "input": OBSERVED,
        "table": TABLE,
        "ledger": study.ISSUED,
        "proof": proof,
        "unresolved": 1,
        "frame": {
            level: detail["units"][level]
            + (
                len(case)
                if level == "label"
                else len({row[level] for row in case.values()})
            )
            for level in ("label", "rtl", "mapped")
        },
        "observed_tasks": {**detail, "contrasts": {}},
        "every_positive_completion_if_eligible": {"contrasts": {}},
    }
    known = {}
    for label in p.METHODS:
        if label != METHOD:
            known.setdefault(case[label]["mapped"], label)
    extended = report["every_positive_completion_if_eligible"]
    extended["representatives"] = {
        **detail["representatives"],
        CASE: list(known.values()),
    }
    for a, b in p.PAIRS:
        key = p.key(a, b)
        rows = trials[key]
        base = box.contrast(rows)
        ref = recorded[key]["complete_cases"]
        require(
            rows.keys() == ref["values_pp"].keys()
            and abs(base["original_mean_pp"] - ref["mean_delta_pp"]) < 1e-12
            and all(
                abs(float(box.upper(t, 0).delta) - ref["values_pp"][k]) < 1e-11
                for k, t in rows.items()
            ),
            "complete task scores",
        )
        report["observed_tasks"]["contrasts"][key] = base
        x, y = (list(known).index(case[decisions[CASE][k]]["mapped"]) for k in (a, b))
        extra = box.Trial(tuple(int(case[m]["target"]) for m in known.values()), x, y)
        full = box.contrast({**rows, CASE: extra})
        require(
            x == y or all(v["ppm"] <= proof["last_safe_ppm"] for v in full["probes"]),
            "unproved radius",
        )
        extended["contrasts"][key] = full
    if audit:
        from .audit_timeout import verify

        count = verify(report, panels, case, decisions)
        print("independently enumerated", count, "corners")
    return report


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    cli.add_argument("--vertices", action="store_true")
    args = cli.parse_args()
    report = compute(*load(), audit=args.write or args.vertices)
    data = (
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"
    ).encode()
    if args.write:
        with ANSWER.open("xb") as f:
            f.write(data)
    require(data == ANSWER.read_bytes(), "changed partial identification")
    print("Full trial WITHHELD. Post hoc only.", report["frame"], report["proof"])
    for name in ("observed_tasks", "every_positive_completion_if_eligible"):
        for key, c in report[name]["contrasts"].items():
            print(
                name,
                key,
                c["original_mean_pp"],
                c["first_ambiguous_ppm"],
                [
                    (v["ppm"], v["fewest_tasks"], v["mean_pp"])
                    for v in c["probes"]
                    if v["ppm"] in (10000, 20000, 50000, c["first_ambiguous_ppm"])
                ],
            )


if __name__ == "__main__":
    main()
