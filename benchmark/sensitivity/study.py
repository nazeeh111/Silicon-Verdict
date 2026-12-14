"""Recover decisions, bound mean regret changes, and replay stored witnesses."""

import argparse
import json

from . import envelope as box
from . import panel as p
from .envelope import require

ISSUED = "bcdd00c31d8fe5251d4dded85c24499d76481c0458496efa4fe64b3dd4f17de5"
HOLDOUT = None


def groups(new=False):
    require(p.hashed(p.HERE / "plan.md") == p.PLAN, "protocol drift")
    frame = p.load(p.FIRST / "frame.json", p.FRAME)
    sample, stress = frame["sample"], frame["stress"]
    require(
        len(sample) == 24 and len(stress) == 8 and len(set(sample + stress)) == 32,
        "old cohorts",
    )
    if new:
        require(HOLDOUT, "follow-up outcome not yet bound")
        report = p.load(p.SECOND / "holdout.json", HOLDOUT)
        data = p.SECOND / "outcomes.csv"
        prior = p.load(p.SECOND / "conventional.json", p.PRIOR)
        require(report["programs"] == ISSUED, "different assigned programs")
        ledger = p.load(p.SECOND / "programs.json", ISSUED)
        require(
            tuple(prior["priority"]) == p.ORDER
            and tuple(ledger["method_order"]) == p.METHODS
            and p.hashed(data) == report["csv"],
            "changed choices or table",
        )
        roster = set(frame["eligibility"]) - set(sample + stress)
        require(len(roster) == 88, "remaining population")
        panels = p.recover(data.read_bytes(), sorted(roster), ledger["programs"])
        outcomes = report["results"]
        require(outcomes["complete"] == len(outcomes["tasks"]) == 88, "partial holdout")
        issued = {
            r["task"]: {k: v["selected"] for k, v in r["decisions"].items()}
            for r in outcomes["tasks"]
        }
        require(issued.keys() == roster, "outcome roster")
        labels = {t: p.choices(q, ledger["strategies"][t]) for t, q in panels.items()}
        means = {k: v["full_mean_delta_pp"] for k, v in outcomes["contrasts"].items()}
        yield "holdout", panels, labels, issued, means
    else:
        report = p.load(p.FIRST / "observed.json", p.DEVELOPMENT)
        ledger = p.load(p.FIRST / "issued.json", report["inputs"]["issued.json"])
        data = p.FIRST / "outcomes.csv"
        require(
            p.hashed(data) == report["outputs"]["outcomes.csv"], "development table"
        )
        panels = p.recover(data.read_bytes(), sample + stress, ledger["programs"])
        for name in ("sample", "stress"):
            results = report["groups"][name]
            wanted = set(frame[name])
            issued = {t: r["pick"] for t, r in results["per_task"].items()}
            group = {t: panels[t] for t in sorted(wanted)}
            require(
                issued.keys() == wanted
                and all(
                    r["cohort"] == name for q in group.values() for r in q.values()
                ),
                "cohort",
            )
            labels = {t: p.choices(q) for t, q in group.items()}
            means = {
                p.key("learned", k): row["full_mean_pp"]
                for k, row in results["learned_minus"].items()
            }
            yield name, group, labels, issued, means


def replay(new=False, audit=False):
    published = {
        "protocol": p.PLAN,
        "input": HOLDOUT if new else p.DEVELOPMENT,
        "evidence": "hypothetical_sensitivity_simulated_layout_costs",
        "physical": False,
        "approved": False,
        "groups": {},
    }
    for name, panels, labels, issued, means in groups(new):
        require(
            all(
                all(issued[t][k] == v for k, v in row.items())
                for t, row in labels.items()
            ),
            "prior decisions differ",
        )
        contrasts = p.PAIRS if new else p.PAIRS[1:]
        detail, trials = p.design(panels, labels, contrasts)
        details = {k: box.contrast(table) for k, table in trials.items()}
        require(
            means.keys() == details.keys()
            and all(
                abs(means[k] - v["original_mean_pp"]) < 1e-12
                for k, v in details.items()
            ),
            "prior sign or score drift",
        )
        if audit:
            from .vertices import verify

            for k, series in details.items():
                count = verify(panels, labels, k, series)
                print(name, k, "corners", count)
        published["groups"][name] = {**detail, "contrasts": details}
    return published


def store(new=False, write=False, audit=False):
    path = p.HERE / ("holdout.json" if new else "development.json")
    result = replay(new, audit or write)
    content = (
        json.dumps(result, sort_keys=True, indent=2, allow_nan=False) + "\n"
    ).encode()
    if write:
        with path.open("xb") as f:
            f.write(content)
    require(path.read_bytes() == content, "altered sensitivity records")
    for name, r in result["groups"].items():
        print(name, r["units"])
        for k, v in r["contrasts"].items():
            print(
                k,
                r["changes"][k],
                v["original_mean_pp"],
                "pp,",
                v["first_ambiguous_ppm"],
                "ppm",
            )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--holdout", action="store_true")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--vertices", action="store_true")
    a = ap.parse_args()
    store(a.holdout, a.write, a.vertices)
