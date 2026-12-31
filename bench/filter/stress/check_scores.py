"""Check the live study's table reductions, baselines and uncertainty limits."""

import sys
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import check_decisions as j
import check_graph as g
import read_queue as rq

P = F(1, 100)
POLICY = {"lo": "4/5", "hi": "6/5", "excess": "0", "local": "1/100"}
check = j.check
RULES = {"adaptive", "nominal", "scalar", "enumerate", "declared", "lut", "depth"}


def result(menu):
    return rq.next_step(menu, j.MAIN, P, F(0))


def first_nominal(values):
    return max((a + b for paths in values.values() for a, b in paths), default=0)


def requested(menu, rule, metrics):
    pending = [m for m, v in menu.items() if not all(v.values())]
    if rule == "enumerate":
        return None if not pending else rq.unreported(menu, pending[0])
    if rule == "scalar":
        minimum = min(first_nominal(row) for row in menu.values())
        if any(
            all(row.values()) and first_nominal(row) == minimum for row in menu.values()
        ):
            return None
    else:
        status, _, step, live = result(menu)
        if status != "continue":
            return None
        if rule == "adaptive":
            return step
    if rule in {"nominal", "scalar"}:
        design = min(pending, key=lambda m: first_nominal(menu[m]))
    else:
        complete = [m for m in live if all(menu[m].values())]
        needed = set(live)
        for name in pending:
            seen = j.flat(menu[name])
            for m in complete:
                if not seen or j.ratio(j.flat(menu[m]), seen, j.MAIN, P) > 1:
                    needed.add(name)
        preference = (
            pending
            if rule == "declared"
            else sorted(pending, key=lambda m: metrics[m][rule])
        )
        design = next((m for m in preference if m in needed), preference[0])
    return rq.unreported(menu, design)


def challenge(rule, item, table, metrics):
    menu = {m: {s: [] for s in rq.SEEDS} for m in rq.LABELS}
    for pair in item["queries"]:
        check(requested(menu, rule, metrics) == pair, "control ordered a different job")
        m, s = pair
        check(not menu[m][s], "repeated control")
        menu[m][s] = table[m][s]
    check(requested(menu, rule, metrics) is None, "early stop")
    check(item["jobs"] == len(item["queries"]), "control job count")
    if rule == "scalar":
        costs = {k: first_nominal(v) for k, v in menu.items()}
        answer = next(
            m
            for m, v in menu.items()
            if all(v.values()) and costs[m] == min(costs.values())
        )
        status = "certified"
    else:
        status, answer, _, _ = result(menu)
    check(item["choice"] == answer and item["decision"] == status, "wrong verdict")
    preference = item["queries"][0][0] if rule != "enumerate" else None
    check(item["preference"] == preference, "opening preference")
    for m, k in [(preference, "first_excess"), (answer, "full_excess")]:
        if m:
            worst = max(
                j.ratio(j.flat(table[m]), j.flat(v), j.MAIN, P)
                for n, v in table.items()
                if n != m
            )
            check(F(item[k]) == max(worst - 1, 0), "different loss")
        else:
            check(item[k] is None, "no fixed choice")


def main():
    queue = j.load(ROOT / "queue.json")
    doc = j.load(ROOT / "live-results.json")
    charts = j.load(ROOT / "live-paths.json")
    check(doc["jobs"] == 120 and doc["measurements"] == 0, "reported evidence")
    check(
        doc["selection"] == "9573e85c7542fd2cb89b7335fce0c831fedd31d2",
        "registered revision",
    )
    first, last = [
        g.read(q + ".json.z", j.load(ROOT / (q + ".json"))["sha256"])
        for q in ("first", "rest")
    ]
    check(
        set(first)
        == set(last)
        == set(queue["plans"])
        == {k + "-" + p for k, items in doc["groups"].items() for p in items},
        "keys",
    )
    check(
        set(charts) == set(doc["groups"])
        and all(set(charts[k]) == set(doc["groups"][k]) for k in charts),
        "chart set",
    )
    count = 0
    for tag in first:
        k, _, p = tag.partition("-")
        raw = charts[k][p]
        item = doc["groups"][k][p]
        inputs = queue[k][p]
        variants = inputs if k == "reserve" else inputs["designs"]
        check(
            item["metrics"]
            == {
                m: {j: variants[m]["metrics"][j] for j in ("lut", "depth")}
                for m in rq.LABELS
            },
            "features",
        )
        check(
            set(raw) == set(rq.LABELS)
            and all(set(line) == set(rq.SEEDS) for line in raw.values()),
            "table shape",
        )
        for original, source in [(True, first), (False, last)]:
            for job in source[tag]["jobs"]:
                m = job["request"]["design"]
                s = str(job["request"]["seed"])
                check(
                    raw[m][s]
                    == {
                        "initial": original,
                        "nominal": job["nominal"],
                        "period": job["period"],
                        "segments": job["lines"],
                    },
                    "altered graph",
                )
        known = {
            m: {
                s: (raw[m][s]["segments"] if raw[m][s]["initial"] else [])
                for s in rq.SEEDS
            }
            for m in rq.LABELS
        }
        full = {m: {s: raw[m][s]["segments"] for s in rq.SEEDS} for m in rq.LABELS}
        rq.terminal(known, item["initial"], POLICY)
        rq.terminal(full, item["complete"], POLICY)
        check(
            item["initial"] == first[tag]["summary"]["outcome"]
            and item["complete"] == last[tag]["summary"]["outcome"],
            "outcome summary",
        )
        check(
            item["period_ps"] == {m: first_nominal(v) for m, v in full.items()},
            "nominal periods",
        )
        check(item["minimax"] == item["complete"]["bounds"]["choice"], "fallback")
        check(
            item["initial"]["status"] == item["complete"]["status"], "changed decision"
        )
        for n in full:
            j.radius(full, n, j.MAIN, F(0), item["radii"][n])
        check(set(item["controls"]) == RULES, "control count")
        for rule, summary in item["controls"].items():
            challenge(rule, summary, full, item["metrics"])
            count += 1
        check(
            item["controls"]["adaptive"]["queries"]
            == [q["query"] for q in first[tag]["summary"]["trace"]],
            "adaptive history",
        )
        check(
            item["nominal_certified"]
            == (F(item["controls"]["scalar"]["full_excess"]) == 0),
            "nominal classification",
        )
        floor = 6 if item["initial"]["choice"] else 8
        check(
            item["proof_floor"]
            == item["historical_minimum"]
            == item["complete"]["proof"]["jobs"]
            == floor,
            "minimum proof",
        )
        check(item["above_floor"] == len(first[tag]["jobs"]) - floor, "gap")
    print(
        "Independently replayed",
        count,
        "control and scalar comparisons, checked both stages and every radius.",
    )


if __name__ == "__main__":
    main()
