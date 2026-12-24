"""Turn a minimizing unordered set into an executable, independently checked circuit."""

import argparse
from functools import lru_cache
from itertools import combinations

from ..program import canonical, evaluate, exact, need, sha
from . import fixed, frame

TABLE = frame.HERE / "minima.txt"
PROGRAMS = frame.HERE / "witnesses.json"


@lru_cache(None)
def operations(a, b):
    return [a & b, (255 - a) & b, a & (255 - b), (255 - a) & (255 - b), a ^ b]


def check(outputs, solution):
    need(set(solution) == {"gates", "roots", "charge"}, "solution keys")
    gates, roots = solution["gates"], solution["roots"]
    need(type(gates) is list and len(gates) <= 10, "gate bound")
    price = 0
    for h, g in enumerate(gates, 3):
        need(type(g) is list and len(g) == 3, "gate format")
        a, b, op = g
        need(exact(b, h) and exact(a, b) and exact(op, 5), "illegal instruction")
        price += 17 if op == 4 else 10
    need(
        type(roots) is list
        and len(roots) == 2
        and all(type(k) is int and -2 <= k < 2 * (3 + len(gates)) for k in roots),
        "bad roots",
    )
    need(type(solution["charge"]) is int and price == solution["charge"], "price")
    for r in range(8):
        value = evaluate(gates, roots, 3, r)
        need(
            value == sum(((out >> r) & 1) << i for i, out in enumerate(outputs)),
            "wrong answer",
        )
    return price


def compile_program(outputs, nodes, cost):
    @lru_cache(None)
    def build(remaining, budget):
        if not remaining:
            return () if budget == 0 else None
        if not 10 * len(remaining) <= budget <= 17 * len(remaining):
            return None
        for x in remaining:
            rest = tuple(y for y in remaining if x != y)
            possible = set()
            for a, b in combinations(frame.AXES + rest, 2):
                possible.update(
                    17 if k == 4 else 10
                    for k, v in enumerate(operations(a, b))
                    if frame.norm(v) == x
                )
            for delta in sorted(possible):
                trial = build(rest, budget - delta)
                if trial is not None:
                    return trial + ((x, delta),)
        return None

    sequence = build(tuple(sorted(nodes)), cost)
    need(sequence is not None, "no legal predecessor")
    live = list(frame.AXES)
    gates = []
    for x, delta in sequence:
        a, b, k = next(
            (a, b, k)
            for a, b in combinations(range(len(live)), 2)
            for k, v in enumerate(operations(live[a], live[b]))
            if frame.norm(v) == x and (17 if k == 4 else 10) == delta
        )
        gates.append([a, b, k])
        live.append(operations(live[a], live[b])[k])
    roots = [
        next(
            2 * i + int(x != target)
            for i, x in enumerate(live)
            if frame.norm(x) == frame.norm(target)
        )
        for target in outputs
    ]
    program = {"gates": gates, "roots": roots, "charge": cost}
    check(outputs, program)
    return program


def parse(raw):
    result = {}
    for row in raw.splitlines():
        a, b, cost, x, y, *nodes = map(int, row.split())
        need(
            (a, b) not in result
            and len(nodes) == len(set(nodes)) <= 7
            and {x, y} <= set(nodes),
            "bad state",
        )
        need(all(0 < k < 128 and k not in (15, 51, 85) for k in nodes), "column range")
        result[a, b] = (cost, x, y, nodes)
    cases = frame.checked()["cases"]
    required = {tuple(r["class"]) for r in cases} | {(23, 105)}
    need(set(result) == required and len(required) == 258, "wrong classes")
    return result


def construct(raw):
    records = parse(raw)
    cases = frame.checked()["cases"]
    answers = []
    for case in [*cases, {"class": [23, 105], "outputs": [150, 232]}]:
        a, b = case["class"]
        cost, x, y, nodes = records[a, b]
        target = case["outputs"]
        # One common change of primary inputs must transform both outputs.
        names = frame.ordered(*target)
        mapping = next(g for g in frame.group() if frame.ordered(g[x], g[y]) == names)
        columns = [frame.norm(mapping[z]) for z in nodes]
        program = compile_program(target, columns, cost)
        answers.append({"case": case["class"], "outputs": target, "solution": program})
    return answers


def verify(lower=False):
    answers = construct(TABLE.read_text())
    need(canonical(answers) == PROGRAMS.read_bytes(), "witness drift")
    if lower:
        prices = {tuple(a["outputs"]): a["solution"]["charge"] for a in answers}
        need(len(prices) == 258, "redundant presentation")
        counts = fixed.verify(prices)
        print("fixed input prices and state counts", counts, flush=True)
    return answers


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check-lower", action="store_true")
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    args = cli.parse_args()
    if args.record:
        data = construct(TABLE.read_text())
        with PROGRAMS.open("xb") as output:
            output.write(canonical(data))
    answers = verify(args.check_lower)
    print(
        "checked", len(answers), "programs including the excluded adder", sha(PROGRAMS)
    )
