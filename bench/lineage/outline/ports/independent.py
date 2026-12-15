"""Recompute the driving-point measurements with an independent iterative solver."""

import os
from decimal import Decimal
from fractions import Fraction
from functools import cache

from manufacturing.records import require

from . import check
from . import network as n


@cache
def ff(s):
    exp = {"a": -3, "f": 0, "p": 3}
    val = (
        Decimal(s[:-1]) * 10 ** exp[s[-1]]
        if s[-1] in ("p", "f")
        else (Decimal(s[:-1]) / 1000 if s[-1] == "a" else Decimal(s) * 10**15)
    )
    require(
        val.is_finite() and val >= 0 and val * 100000 == int(val * 100000),
        "input scale",
    )
    return float(val)


def run(view, lines, details, report):
    # The data supplier and committed file hashes are shared. This path
    # independently builds the full uncompressed two-terminal Laplacian.
    import numpy as np
    from scipy.sparse import coo_matrix, diags
    from scipy.sparse.linalg import cg

    ids = {}
    left = []
    right = []
    weights = []
    for line in lines:
        _, a, b, value = line.partition(";")[0].split()
        left.append(ids.setdefault(a, len(ids)))
        right.append(ids.setdefault(b, len(ids)))
        weights.append(ff(value))
    require(
        len(lines) == details["capacitors"] and len(ids) == report["summary"]["nodes"],
        "node set",
    )
    x, y = np.array(left), np.array(right)
    c = np.array(weights)
    square = (len(ids), len(ids))
    matrix = coo_matrix(
        (
            np.concatenate([c, c, -c, -c]),
            (np.concatenate([x, y, x, y]), np.concatenate([x, y, y, x])),
        ),
        shape=square,
    ).tocsr()
    matrix.eliminate_zeros()
    boundary = (
        "VGND",
        "VPWR",
        "clk",
        "ena",
        "rst_n",
        *(
            f"{name}[{j}]"
            for j in range(8)
            for name in ("ui_in", "uo_out", "uio_in", "uio_out", "uio_oe")
        ),
    )
    fixed = np.array([ids[key] for key in boundary])
    free = np.setdiff1d(np.arange(len(ids)), fixed)
    interior = matrix[free, :][:, free]
    require((interior.diagonal() > 0).all(), "unanchored nodes")
    pre = diags(1 / interior.diagonal())
    inputs = {name: [ids[name]] for name in boundary[2:]}
    inputs["all_ui"] = [ids[f"ui_in[{j}]"] for j in range(8)]
    require(set(inputs) == report["tests"].keys(), "observed labels")
    worst = 0.0
    steps = 0
    for key, nodes in inputs.items():
        result = report["tests"][key]
        state = np.zeros(len(ids))
        state[nodes] = 1
        rhs = -(matrix @ state)[free]
        grounded = (matrix @ state)[nodes].sum()
        require(
            abs(grounded - sum(result["grounded"].values()) / 100000) < 1.0e-9,
            "grounded disagreement",
        )

        def iterate(_):
            nonlocal steps
            steps += 1

        v, code = cg(
            interior,
            rhs,
            rtol=5.0e-12,
            atol=1.0e-16,
            maxiter=2000,
            M=pre,
            callback=iterate,
        )
        require(code == 0 and np.all(np.isfinite(v)), "iterative solver failure")
        state[free] = v
        current = matrix @ state
        draw = current[nodes].sum()
        half = (c * (state[x] - state[y]) ** 2).sum()
        require(
            np.max(np.abs(current[free])) < 1.0e-8 and abs(draw - half) < 1.0e-8,
            "Kirchhoff check",
        )
        lo, hi = (
            float(Fraction(code, 100000 * 10**18)) for code in result["effective"]
        )
        discrepancy = max(
            abs(draw - lo), abs(draw - hi), abs(half - lo), abs(half - hi)
        )
        require(discrepancy < 1.0e-8, "effective capacitance mismatch " + key)
        worst = max(worst, float(discrepancy))
    print(
        view,
        len(inputs),
        "conjugate gradient solutions,",
        steps,
        "iterations, worst endpoint difference",
        worst,
        "fF. Diagnostic only.",
        flush=True,
    )


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    opts = cli.parse_args()
    for k in (
        "OPENBLAS_NUM_THREADS",
        "OMP_NUM_THREADS",
        "VECLIB_MAXIMUM_THREADS",
        "MKL_NUM_THREADS",
    ):
        os.environ[k] = "1"
    locked = check.replay()
    for name, lines, meta in n.source(fetch=opts.fetch):
        run(name, lines, meta, locked["views"][name])
