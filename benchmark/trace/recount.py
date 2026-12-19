"""Independent recount of the selection experiment.

This module uses an integer design matrix, explicit determinant expansion and
rational comparisons. It shares no estimator, feature, sampling or scoring code
with the prospective selector. The inputs are observations and the public plan.
"""

from fractions import Fraction
from hashlib import sha256
from itertools import combinations, permutations

from manufacturing.records import require

S = 1000000
PENALTIES = ["infinite", "1", "1/16", "1/256", "1/4096"]
METRICS = ("ticks", "depth", "period", "inverse_fpga")


def nearest(q):
    unit, left = divmod(S * q.numerator, q.denominator)
    if 2 * left > q.denominator or (2 * left == q.denominator and unit % 2):
        unit += 1
    return unit


def det(a):
    n = len(a)
    answer = 0
    for p in permutations(range(n)):
        parity = sum(p[i] > p[j] for i, j in combinations(range(n), 2))
        total = (-1) ** parity
        for i, k in enumerate(p):
            total *= a[i][k]
        answer += total
    return answer


def rerank(x, values):
    return [v for _, _, v in sorted((values[k], i, k) for i, k in enumerate(x))]


def reparse(rows, order, prior):
    base = {}
    costs = {}
    for name in order:
        t = rows[name]
        d = t["ideal"]
        period = max(d["ideal"][c]["period_fs"] for c in ("tt", "ss", "ff"))
        area = d["area_nm2"]
        med = sorted(p[0] for p in t["fpga"]["seeds_khz_lc"].values())[1]
        base[name] = {
            "inverse_fpga": Fraction(1, med),
            "area": area,
            "period": period,
            "ticks": d["simulation"]["ticks"],
            "depth": d["depth"],
            "product": area * period,
        }
        if prior:
            costs[name] = max(
                v["period_fs"] * t["layouts"][side]["area_nm2"]
                for side in ["left", "right"]
                for v in t["layouts"][side]["timing"].values()
            )
        else:
            require("layouts" not in t, "target data in design")
    ref = base["default"]
    x = {}
    ratio = {}
    for name in order:
        row = base[name]
        x[name] = [
            nearest(Fraction(row[k], ref[k]) - 1)
            for k in ("area", "period", "depth", "inverse_fpga")
        ]
        ratio[name] = Fraction(row["product"], ref["product"])
    return base, costs, x, ratio


def fit(records, held, penalty):
    if penalty == "infinite":
        return [Fraction(0)] * 4
    train = [v for k, v in records.items() if k not in held]
    sums = [[Fraction() for _ in range(5)] for _ in range(4)]
    for _, cost, x, relative in train:
        for name, predictors in x.items():
            y = nearest(Fraction(cost[name], cost["default"]) - relative[name])
            for a, v in enumerate(predictors):
                for b, z in enumerate([*predictors, y]):
                    sums[a][b] += Fraction(v * z, len(x))
    for i in range(4):
        sums[i][i] += Fraction(penalty) * len(train) * S**2
    main = det(sums)
    require(main > 0, "singular matrix")
    return [
        det([[row[j] if j != i else row[4] for j in range(4)] for row in sums]) / main
        for i in range(4)
    ]


def scores(weights, values):
    _, _, x, relative = values
    return {
        k: p + sum(weights[i] * x[k][i] for i in range(4)) / S
        for k, p in relative.items()
    }


def check(board, inputs, pred):
    all_keys = board["tasks"]
    methods = board["methods"]
    records = {}
    orders = {}
    pending = {}
    for key, group in all_keys.items():
        rows = inputs[key]["results"]
        previous = {}
        pool = group["decisions"]
        for method in methods:
            name = previous.setdefault(pool[method]["task"]["sha256"], method)
            require(pool[method]["alias"] == name, "alias error")
        orders[key] = list(previous.values())
        require(set(orders[key]) == set(rows), "unique set")
        prior = group["population"] == "prior"
        (records if prior else pending)[key] = reparse(rows, orders[key], prior)
    info = pred["model"]
    require(
        (len(records), len(pending)) == (14, 24) and set(pending) == set(pred["tasks"]),
        "coverage",
    )
    losses = {}
    for p in PENALTIES:
        regrets = []
        for n in range(16, 73, 8):
            fold = info["folds"][str(n)]
            held = {k for k in records if k.endswith("-" + str(n))}
            require(
                held == set(fold["test"]) and set(fold["train"]) == set(records) - held,
                "fold",
            )
            w = fit(records, held, p)
            stage = fold["fits"][p]
            require(list(map(str, w)) == stage["weights"], "coefficient mismatch")
            for k in sorted(held):
                best = rerank(orders[k], scores(w, records[k]))[0]
                values = records[k][1]
                loss = Fraction(values[best], min(values.values())) - 1
                regrets.append(loss)
                require(
                    stage["validation"][k] == {"choice": best, "regret": str(loss)},
                    "ranking error",
                )
        losses[p] = sum(regrets) / 14
        require(
            len(regrets) == 14 and str(losses[p]) == info["validation_loss"][p],
            "validation loss",
        )
    winner = min(PENALTIES, key=losses.get)
    weights = fit(records, set(), winner)
    require(
        winner == info["penalty"] and list(map(str, weights)) == info["weights"],
        "final model",
    )
    disagree = {}
    for k, r in pending.items():
        item = pred["tasks"][k]
        order = orders[k]
        s = scores(weights, r)
        require({a: str(v) for a, v in s.items()} == item["scores"], "score drift")
        require(item["ranking"]["fitted"] == rerank(order, s), "new ranking")
        for m in methods:
            require(
                item["choices"][m] == all_keys[k]["decisions"][m]["alias"],
                "fixed recommendation",
            )
        proxy = r[0]
        pairs = []
        for a, b in combinations(order, 2):
            differences = [proxy[a][j] - proxy[b][j] for j in METRICS]
            if min(differences) < 0 < max(differences):
                pairs.append([a, b])
        disagree[k] = len(pairs)
        require(
            item["disagreements"]["opposing"] == pairs
            and item["disagreements"]["count"] == len(pairs),
            "proxy conflict",
        )
        for m in (*METRICS, "area", "product", "fitted"):
            observed = s if m == "fitted" else {a: proxy[a][m] for a in order}
            ranking = rerank(order, observed)
            require(
                item["ranking"][m] == ranking
                and item["choices"]["logic_depth" if m == "depth" else m] == ranking[0],
                "recommendation",
            )
    for family in ("add", "sub", "cin", "addsub", "fir3", "fir5"):
        keys = [k for k in pending if k.split("-")[0] == family]
        keys.sort(key=lambda k: sha256(("sv-trace-2026-1/" + k).encode()).digest())
        keys[2:] = sorted(keys[2:], key=lambda k: -disagree[k])
        require(
            [pred["tasks"][k]["arm"] for k in keys]
            == ["reference", "reference", "stress", "remainder"],
            "sample",
        )
    return {
        "prior": len(records),
        "prospective": len(pending),
        "predicted": sum(len(orders[k]) for k in pending),
        "penalty": winner,
        "disagreements": sum(disagree.values()),
        "validation_choices": 70,
    }
