"""Preserve the option of a third comparison independent of all cost forecasts."""

from fractions import Fraction as Q
from itertools import combinations, product

from . import check, solver
from .data import ONE, digest, require, validate


def contract(p):
    validate(p)
    t = p["tests"]
    require(
        len(p["names"]) == p.get("ranked", 4) == 4
        and len(t) == 6
        and p["budget"] == 2
        and len({tuple(sorted(v[:2])) for v in t}) == 6
        and all(a == b and w == t[0][4] and fee == 1 for i, j, a, b, w, fee in t),
        "need four choices, six equally precise unit comparisons and two initial tests",
    )
    return 1 + Q(t[0][4], ONE)


def plan(p):
    factor = contract(p)
    s = solver.Solver(p)
    results = {}
    bad = {}
    for a, b in combinations(range(6), 2):
        t = p["tests"]
        if not set(t[a][:2]).isdisjoint(t[b][:2]):
            continue
        states = [((a, i), (b, j)) for i, j in product(range(2), repeat=2)]
        live = [v for v in states if s.node(v)]
        value, adverse = max((s.stop(v)[0], v) for v in live)
        bad[f"{a}-{b}"] = {
            "bits": [x for _, x in adverse],
            "worlds": [[str(x), list(map(str, y))] for _, x, y in s.node(adverse)],
        }
        results[value, a, b] = [s.stop(v)[1] if v in live else None for v in states]
    cost, left, right = min(results)
    return {
        "format": "reserve-1",
        "input": digest(p),
        "tests": [left, right],
        "ratio": str(cost),
        "fallback": str(factor * factor),
        "choices": results[cost, left, right],
        "witnesses": bad,
    }


def verify(p, doc):
    f = contract(p)
    require(
        set(doc)
        == {"format", "input", "tests", "ratio", "fallback", "choices", "witnesses"}
        and doc["format"] == "reserve-1"
        and doc["input"] == digest(p)
        and doc["fallback"] == str(f * f),
        "wrong fallback contract",
    )
    goal = check.ratio(doc["ratio"])
    require(goal >= 1, "bad target")
    ids = doc["tests"]
    t = p["tests"]
    require(
        type(ids) is list
        and len(ids) == 2
        and all(type(i) is int and 0 <= i < 6 for i in ids)
        and ids[0] < ids[1]
        and len({u for i in ids for u in t[i][:2]}) == 4,
        "overlapping tests",
    )
    cells = list(check.stripes(p))
    require(type(doc["choices"]) is list and len(doc["choices"]) == 4, "history count")
    for bits, choice in zip(product(range(2), repeat=2), doc["choices"], strict=True):
        edges = [check.assertion(p, i, b) for i, b in zip(ids, bits, strict=True)]
        if choice is None:
            require(not check.exists(4, edges, cells), "false contradiction")
        else:
            require(
                type(choice) is int
                and 0 <= choice < 4
                and check.exists(4, edges, cells),
                "unreachable",
            )
            for j in range(4):
                require(
                    not check.exists(4, edges + [(j, choice, 1 / goal, True)], cells),
                    "weaker than promised",
                )
        # All four replies, even those a wrong forecast deems impossible.
        u = final(p, ids, bits)
        for b in (0, 1):
            d = check.paths(4, edges + [check.assertion(p, u, b)])
            root = t[u][b]
            require(
                d
                and {j for i, j, c, _ in d if i == root and c <= f * f}
                == set(range(4)),
                "unprotected branch",
            )
    proof = doc["witnesses"]
    require(type(proof) is dict and len(proof) == 3, "matching count")
    for a in range(6):
        if 0 not in t[a][:2]:
            continue
        b = next(u for u in range(6) if len(set(t[a][:2] + t[u][:2])) == 4)
        x, y = sorted([a, b])
        data = proof[f"{x}-{y}"]
        bits = data["bits"]
        require(
            set(data) == {"bits", "worlds"}
            and type(bits) is list
            and len(bits) == 2
            and all(type(v) is int and v in (0, 1) for v in bits),
            "incorrect lower answers",
        )
        history = [(x, bits[0]), (y, bits[1])]
        require(
            type(data["worlds"]) is list and len(data["worlds"]) == 4, "choice count"
        )
        for i, (at, values) in enumerate(data["worlds"]):
            v = [check.ratio(q) for q in values]
            require(
                v[i] >= goal * check.world(p, history, check.ratio(at), v),
                "failed lower witness",
            )
    return 2


def final(p, ids, bits):
    tests = p["tests"]
    winners = {tests[i][b] for i, b in zip(ids, bits, strict=True)}
    return next(u for u, test in enumerate(tests) if set(test[:2]) == winners)


def follow(p, d, answers):
    require(
        len(answers) <= 3 and all(c in "LR" for c in answers),
        "use up to three L or R answers",
    )
    bits = [int(c == "R") for c in answers]
    n = p["names"]
    t = p["tests"]
    if len(bits) < 2:
        test = d["tests"][len(bits)]
        i, j = t[test][:2]
        return f"Test {test} · {n[i]} (L) against {n[j]} (R)"
    u = final(p, d["tests"], bits[:2])
    if len(bits) == 3:
        return "Forecast-independent choice · " + n[t[u][bits[2]]]
    opt = d["choices"][2 * bits[0] + bits[1]]
    msg = (
        "HOLD · responses contradict forecast"
        if opt is None
        else "Conditional on forecast · " + n[opt]
    )
    i, j = t[u][:2]
    return msg + f"\n  Reserve test {u} · {n[i]} (L) against {n[j]} (R)"
