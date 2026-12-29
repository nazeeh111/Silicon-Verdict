"""Independent replay of operating-point choices. Python 3.12+, standard library."""

import argparse
import csv
import hashlib
import io
import json
import subprocess
from collections import Counter
from fractions import Fraction as Q
from functools import lru_cache
from itertools import combinations, product
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RECORDS = HERE / "records"
ORIGIN = "00c22a801d76d8ed1b407cf7c650e81159c3c54d"
FORECAST = "2479a8840b397db4e863eeab90b997a01fa1a3e9"
PLAN = "e2c5f5154428b77d6db3142807b19b65913a526c"
CREATED = "2026-12-29T11:45:45Z"
NOTICE = "791a4895b42e8fed64a36d3a9904a85a692f58ddc7d8b5b6ee95fca911d70731"
PINS = {
    "collection.json": NOTICE,
    "seal.json": "88f9c9b720ac6467b4c619ea84b2b6e8e331d9475e5335f3b70b3d58c7fd2cab",
    "fit.csv": "54b129fdf151a0ed09f880b1ece49da44a8efd843cfe06e159c0e9c912233b82",
    "choices.csv": "c36cee21e83f3f1f935f13986123850c543d4b84c1fa48a40802261b0178cef6",
    "issue.json": "ff029daaf1f986ca16fb60ce4b5ffd0d08093c910d4d3b26766170b1c509a865",
    "test.csv": "c413ab48583c07f3469a00a5ab39aa816c54fb426b30d7a6ed1c7db020b58fb3",
    "losses.csv": "802416b2562f221425c25647d60e472065ed0c7da0deeeae44d75360996a765d",
    "scores.json": "410b306f0efd4442299876b48746b00cc0d8ac9a32679e95a8155e36d0bebacc",
}
DONORS = (1, 2, 4, 5)
CAL = ((73, -180, 20), (73, -20, 180), (87, -180, 180), (87, -20, 20))
HELD = tuple(range(6, 11))
IND = tuple(range(4))
POINT = ("center", "median", "nearest", "fast", "ridge")
RULES = tuple(
    f"{n}_{m}"
    for n in (1, 2)
    for m in POINT + (() if n == 1 else ("training", "robust")) + ("residual",)
)
UNIT = 10**9
PANELS = ("reference", "disagreement")
V = tuple(range(72, 89))


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def encoded(info):
    return (json.dumps(info, sort_keys=True, indent=2, allow_nan=False) + "\n").encode(
        "ascii"
    )


def content(name):
    return (RECORDS / name).read_bytes()


def load(name):
    return json.loads(content(name))


def read(raw):
    return list(csv.reader(io.StringIO(raw.decode("ascii"), newline="")))


def git(*args):
    return subprocess.check_output(["git", "--no-replace-objects", *args], cwd=ROOT)


def verify_history():
    for first, second in [(PLAN, ORIGIN), (ORIGIN, FORECAST), (FORECAST, "HEAD")]:
        git("merge-base", "--is-ancestor", first, second)
    require(
        git("show", PLAN + ":external/shortlist/plan.md")
        == (HERE / "plan.md").read_bytes(),
        "plan changed",
    )
    for file in (*load("seal.json"), "external/shortlist/records/seal.json"):
        require(
            git("show", ORIGIN + ":" + file) == (ROOT / file).read_bytes(),
            "initial source",
        )
    for name in (
        "fit.csv",
        "collection.json",
        "collect-run.json",
        "menus.csv",
        "predictions.csv",
        "choices.csv",
        "issue.json",
    ):
        require(
            git("show", FORECAST + ":external/shortlist/records/" + name)
            == content(name),
            "forecast changed",
        )
    for rev, blocked in [
        (
            ORIGIN,
            {"collection.json", "fit.csv", "test.csv", "issue.json", "scores.json"},
        ),
        (FORECAST, {"test.csv", "losses.csv", "assess-run.json", "scores.json"}),
    ]:
        tracked = (
            git("ls-tree", "-r", "--name-only", rev, "external/shortlist/records/")
            .decode()
            .splitlines()
        )
        require(
            not blocked.intersection(Path(s).name for s in tracked),
            "unexpected earlier derived records",
        )


def provenance():
    for file, checksum in PINS.items():
        require(
            sha(content(file)) == checksum, file + " differs from the published digest"
        )
    card = load("collection.json")
    require(
        card["stage"] == "collect"
        and card["plan"] == PLAN
        and card["revision"] == ORIGIN
        and card["run"] == 52513687586,
        "collection identity",
    )
    seal = load("seal.json")
    for name, digest in seal.items():
        require(sha((ROOT / name).read_bytes()) == digest, "changed input " + name)
    require(
        sha((HERE / "plan.md").read_bytes()) == card["plan_sha256"], "protocol digest"
    )
    for key, file in zip(
        ("fit", "seal", "choices", "issue"),
        ("fit.csv", "seal.json", "choices.csv", "issue.json"),
        strict=True,
    ):
        require(card[key + "_sha256"] == PINS[file], "unbound " + key)
    issue = load("issue.json")
    for file, h in issue["sha256"].items():
        require(sha(content(file)) == h, "changed forecast " + file)
    for phase, revision, run, job, file, digests in [
        (
            "collect",
            ORIGIN,
            52513687586,
            162465445138,
            "fit.csv",
            ["choices.csv", "issue.json"],
        ),
        (
            "assess",
            FORECAST,
            52522355956,
            162494727086,
            "test.csv",
            ["losses.csv", "scores.json"],
        ),
    ]:
        r = load(phase + "-run.json")
        info = r["run"]
        require(
            info["head_sha"] == revision
            and info["id"] == run
            and r["job"] == job
            and info["path"] == ".github/workflows/darus.yml"
            and info["conclusion"] == "success"
            and info["head_branch"] == "main"
            and info["event"] == "workflow_dispatch"
            and info["run_attempt"] == 1
            and info["workflow_id"] == 451445623
            and info["html_url"]
            == "https://github.com/nazeeh111/Silicon-Verdict/actions/runs/" + str(run)
            and r["digest_pair"] == [PINS[k] for k in digests]
            and r["committed_table_sha256"] == PINS[file]
            and r["project_measurements"] == 0
            and r["derived_table"] == file,
            phase + " receipt",
        )
        require(
            info["created_at"] <= info["run_started_at"] <= info["updated_at"],
            "run timeline",
        )
    require(
        load("collect-run.json")["run"]["created_at"] == CREATED
        and load("collect-run.json")["run"]["updated_at"]
        < load("assess-run.json")["run"]["created_at"],
        "run order",
    )
    require(
        issue["plan"] == PLAN
        and issue["donors"] == list(DONORS)
        and issue["excluded_development"] == [3]
        and issue["held_devices"] == list(HELD)
        and issue["fit_sha256"] == PINS["fit.csv"],
        "device split",
    )


def source_used(file):
    return {tuple(map(int, row[1:4])) for row in read((ROOT / file).read_bytes())[1:]}


@lru_cache(maxsize=1)
def design_grid():
    used = source_used("external/anchors/records/fit.csv") | source_used(
        "external/darus/data/fit.csv"
    )
    require(len(used) == 590 and not used.intersection(CAL), "exposure")
    skip = used | set(CAL)
    result = {}
    for v in V:
        keys = [
            (v, -i, j)
            for i, j in product(range(200), repeat=2)
            if (i + j) > 0 and (v, -i, j) not in skip
        ]
        rank = sorted(
            (sha(f"sv-shortlist-1|{t[0]}|{t[1]}|{t[2]}".encode()), t) for t in keys
        )
        result[v] = tuple(t for _, t in rank[:80])
    require(len({t for group in result.values() for t in group}) == 1360, "strata")
    return result


def observations(raw, expected, stage):
    header, *rows = read(raw)
    require(
        header == ["dut", "vdd", "vbbn", "vbbp", "frequency", "vdd_current", "status"],
        "schema",
    )
    schedule = sorted((u, *t) for u, settings in expected.items() for t in settings)
    require(len(schedule) == len(rows), "row count")
    table = {}
    for key, row in zip(schedule, rows, strict=True):
        require(len(row) == 7 and row[:4] == list(map(str, key)), "record assignment")
        u, *t = key
        if u == 3:
            require(stage == "fit" and row[4:] == ["", "", "flagged"], "donor mask")
            continue
        f, i = map(Q, row[4:6])
        require(row[6] == "ok" and f > 0 and i != 0, "invalid extraction")
        table.setdefault(u, {})[tuple(t)] = (
            abs(i) / (f * f),
            1 / f,
            1 if i > 0 else -1,
        )
    return table


def round_even(x):
    # An integer implementation independent of round(Fraction).
    whole, remainder = divmod(x.numerator, x.denominator)
    return whole + int(
        2 * remainder > x.denominator
        or (2 * remainder == x.denominator and whole % 2 == 1)
    )


def scale(raw):
    total = sum(raw)
    return tuple(round_even((4 * x - total) * UNIT / total) for x in raw)


def mean(vector):
    return sum(vector, Q(0)) / len(vector)


def winners(values):
    return tuple(i for i, v in enumerate(values) if v == min(values))


def cost(arm, pair):
    best = min(arm)
    selected = min(arm[i] for i in pair)
    return round_even(UNIT * (selected / best - 1)), int(selected != best)


def menus(train):
    rows = read(content("menus.csv"))
    require(len(rows) == 137, "menu count")
    i = 0
    for v, group in design_grid().items():
        reference = [(g, group[4 * g : 4 * g + 4], ("", "")) for g in range(4)]
        donor_totals = [sum(train[u][t][0] for t in group[16:]) for u in DONORS]

        def key(t, denoms=donor_totals):
            return (
                sum(train[u][t][0] / s for u, s in zip(DONORS, denoms, strict=True)),
                t,
            )

        pool = sorted(group[16:], key=key)
        candidates = []
        for g in range(16):
            quartet = tuple(sorted(pool[4 * g : 4 * g + 4], key=group.index))
            prices = [[train[u][t][0] for t in quartet] for u in DONORS]
            first = Counter(row.index(min(row)) for row in prices)
            disagreement = 6 - sum(n * (n - 1) // 2 for n in first.values())
            pooled = [sum(z) for z in zip(*(scale(row) for row in prices), strict=True)]
            selected = pooled.index(min(pooled))
            penalty = max(cost(row, (selected,))[0] for row in prices)
            candidates.append((g, quartet, (disagreement, penalty)))
        stress = sorted(sorted(candidates, key=lambda r: r[2], reverse=True)[:4])
        for label, batches in zip(PANELS, (reference, stress), strict=True):
            for number, positions, metric in batches:
                expected = [
                    i,
                    label,
                    number,
                    v,
                    *metric,
                    *(b for t in positions for b in t[1:]),
                ]
                require(
                    rows[i + 1] == list(map(str, expected)), "selected menu " + str(i)
                )
                yield i, v, label, positions
                i += 1


def determinant(matrix):
    if len(matrix) == 1:
        return matrix[0][0]
    return sum(
        (-1) ** col
        * val
        * determinant([row[:col] + row[col + 1 :] for row in matrix[1:]])
        for col, val in enumerate(matrix[0])
    )


def primal(calibration, key, roster):
    """Ridge in feature space, using integer normal equations and Cramer's rule."""
    n = len(roster)
    totals = [sum(calibration[u][i] for u in roster) for i in IND]

    def differences(u):
        return tuple(n * calibration[u][i] - totals[i] for i in IND)

    x = [differences(u) for u in roster]
    mass = sum(t * t for row in x for t in row)
    if mass == 0:
        return {u: Q(1, n) for u in roster}
    factor = 8 * (n - 1)
    left = [
        [factor * sum(row[i] * row[j] for row in x) + int(i == j) * mass for j in IND]
        for i in IND
    ]
    rhs = [factor * t for t in differences(key)]
    denom = determinant(left)
    require(denom > 0, "singular regularization")
    numer = [
        determinant([row[:k] + [rhs[j]] + row[k + 1 :] for j, row in enumerate(left)])
        for k in IND
    ]
    require(
        all(sum(left[i][j] * numer[j] for j in IND) == denom * rhs[i] for i in IND),
        "ridge system",
    )
    # X and the test vector were both scaled by n.
    return {
        u: Q(1, n) + Q(sum(row[i] * numer[i] for i in IND), denom)
        for u, row in zip(roster, x, strict=True)
    }


def estimate(vector, weights):
    return tuple(sum(w * vector[u][i] for u, w in weights.items()) for i in IND)


def model(train):
    c = {k: scale([t[0] * data[t][0] for t in CAL]) for k, data in train.items()}
    w = {k: primal(c, k, tuple(u for u in DONORS if u != k)) for k in train}
    nearest = {}
    for u in HELD:
        dist = [sum((c[v][i] - c[u][i]) ** 2 for i in IND) for v in DONORS]
        nearest[u] = DONORS[dist.index(min(dist))]
    require(
        {str(k): v for k, v in nearest.items()} == load("issue.json")["nearest"],
        "calibration distances",
    )
    return nearest, w


def checked_predictions(train, menu, learner):
    nearest, w = learner
    money = {u: [train[u][t][0] for t in menu] for u in DONORS}
    y = {u: scale(money[u]) for u in DONORS}
    fast = {u: scale([train[u][t][1] for t in menu]) for u in DONORS}
    err = []
    for u in DONORS:
        base = estimate(y, w[u])
        err.append([y[u][i] - base[i] for i in IND])
    table = {}
    for pair in combinations(IND, 2):
        series = [cost(a, pair)[0] for a in money.values()]
        table[pair] = sum(series), max(series)
    minimax = min(table, key=lambda z: (table[z][::-1], z))
    expected = min(table, key=lambda z: (table[z], z))
    for u in HELD:
        pred = {
            "center": tuple(mean([r[i] for r in y.values()]) for i in IND),
            "median": tuple(mean(sorted(r[i] for r in y.values())[1:3]) for i in IND),
            "nearest": y[nearest[u]],
            "fast": tuple(mean([r[i] for r in fast.values()]) for i in IND),
            "ridge": estimate(y, w[u]),
        }
        choices = {}
        scenarios = [pred["ridge"]] + [
            tuple(pred["ridge"][i] + res[i] for i in IND) for res in err
        ]
        for n in (1, 2):
            for name, scores in pred.items():
                arg = sorted(IND, key=scores.__getitem__)
                choices[str(n) + "_" + name] = tuple(sorted(arg[:n]))
            lookup = {}
            for sites in combinations(IND, n):
                regret = [min(y[j] for j in sites) - min(y) for y in scenarios]
                lookup[sites] = (max(regret), sum(regret), regret[0], sites)
            choices[str(n) + "_residual"] = min(lookup, key=lookup.__getitem__)
        choices["2_training"] = expected
        choices["2_robust"] = minimax
        yield u, pred, choices


def codes(picks):
    return "+".join(str(x) for x in picks)


def reissue(train, design):
    learner = model(train)
    decisions = iter(read(content("choices.csv")))
    preds = iter(read(content("predictions.csv")))
    require(next(decisions) == ["id", "dut", *RULES], "decision header")
    require(
        next(preds) == ["id", "dut", "rule", "y0", "y1", "y2", "y3"],
        "prediction header",
    )
    changes = {k: dict.fromkeys(RULES, 0) for k in PANELS}
    total = {}
    for i, v, panel, menu in design:
        for u, pred, choices in checked_predictions(train, menu, learner):
            require(
                next(decisions)
                == [str(i), str(u), *(codes(choices[k]) for k in RULES)],
                f"choices {i} {u}",
            )
            for name in POINT:
                want = [str(i), str(u), name, *map(str, pred[name])]
                require(next(preds) == want, f"predictions {i} {u} {name}")
            for k, action in choices.items():
                changes[panel][k] += int(action != choices[k[:2] + "ridge"])
            total[i, u] = {
                "id": i,
                "dut": u,
                "supply": v,
                "panel": panel,
                "labels": menu,
                "set": choices,
                "pred": pred,
            }
    require(
        len(total) == 680
        and next(decisions, None) is None
        and next(preds, None) is None,
        "record counts",
    )
    require(changes == load("issue.json")["changes_from_ridge"], "change totals")
    return total


def score_rows(total, test):
    data = iter(read(content("losses.csv")))
    require(
        next(data)
        == [
            "id",
            "dut",
            "best",
            "fastest",
            *(
                rule + "_" + f
                for rule in RULES
                for f in ("loss_ppb", "miss", "period_ppb", "slower")
            ),
        ],
        "loss schema",
    )
    for (i, u), r in total.items():
        money = [test[u][t][0] for t in r["labels"]]
        seconds = [test[u][t][1] for t in r["labels"]]
        r["price"] = money
        r["fast"] = seconds
        r["loss"] = {
            k: (*cost(money, a), *cost(seconds, a)) for k, a in r["set"].items()
        }
        rating = [
            i,
            u,
            codes(winners(money)),
            codes(winners(seconds)),
            *(z for k in RULES for z in r["loss"][k]),
        ]
        require(next(data) == list(map(str, rating)), f"score {i} {u}")
    require(next(data, None) is None, "trailing score")


def summarize(vec):
    return {
        "mean_ppb": str(mean(vec)),
        "max_ppb": max(vec),
        "min_ppb": min(vec),
        "sum_ppb": sum(vec),
        "n": len(vec),
    }


def contrasts(key, base, rows, blocks=False):
    net = [r["loss"][key][0] - r["loss"][base][0] for r in rows]
    j = max(range(len(net)), key=lambda i: abs(net[i]))
    report = summarize(net)
    report["largest"] = None
    if net[j]:
        report["largest"] = {
            "id": rows[j]["id"],
            "dut": rows[j]["dut"],
            "delta_ppb": net[j],
            "share_of_absolute_movement": str(Q(abs(net[j]), sum(map(abs, net)))),
            "magnitude_over_absolute_net": str(abs(Q(net[j], sum(net))))
            if sum(net)
            else None,
        }
    report["better"] = sum(i < 0 for i in net)
    report["worse"] = sum(i > 0 for i in net)
    report["equal"] = sum(i == 0 for i in net)
    report["changed"] = sum(r["set"][key] != r["set"][base] for r in rows)
    if blocks:
        for column, values in (("dut", HELD), ("supply", V)):
            subsets = {}
            for value in values:
                inner = [r for r in rows if r[column] == value]
                inner_sum = contrasts(key, base, inner)
                omit = [
                    change
                    for row, change in zip(rows, net, strict=True)
                    if row[column] != value
                ]
                subsets[str(value)] = {**inner_sum, "without_mean_ppb": str(mean(omit))}
            report[column] = subsets
    return report


def inversions(rule, rows):
    result = dict.fromkeys(
        ("reversed", "same", "target_tie", "prediction_tie", "both_tie"), 0
    )
    for r in rows:
        p = r["pred"][rule]
        y = r["price"]
        for i, j in combinations(IND, 2):
            dx, dy = p[j] - p[i], y[j] - y[i]
            if dx * dy == 0:
                label = "target_tie" if dx else ("prediction_tie" if dy else "both_tie")
            else:
                label = "reversed" if dx * dy < 0 else "same"
            result[label] += 1
    return result


def aggregate(total):
    scores = load("scores.json")
    expected = {}
    for panel in PANELS:
        rows = [r for r in total.values() if r["panel"] == panel]
        require(len(rows) == 340, "panel size")
        rules = {}
        for key in RULES:
            vals = [r["loss"][key] for r in rows]
            money, miss, period, slow = zip(*vals, strict=True)
            rules[key] = {
                "misses": sum(miss),
                "proxy": summarize(money),
                "period": summarize(period),
                "period_misses": sum(slow),
                "settings_per_menu": int(key[0]),
                "versus_ridge": contrasts(key, key[:2] + "ridge", rows),
            }
        expected[panel] = {
            "tied_best": sum(len(winners(r["price"])) > 1 for r in rows),
            "tied_fastest": sum(len(winners(r["fast"])) > 1 for r in rows),
            "orders_against_proxy": {k: inversions(k, rows) for k in POINT},
            "rules": rules,
            "residual_minus_ridge": contrasts("2_residual", "2_ridge", rows, True),
            "ridge_minus_center": contrasts("2_ridge", "2_center", rows, True),
        }
    require(encoded(expected) == encoded(scores["panels"]), "aggregate")
    require(
        scores["fabrication_authorized"] is False
        and scores["silicon_verdict_measurements"] == 0
        and scores["independent_sample_size"] is None,
        "scope",
    )
    require(
        scores["loss_sha256"] == sha(content("losses.csv"))
        and all(sha(content(k)) == v for k, v in scores["input_sha256"].items()),
        "score binding",
    )
    main = expected["reference"]["residual_minus_ridge"]
    require(scores["primary_mean_ppb"] == main["mean_ppb"], "primary")
    return main


def replay(history=False):
    provenance()
    if history:
        verify_history()
    keys = set(CAL)
    for group in design_grid().values():
        keys.update(group)
    train = observations(
        content("fit.csv"), {j: keys if j < 6 else CAL for j in range(1, 11)}, "fit"
    )
    design = list(menus(train))
    issued = reissue(train, design)
    print(
        "Reproduced 136 menus and 9,520 individual choices with primal ridge.",
        flush=True,
    )
    requested = {t for _, _, _, menu in design for t in menu}
    require(len(requested) == 544 and not requested.intersection(CAL), "target overlap")
    test = observations(content("test.csv"), dict.fromkeys(HELD, requested), "test")
    for u, body in train.items():
        signs = {v[2] for v in body.values()} | {v[2] for v in test.get(u, {}).values()}
        require(len(signs) == 1, "current changed sign")
    score_rows(issued, test)
    primary = aggregate(issued)
    print(
        "Samples, ranks, losses and omissions verified. Primary difference in ppb",
        primary["mean_ppb"],
    )
    print("Historical external data only. No physical project measurements.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--history",
        action="store_true",
        help="verify the three stages in a full Git history",
    )
    replay(parser.parse_args().history)
