"""Freeze scarce verification choices on one device at a time, using development responses only."""

from fractions import Fraction as Q
from itertools import combinations
from statistics import median_high, median_low

from . import data as d

PPB = 10**9
FOUR = range(4)
PAIRS = tuple(combinations(FOUR, 2))
POINT = ("center", "median", "nearest", "fast", "ridge")
SINGLES = (*POINT, "residual")
SLATES = (*POINT, "training", "robust", "residual")
RULES = tuple(
    (size, name) for size, methods in ((1, SINGLES), (2, SLATES)) for name in methods
)


def cost(val):
    f, current = val
    return abs(current) / (f * f)


def feature(raw):
    d.need(len(raw) == 4 and min(raw) > 0, "positive quartet")
    total = sum(raw)
    return tuple(round(Q(4 * PPB * x, total)) - PPB for x in raw)


def period_costs(values, menu):
    return tuple(1 / values[t][0] for t in menu)


def costs(values, menu):
    return tuple(cost(values[t]) for t in menu)


def penalties(values, pick):
    best = min(values)
    chosen = min(values[i] for i in pick)
    return round(PPB * Q(chosen - best, best)), int(chosen > best)


def order(vector):
    return sorted(FOUR, key=lambda j: (vector[j], j))


def mean(rows):
    return tuple(Q(sum(column), len(rows)) for column in zip(*rows, strict=True))


def minus(a, b):
    return tuple(x - y for x, y in zip(a, b, strict=True))


def dot(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))


def solve(matrix, rhs):
    n = len(rhs)
    work = [[*map(Q, row), Q(y)] for row, y in zip(matrix, rhs, strict=True)]
    # Positive definite after shrinkage. The unregularized, zero-scatter
    # case is handled by the caller before solving this system.
    for j in range(n):
        diag = work[j][j]
        d.need(diag > 0, "nonpositive pivot")
        work[j] = [v / diag for v in work[j]]
        for k in range(n):
            if k != j:
                work[k] = minus(work[k], [work[k][j] * v for v in work[j]])
    return tuple(row[-1] for row in work)


def weights(training, x):
    xc = mean(training)
    centered = [minus(t, xc) for t in training]
    n = len(centered)
    gram = [[dot(a, b) for b in centered] for a in centered]
    penalty = sum(gram[i][i] for i in range(n)) / (8 * (n - 1))
    baseline = Q(1, n)
    if not penalty:
        return (baseline,) * n
    for i, row in enumerate(gram):
        row[i] += penalty
    fit = solve(gram, [dot(row, minus(x, xc)) for row in centered])
    d.need(sum(fit) == 0, "ridge centering")
    return tuple(baseline + t for t in fit)


def weighted(w, rows):
    return tuple(dot(w, col) for col in zip(*rows, strict=True))


def anchor(record):
    return feature(tuple(t[0] * cost(record[t]) for t in d.CAL))


def calibration(fit, donors):
    x = {u: anchor(fit[u]) for u in (*donors, *d.HELD)}
    train = [x[u] for u in donors]
    held = {u: weights(train, x[u]) for u in d.HELD}
    ali = {u: weights([x[v] for v in donors if v != u], x[u]) for u in donors}
    matches = {}
    for u in d.HELD:

        def distance(v, asked=x[u]):
            delta = minus(asked, x[v])
            return dot(delta, delta), v

        matches[u] = min(donors, key=distance)
    return held, ali, matches


def menus_for_supply(v, fit, donors):
    pool = d.allocation()[v]
    for n in range(4):
        yield "reference", n, pool[n * 4 : n * 4 + 4], None
    other = pool[16:]
    per = {u: [cost(fit[u][t]) for t in other] for u in donors}
    sums = {u: sum(values) for u, values in per.items()}

    # The 64/m multiplier is common to every sort key.
    def metric(j):
        return (sum(per[u][j] / sums[u] for u in donors), other[j])

    indices = sorted(range(64), key=metric)
    proposals = []
    for number in range(16):
        # Original hash order is the input order in 'other'.
        menu = tuple(other[i] for i in sorted(indices[4 * number : 4 * number + 4]))
        values = [costs(fit[u], menu) for u in donors]
        winners = [order(x)[0] for x in values]
        splits = sum(a != b for a, b in combinations(winners, 2))
        center = order(mean([feature(y) for y in values]))[0]
        worst = max(penalties(y, (center,))[0] for y in values)
        proposals.append(((-splits, -worst, number), menu))
    for (a, b, n), menu in sorted(sorted(proposals)[:4], key=lambda t: t[0][2]):
        yield "disagreement", n, menu, (-a, -b)


def reserve(score, errors, size):
    choices = combinations(FOUR, size)
    rows = [score] + [
        tuple(a + b for a, b in zip(score, e, strict=True)) for e in errors
    ]

    def risk(pick):
        losses = [min(row[j] for j in pick) - min(row) for row in rows]
        return max(losses), sum(losses), losses[0], pick

    return min(choices, key=risk)


def forecast(menu, fit, donors, cal):
    held, omit, nearest = cal
    raw = {u: costs(fit[u], menu) for u in donors}
    obs = {u: feature(raw[u]) for u in donors}
    rows = list(obs.values())
    center = mean(rows)
    mid = tuple(
        Q(median_low(col) + median_high(col), 2) for col in zip(*rows, strict=True)
    )
    speed = mean([feature(period_costs(fit[u], menu)) for u in donors])
    errors = []
    for u in donors:
        est = weighted(omit[u], [obs[v] for v in donors if v != u])
        errors.append(minus(obs[u], est))
    losses = {pick: [penalties(y, pick)[0] for y in raw.values()] for pick in PAIRS}
    low_mean = min(PAIRS, key=lambda p: (sum(losses[p]), max(losses[p]), p))
    low_worst = min(PAIRS, key=lambda p: (max(losses[p]), sum(losses[p]), p))
    for u in d.HELD:
        ridge = weighted(held[u], rows)
        scores = {
            "center": center,
            "median": mid,
            "nearest": obs[nearest[u]],
            "fast": speed,
            "ridge": ridge,
        }
        choices = {
            (size, name): tuple(sorted(order(vec)[:size]))
            for name, vec in scores.items()
            for size in (1, 2)
        }
        choices[2, "training"] = low_mean
        choices[2, "robust"] = low_worst
        for size in (1, 2):
            choices[size, "residual"] = reserve(ridge, errors, size)
        d.need(choices.keys() == set(RULES), "rule inventory")
        yield u, scores, choices


def token(pick):
    return "+".join(map(str, pick))


def design(blob):
    fit = d.load_table(blob)
    donors = d.devices(fit)
    cal = calibration(fit, donors)
    rows = []
    for v in d.VOLTAGES:
        for panel, group, menu, stress in menus_for_supply(v, fit, donors):
            rows.append((v, panel, group, menu, stress))
    return fit, donors, cal, rows


def issue(blob):
    fit, donors, cal, designs = design(blob)
    menus = [
        [
            "id",
            "panel",
            "group",
            "supply",
            "winner_disagreements",
            "worst_center_ppb",
            *(f"{name}{i}" for i in FOUR for name in ("x", "y")),
        ]
    ]
    decisions = [["id", "dut", *(f"{n}_{rule}" for n, rule in RULES)]]
    preds = [["id", "dut", "rule", "y0", "y1", "y2", "y3"]]
    issued = {}
    for key, (v, panel, group, menu, stress) in enumerate(designs):
        menus.append(
            [
                key,
                panel,
                group,
                v,
                *(stress if stress is not None else ("", "")),
                *(z for _, a, b in menu for z in (a, b)),
            ]
        )
        for u, scores, choices in forecast(menu, fit, donors, cal):
            decisions.append([key, u, *(token(choices[q]) for q in RULES)])
            preds.extend([key, u, name, *scores[name]] for name in POINT)
            issued[key, u] = scores, choices
    targets = tuple(row[3] for row in designs)
    d.labels(targets)
    ans = {
        "menus.csv": d.encode(menus),
        "choices.csv": d.encode(decisions),
        "predictions.csv": d.encode(preds),
    }
    changed = {}
    for panel in d.PANELS:
        ids = [(key, u) for (key, u) in issued if designs[key][1] == panel]
        changed[panel] = {
            f"{n}_{r}": sum(issued[k][1][n, r] != issued[k][1][n, "ridge"] for k in ids)
            for n, r in RULES
        }
    ans["issue.json"] = d.pretty(
        {
            "source": d.CREDIT,
            "experiment": "shortlist-1",
            "scope": "historical same-device settings only",
            "silicon_verdict_measurements": 0,
            "fabrication_authorized": False,
            "plan": "e2c5f5154428b77d6db3142807b19b65913a526c",
            "fit_sha256": d.digest(blob),
            "donors": donors,
            "excluded_development": [u for u in d.TRAIN if u not in donors],
            "nearest": cal[2],
            "changes_from_ridge": changed,
            "held_devices": d.HELD,
            "calibration_per_held": 4,
            "menus": len(targets),
            "labels_per_held": sum(map(len, targets)),
            "device_menus": len(issued),
            "sha256": {p: d.digest(data) for p, data in ans.items()},
        }
    )
    return ans, designs, issued, fit
