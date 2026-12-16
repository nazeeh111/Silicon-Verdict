"""Read two coupled solutions without borrowing the prior core's functional oracle."""

from itertools import pairwise

from characterization.aliases import readout as bits
from characterization.carrier import composite, delivery, joint
from characterization.words import experiment
from manufacturing.records import digest, formatted, require

from . import decks as d

PERIOD_CHECKS = ("period_fs", "low_fs")


def widths(terminal):
    return [terminal[k] for k in PERIOD_CHECKS] + terminal["highs_fs"]


def clocks(nets, port, idle, source):
    row = nets["pad"]
    ext = [t * 1000 for t, _ in joint.source(source["period_ps"])[1:]]
    actual = [t for z in zip(row["rises_fs"], row["falls_fs"]) for t in z]
    require(
        row["ordered"]
        and len(ext) == len(actual) == 10
        and all(abs(x - y) <= 1 for x, y in zip(ext, actual, strict=True)),
        "source pulse",
    )
    errors = composite.correlate({"nets": nets})
    c = nets["clk"]
    if not c["ordered"] or not all(
        a * 1000 < b < cand < e * 1000
        for a, b, cand, e in zip(
            joint.WINDOW, c["rises_fs"][:3], c["falls_fs"][:3], joint.LATE, strict=True
        )
    ):
        errors.append("preparation")
    if max(idle.values()) > 200:
        errors.append("isolation")
    if port["status"] != "pair":
        errors.append("pin_" + port["status"])
    elif any(c[k][-2:] != port[k] for k in ("rises_fs", "falls_fs")):
        errors.append("alignment")
    elif port["rises_fs"][-1] + 3000000 >= 1000 * source["end_ps"]:
        errors.append("late")
    return errors


def read(samples, cols, row):
    pos = {name: j + 1 for j, name in enumerate(cols)}
    times = [v[0] * 1e12 for v in samples]
    stop = row["end_ps"]
    require(
        len(pos) == len(cols)
        and times[0] == 0
        and abs(times[-1] - stop) < 0.01
        and all(0 < v - u < 7 for u, v in pairwise(times)),
        "sample grid",
    )
    io = float(joint.ref.IO["tt"])
    v = float(joint.sim.VIEWS["tt"][0])
    require(v == bits.V, "core rail")
    nets = {
        "pad": joint.clock(samples, pos["pad"], io, stop),
        "clk": joint.clock(samples, pos["clk"], v, stop),
    }
    for j in range(bits.N):
        nets[str(j)] = joint.clock(samples, pos[f"{j}_CLK"], v, stop)
    phases = {
        k: delivery.segment(
            samples, pos[k], io if k == "pad" else v, joint.LATE[-1] + 1800, stop
        )
        for k in ("pad", "p2c", "ctrl_input", "ctrl_gate", "slot_gate", "clk")
    }
    port = phases["clk"]
    idle = {
        k: round(1000 * max(abs(t[pos[k]]) for t in samples) / v)
        for k in ("idle_half", "idle_project")
    }
    faults = clocks(nets, port, idle, row)

    def clock_state(n):
        return bits.oracle(row, n)

    points = []
    final = [None] * bits.N
    veto = {"clock": faults}
    if not faults:
        t0, t1 = [f / 1000 for f in port["rises_fs"]]
        points = [
            bits.snapshot(samples, times, pos, t)
            for t in [t0 - 500, t1 - 100, *[t1 + z for z in bits.TIMES]]
        ]
        final = bits.consensus([p["states"] for p in points[2:]])
        veto.update(
            preload=bits.wrong(points[0]["states"], clock_state(0)),
            launch=bits.wrong(points[1]["states"], clock_state(1)),
            controls=bits.wrong(final, clock_state(2), True),
        )
    return {
        "nets": nets,
        "terminal": port,
        "path": phases,
        "idle": idle,
        "veto": veto,
        "valid": not any(veto.values()),
        "samples": points,
        "settled": final,
        "observed": bits.fields(final),
    }


def outcome(data, raw, row):
    require(
        raw["input_sha256"] == row["input"]
        and raw["rows"] == len(data)
        and digest(formatted(raw["columns"])) == row["columns"],
        "inconsistent simulation",
    )
    return {
        "source": row,
        "raw_sha256": digest(formatted(raw)),
        "diagnostics": experiment.diagnostics(raw),
        "rows": len(data),
        **read(data, raw["columns"], row),
    }


def combine(result, source):
    require(set(result) == set(d.SETTINGS), "solver settings")
    parts = [result[q] for q in d.SETTINGS]
    terms = [p["terminal"] for p in parts]
    delta = None
    if all(t["status"] == "pair" for t in terms):
        delta = max(
            abs(x - y) for x, y in zip(*[widths(t) for t in terms], strict=True)
        )
    valid = delta is not None and delta <= 10000 and all(p["valid"] for p in parts)
    final = bits.consensus([v["settled"] for v in parts])
    target = bits.oracle(source, 2)
    return {
        "valid": valid,
        "drift_fs": delta,
        "periods_fs": [z.get("period_fs") for z in terms],
        "readback": bits.fields(final),
        "expected": bits.fields(target),
        "unknown": [j for j, q in enumerate(final) if q is None],
        "pass": bits.classify(final, target) if valid else None,
        "all_correct": valid and final == target,
        "rejections": [p["veto"] for p in parts],
    }
