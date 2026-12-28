"""Independently score every query, triplet and grid using primary timing records."""

import argparse
import csv
import json
from itertools import product
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from .. import check as earlier

HERE = Path(__file__).resolve().parent
PLAN = "282ebb48c1eb460a68f2b88196cc09b03f5e18019fa223299b4b9526bd294f38"
MODES = ("carrytile-matched", "carryfliptile-matched")
VERSIONS = list(product(MODES, ("tt", "ff", "ss")))
DIVISOR = 1 << 30


def need(ok, label):
    if not ok:
        raise ValueError(label)


def require_equal(given, expected, label):
    need(earlier.canonical(given) == earlier.canonical(expected), label)


def inputs():
    src = earlier.RECORDS
    single, _ = earlier.tables()
    both = {}
    stream = earlier.trusted(
        src / "directions/slots.csv.z",
        "b3479999fc9d973020a91026cb5386c00d87e8a930ea12739484df5bb2ad2327",
        packed=True,
    )
    for row in csv.DictReader(stream.decode("ascii").splitlines()):
        if row["mask"] != "0" or row["layout"] not in MODES:
            continue
        key = row["layout"], row["corner"], int(row["carry"])
        both.setdefault(key, [[], []])[int(row["lane"])].append((
            int(row["period_fs"]), int(row["bit"]), int(row["initial"])
        ))
    need(len(both) == 12 and all(len(r) == 64 for v in both.values() for r in v),
         "split path counts")
    return {"one": single, "both": both}


def trial(source, version, a, q, c):
    layout, corner = VERSIONS[version]
    pair = earlier.choose(source[layout, corner, c], a, q, c)
    if not pair:
        return {"mask": 0, "status": "unranked", "bits": [None, None], "direction": None}
    mask = sum((old ^ c) * (1 << j) for j, (_, _, old) in enumerate(pair))
    if layout == MODES[1]:
        pair.reverse()
    delta = pair[0][0] - pair[1][0]
    bits = [p[1] for p in pair]
    visible = all(
        ((q >> bit) & 1) != (((a + q + 1 - c) >> bit) & 1)
        for bit in bits
    )
    return {
        "mask": mask,
        "bits": bits,
        "period": [r[0] for r in pair],
        "direction": (1 if delta > 0 else -1) if abs(delta) > 50000 else 0,
        "status": "visible" if visible else "hidden",
    }


def ranked(case):
    return case["status"] == "visible" and bool(case["direction"])


def population(source):
    for i, (layout, corner) in enumerate(VERSIONS):
        population_total = 0
        for c, k in product((0, 1), range(33)):
            spread = (1 << k) - 1
            case = trial(source, i, spread, 0, c)
            total = 2 ** (64 - min(k + 1, 32))
            population_total += total
            weight = 0
            if case["direction"] is not None:
                # Enumerate the distinct assignments of Q on every nominated
                # bit and form A by holding that same XOR prefix fixed.
                positions = sorted(set(case["bits"]))
                for values in product((0, 1), repeat=len(positions)):
                    q = sum(v << p for v, p in zip(values, positions, strict=True))
                    hit = trial(source, i, q ^ spread, q, c)
                    need(hit["period"] == case["period"] and hit["bits"] == case["bits"],
                         "direction changed inside a class")
                    if hit["status"] == "visible":
                        weight += total // (1 << len(positions))
            yield i, case, total, weight
        need(population_total == 2**65, "input partition")


def interval(row, g):
    fast, slow = sorted(row["period"])
    radius = 25000 + 1000 * g
    first = fast // 1000 + radius // 1000 + int(fast % 1000 != 0)
    last = slow // 1000 - radius // 1000 - int(slow % 1000 == 0)
    return first, last


def score(row, points, g, count):
    fast, slow = sorted(row["period"])
    successes = sum(
        fast + 25000 <= 1000 * (t - g) and 1000 * (t + g) < slow - 25000
        for t in points
    )
    return successes >= count


def fixed(doc, systems):
    prior = earlier.read()
    original = prior["rows"]
    cases = {}
    for key, source in systems.items():
        cases[key] = [
            trial(source, VERSIONS.index((r["layout"], r["corner"])), *r["inputs"])
            for r in original
        ]
    old, new = cases["one"], cases["both"]
    need(all(r["direction"] is not None for r in new), "unscoreable expanded class")
    changes = {}
    for arm in ("targeted", "reference"):
        ids = [j for j, r in enumerate(original) if r["arm"] == arm]
        a = {j for j in ids if ranked(old[j])}
        b = {j for j in ids if ranked(new[j])}
        changes[arm] = {
            "count": len(ids), "old_ranked": len(a), "new_ranked": len(b),
            "new_hidden": sum(new[j]["status"] == "hidden" for j in ids),
            "new_within_margin": sum(new[j]["status"] == "visible" and new[j]["direction"] == 0
                                     for j in ids),
            "gain": len(b - a), "loss": len(a - b),
            "sign_changed": sum(new[j]["direction"] != old[j]["direction"] for j in a & b),
            "added_nominations": sum(old[j]["status"] == "unranked" for j in ids),
            "renominated": sum(old[j]["status"] != "unranked" and old[j]["bits"] != new[j]["bits"]
                               for j in ids),
            "matching_mask": sum(old[j]["mask"] == new[j]["mask"] for j in ids),
            "ranked_matching_mask": sum(old[j]["mask"] == new[j]["mask"] for j in b),
        }
    require_equal(doc["changes"], changes, "case changes")
    report = doc["prior_schedules"]
    need(set(report) == {"shared", "same_cases", "closed"}, "fixed grids")
    for name in report:
        n = 2 if name == "closed" else 1
        prior_points = prior["scenarios"][7][name]["levels_ps"]
        a, b = [
            {j for j, row in enumerate(data) if ranked(row) and score(row, prior_points, 25, n)}
            for data in (old, new)
        ]
        aligned = {j for j in a & b if old[j]["direction"] == new[j]["direction"]}
        wrong = {j for j in b if old[j]["mask"] != new[j]["mask"]}
        fresh = report[name]["new_grid"]
        require_equal(report[name], {
            "old_indices": sorted(a), "new_indices": sorted(b), "retained": sorted(a & b),
            "same_sign": sorted(aligned), "gains": sorted(b - a), "losses": sorted(a - b),
            "mask_mismatch": sorted(wrong), "new_grid": fresh,
        }, "transferred indices")
        new_cases = [{**r, "ordinal": row["direction"] if ranked(row) else None,
                      "threshold_fs": row["period"]} for r, row in zip(original, new, strict=True)]
        earlier.recount(new_cases, 25, 25, 1 if name == "shared" else 2, n, fresh)
    return cases


def limits(data, g, hits):
    columns = [[0] * 6 for _ in range(4)]
    windows = []
    for i, case, total, n in data:
        if case["direction"] is None:
            continue
        columns[0][i] += total
        columns[1][i] += n
        if not case["direction"]:
            continue
        columns[2][i] += n
        a, b = interval(case, g)
        if a > b:
            continue
        if b - a >= (hits - 1) * (2 * g + 1):
            columns[3][i] += n
        need(n > 0 and n % DIVISOR == 0, "inexact count scaling")
        windows.append((a, b, n // DIVISOR))
    labels = ("rankable", "visible", "ranked_visible", "feasible")
    return {k: list(map(str, v)) for k, v in zip(labels, columns, strict=True)}, windows


def direct(data, samples, points, g, hits):
    counts = [0] * 6
    for i, case, total, weight in data:
        if case["direction"] and score(case, points, g, hits):
            counts[i] += weight
    return {
        "mass": str(sum(counts)), "by_configuration": list(map(str, counts)),
        "minimum": str(min(counts)),
        "panel_indices": [
            j for j, row in enumerate(samples) if ranked(row) and score(row, points, g, hits)
        ],
    }


def problems(doc):
    structure = {
        "schema": "sv-clock-query-transfer-1", "decision": "HOLD", "device_tested": False,
        "approved": False, "evidence": "archived_asic_model", "plan_sha256": PLAN,
        "order": VERSIONS, "per_configuration": str(1 << 65),
    }
    require_equal(doc, {**structure, **{k: doc[k] for k in ("changes", "prior_schedules", "frontier")}},
                  "metadata or scope")
    systems = inputs()
    cases = fixed(doc, systems)
    data = {k: list(population(raw)) for k, raw in systems.items()}
    runs = [
        (g, k, m) for g, k in product((5, 25, 50, 100, 250, 650), (1, 2))
        for m in ((2, 4, 8) if g == 25 else (4,))
    ]
    for (g, k, m), run in zip(runs, doc["frontier"], strict=True):
        require_equal(run, {"clock_ps": g, "demand": k, "budget": m,
                            "one": run["one"], "both": run["both"]}, "budget")
        for label in ("one", "both"):
            expected, events = limits(data[label], g, k)
            section = run[label]
            require_equal(section["limits"], expected, "maximum opportunity")
            policies = ["free"] + (["uniform"] if m == 4 else [])
            need(set(section) == set(policies + ["limits"]), "policy inventory")
            scores = []
            for policy in policies:
                info = section[policy]
                levels = info["levels_ps"]
                need(len(levels) == m and all(type(t) is int and t > g for t in levels),
                     "invalid requests")
                deltas = {b - a for a, b in zip(levels, levels[1:])}
                need(min(deltas) > 2 * g and (policy == "free" or len(deltas) == 1), "spacing")
                expected_hit = direct(data[label], cases[label], levels, g, k)
                if label == "one":
                    expected_hit["transfer"] = direct(data["both"], cases["both"], levels, g, k)
                require_equal(info, {"levels_ps": levels, **expected_hit}, "coverage")
                scores.append((int(info["mass"]), levels))
            yield (g + 1, 2 * g + 1, k, m, events, scores)


def optimize(items):
    import os
    base = HERE.parents[3] / "build" / "common-pulse"
    base.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=base, ignore_cleanup_errors=True) as scratch:
        exe = Path(scratch) / "oracle"
        subprocess.run(
            [os.environ.get("CXX", "c++"), "-O3", "-std=c++17", "-Wall", "-Wextra",
             "-pedantic", str(HERE / "oracle.cpp"), "-o", str(exe)], check=True,
        )
        lines = []
        solutions = []
        for low, step, k, budget, spans, answers in items:
            lines.append(f"{low} {step} {k} {budget} {len(spans)}")
            lines.extend(f"{a} {b} {weight}" for a, b, weight in spans)
            solutions.extend(answers)
        completed = subprocess.run(
            [str(exe)], input=("\n".join(lines) + "\n").encode(),
            check=True, stdout=subprocess.PIPE,
        )
        for i, ((win, points), line) in enumerate(
            zip(solutions, completed.stdout.splitlines(), strict=True)
        ):
            mass, *grid = map(int, line.split())
            need(mass * DIVISOR == win and points == grid, f"different optimum or tie {i}")
        print("Independent optimum and tie rule", len(solutions), "grids", flush=True)


def read():
    earlier.trusted(HERE / "plan.md", PLAN)
    raw = (HERE / "results.json").read_bytes()
    doc = json.loads(raw)
    need(raw == (earlier.canonical(doc) + "\n").encode(), "canonical transfer record")
    return doc


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--optimal", action="store_true", help="compile the separate C++17 solver")
    args = cli.parse_args()
    results = read()
    tasks = list(problems(results))
    print("Verified 396 trials, six complete input distributions and", len(tasks),
          "fixed-budget problems across both queries. HOLD.", flush=True)
    if args.optimal:
        optimize(tasks)
