"""An adaptive querying policy. The only test-time access to costs is observe()."""

import itertools
from fractions import Fraction

METHODS = ("signed", "split", "direct", "binary", "fold")
CONTEXTS = ("base-left", "base-right", "names-left", "names-right")
SEQUENCE = tuple(range(4))
PERMUTATIONS = tuple(itertools.permutations(SEQUENCE))
STRATEGIES = ("adaptive", "one_shot", "historical", "canonical")
LIMIT = 20_000_000


def need(test, why):
    if not test:
        raise ValueError(why)


def point(name):
    a, b = name[1:].split("x")
    return int(a), int(b)


def rank(descriptors):
    need(set(descriptors) == set(METHODS), "method set")
    for item in descriptors.values():
        need(
            set(item) == {"ideal", "limits", "spread"}
            and type(item["ideal"]) is int
            and item["ideal"] > 0
            and type(item["limits"]) is int
            and item["limits"] >= 0
            and len(item["spread"]) == 8
            and min(item["spread"]) == 0
            and all(type(k) is int for k in item["spread"]),
            "descriptor",
        )
    return sorted(METHODS, key=lambda m: descriptors[m]["ideal"])


def descriptor(item):
    q = item["map"]["ideal"]
    low = min(q["setup_slack_fs"])
    need(q["period_fs"] == LIMIT - low, "inconsistent ideal estimate")
    return {
        "ideal": q["period_fs"],
        "limits": q["limit_violations"],
        "spread": [z - low for z in q["setup_slack_fs"]],
    }


def distance(descriptor, observed, row):
    old = row["descriptor"]
    d = 8 * abs(descriptor["ideal"] - old["ideal"]) + 400000 * abs(
        min(12, descriptor["limits"]) - min(12, old["limits"])
    )
    d += sum(
        abs(a - b) for a, b in zip(descriptor["spread"], old["spread"], strict=True)
    )
    d += 32 * sum(
        abs(x - descriptor["ideal"] - row["discrepancy"][j])
        for j, x in observed.items()
    )
    return d


def cost(permutation, vector, limit):
    for i, j in enumerate(permutation, 1):
        if vector[j] >= limit:
            return i
    return len(permutation)


def predict(descriptor, observed, limit, training):
    need(
        len(training) >= 8
        and len(observed) < 4
        and all(j in SEQUENCE and value < limit for j, value in observed.items()),
        "information state",
    )
    unused = tuple(i for i in SEQUENCE if i not in observed)
    ranked = sorted(
        training, key=lambda q: (distance(descriptor, observed, q), point(q["task"]))
    )
    profiles = [[descriptor["ideal"] + x for x in q["discrepancy"]] for q in ranked[:8]]

    def key(order):
        return (
            sum(cost(order, v, limit) for v in profiles),
            -sum(v[order[0]] for v in profiles),
            order,
        )

    return min(itertools.permutations(unused), key=key)


def fit(cases):
    """Fit the best common ordering for each method, from a full finite census."""
    records = {m: [] for m in METHODS}
    for row in cases.values():
        upper = None
        for m in rank(row["descriptors"]):
            v = row["costs"][m]
            need(
                len(v) == 4 and all(type(x) is int and 0 < x <= LIMIT for x in v),
                "training layout",
            )
            if upper is not None:
                records[m].append((upper, v))
            upper = min(upper or LIMIT, max(v))

    def score(m, p):
        return sum(cost(p, v, u) for u, v in records[m])

    return {m: list(min(PERMUTATIONS, key=lambda p: (score(m, p), p))) for m in METHODS}


def profiles(cases):
    return {
        m: [
            {
                "task": t,
                "descriptor": q["descriptors"][m],
                "discrepancy": [
                    x - q["descriptors"][m]["ideal"] for x in q["costs"][m]
                ],
            }
            for t, q in sorted(cases.items(), key=lambda v: point(v[0]))
        ]
        for m in METHODS
    }


def blind_order(strategy, descriptor, current, observed, training, fixed, original):
    need(strategy in STRATEGIES, "unknown policy")
    if current is None or strategy == "canonical":
        order = SEQUENCE
    elif strategy == "historical":
        order = fixed
    elif strategy == "one_shot" and original:
        order = original
    else:
        order = predict(descriptor, observed, current, training)
    return tuple(k for k in order if k not in observed)


def run(descriptors, observe, settings, strategy):
    """The observer is a function of method and context only. No outcome array here."""
    upper = None
    choice = None
    trace = []
    for m in rank(descriptors):
        observed = {}
        initial = ()
        while len(observed) < 4:
            order = blind_order(
                strategy,
                descriptors[m],
                upper,
                observed,
                settings["profiles"][m],
                settings["fixed"][m],
                initial,
            )
            need(
                set(order) == set(SEQUENCE) - set(observed)
                and len(order) == 4 - len(observed),
                "omitted or repeated route",
            )
            if not observed:
                initial = order
            j = order[0]
            period = observe(m, j)
            need(type(period) is int and 0 < period <= LIMIT, "invalid cost")
            observed[j] = period
            trace.append([m, j, period])
            if upper is not None and period >= upper:
                break
        if len(observed) == 4 and (upper is None or max(observed.values()) < upper):
            upper = max(observed.values())
            choice = m
    result = {"winner": choice, "optimum": upper, "trace": trace, "calls": len(trace)}
    verify(result)
    return result


def verify(record):
    """Check without the map, learning model or any missing period."""
    winner = record["winner"]
    cells = {m: {} for m in METHODS}
    for m, j, x in record["trace"]:
        need(
            m in cells
            and type(j) is int
            and j in SEQUENCE
            and j not in cells[m]
            and type(x) is int
            and 0 < x <= LIMIT,
            "invalid observation",
        )
        cells[m][j] = x
    need(
        type(record["calls"]) is int
        and record["calls"] == sum(map(len, cells.values())),
        "cost",
    )
    value = record["optimum"]
    need(
        winner in cells
        and type(value) is int
        and 1 < value < LIMIT
        and len(cells[winner]) == 4
        and max(cells[winner].values()) == value,
        "winner incomplete",
    )
    need(
        all(max(row.values(), default=0) >= value for row in cells.values()),
        "rival not eliminated",
    )
    return True


def authenticate(record, costs):
    """Compare the partial proof to source cells after the blind check."""
    verify(record)
    need(all(costs[m][j] == v for m, j, v in record["trace"]), "forged observation")
    return True


def expectation(case):
    current = None
    total = Fraction(4)
    for m in rank(case["descriptors"]):
        v = case["costs"][m]
        if current is not None:
            hits = sum(x >= current for x in v)
            total += Fraction(5, hits + 1) if hits else 4
        current = min(current or LIMIT, max(v))
    return total


def witness(case):
    """An attaining eight-observation proof, constructed only after the census."""
    v = case["costs"]
    winner = min(rank(case["descriptors"]), key=lambda m: max(v[m]))
    value = max(v[winner])
    trace = [[winner, j, v[winner][j]] for j in SEQUENCE]
    for m in METHODS:
        if m != winner:
            i = next(j for j in SEQUENCE if v[m][j] >= value)
            trace.append([m, i, v[m][i]])
    result = {"winner": winner, "optimum": value, "trace": trace, "calls": 8}
    verify(result)
    return result
