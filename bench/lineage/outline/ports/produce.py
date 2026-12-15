"""Use a floating-point solve only to propose potentials for integer verification."""

import argparse
import os
import struct
import zlib

from manufacturing.records import digest, formatted, require

from . import network as n


def solve(net, tests=n.TESTS):
    import numpy as np
    from scipy.sparse import csc_matrix
    from scipy.sparse.linalg import splu

    g = {j: i for i, j in enumerate(net.active)}
    triples = []
    for j, index in g.items():
        entries = net.adj[j]
        triples.append((index, index, sum(c for k, c in entries)))
        for k, c in entries:
            if k in g:
                triples.append((index, g[k], -c))
    if triples:
        ii, jj, vals = zip(*triples)
        a = csc_matrix(
            (np.array(vals, dtype=np.float64), (ii, jj)), shape=(len(g), len(g))
        )
        factor = splu(
            a,
            permc_spec="MMD_AT_PLUS_A",
            diag_pivot_thresh=0.0,
            options={"SymmetricMode": True},
        )
    for label, drive in tests.items():
        rhs = np.zeros(len(g))
        for src in net.clamps(drive):
            for node, c in net.adj[src]:
                if node in g:
                    rhs[g[node]] += c
        out = factor.solve(rhs) if len(g) else rhs
        require(
            np.isfinite(out).all() and ((out >= -1e-8) & (out <= 1 + 1e-8)).all(),
            "bad solve",
        )
        buf = struct.pack(
            "<" + "I" * len(g),
            *np.rint(np.clip(out, 0, 1) * n.Q).astype(np.uint32).tolist(),
        )
        yield label, buf


def produce(fetch):
    data = {}
    for view, lines, meta in n.source(fetch=fetch):
        print(view, len(lines), "input capacitor rows", flush=True)
        net, info = n.graph(lines, meta)
        print(
            "graph",
            len(net.active),
            len(net.isolated),
            info["positive_edges"],
            flush=True,
        )
        records = {}
        pack = bytearray()
        for key, buf in solve(net):
            result = net.certify(n.TESTS[key], buf)
            records[key] = result
            pack.extend(buf)
            if key in ("clk", "all_ui"):
                print(
                    key,
                    sum(result["grounded"].values()) / n.UNIT,
                    [v / n.DEN for v in result["effective"]],
                    flush=True,
                )
        payload = zlib.compress(bytes(pack), level=6)
        output = n.HERE / (view + ".bin.z")
        row = {
            "graph": net.hash,
            "summary": info,
            "terminals": list(net.border),
            "active": len(net.active),
            "isolated": len(net.isolated),
            "tests": records,
            "potential_file": digest(payload),
        }
        if output.exists():
            require(output.read_bytes() == payload, "saved potentials differ")
        else:
            with output.open("xb") as f:
                f.write(payload)
        n.SCRATCH.mkdir(exist_ok=True, parents=True)
        (n.SCRATCH / (view + ".pending")).write_bytes(formatted(row))
        data[view] = row
    return data


if __name__ == "__main__":
    for name in (
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "OMP_NUM_THREADS",
        "VECLIB_MAXIMUM_THREADS",
    ):
        os.environ[name] = "1"
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--fetch", action="store_true")
    cfg = ap.parse_args()
    print("verified systems", len(produce(cfg.fetch)) * len(n.TESTS))
