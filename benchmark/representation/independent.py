"""Second arithmetic implementation, independent of the generators and scoring code.

Only the Python standard library and the retained public data tables are used.
Run recovery.py --raw separately to regenerate the diagnostic tables.
"""

import argparse
import csv
import hashlib
import json
import random
from collections import Counter
from fractions import Fraction
from itertools import combinations, product
from math import lcm
from pathlib import Path
from statistics import median

HOME = Path(__file__).resolve().parent
DATA = HOME / "records"
REPAIRED = DATA / "recovered"
FAILURE_PIN = "157865a9c1fe7b2741531e1b4b5521c656cf1ae0dd0cf5019d34f47a12bd95b0"
BEFORE = "40710615b02615c03d79d0ec41f90814c8300d9a2a7cacabff5fb8046becbb77"
M = ("signed", "split", "direct", "binary", "fold")
V = ("base", "names", "order", "both")
LR = ("left", "right")
C = ("tt", "ff", "ss")
STAGES = [a + "-" + b for a, b in product(V, LR)]
ASSIGNED = {
    "map": 49788563171,
    "base-left": 49794666446,
    "base-right": 49794683579,
    "names-left": 49794700824,
    "names-right": 49794712682,
    "order-left": 49794726971,
    "order-right": 49794741762,
    "both-left": 49794753382,
    "both-right": 49794769028,
}
SOURCE = "7773158ebb6175831e3c70b77dbe7e28940771cb"


def check(condition, label):
    if not condition:
        raise ValueError("independent check: " + label)


def sha(content):
    return hashlib.sha256(content).hexdigest()


def filehash(path):
    return sha(path.read_bytes())


def data(name):
    return json.loads((DATA / (name + ".json")).read_bytes())


def dot(u, v):
    return sum(x * y for x, y in zip(u, v, strict=True))


def derive(code, period, bad, task):
    # Independently recover the two coefficients modulo 256 as the list is read.
    basis = [(1, 0), (0, 1)]
    depth = [0, 0]
    consumers = Counter()
    for opcode, a, b in code:
        x, y = basis[a]
        parents = [a]
        if opcode in ("+", "-"):
            parents.append(b)
            sign = 1 if opcode == "+" else -1
            x += sign * basis[b][0]
            y += sign * basis[b][1]
        else:
            check(opcode in ("*", "<<"), "operation type")
            mult = b if opcode == "*" else (1 << b)
            x *= mult
            y *= mult
        basis.append((x % 256, y % 256))
        depth.append(max(depth[v] for v in parents) + (opcode != "<<"))
        consumers.update(n for n in parents if n >= 2)
    check(f"k{basis[-1][0]}x{basis[-1][1]}" == task, "wrong arithmetic")
    counter = Counter(q[0] for q in code)
    vector = [
        period,
        min(bad, 12),
        counter["+"],
        counter["-"],
        counter["*"],
        counter["<<"],
        max(depth),
        max(consumers.values(), default=0),
    ]
    return [
        Fraction(num, den)
        for num, den in zip(vector, (1000000, 4, 8, 4, 2, 8, 8, 4), strict=True)
    ]


def regression(book):
    beta = [Fraction(x) for x in book["beta_fs"]]
    # With four training rows per function, multiplying the normal equations
    # by four gives a ridge term of 16 and six uncentred pair differences.
    error = [16 * b for b in beta]
    seen = set()
    for study in ["gain", "split"]:
        src = HOME.parent / study / "records"
        for name, h in zip(
            ("programs.json", "costs.csv"), book["training"][study], strict=True
        ):
            check(filehash(src / name) == h, "changed historical response")
        table = json.loads((src / "programs.json").read_bytes())["programs"]
        with (src / "costs.csv").open(newline="") as stream:
            entries = list(csv.DictReader(stream))
        costs = {(r["task"], r["method"]): r for r in entries}
        check(len(costs) == len(entries) == 9 * len(table), "prior membership")
        for t in table:
            check(t not in seen and t not in book["risk"], "overlap")
            seen.add(t)
            rows = []
            for method in M[:4]:
                row = costs[t, method]
                check(
                    row["left_issues"] == row["right_issues"] == "[]"
                    and table[t][method]["source"] == row["rtl"],
                    "bad training row",
                )
                q = int(row["mapped_fs"])
                matrix = derive(
                    table[t][method]["ops"], q, int(row["mapped_limits"]), t
                )
                residual = max(int(row["left_tt"]), int(row["right_tt"])) - q
                rows.append((matrix, dot(matrix, beta) - residual))
            for (v, a), (w, b) in combinations(rows, 2):
                for i in range(8):
                    error[i] += (a - b) * (v[i] - w[i])
    check(len(seen) == 120 and error == [0] * 8 and beta[7] == 0, "training residual")
    return beta


def period(timing, ideal=False):
    times = timing["setup_slack_fs"]
    hold = timing["hold_slack_fs"]
    check(
        len(times) == len(hold) == 8 and all(type(x) is int for x in times + hold),
        "endpoint sample",
    )
    p = max(20_000_000 - t for t in times)
    check(
        p == timing["period_fs"] and p > 0 and min(hold) == timing["hold_fs"],
        "period or hold",
    )
    for field, sample in (("setup_path", times), ("hold_path", hold)):
        port, i = timing[field]
        check(
            port in ["bank" + b + str(k) for b, k in product("AB", range(8))]
            and type(i) is int
            and 0 <= i < 8
            and sample[i] == min(sample),
            "critical path",
        )
    if ideal:
        return p
    if (
        min(times + hold) < 0
        or timing["missing_checks"] is not False
        or timing["signal_annotation"] is not True
        or timing["limit_violations"] != 0
    ):
        return None
    return p


def expected_scores(task, book, pre, beta):
    unit = {key: {} for key in ("ideal", "calibrated", "ticks", "depth", "fpga")}
    for m in M:
        h = pre[task + "_" + m]
        raw = h["map"]
        fpga = h["fpga"]
        program = book["programs"][task][m]
        check(
            raw["proof"] is True
            and raw["task"] == fpga["task"] == task
            and raw["method"] == fpga["method"] == m
            and fpga["sat"] == "pass"
            and fpga["exhaustive"] == 65536
            and raw["rtl"] == program["source"] == fpga["rtl_sha256"]
            and raw["mapped"] == h["identities"]["base"]
            and set(h["identities"]) == set(V)
            and len(set(h["identities"].values())) == 4,
            "program identities",
        )
        p = period(raw["ideal"], True)
        score = dot(
            derive(program["ops"], p, raw["ideal"]["limit_violations"], task), beta
        )
        unit["calibrated"][m] = p + score
        unit["ideal"][m] = p
        unit["ticks"][m] = fpga["ticks"]
        unit["depth"][m] = fpga["depth"]
        unit["fpga"][m] = median(fpga[f"seed_{n}_ps"] for n in (29, 47, 11))
        check(fpga["route_ps"] == unit["fpga"][m], "route median")
    return unit


def pick(table):
    return [key for key in table if table[key] == min(table.values())]


def crossing(unit):
    # Secondary sensitivity calculation only. No alternate predictions are made.
    ideal = unit["ideal"]
    y = pick(ideal)[0]
    candidates = []
    for x in M:
        delta = ideal[x] - ideal[y]
        improvement = delta - (unit["calibrated"][x] - unit["calibrated"][y])
        if improvement > 0:
            candidates.append(
                (Fraction(delta, improvement), x, y, M.index(x) < M.index(y))
            )
    return min(candidates) if candidates else None


def before():
    check(filehash(DATA / "forecast.json") == BEFORE, "forecast digest")
    book = data("programs")
    forecast = data("forecast")
    mapped = data("map")
    check(
        filehash(DATA / "programs.json") == mapped["source"] == forecast["source"]
        and forecast["map"] == filehash(DATA / "map.json")
        and forecast["schedule"] == filehash(DATA / "map-receipt.json")
        and book["plan"] == filehash(HOME / "plan.md"),
        "changed inputs",
    )
    check(
        all(q["approved"] is q["physical"] is False for q in [book, forecast, mapped]),
        "class",
    )
    tasks = sorted(
        (f"k{v[0]}x{v[1]}" for v in combinations(range(97, 128, 2), 2)),
        key=lambda k: sha(("sv-presentation-1|" + k).encode()),
    )
    check(
        book["sample"] == tasks[:24]
        and book["stress"] == sorted(tasks[24:], key=lambda k: -book["risk"][k])[:8],
        "draw",
    )
    beta = regression(book)
    pre = mapped["observations"]
    scores = {}
    for group in ("sample", "stress"):
        n = 0
        distances = []
        for name in book[group]:
            unit = expected_scores(name, book, pre, beta)
            scores[name] = unit
            chosen = forecast["decisions"][name]
            check(
                chosen["pick"] == {k: pick(v)[0] for k, v in unit.items()}, "decisions"
            )
            check(
                chosen["pairs"]
                == {
                    a + "+" + b: pick({a: unit["ideal"][a], b: unit["ideal"][b]})[0]
                    for a, b in combinations(M, 2)
                },
                "pair ordering",
            )
            for m in M:
                check(
                    str(unit["calibrated"][m]) == chosen["calibrated_fs"][m]
                    and str(unit["calibrated"][m] - unit["ideal"][m])
                    == chosen["adjustment_fs"][m],
                    "regression output",
                )
            n += chosen["pick"]["ideal"] != chosen["pick"]["calibrated"]
            x = crossing(unit)
            if x is not None:
                distances.append((x[0], name, *x[1:]))
        check(n == 0, "different null forecast")
        d = min(distances) if distances else None
        print(
            group,
            len(book[group]),
            "no label changes. First positive crossing",
            d and (float(d[0]), *d[1:]),
            flush=True,
        )
    check(len(scores) == 32 and len(pre) == 160, "record count")
    return book, scores, pre


def diagnostic(name):
    obj = json.loads((REPAIRED / (name + ".json")).read_bytes())
    check(
        obj["physical"] is obj["approved"] is False
        and obj["diagnostic_only"] is True
        and obj["official"] == "withheld",
        "improper evidence class",
    )
    return obj


def phase_tables(base):
    check(filehash(DATA / "attempts.json") == FAILURE_PIN, "attempt record")
    ledger = data("attempts")
    roster = ledger["phases"]
    check(set(roster) == set(STAGES), "phase set")
    index = diagnostic("evidence")
    check(
        index["attempts"] == FAILURE_PIN
        and index["forecast"] == BEFORE
        and index["source"] == SOURCE,
        "recovery registry",
    )
    outputs = {}
    for k in STAGES:
        entry = roster[k]
        receipt = diagnostic(k + "-receipt")
        table = diagnostic(k)
        manifest = receipt["manifest"]
        check(
            ASSIGNED[k] == entry["run"]
            and str(entry["run"]) == receipt["pin"]["run"]
            and entry["commit"] == receipt["pin"]["commit"]
            and manifest["html_url"]
            == "https://github.com/nazeeh111/Silicon-Verdict/actions/runs/"
            + str(entry["run"])
            and SOURCE == ledger["source"] == manifest["head_sha"]
            and manifest["conclusion"] == entry["conclusion"] == "failure"
            and entry["completed"] == 160
            and manifest["run_attempt"] == 1
            and manifest["artifacts"][0]["name"]
            == "audit-presentation-" + k + "-" + SOURCE,
            "wrong workflow",
        )
        check(
            filehash(REPAIRED / (k + ".json")) == index["trials"][k][k + ".json"]
            and set(manifest["files"])
            == {"audit/representation/records/" + name + ".json" for name in base}
            and filehash(REPAIRED / (k + "-receipt.json"))
            == index["trials"][k][k + "-receipt.json"]
            and sha((json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode())
            == receipt["pin"]["manifest_sha256"],
            "workflow digest",
        )
        panel = table["observations"]
        check(
            set(panel) == set(base)
            and table["phase"] == k
            and table["before"] == BEFORE
            and table["physical"] is table["approved"] is False,
            "different roster",
        )
        outputs[k] = panel
        for name, m in panel.items():
            check(
                m["snapshot"]
                == manifest["files"]["audit/representation/records/" + name + ".json"],
                "snapshot",
            )
            if "failure" in m:
                check(
                    m["failure"] and set(m) == {"snapshot", "failure"},
                    "malformed failure",
                )
            else:
                check(
                    m["presentation"] == base[name]["identities"][k.split("-")[0]],
                    "wrong serialization",
                )
    return outputs


def recover(outcome):
    if "failure" in outcome:
        return None
    v = outcome["routed"]
    x = v["connectivity"]
    check(
        v["nets"] == x["nets"] > 0
        and x["nodes"] >= x["terminals"] >= 2 * v["nets"]
        and min(x["resistors"], v["cells"], v["cap_af"]) > 0
        and set(v["views"]) == set(C),
        "geometry",
    )
    problems = [
        v["drc"],
        v["antenna"],
        x["different_pins"],
        x["disconnected"],
        x["sta_exceptions"],
    ]
    values = {c: period(v["views"][c]) for c in C}
    ok = not any(problems) and all(values.values())
    check(
        (outcome["issues"] == []) == ok and (not ok or v["eligible"] is True),
        "qualification",
    )
    return values if ok else None


def quantile(delta):
    # Draw indices via choice with the same stream. Common factor avoids
    # floating point comparisons, including at a tie.
    g = random.Random(97127)
    n = len(delta)
    factor = lcm(*(v.denominator for v in delta))
    totals = [int(factor * r) for r in delta]
    if len(set(totals)) == 1:
        return [delta[0]] * 2
    ordered = sorted(sum(g.choice(totals) for _ in range(n)) for j in range(10000))
    return [Fraction(ordered[index], factor * n) for index in (249, 9749)]


def percent(a, b):
    return 100 * Fraction(a, b) - 100


def state(x):
    return "tie" if x == 0 else "first" if x < 0 else "second"


def compare(initial, final):
    if initial == 0:
        return "tied_twice" if final == 0 else "left_tie"
    if final == 0:
        return "entered_tie"
    return "stable" if initial * final > 0 else "reversed"


def same(value, expected, tag):
    check(Fraction(value) == expected, tag)


def check_table(table, unit, row, source, t):
    costs = {m: max(table[m].values()) for m in M}
    optimum = min(costs.values())
    check(row["cost_fs"] == costs and row["best"] == pick(costs), "worst period")
    losses = {}
    menus = {key: [key] for key in M}
    menus.update({k: pick(v) for k, v in unit.items()})
    menus.update(
        {
            a + "+" + b: pick({a: unit["ideal"][a], b: unit["ideal"][b]})
            for a, b in combinations(M, 2)
        }
    )
    check(set(menus) == set(row["policies"]), "policy coverage")
    for key, leaders in menus.items():
        option = row["policies"][key]
        m = leaders[0]
        check(
            option["pick"] == m
            and option["ties"] == leaders
            and option["extra_fs"] == costs[m] - optimum,
            "chosen period",
        )
        losses[key] = percent(costs[m], optimum)
        same(option["regret"], losses[key], "relative loss")
    a, b = menus["ideal"][0], menus["calibrated"][0]
    check(
        row["changed_label"] == (a != b)
        and row["changed_map_bytes"]
        == (
            source[t + "_" + a]["map"]["mapped"] != source[t + "_" + b]["map"]["mapped"]
        ),
        "switch",
    )
    same(row["difference"], losses["calibrated"] - losses["ideal"], "paired loss")
    for a, b in combinations(M, 2):
        pair = row["pairs"][a + "+" + b]
        gaps = [table[a][s] - table[b][s] for s in STAGES]
        tag = (
            "first"
            if max(gaps) < -50000
            else "second"
            if min(gaps) > 50000
            else "unresolved"
        )
        check(
            min(gaps) == -pair["max_paired_gap_fs"]
            and max(gaps) == -pair["min_paired_gap_fs"]
            and pair["max_cost_second_minus_first_fs"] == costs[b] - costs[a]
            and pair["robust_25ps"] == tag
            and pair["cost_order"] == state(costs[a] - costs[b])
            and pair["matched_reversal"] == (min(gaps) < 0 < max(gaps))
            and pair["mixed_tie"] == (0 in gaps and len(set(gaps)) > 1),
            "matched comparisons",
        )
        check(
            pair["contexts"] == dict(zip(STAGES, map(state, gaps), strict=True)),
            "orders",
        )
        for key, scores in unit.items():
            check(
                pair["changes"][key]
                == compare(scores[a] - scores[b], costs[a] - costs[b]),
                "ranking reversal",
            )
    for m in M:
        for side in LR:
            x, y, z, w = [table[m][v + "-" + side] for v in V]
            result = row["presentation"][m][side]
            check(
                result["range_fs"] == max(x, y, z, w) - min(x, y, z, w)
                and result["interaction_fs"] == x + w - y - z
                and result["deltas_fs"]
                == {"names": y - x, "order": z - x, "both": w - x},
                "treatment effects",
            )
    attempts = {
        "representations": [("signed", j) for j in V],
        "arithmetic": [(j, "base") for j in M[:4]],
        "arithmetic_fold": [(j, "base") for j in (*M[:3], M[4])],
    }
    for k, choices in attempts.items():
        left = [table[m][v + "-left"] for m, v in choices]
        m, v = choices[left.index(min(left))]
        winner = row["search"][k]
        check(
            winner["choice"] == m + "+" + v
            and winner["charged_routes"] == 4
            and winner["preparations"] == len({j for j, _ in choices})
            and winner["left_ties"]
            == [
                p + "+" + q for i, (p, q) in enumerate(choices) if left[i] == min(left)
            ],
            "four-attempt selection",
        )
        for side in LR:
            oracle = min(table[u][w + "-" + side] for u, w in product(M, V))
            base = table["signed"]["base-" + side]
            chosen = table[m][v + "-" + side]
            outcome = winner[side]
            check(
                outcome["cost_fs"] == chosen
                and outcome["oracle_fs"] == oracle
                and outcome["excess_fs"] == chosen - oracle
                and outcome["saved_fs"] == base - chosen,
                "cross-side transfer",
            )
            same(outcome["improvement"], -percent(chosen, base), "baseline")
            same(outcome["excess"], percent(chosen, oracle), "oracle")
    return losses


def aggregates(summary, losses):
    delta = [item["calibrated"] - item["ideal"] for item in losses]
    n = len(losses)
    paired = summary["paired"]
    check(
        summary["n"] == n
        and paired["ties"] == delta.count(0)
        and paired["wins"] == sum(v < 0 for v in delta)
        and paired["losses"] == sum(v > 0 for v in delta),
        "paired counts",
    )
    same(paired["mean"], sum(delta) / n, "paired mean")
    check(
        list(map(Fraction, paired["paired_interval"])) == quantile(delta), "resampling"
    )
    if n > 1:
        omit = [sum(delta[:i] + delta[i + 1 :]) / (n - 1) for i in range(n)]
        check(
            list(map(Fraction, paired["omit_one"])) == [min(omit), max(omit)],
            "delete one",
        )
    for rule in losses[0]:
        z = [item[rule] for item in losses]
        observed = summary["strategies"][rule]
        for key, expected in (("mean", sum(z) / n), ("min", min(z)), ("max", max(z))):
            same(observed[key], expected, "policy " + key)
        check(observed["attains_minimum"] == z.count(0), "win count")


def complete(book, scores, source):
    results = diagnostic("results")
    detail = diagnostic("task-results")
    check(
        filehash(REPAIRED / "task-results.json") == results["detail_sha256"]
        and results["evidence_sha256"]
        == detail["evidence_sha256"]
        == filehash(REPAIRED / "evidence.json"),
        "outcome identity",
    )
    traces = phase_tables(source)
    valid = {}
    withheld = {}
    nbad = 0
    for t in scores:
        table = {m: {v: recover(traces[v][t + "_" + m]) for v in STAGES} for m in M}
        bad = {m + "/" + stage for m in M for stage, p in table[m].items() if not p}
        if bad:
            withheld[t] = bad
            nbad += len(bad)
            check(set(detail["excluded"][t]) == bad, "ineligible slots")
        else:
            valid[t] = {}
            for c in C:
                matrix = {m: {v: table[m][v][c] for v in STAGES} for m in M}
                valid[t][c] = check_table(
                    matrix, scores[t], detail["qualified"][t][c], source, t
                )
    check(
        set(valid) == set(detail["qualified"])
        and set(withheld) == set(detail["excluded"]),
        "task selection",
    )
    check(
        results["inventory"]["qualified_tasks"] == len(valid)
        and results["inventory"]["unqualified_slots"] == nbad,
        "count",
    )
    for group, c in product(("sample", "stress"), C):
        cohort = results["cohorts"][group][c]
        good = [t for t in book[group] if t in valid]
        check(
            cohort["included"] == good
            and cohort["withheld"] == [t for t in book[group] if t in withheld],
            "sets",
        )
        full = len(good) == len(book[group])
        check(
            (cohort["cohort"] is not None) == full
            and (cohort["complete_cases"] is not None) == (not full and bool(good)),
            "abstention",
        )
        if good:
            aggregates(
                cohort["cohort"] or cohort["complete_cases"],
                [valid[t][c] for t in good],
            )
        expected = False if group == "sample" and c == "tt" and full else None
        check(cohort["lower_loss_prediction"] is expected, "primary conclusion")
    print(
        len(valid),
        "eligible diagnostics,",
        nbad,
        "unqualified slots, 3 corners, 20 policies independently checked",
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--prepare", action="store_true")
    args = cli.parse_args()
    exports = before()
    if not args.prepare:
        complete(*exports)
    print(
        "Original jobs failed. Independent diagnostic only. No device evidence or submission authority."
    )
