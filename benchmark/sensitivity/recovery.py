"""Test the post-timeout bounds on the separately recovered simulated route."""

import argparse
import csv
import io
import json
from fractions import Fraction

from . import envelope as box
from . import panel as p
from . import study
from . import timeout as original
from .envelope import require

HERE = p.SECOND / "blue" / "repeat"
REPORT = "f37c1696618df99aed6db81308b6fe594dafe54895fec7812a8fcb47215b0ef7"
REPEAT = "f6a6a1f733c457e760c7603a448add0ebe769defe399077a61054f55e3102a71"
PARTIAL = "d583365a2fb1d1841e882257d0efeb4c53216300a91e1119b50c57f3327ed31c"
RESULT = p.HERE / "recovery.json"
# Every issued alternative to Signed including the fixed conventional fallback.
PARTNERS = (
    "conventional",
    "direct",
    "binary",
    "skew",
    "shared",
    "joint",
    "analytic",
    "learned",
    "digits",
)


def compare_tables(source, followup, observed):
    before, after = [
        list(csv.DictReader(io.StringIO(s.decode("utf-8")))) for s in (source, followup)
    ]
    require(len(before) == len(after) == 792, "panel count")
    changed = []
    for a, b in zip(before, after, strict=True):
        require(
            set(a) == set(b) | {"right_failure"} and "right_failure" not in b,
            "unexpected schema",
        )
        differences = {k for k in b if a[k] != b[k]}
        if not differences:
            require(not a["right_failure"], "missing repeat")
            continue
        name = (b["task"], b["method"])
        changed.append(name)
        require(
            json.loads(a["right_failure"])["missing"] is True
            and not a["right"]
            and all(
                k == "target" or k == "right" or k.startswith("right_")
                for k in differences
            )
            and name == (observed["task"], observed["method"])
            and all(b[k] == observed[k] for k in ("rtl", "mapped")),
            "nonlocal replacement",
        )
        q = observed["right"]
        require(
            q["eligible"] is True
            and q["antenna"] == q["drc"] == 0
            and all(
                int(b["right_" + c]) == q["views"][c]["period_fs"]
                for c in ("ff", "tt", "ss")
            )
            and b["right_issues"] == "[]"
            and b["right"] == b["right_tt"],
            "unverified side",
        )
    require(changed == [(original.CASE, original.METHOD)], "wrong repair")


def recover_labels(rows, programs):
    labels = p.choices(rows, programs)
    fall = next(k for k in p.ORDER if rows[k]["rtl"] != rows["signed"]["rtl"])
    for partner in PARTNERS:
        candidate = p.ORDER[0] if partner == "conventional" else partner
        alias = rows[candidate]["rtl"] == rows["signed"]["rtl"]
        second = fall if alias else candidate
        require(
            programs[partner] == {"second": second, "fallback": alias}, "assignment"
        )
        winner = (
            second
            if int(rows[second]["mapped_fs"]) < int(rows["signed"]["mapped_fs"])
            else "signed"
        )
        require(labels.setdefault("pair_" + partner, winner) == winner, "selection")
    return labels


def regenerate():
    _, _, picks, _ = original.load()
    previous = p.load(original.ANSWER, PARTIAL)
    record = p.load(HERE / "sensitivity.json", REPORT)
    followup = p.load(HERE / "repeat.json", REPEAT)
    require(
        record["original"] == followup["original"] == original.OBSERVED
        and record["original_csv"] == original.TABLE
        and record["original_complete"] == 87
        and record["approved"]
        is record["physical"]
        is followup["approved"]
        is followup["physical"]
        is False
        and record["plan"]
        == followup["plan"]
        == p.hashed(p.SECOND.parent / "repeat.md")
        and record["deadline_seconds"] == followup["deadline_seconds"] == 2400
        and record["rerouted"] == p.hashed(HERE / "budget-blue-repair.json")
        and previous["full_contrast_withheld"] is True,
        "unaligned trials",
    )
    data = HERE / "complete.csv"
    require(p.hashed(data) == record["csv"], "table drift")
    compare_tables(
        (p.SECOND / "outcomes.csv").read_bytes(), data.read_bytes(), followup["row"]
    )
    ledger = p.load(p.SECOND / "programs.json", study.ISSUED)
    tasks = sorted(ledger["programs"])
    panels = p.recover(data.read_bytes(), tasks, ledger["programs"])
    labels = {t: recover_labels(q, ledger["strategies"][t]) for t, q in panels.items()}
    outcome = record["results"]
    require(
        len(outcome["tasks"]) == outcome["complete"] == 88
        and set(tasks) == {q["task"] for q in outcome["tasks"]},
        "population",
    )
    for q in outcome["tasks"]:
        t = q["task"]
        require(
            q["complete"]
            and all(labels[t][k] == v for k, v in picks[t].items())
            and all(q["decisions"][k]["selected"] == v for k, v in labels[t].items()),
            "changed choice",
        )
    return previous, panels, labels, outcome


def matched(actual, proposal):
    for k in (
        "tasks",
        "filtered_graph_choices",
        "distinct_decisions",
        "original_mean_pp",
        "first_ambiguous_ppm",
    ):
        require(actual[k] == proposal[k], "completion disagrees at " + k)
    for a, b in zip(actual["probes"], proposal["probes"], strict=True):
        # The known ninth graph needs its own perturbation bit in the follow-up.
        # Its earlier, algebraically eliminated cost has no such bit.
        require(
            {k: v for k, v in a.items() if k != "high_masks"}
            == {k: v for k, v in b.items() if k != "high_masks"},
            "incompatible endpoint or sparse change",
        )


def compute(audit=False):
    previous, panels, labels, outcome = regenerate()
    scores = {}
    for name in PARTNERS:
        method = "pair_" + name
        trials = []
        for task, group in panels.items():
            oracle = min(int(row["target"]) for row in group.values())
            trials.append(
                Fraction(int(group[labels[task][method]]["target"]) - oracle, oracle)
            )
        scores[method] = sum(trials) * 100 / len(panels)
        require(
            abs(float(scores[method]) - outcome["policies"][method]["mean_regret_pct"])
            < 1e-12,
            "mean",
        )
    # A descriptive ranking on a fixed, already inspected frame. This is a
    # union over the other policies, not a test on a prospective selection.
    ranked = sorted(scores, key=lambda name: (scores[name], name))
    best = ranked[0]
    contrasts = list(p.PAIRS) + [(best, k) for k in ranked[1:]]
    detail, trials = p.design(panels, labels, contrasts)
    require(detail["units"] == previous["frame"], "alias counts")
    certificate = {}
    transitions = {}
    corners = 0
    for pair in contrasts:
        key = p.key(*pair)
        values = box.contrast(trials[key])
        if pair in p.PAIRS:
            ref = previous["every_positive_completion_if_eligible"]["contrasts"][key]
            matched(values, ref)
            require(
                abs(
                    values["original_mean_pp"]
                    - outcome["contrasts"][key]["full_mean_delta_pp"]
                )
                < 1e-12,
                "reported effect",
            )
        else:
            require(
                values["original_mean_pp"] == float(scores[best] - scores[pair[1]])
                and values["original_mean_pp"] < 0,
                "ambiguous empirical winner",
            )
            transitions[pair[1]] = values["first_ambiguous_ppm"]
        if audit:
            from .vertices import verify

            corners += verify(panels, labels, key, values)
        certificate[key] = values
    first = min(t for t in transitions.values() if t is not None)
    if audit:
        print("corner evaluations", corners)
    return {
        "evidence": "separate_timeout_recovery_simulated_costs",
        "approved": False,
        "physical": False,
        "first_trial_withheld": True,
        "original": original.OBSERVED,
        "recovered": REPORT,
        "original_bounds": PARTIAL,
        "frame": detail["units"],
        "representatives": detail["representatives"],
        "witnesses": certificate,
        "post_hoc_equal_budget": {
            "rank": ranked,
            "mean_pp": {k: float(v) for k, v in scores.items()},
            "first_possible_tie_ppm": first,
            "challengers": sorted(k for k, t in transitions.items() if t == first),
            "by_policy_ppm": transitions,
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vertices", action="store_true")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    report = compute(args.write or args.vertices)
    data = (
        json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n"
    ).encode()
    if args.write:
        with RESULT.open("xb") as f:
            f.write(data)
    require(RESULT.read_bytes() == data, "changed recovery analysis")
    print("All four prior envelopes matched with every endpoint and task count.")
    print(report["post_hoc_equal_budget"])
