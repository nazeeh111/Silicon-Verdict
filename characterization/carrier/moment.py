"""DC first moments of passive sheets. Locations are compared without gate delay."""

import heapq
import json
import math
import re
from collections import Counter
from decimal import Decimal
from itertools import combinations

from characterization.transient.reduce import load
from manufacturing.records import digest, formatted, from_zip, require

from . import geometry, references, surface, trace
from .inspect import BASE

PREDICT = {"ff": 965, "tt": 1462.5, "ss": 2333}
PLAN = BASE / "delivery.md"
STORE = trace.HOME / "locations.json"


def terminate():
    root = BASE.parents[1]
    data = (root / "manufacturing/dsp/tt_submission.zip").read_bytes()
    require(
        digest(data)
        == "a2a7e0bdee6ef72a9f9e6c4d47c015b51e2dc7377a02c3d56d878ebbde1fea89",
        "different submission",
    )
    header = from_zip(data)["tt_submission/tt_um_silicon_verdict.nom.spef"].decode()
    require(
        "*C_UNIT 1 PF" in header.upper() or "*C_UNIT 1.0 PF" in header.upper(),
        "SPEF units",
    )
    (idx,) = re.findall(r"(?m)^(\*\d+) clk$", header)
    _start, rest = header.split("\n*D_NET " + idx + " ", 1)
    piece = rest.split("*END", 1)[0]
    expected = Decimal(piece.split()[0])
    rows = piece.split("*CAP\n")[1].split("*RES")[0].splitlines()
    total = sum(Decimal(t.split()[-1]) for t in rows if t.strip())
    require(
        piece.count("*I ") == 1
        and "*P clk I" in piece
        and ":A I *D sg13cmos5l_buf_16" in piece
        and abs(expected - total) < Decimal("0.000001"),
        "DSP load",
    )
    return {
        k: float(1000 * (expected + load(k, "sg13cmos5l_buf_16", "A"))) for k in PREDICT
    }


def choices():
    v = json.loads((BASE.parent / "transient/records/wide.json").read_bytes())[
        "matched_ramp"
    ]
    for k, rows in v.items():
        hi = min(rows[l]["sdf_period_fs"][0] for l in ("10", "13"))
        lo = max(rows[l]["sdf_period_fs"][1] for l in ("11", "12"))
        require(hi > lo and PREDICT[k] == (hi + lo) / 2000 - 250, "center period")


def solve(grid, source, loads):
    """Solve Gt=C with a grounded driver by eliminating low-degree vertices.

    The source time is zero. Each elimination stores one equation for back
    substitution. Conductances are positive. Parallel links are summed.
    """
    coord = grid.index
    n = len(coord)
    root = coord[source]
    adj = [{} for _ in range(n)]
    for (x, y), g in grid.g.items():
        a, b = coord[x], coord[y]
        require(a != b and g > 0 and b not in adj[a], "invalid resistor")
        adj[a][b] = adj[b][a] = g
    charge = [0.0] * n
    for x in grid.c:
        charge[coord[x]] = grid.c[x] + loads.get(x, 0.0)
    rhs = charge.copy()
    queue = [(len(neighbors), i) for i, neighbors in enumerate(adj) if i != root]
    heapq.heapify(queue)
    steps = []
    while queue:
        count, i = heapq.heappop(queue)
        a = adj[i]
        if not a or len(a) != count:
            continue
        diag = math.fsum(a.values())
        mean = rhs[i] / diag
        terms = tuple(a.items())
        steps.append((i, mean, terms, diag))
        for j, g in terms:
            del adj[j][i]
            rhs[j] += g * mean
        for (u, gu), (v, gv) in combinations(terms, 2):
            adj[u][v] = adj[v][u] = adj[u].get(v, 0.0) + gu * gv / diag
        for j, _ in terms:
            if j != root:
                heapq.heappush(queue, (len(adj[j]), j))
        adj[i] = {}
    require(len(steps) == n - 1, "singular moment problem")
    t = [0.0] * n
    for i, b, terms, total in reversed(steps):
        t[i] = b + math.fsum(g * t[j] for j, g in terms) / total
    residual = charge.copy()
    for (x, y), g in grid.g.items():
        a, b = coord[x], coord[y]
        flow = g * (t[a] - t[b])
        residual[a] -= flow
        residual[b] += flow
    residual[root] -= math.fsum(charge)
    err = max(map(abs, residual))
    require(
        err < 1.0e-4 and all(math.isfinite(s) and s >= 0 for s in t),
        f"first-moment residual {err} fF",
    )
    return {k: t[j] for k, j in coord.items()}, err


def terminal(sheet, cell, pin):
    return [
        (src, name, x)
        for (src, name, _), x in sheet.pins.items()
        if trace.name(name) == (cell, pin)
    ]


def gate(sheet, kind, pin):
    (u,) = terminal(sheet, kind, pin)
    return u[2]


def devices(sheet, termination):
    sources = []
    cap = Counter()
    for (_, full, _), pos in sheet.pins.items():
        kind, k = trace.name(full)
        if kind.startswith("tt_um_"):
            require(k == "clk", "project terminal")
            cap[pos] += termination
        elif kind in ("TOP", "tt_ctrl", "tt_mux", "IOPadIn"):
            continue
        elif (kind, k) == ("LevelDown", "core") or k == "X":
            sources.append(pos)
        else:
            require(
                k == "A" and kind in ["and2_2", "antennanp", "buf_8"],
                "clock load " + full,
            )
            cap[pos] += float(load("tt", "sg13cmos5l_" + kind, k) * 1000)
    (source,) = sources
    return source, cap


def grade(sheets, design, termination):
    moments = {}
    metrics = {}
    error = 0
    for key, s in sheets.items():
        if key.startswith("unused"):
            continue
        source, loads = devices(s, termination)
        t, e = solve(s, source, loads)
        error = max(error, e)
        moments[key] = t
        metrics[key] = dict(
            s.summary(),
            pin_load_af=round(math.fsum(loads.values()) * 1000),
            worst_moment_fs=round(max(t.values())),
        )

    def term(key, kind, pin):
        return moments[key][gate(sheets[key], kind, pin)]

    def receiver(key, unit, cell="and2_2"):
        (p,) = [
            x
            for src, name, x in terminal(sheets[key], cell, "A")
            if (
                src == "leaf:" + unit
                if key in ("top", "bot")
                else name.split("/")[0] == unit
            )
        ]
        return moments[key][p]

    locations = []
    for site in design["placed"]:
        stub, side = site["wire"], site["side"]

        def source(key):
            (owner,) = [
                pin.split("/")[0] for _, pin, _ in terminal(sheets[key], "and2_2", "X")
            ]
            return owner

        drv = "driver_" + side
        (project,) = [
            pos
            for (_, pin, _), pos in sheets[stub].pins.items()
            if pin.endswith("/clk")
        ]
        branches = [
            receiver("pad", source(drv)),
            term(drv, "buf_8", "A"),
            receiver(side, site["mux"]),
            term("local", "buf_8", "A"),
            receiver("bus", source(stub)),
            moments[stub][project],
        ]
        locations.append(
            dict(
                **site,
                moments_fs=[round(x) for x in branches],
                score_fs=round(math.fsum(branches)),
            )
        )
    order = lambda v: int(v["wire"].removeprefix("stub"))
    low = min(locations, key=lambda v: (v["score_fs"], order(v)))
    high = min(locations, key=lambda v: (-v["score_fs"], order(v)))
    return {
        "sheets": metrics,
        "locations": locations,
        "low": low["wire"],
        "high": high["wire"],
        "satisfied_residual_ff": 1e-4,
    }


def study():
    choices()
    surface.verify()
    limits = terminate()
    g = geometry.read()
    allnets = geometry.assemblies(*g)
    rows = {}
    for pitch in (40000, 20000):
        sheets = {k: surface.Sheet(v, pitch) for k, v in allnets.items()}
        r = grade(sheets, g[0], limits["tt"])
        rows[str(pitch)] = r
        print(
            pitch,
            r["low"],
            r["high"],
            min(v["score_fs"] for v in r["locations"]),
            max(v["score_fs"] for v in r["locations"]),
            flush=True,
        )
    base, fine = rows.values()
    for k, s in base["sheets"].items():
        require(
            all(
                s[name] == fine["sheets"][k][name]
                for name in (
                    "capacitance_af",
                    "area_nm2_perimeter_nm",
                    "removed_overlap_nm2",
                    "pin_load_af",
                )
            ),
            "changed mesh geometry",
        )
    return {
        "schema": "historical-clock-selection-1",
        "evidence": "passive_model",
        "physical": False,
        "approved": False,
        "method": digest(PLAN.read_bytes()),
        "geometry": geometry.PIN,
        "load_af": {k: round(v * 1000) for k, v in limits.items()},
        "views": rows,
        "changed_selection": any(base[k] != fine[k] for k in ("low", "high")),
        "largest_shift_fs": max(
            abs(a["score_fs"] - b["score_fs"])
            for a, b in zip(base["locations"], fine["locations"], strict=True)
        ),
    }


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--create", action="store_true")
    p.add_argument("--fetch", action="store_true")
    opt = p.parse_args()
    references.verify(opt.fetch)
    raw = formatted(study())
    if opt.create:
        with STORE.open("xb") as f:
            f.write(raw)
    require(STORE.read_bytes() == raw, "changed location census")
    print("Matched all 40 projected sites. No physical measurements.")
