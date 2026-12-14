"""Compress archived voltage grids for plotting with a checked vertical error."""

import argparse
import json

from manufacturing.records import digest, formatted, require

from . import cone, decisions, integrity, simulator

VIEWS = integrity.HOME / "display"
PINS = [
    "clk",
    "121_Q",
    *(str(k) + "_" + pin for k in cone.TARGET for pin in ("CLK", "D", "Q")),
]
SCALE = 10000
TOL = 15  # 0.15% of VDD at the saved grid points


def simplify(t, y, eps=TOL):
    """Keep a subset of original samples. No curve fitting or averaging."""
    require(
        len(t) == len(y) >= 2 and all(a < b for a, b in zip(t, t[1:])), "plot samples"
    )
    pending = [(0, len(t) - 1)]
    keep = [0]
    while pending:
        a, b = pending.pop()
        dx = t[b] - t[a]
        slope = (y[b] - y[a]) / dx
        worst = eps
        split = None
        for k in range(a + 1, b):
            e = abs(y[k] - y[a] - (t[k] - t[a]) * slope)
            if e > worst:
                worst, split = e, k
        if split is None:
            keep.append(b)
        else:
            pending.extend(((split, b), (a, split)))
    # Independently verify the error bound in integer arithmetic, widening
    # by one quantization unit only for floating-point equality at the limit.
    for a, b in zip(keep, keep[1:]):
        for j in range(a + 1, b):
            dx = t[b] - t[a]
            error = abs((y[j] - y[a]) * dx - (t[j] - t[a]) * (y[b] - y[a]))
            require(error <= dx * (eps + 1), "excess display error")
    return [[t[i], y[i]] for i in keep]


def save_trace(target, case, rows, cols, meta):
    v = float(simulator.VIEWS[meta["corner"]][0])
    launch = meta.get("first_ps", cone.FIRST)
    segment = [r for r in rows if r[0] * 1e12 >= launch - 700]
    t = [round((r[0] * 1e12 - launch) * 1000) for r in segment]
    require(t[-1] == 1000 * (meta["period_ps"] + 3500), "truncated display")
    require(len(set(t)) == len(t), "non-unique rounded times")
    result = {}
    for pin in PINS:
        n = cols.index(pin) + 1
        y = [round(r[n] * SCALE / v) for r in segment]
        result[pin] = simplify(t, y)
    return {
        "traces": result,
        "source": digest(formatted(case)),
        "points": len(t),
        "solver": bool(case.get("solver_messages")),
    }


def build(reader, corner, patient):
    traces = {}

    def chart(target, *args):
        traces[target.split("/")[-1]] = save_trace(target, *args)

    results = decisions.replay(reader, corner, patient, chart)
    return {
        "label": "reduced_circuit_simulation",
        "approved": False,
        "physical": False,
        "view": corner,
        "patient": patient,
        "scale": SCALE,
        "tolerance": TOL,
        "curves": traces,
        "replay": digest(formatted(results)),
    }


def encode(data):
    return (
        json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode()


def filename(corner, patient):
    return VIEWS / (corner + ("-capture" if patient else "") + ".json")


def verify(reader, corner, patient):
    path = filename(corner, patient)
    data = json.loads(path.read_bytes())
    r = decisions.replay(reader, corner, patient)
    require(
        data["label"] == "reduced_circuit_simulation"
        and data["approved"] is data["physical"] is False
        and data["view"] == corner
        and data["patient"] is patient
        and data["scale"] == SCALE
        and data["tolerance"] == TOL
        and data["replay"] == digest(formatted(r))
        and data["curves"].keys() == r["readings"].keys(),
        "wrong displayed trial list",
    )
    rec = integrity.HOME / path.stem
    b = json.loads((rec / (corner + "-boundaries.json")).read_bytes())
    for key, item in data["curves"].items():
        require(
            item["source"] == b["traces"][corner + "-" + key + ".json"]
            and set(item["traces"]) == set(PINS),
            "plotted source",
        )
        period = r["readings"][key]["period_ps"]
        for pin, pts in item["traces"].items():
            require(
                -700000 <= pts[0][0] < -680000
                and pts[-1][0] == 1000 * (period + 3500)
                and all(a[0] < b[0] for a, b in zip(pts, pts[1:])),
                "curve extent " + pin,
            )
    return data, r


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--create", action="store_true")
    p.add_argument("--patient", action="store_true")
    p.add_argument("corners", nargs="+", choices=list(simulator.VIEWS))
    a = p.parse_args()
    reader = integrity.Replay(True, a.fetch)
    VIEWS.mkdir(exist_ok=True)
    for corner in a.corners:
        path = filename(corner, a.patient)
        blob = encode(build(reader, corner, a.patient))
        if a.create and not path.exists():
            with path.open("xb") as f:
                f.write(blob)
        require(blob == path.read_bytes(), "changed plot " + path.name)
        data, r = verify(integrity.Replay(), corner, a.patient)
        print(
            path.name,
            len(blob),
            digest(blob),
            len(data["curves"]),
            "traces checked",
            flush=True,
        )
