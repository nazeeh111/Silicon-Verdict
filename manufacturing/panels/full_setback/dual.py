"""Certify one-axis area bounds independently by balancing integer face weights."""

from collections import deque
from itertools import pairwise

from manufacturing.density import combine as C
from manufacturing.records import require

from . import inputs as I


def balance(weights, arcs):
    """Route every positive unit along tight inequalities to a negative unit."""
    residual = [{} for _ in weights]
    total = sum(x for x in weights if x > 0)
    for u, v in sorted(arcs):
        residual[u][v] = total
        residual[v].setdefault(u, 0)
    need = [max(0, -x) for x in weights]
    for start, supply in enumerate(weights):
        while supply > 0:
            prev = {start: None}
            q = deque([start])
            while q:
                node = q.popleft()
                if need[node]:
                    break
                for nxt, capacity in residual[node].items():
                    if capacity and nxt not in prev:
                        q.append(nxt)
                        prev[nxt] = node
            else:
                raise ValueError("uncertified axis bound")
            path = [node]
            while path[-1] != start:
                path.append(prev[path[-1]])
            edges = list(pairwise(reversed(path)))
            amount = min(supply, need[node], *(residual[u][v] for u, v in edges))
            for u, v in edges:
                residual[u][v] -= amount
                residual[v][u] += amount
            need[node] -= amount
            supply -= amount
    require(not any(need), "unmatched weights")
    # Check the resulting dual on the original constraints. Cancel opposing flows.
    net = [0] * len(weights)
    for u, v in arcs:
        amount = total - residual[u][v]
        if amount > 0:
            net[u] += amount
            net[v] -= amount
    require(net == weights, "incorrect balance")
    return total


def certify(axis, initial, output, metal):
    require(
        axis in ("x", "y") and len(output) == len(initial), "invalid axis assignment"
    )
    C.verify(output, metal, I.WIDTH, I.HEIGHT)

    def turn(group):
        return list(group) if axis == "x" else [(y, x, v, u) for x, y, u, v in group]

    before, after, wires = map(turn, (initial, output, metal))
    edge = (I.WIDTH if axis == "x" else I.HEIGHT) - 420
    swept = []
    weights = [0]
    arcs = set()
    for i, (old, new) in enumerate(zip(before, after, strict=True)):
        x, y, u, v = new
        require((old[1], old[3]) == (y, v), "orthogonal move")
        swept.append((min(old[0], x), y, max(old[2], u), v))
        left, right = 2 * i + 1, 2 * i + 2
        weights.extend([y - v, v - y])
        if x == 420:
            arcs.add((0, left))
        if u == edge:
            arcs.add((right, 0))
        if u - x == 5000:
            arcs.add((right, left))
        if u - x == 1000:
            arcs.add((left, right))
    # A continuous slide across a wire is excluded. Crossing fills must have
    # had overlapping swept boxes even if the endpoints were both clear.
    require(next(C.edges(swept, wires), None) is None, "changed wire order")
    for i, j in C.edges(swept, swept):
        if i < j:
            require(
                (before[i][0] < before[j][0]) == (after[i][0] < after[j][0]),
                "changed fill order",
            )
    # Test physical collisions at one more grid step, without using the
    # optimizer's clearance table, list of active rules or min-cut code.
    grown = [(x - 5, y, u + 5, v) for x, y, u, v in after]
    for i, j in C.edges(grown, wires):
        arcs.add((0, 2 * i + 1) if wires[j][2] <= after[i][0] else (2 * i + 2, 0))
    for i, j in C.edges(grown, after):
        if after[i][2] <= after[j][0]:
            arcs.add((2 * i + 2, 2 * j + 1))
    bound = balance(weights, arcs)
    amount = C.measure(after)
    require(
        amount >= C.measure(before) and (amount > C.measure(before) or before == after),
        "tie or loss",
    )
    return {"axis": axis, "tight": len(arcs), "flow_nm": bound, "bound_nm2": amount}
