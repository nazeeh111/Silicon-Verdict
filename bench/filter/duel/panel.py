"""Find the best fixed panel and challenge every other affordable panel."""

from .data import digest, require


def panel(solver):
    weakest = {}
    best = None

    def visit(ids, states):
        nonlocal best
        worst, state = max((solver.stop(s)[0], s) for s in states)
        score = (worst, sum(solver.tests[i][5] for i in ids), ids)
        if best is None or score < best:
            best = score
        if best[0] == 1:
            return
        allowed = solver.available(states[0])
        if not allowed:
            weakest[",".join(map(str, ids))] = {
                "answers": [b for _, b in state],
                "worlds": [
                    [str(x), list(map(str, v))] for _, x, v in solver.node(state)
                ],
            }
        for i in allowed:
            if not ids or i > ids[-1]:
                visit((*ids, i), [c for s in states for c in solver.children(s, i)])
                if best[0] == 1:
                    return

    visit((), [()])
    bound, _, ids = best
    require(bound >= solver.solve()[0], "fixed better than minimax")

    def plan(s):
        if solver.node(s) is None:
            return None
        if len(s) == len(ids):
            return {"choose": solver.stop(s)[1]}
        i = ids[len(s)]
        return {"test": i, "branches": [plan((*s, (i, b))) for b in (0, 1)]}

    return {
        "format": "panel-1",
        "input": digest(solver.p),
        "ratio": str(bound),
        "strategy": plan(()),
        "adversary": weakest if bound > 1 else {},
    }
