"""Run the registered Johnson comparison. This only drives model inputs."""

import argparse
import itertools
import math
import re
import time
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

from asic.accumulator.study import pack
from characterization.library import verify
from characterization.transient import simulator as sim
from characterization.transient.cone import drive
from manufacturing.records import digest, formatted, require

from . import circuit, predict

CONDITIONS = ("wide", "initial", "center", "fine", "shift")
FIRST = 73000
PRE = [FIRST - 10000 * i for i in reversed(range(1, 8))]
OUTPUT = sim.OUT / "aperture"


def command(case, delta):
    pulses = [(r, 2500) for r in PRE] + [(FIRST, delta / 2), (FIRST + delta, delta / 2)]
    levels = [(0, 0, 0)] + [
        (PRE[i] + 2000, (i + 1) << 5, x) for i, x in enumerate(case["stimulus"])
    ]
    levels.extend([(PRE[4] + 2000, 0xB0, 0), (PRE[6] + 2000, 0xD0, 0)])
    inputs = {
        "clk": [(0, 0)] + [edge for r, h in pulses for edge in ((r, 1), (r + h, 0))],
        "ena": [(0, 1)],
        "rst_n": [(0, 0), (PRE[0] + 2000, 1)],
    }
    for j in range(8):
        for idx, k in [(1, "uio_in"), (2, "ui_in")]:
            inputs[f"{k}[{j}]"] = [(p[0], (p[idx] >> j) & 1) for p in levels]
    # Sample after the final falling edge, including in the slow positive control.
    return inputs, math.ceil(FIRST + delta * 1.5) + 6000


def setup(net, case, arm, corner, which, *, capture=None):
    require(
        which in CONDITIONS and corner in predict.VIEWS and arm in predict.PERIODS,
        "test case",
    )
    v, temp = sim.VIEWS[corner]
    dt = 4 if which == "fine" else 8
    rel = "2e-5" if dt == 4 else "1e-4"
    p = Decimal(case["corner"][corner]["period_ps"])
    if which in ("wide", "initial"):
        p = Decimal(8000)
    if which == "shift":
        p -= 250
    require(Decimal(1000 if capture is None else 800) < p <= 8000, "period")
    block, meta = net.wires(corner)
    inputs, stop = command(case, float(p))
    if capture is None:
        require(inputs.keys() == net.bindings.keys(), "port set")
    else:
        require(
            net.bindings.keys() <= inputs.keys()
            and {"clk", "rst_n", "ena"} <= net.bindings.keys(),
            "reduced port set",
        )
    stimuli = [
        drive(i, k, n, inputs[k], v, 50)
        for i, (k, n) in enumerate(net.bindings.items())
    ]
    watch = {"clk": "v(" + net.bindings["clk"] + ")"}
    target, refs, count = circuit.labels(case) if capture is None else capture["roots"]
    expected_size = 122 if capture is None else capture["registers"]
    for wire, g in sorted(net.state.items()):
        for pin in ("Q", "CLK", "D") if wire in target else ("Q", "CLK"):
            watch[wire + "/" + pin] = "v(" + net.pin[g, pin] + ")"
    require(
        len(net.state) == expected_size
        and len(watch) == 5 + 2 * expected_size
        and len(set(watch.values())) == len(watch),
        "missing probes",
    )
    if which == "initial":
        stimuli.extend(
            f".nodeset {sig}={v}" for k, sig in watch.items() if k.endswith("/Q")
        )
    probes = " ".join(watch.values())
    meta.update(
        arm=arm,
        corner=corner,
        which=which,
        targets=target,
        references=refs,
        count=count,
        step_ps=dt,
        period_ps=str(p),
        stop_ps=stop,
        columns=list(watch),
        launch_ps=FIRST,
        observable_sha256=digest(formatted(watch)),
        stimulus=case["stimulus"],
        plan=predict.PLAN,
    )
    deck = f"""Two-edge controlled comparison of a subtraction bit {arm} {corner} {which}
.lib models/cornerMOSlv.lib mos_{corner}
.temp {temp}
.option reltol={rel} abstol=1e-14 vntol=1e-7
{block}
Vdd rail 0 {v}
{chr(10).join(stimuli)}
.control
set wr_singlescale
set numdgt=12
save {probes}
tran {dt}p {stop}p 0 {dt}p
wrdata raw.dat {probes}
echo SV_TRANSIENT_COMPLETE
quit
.endc
.end
"""
    return deck, meta


def expected(w, stimulus, last):
    a0, b0, a1, b1 = stimulus
    a, b = (a1, b1) if last else (a0, b0)
    text, idx = w.split("[")
    k = int(idx[:-1])
    if text in ("a0", "b0", "a1", "b1"):
        z = stimulus[("a0", "b0", "a1", "b1").index(text)]
    elif text in ("monitor.lo", "monitor.hi", "edges"):
        if text == "edges":
            require(k in (3, 7), "counter alias")
            text = "monitor.lo" if k == 3 else "monitor.hi"
            k = 7
        z = (255 if last else 63) if text == "monitor.lo" else 0
    else:
        p = re.fullmatch(r"lane_(\d+)\.(a_q|b_q|sampled)", text)
        require(p is not None, "unknown state")
        if p[2] == "sampled":
            z = (a ^ b) if int(p[1]) in (1, 14) else ((a - b) % 256)
        else:
            z = a if p[2] == "a_q" else b
    return (z >> k) & 1


def review(data, meta, *, truth=expected):
    v = float(sim.VIEWS[meta["corner"]][0])
    columns = {k: i + 1 for i, k in enumerate(meta["columns"])}
    t0 = meta["launch_ps"]
    t1 = t0 + float(meta["period_ps"])
    times = [r[0] * 1e12 for r in data]
    require(
        abs(times[0]) < 1e-6
        and abs(times[-1] - meta["stop_ps"]) < 0.001
        and max(b - a for a, b in itertools.pairwise(times)) <= meta["step_ps"] + 0.001,
        "truncated or undersampled record",
    )
    before = min(range(len(times)), key=lambda i: abs(times[i] - (t0 - 500)))
    end = len(times) - 1
    first = min(range(len(times)), key=lambda i: abs(times[i] - (PRE[-1] + 2000)))
    target = meta["targets"]
    missing = []
    events = {}
    post = data[first:]

    def edges(key, rise):
        return sim.crossing(post, columns[key], v / 2, rise)

    def level(key, j):
        x = data[j][columns[key]] / v
        return 0 if x <= 0.2 else 1 if x >= 0.8 else None

    for name in ["clk"] + [w + "/CLK" for w in meta["registers"]]:
        up, down = edges(name, True), edges(name, False)
        ok = (
            len(up) == len(down) == 2
            and up[0] < down[0] < up[1] < down[1]
            and level(name, first) == level(name, end) == 0
        )
        if name == "clk":
            ok = ok and max(abs(up[0] - t0), abs(up[1] - t1)) < 0.01
        if not ok:
            missing.append([name, "clock"])
        events[name] = [up, down]
    for w in meta["registers"]:
        for final, j in [(False, before), (True, end)]:
            if w in target and final:
                continue
            if level(w + "/Q", j) != truth(w, meta["stimulus"], final):
                missing.append([w, "final" if final else "preload"])
    bits = []
    signals = []
    for w in target:
        old, new = (truth(w, meta["stimulus"], j) for j in (False, True))
        d = w + "/D"
        q = w + "/Q"
        arrivals = edges(d, new == 1)
        checks = (
            len(arrivals) == 1
            and not edges(d, new == 0)
            and level(d, before) == old
            and level(d, end) == new
        )
        if not checks:
            missing.append([w, "D"])
        up = events[w + "/CLK"][0]
        r = arrivals[0] if checks else None
        bit = level(q, end)
        if bit is None:
            missing.append([w, "ambiguous"])
        bits.append(bit)
        signals.append(
            {
                "wire": w,
                "D_ps": r,
                "clock_ps": up,
                "Q": bit,
                "Q_rises_ps": edges(q, True),
                "Q_falls_ps": edges(q, False),
                "D_minus_first_ps": r - up[0]
                if r is not None and len(up) == 2
                else None,
                "D_minus_capture_ps": r - up[1]
                if r is not None and len(up) == 2
                else None,
            }
        )
    return {
        "state": "qualified" if not missing else "unqualified",
        "wrong": missing,
        "signals": signals,
        "bits": bits,
        "clocks": len(events) - 1,
        "clock_sha256": digest(formatted(events)),
        "sample_ps": [times[before], times[end]],
    }


def job(sources, doc, arm, corner, which, tool, transform=None):
    tag = "readout-" + arm + "-" + corner + "-" + which
    case = doc["trials"][arm]
    net = circuit.create(sources, case)
    deck, meta = setup(net, case, arm, corner, which)
    if transform is not None:
        tag = "renewed-" + tag
        deck, meta = transform(deck, meta, net, case, arm, corner, which)
    return solve(tag, deck, meta, arm, tool)


def solve(tag, deck, meta, arm, tool, *, truth=expected, output=OUTPUT):
    """Run an already checked deck and retain all saved samples."""
    print(
        "Starting",
        tag,
        digest(deck.encode()),
        len(meta["columns"]),
        meta["cells"],
        flush=True,
    )
    start = time.monotonic()
    trace, raw = sim.simulate(tag, deck, meta["columns"], timeout=18000)
    seconds = round(time.monotonic() - start, 1)
    score = review(trace, meta, truth=truth)
    lines = (sim.BASE / "jobs" / tag / "raw.dat").read_text().splitlines(keepends=True)
    trace_digest = raw.pop("trace")["sha256"]
    for i, j in enumerate(range(0, len(lines), 2000)):
        record = pack("".join(lines[j : j + 2000]))
        (output / f"{arm}-{i:03}.json").write_bytes(formatted(record))
    out = {
        "physical": False,
        "approval": False,
        "tool": tool,
        "record": raw,
        "uncompressed_sha256": trace_digest,
        "chunks": (len(lines) + 1999) // 2000,
        "model": meta,
        "observations": score,
        "status": "HOLD",
    }
    (output / (arm + ".json")).write_bytes(formatted(out))
    print(
        "Complete",
        tag,
        seconds,
        "s",
        len(lines),
        "rows",
        score["state"],
        len(score["wrong"]),
        score["bits"],
        [s["D_minus_capture_ps"] for s in score["signals"]],
        flush=True,
    )
    return out


def run(corner, which, fetch, *, transform=None):
    verify()
    tool = sim.tools()
    doc = predict.freeze()
    sources = circuit.sources(doc, fetch)
    OUTPUT.mkdir(parents=True, exist_ok=False)
    with ThreadPoolExecutor(max_workers=2) as pool:
        tasks = [
            pool.submit(job, sources, doc, arm, corner, which, tool, transform)
            for arm in predict.PERIODS
        ]
        for t in tasks:
            t.result()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("corner", choices=predict.VIEWS)
    cli.add_argument("condition", choices=CONDITIONS)
    cli.add_argument("--fetch", action="store_true")
    a = cli.parse_args()
    run(a.corner, a.condition, a.fetch)
