"""The preregistered carry-graph chooser, implemented with rational arithmetic."""

from fractions import Fraction as F
from itertools import combinations
from statistics import median

from manufacturing.records import digest, formatted, require

from . import blocks, issue

FEATURES = ("area", "period", "depth", "inverse_fpga")
PROXIES = ("ticks", "depth", "period", "inverse_fpga")
PENALTIES = ("infinite", "1", "1/16", "1/256", "1/4096")
SCALE = 10**6
SOURCES = blocks.METHODS


def fixed(number):
    return F(round(number * SCALE), SCALE)


def members(group):
    return tuple(m for m in SOURCES if group["decisions"][m]["alias"] == m)


def mean(x):
    values = tuple(x)
    return sum(values, F(0)) / len(values)


def dot(a, b):
    return sum((i * j for i, j in zip(a, b, strict=True)), F(0))


def pre(s):
    ideal = s["ideal"]
    bins = s["fpga"]["seeds_khz_lc"]
    a = ideal["area_nm2"]
    t = max(z["period_fs"] for z in ideal["ideal"].values())
    d = ideal["depth"]
    ticks = ideal["simulation"]["ticks"]
    f = median([bins[k][0] for k in ("11", "29", "47")])
    require(min(a, t, d, ticks, f) > 0, "invalid measured proxy")
    return {
        "area": a,
        "period": t,
        "product": a * t,
        "depth": d,
        "ticks": ticks,
        "inverse_fpga": F(1, f),
    }


def cost(s):
    # Worst same-orientation product. Never combine maxima across layouts.
    require(set(s["layouts"]) == {"left", "right"}, "both pin directions required")
    return max(
        a["area_nm2"] * max(v["period_fs"] for v in a["timing"].values())
        for a in s["layouts"].values()
    )


def features(base, row):
    return tuple(fixed(F(row[k], base[k]) - 1) for k in FEATURES)


def point(row, base):
    proxy = pre(row)
    ref = pre(base)
    return features(ref, proxy), F(proxy["product"], ref["product"])


def observations(rows):
    base = rows["default"]
    d = cost(base)
    for row in rows.values():
        x, p = point(row, base)
        yield x, fixed(F(cost(row), d) - p)


def moments(rows):
    require(rows, "empty task")
    obs = list(observations(rows))
    return [
        [mean(x[i] * (x[j] if j < 4 else y) for x, y in obs) for j in range(5)]
        for i in range(4)
    ]


def solve(m):
    require(len(m) == 4 and all(len(x) == 5 for x in m), "matrix shape")
    a = [list(map(F, row)) for row in m]
    for k in range(4):
        pivot = next((i for i in range(k, 4) if a[i][k]), None)
        require(pivot is not None, "degenerate fit")
        a[pivot], a[k] = a[k], a[pivot]
        a[k] = [z / a[k][k] for z in a[k]]
        for j in range(4):
            if j != k:
                a[j] = [z - a[j][k] * p for z, p in zip(a[j], a[k], strict=True)]
    result = tuple(row[-1] for row in a)
    require(all(dot(row[:-1], result) == row[-1] for row in m), "normal equations")
    return result


def fit(matrices, penalty):
    require(matrices and penalty in PENALTIES, "invalid fit")
    if penalty == "infinite":
        return (F(0),) * 4
    return solve(
        [
            [
                mean(s[i][j] for s in matrices.values()) + (F(penalty) if i == j else 0)
                for j in range(5)
            ]
            for i in range(4)
        ]
    )


def score(row, base, w):
    x, p = point(row, base)
    return p + dot(w, x)


def ordered(rows):
    require(rows and set(rows) <= set(SOURCES) and "default" in rows, "candidate order")
    return [m for m in SOURCES if m in rows]


def ranking(scores, order):
    # sorted is stable even for a perfect tie
    return sorted(order, key=scores.__getitem__)


def regret(rows, m):
    costs = {k: cost(s) for k, s in rows.items()}
    require(min(costs.values()) > 0, "invalid physical estimate")
    return F(costs[m], min(costs.values())) - 1


def prediction(rows, w):
    names = ordered(rows)
    return {m: score(rows[m], rows["default"], w) for m in names}


def train(training, groups):
    widths = {tag: groups[tag]["width"] for tag in training}
    require(
        set(training) == {k for k, x in groups.items() if x["population"] == "prior"}
        and len(training) == 14,
        "all prior tasks required",
    )
    matrix = {label: moments(rows) for label, rows in training.items()}
    losses = {p: {} for p in PENALTIES}
    folds = {}
    for width in sorted(set(widths.values())):
        held = sorted(k for k, v in widths.items() if v == width)
        learn = {k: m for k, m in matrix.items() if k not in held}
        require(
            set(learn).isdisjoint(held) and len(learn) + len(held) == 14, "fold overlap"
        )
        fold = {"train": sorted(learn), "test": held, "fits": {}}
        for p in PENALTIES:
            w = fit(learn, p)
            picks = {}
            for k in held:
                rows = training[k]
                select = ranking(prediction(rows, w), ordered(rows))[0]
                loss = regret(rows, select)
                losses[p][k] = loss
                picks[k] = {"choice": select, "regret": str(loss)}
            fold["fits"][p] = {"weights": list(map(str, w)), "validation": picks}
        folds[str(width)] = fold
    summary = {p: mean(v.values()) for p, v in losses.items()}
    best = min(PENALTIES, key=summary.__getitem__)
    final = fit(matrix, best)
    return {
        "features": list(FEATURES),
        "feature_scale": SCALE,
        "folds": folds,
        "validation_loss": {k: str(v) for k, v in summary.items()},
        "penalty_order": list(PENALTIES),
        "penalty": best,
        "weights": list(map(str, final)),
    }


def compare(a, b):
    return (a > b) - (a < b)


def disagreements(rows):
    ordered_names = ordered(rows)
    proxies = {k: pre(v) for k, v in rows.items()}
    comparisons = {
        f"{p}/{q}": {"opposite": 0, "agree": 0, "ties": 0}
        for p, q in combinations(PROXIES, 2)
    }
    pairs = []
    total = 0
    for i, j in combinations(ordered_names, 2):
        total += 1
        signs = {k: compare(proxies[i][k], proxies[j][k]) for k in PROXIES}
        if {-1, 1} <= set(signs.values()):
            pairs.append([i, j])
        for p, q in combinations(PROXIES, 2):
            v = signs[p] * signs[q]
            comparisons[p + "/" + q][{-1: "opposite", 0: "ties", 1: "agree"}[v]] += 1
    return {
        "total": total,
        "count": len(pairs),
        "opposing": pairs,
        "pairwise": comparisons,
    }


def assign(tags, groups):
    arms = {k: groups[k]["population"] for k in tags}
    for op in issue.LEVELS:
        reserve = [
            k for k in arms if groups[k]["operation"] == op and arms[k] == "reserve"
        ]
        require(len(reserve) == 2, "missing reserve")
        stress, other = sorted(
            reserve, key=lambda k: (-tags[k]["count"], groups[k]["draw"])
        )
        arms[stress] = "stress"
        arms[other] = "remainder"
    return arms


def choose(rows, group, w):
    names = ordered(rows)
    require(tuple(names) == members(group), "decision set")
    scores = prediction(rows, w)
    data = {m: pre(rows[m]) for m in names}
    table = {}
    for k in (*PROXIES, "area", "product"):
        table[k] = ranking({m: data[m][k] for m in names}, names)
    table["fitted"] = ranking(scores, names)
    choices = {m: group["decisions"][m]["alias"] for m in SOURCES}
    # The source names one of its generator policies "depth". A minimum
    # generic logic depth is a different policy.
    choices.update(
        {("logic_depth" if k == "depth" else k): v[0] for k, v in table.items()}
    )
    require(len(choices) == len(SOURCES) + len(table), "policy key collision")
    return {
        "sources": {m: rows[m]["source"] for m in names},
        "features": {
            m: list(map(str, features(data["default"], data[m]))) for m in names
        },
        "proxy": {m: {k: str(v) for k, v in data[m].items()} for m in names},
        "scores": {m: str(v) for m, v in scores.items()},
        "ranking": table,
        "choices": choices,
    }


def freeze(board, inputs):
    groups = board["tasks"]
    require(set(groups) == set(inputs), "missing tasks")
    sets = {}
    for k, g in groups.items():
        run = inputs[k]
        prior = g["population"] == "prior"
        require(
            run["case"] == k and run["phase"] == ("prior" if prior else "new"),
            "wrong cohort",
        )
        rows = run["results"]
        require(
            set(rows) == set(members(g))
            and all(
                s["source"] == g["decisions"][m]["task"]["sha256"]
                for m, s in rows.items()
            ),
            "source alignment",
        )
        require(
            all(
                set(s)
                == (
                    {"fpga", "source", "ideal", "layouts"}
                    if prior
                    else {"fpga", "source", "ideal"}
                )
                for s in rows.values()
            ),
            "premature route or missing evidence",
        )
        sets[k] = rows
    training = {k: v for k, v in sets.items() if groups[k]["population"] == "prior"}
    model = train(training, groups)
    w = tuple(map(F, model["weights"]))
    future = {k: v for k, v in sets.items() if k not in training}
    draws = {k: disagreements(v) for k, v in future.items()}
    arms = assign(draws, groups)
    plans = {
        k: {"arm": arms[k], "disagreements": draws[k], **choose(v, groups[k], w)}
        for k, v in future.items()
    }
    return {
        "schema": "sv-trace-prediction-1",
        "physical": False,
        "submitted": False,
        "roster": issue.LOCK,
        "protocol": board["plan"],
        "learned_from": "isolated_simulated_asic_only",
        "prescreen": digest(formatted(inputs)),
        "model": model,
        "tasks": plans,
    }
