"""Replay the decisive inputs through a second gate bench and direct rational solves."""

import argparse
import json
import subprocess
from decimal import Decimal, localcontext
from fractions import Fraction as Q
from pathlib import Path
from tempfile import TemporaryDirectory

from . import audit as a


def selected(doc):
    ids = {0, 1, 65535, *doc["examples"].values()}
    for subset in doc["slices"].values():
        ids.update(subset["reversal_witnesses"].values())
        ids.update(t["witness"] for t in subset["scores"].values())
    return sorted(ids)


def received(lines, n, words):
    rows = iter(
        row.split()
        for row in lines.splitlines()
        if row.startswith(("BEFORE ", "AFTER ", "COMPLETE"))
    )
    result = {}
    for w in words:
        samples = []
        for mark in ("BEFORE", "AFTER"):
            tag, which, bits = next(rows)
            a.ensure(
                tag == mark
                and int(which) == w
                and len(bits) == n
                and not set(bits) - set("01"),
                "invalid read",
            )
            samples.append(bits)
        result[str(w)] = samples
    a.ensure(list(rows) == [["COMPLETE"]], "incomplete bus checks")
    return result


def simulate(case, words):
    from .gates import inputs

    net, _, models = inputs(case["assignment"])
    a.ensure(a.hashbytes(net) == case["net"], "routed gate identity")
    ports = case["drivers"]
    taps = ",\n    ".join("chip." + ports[k].replace("/", ".") for k in sorted(ports))
    source = (a.HERE / "trace.sv").read_text()
    text = (
        source.replace("ENDPOINT", str(len(ports) - 1))
        .replace("LAST_WORD", str(len(words) - 1))
        .replace("OBSERVATIONS", taps)
    )
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for n, v in models.items():
            (root / n).write_bytes(v)
        (root / "dut.v").write_bytes(net)
        (root / "trace.sv").write_text(text)
        (root / "inputs.txt").write_text("".join(f"{n:04x}\n" for n in words))
        subprocess.run(
            [
                "iverilog",
                "-g2012",
                "-s",
                "replay",
                "-o",
                "run.vvp",
                *models,
                "dut.v",
                "trace.sv",
            ],
            cwd=root,
            check=True,
            timeout=360,
        )
        trace = subprocess.check_output(
            ["vvp", "run.vvp"], cwd=root, text=True, timeout=600
        )
    return received(trace, len(ports), words)


def components(adjacency):
    todo = set(range(len(adjacency)))
    while todo:
        root = min(todo)
        stack = [root]
        discovered = []
        while stack:
            k = stack.pop()
            if k in todo:
                discovered.append(k)
                todo.remove(k)
                stack.extend(adjacency[k])
        yield sorted(discovered)


def inverse(A):
    """Dense Gauss-Jordan on each small connected component. Check A X = I."""
    n = len(A)
    out = [
        [Q(w) for w in row] + [Q(int(i == j)) for j in range(n)]
        for i, row in enumerate(A)
    ]
    for i in range(n):
        p = out[i][i]
        a.ensure(p > 0, "nonpositive pivot in anchored component")
        v = out[i] = [x / p for x in out[i]]
        for j in range(n):
            if j != i and out[j][i]:
                m = out[j][i]
                out[j] = [x - m * y for x, y in zip(out[j], v, strict=True)]
    B = [row[n:] for row in out]
    a.ensure(
        all(
            sum(A[i][r] * B[r][j] for r in range(n)) == int(i == j)
            for i in range(n)
            for j in range(n)
        ),
        "inverse identity",
    )
    return B


def dot(u, v):
    return sum((x * y for x, y in zip(u, v, strict=True) if x and y), Q(0))


def matvec(mat, v):
    return [dot(row, v) for row in mat]


def terms(graph):
    names = sorted(graph["sources"])
    d = graph["diagonal"]
    network = [{} for _ in d]
    for i, j, w in graph["mutual"]:
        network[i][j] = network[j][i] = w
    # Each star weight is strictly positive on these five projections.
    denom = [d[i] - sum(row.values()) for i, row in enumerate(network)]
    a.ensure(all(x > 0 for x in denom), "unanchored star")
    touches = [{} for _ in d]
    for k, name in enumerate(names):
        for i, value in graph["sources"][name][1]:
            touches[i][k] = value
    self_terms = [Q(graph["sources"][k][0]) for k in names]
    blocks = []
    for g in components(network):
        m = [[d[i] if i == j else -network[i].get(j, 0) for j in g] for i in g]
        inv = inverse(m)
        for k in set().union(*(touches[i].keys() for i in g)):
            col = [touches[i].get(k, 0) for i in g]
            self_terms[k] -= dot(col, matvec(inv, col))
        blocks.append((g, m, inv))
    return names, denom, touches, self_terms, blocks


def values(graph, compiled, x):
    names, denom, touches, self_terms, blocks = compiled
    incident = sum(graph["sources"][key][0] * x[i] ** 2 for i, key in enumerate(names))
    diagonal = dot(self_terms, [v * v for v in x])
    ground = incident - 2 * sum(w * x[i] * x[j] for i, j, w in graph["direct"])
    rhs = [sum(x[i] * w for i, w in row.items()) for row in touches]
    z = [Q(r, c) for r, c in zip(rhs, denom, strict=True)]
    relaxed = ground - dot(rhs, z)
    feasible = relaxed + sum(w * (z[i] - z[j]) ** 2 for i, j, w in graph["mutual"])
    y = [Q(0)] * len(rhs)
    for g, mat, inv in blocks:
        r = [rhs[k] for k in g]
        if any(r):
            h = matvec(inv, r)
            a.ensure(matvec(mat, h) == r, "charge equation")
            for i, v in zip(g, h, strict=True):
                y[i] = v
    # Sum on the unreduced graph at the minimizer, including each shunt.
    full = Q(0)
    terminal = [graph["sources"][key][0] for key in names]
    for i, j, w in graph["direct"]:
        terminal[i] -= w
        terminal[j] -= w
        full += w * (x[i] - x[j]) ** 2
    for j, row in enumerate(touches):
        anchor = denom[j] - sum(row.values())
        a.ensure(anchor >= 0, "floating shunt")
        full += anchor * y[j] ** 2
        for i, w in row.items():
            full += w * (x[i] - y[j]) ** 2
            terminal[i] -= w
    a.ensure(min(terminal) >= 0, "source shunt")
    full += dot(terminal, [v * v for v in x])
    full += sum(w * (y[i] - y[j]) ** 2 for i, j, w in graph["mutual"])
    a.ensure(
        relaxed <= full <= feasible and full == ground - dot(rhs, y), "direct minimum"
    )
    return [incident, diagonal, ground, relaxed, feasible, full]


def difference(rows):
    with localcontext() as c:
        c.prec = 18

        def ff(r):
            return str(Decimal(r.numerator) / Decimal(r.denominator) / 10**9)

        x, y = rows
        differences = [p - q for p, q in zip(x, y, strict=True)]
        lo, hi = differences[3:5]
        result = {k: ff(v) for k, v in zip(a.KINDS, differences, strict=True)}
        result["fit"] = ff((9 * lo + 7 * hi) / 16)
        result["midpoint"] = ff((lo + hi) / 2)
        result["radius_ppm"] = str(
            Decimal(10**6)
            * Decimal(abs(differences[-1] / (x[-1] + y[-1])).numerator)
            / Decimal(abs(differences[-1] / (x[-1] + y[-1])).denominator)
        )
        return result


def verify_equal(case, chosen, traces, run):
    """Resolve the only overlapping positive maxima by exact arithmetic."""
    raw = (a.DATA / "extreme.json").read_bytes()
    a.ensure(
        a.hashbytes(raw)
        == "73e55995d8f7d5d4405170b78601f90554534bfe4d80e296ed596f6041052186",
        "changed extremum controls",
    )
    extra = json.loads(raw)
    a.ensure(traces["28494"] == extra["28494"], "different reference read")
    if run:
        a.ensure(simulate(case, [28494, 61262]) == extra, "changed extremum replay")
    change = []
    for w in ("28494", "61262"):
        before, after = extra[w]
        change.append([int(t) - int(s) for s, t in zip(before, after, strict=True)])
    a.ensure(
        sum(i != j for i, j in zip(*change, strict=True)) == 19,
        "missing distinct activity",
    )
    costs = []
    for x in change:
        full = {name: values(g, system, x)[-1] for name, (g, system) in chosen.items()}
        a.ensure(
            full["325"] < min(full["210"], full["285"]), "changed winner at maximum"
        )
        costs.append(full["285"] - full["325"])
    a.ensure(
        costs[0] == costs[1] and 92060199343905 <= costs[0] * 500000 <= 92060199345165,
        "no exact tie",
    )
    print(
        "Primary tied maxima 28494 and 61262, different terminal changes, equal positive regret",
        flush=True,
    )


def check(k, run, record):
    case, _, doc, lines = a.records(k)
    words = selected(doc)
    targets = {
        int(row[0]): list(map(int, row[18:])) for row in lines if int(row[0]) in words
    }
    a.ensure(sorted(targets) == words, "missing witness")
    out = a.DATA / (k + "-trace.json")
    if run:
        traces = simulate(case, words)
    else:
        traces = json.loads(out.read_bytes())["traces"]
    a.ensure(sorted(map(int, traces)) == words, "trace list")
    chosen = {}
    for name in a.CANDIDATES[k]:
        g = case["cases"][name]["projection"]
        system = terms(g)
        a.ensure(system[0] == sorted(case["drivers"]), "terminal order")
        chosen[name] = (g, system)
    if k == "four":
        verify_equal(case, chosen, traces, run)
    width = len(case["drivers"])
    counterexample = None
    for w in words:
        before, after = traces[str(w)]
        a.ensure(
            len(before) == len(after) == width and not set(before + after) - set("01"),
            "invalid trace",
        )
        x = [int(t) - int(s) for s, t in zip(before, after, strict=True)]
        row = targets[w]
        rows = []
        for j, (g, system) in enumerate(chosen.values()):
            vals = values(g, system, x)
            rows.append(vals)
            for n, val in enumerate(vals):
                pos = j * 12 + n
                a.ensure(
                    row[pos] <= val * 500000 <= row[pos + 6],
                    f"{k} {w} {j} {n} missed interval",
                )
        if k == "exchange4" and w == 56865:
            left, right = rows

            def cmp(m, lo=left[3] - right[3], hi=left[4] - right[4]):
                return lo * (16 - m) + hi * m

            a.ensure(
                cmp(7) * cmp(8) < 0 and cmp(7) * (left[5] - right[5]) < 0,
                "wrong failure",
            )
            counterexample = difference(rows)
    summary = {
        "model": "routed gate simulation and exact printed capacitor graph",
        "scope": "published examples and all first worst-regret witnesses plus controls",
        "physical": False,
        "approved": False,
        "mode": k,
        "net": case["net"],
        "bench_sha256": a.hashbytes((a.HERE / "trace.sv").read_bytes()),
        "captures": len(words),
        "bus_reads": 9 * len(words),
        "checked_values": len(words) * len(chosen) * 6,
        "traces": traces,
        "prior_minus_revised_fF_at_56865": counterexample,
    }
    raw = (json.dumps(summary, sort_keys=True, indent=2) + "\n").encode()
    a.ensure(
        a.hashbytes(raw)
        == {
            "four": "a72c932b724ad36693696d061e2db92cbe883e67a7868fb26c21450724d4fab5",
            "exchange4": "5e9b26bccb626e27a4b38bc5c61d696e04554eb6ad1ceddc747d6b52324c745a",
        }[k],
        "unrecognized sparse trace",
    )
    if record:
        a.ensure(run, "recording requires the simulator")
        with out.open("xb") as f:
            f.write(raw)
    a.ensure(out.read_bytes() == raw, "different exact replay")
    print(
        k,
        len(words),
        "captures",
        summary["checked_values"],
        "rational checks",
        a.hashbytes(raw),
        counterexample,
        flush=True,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--simulate", action="store_true")
    p.add_argument("--record", action="store_true")
    p.add_argument("--mode", choices=a.CANDIDATES)
    opt = p.parse_args()
    for name in [opt.mode] if opt.mode else a.CANDIDATES:
        check(name, opt.simulate, opt.record)
