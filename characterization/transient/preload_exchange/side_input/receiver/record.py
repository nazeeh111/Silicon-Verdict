"""Run or replay a matched NOR receiver, retaining raw voltages and diagnostics."""

import argparse
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
from decimal import ROUND_CEILING, ROUND_FLOOR
from decimal import Decimal as D
from itertools import pairwise

from manufacturing.records import digest, formatted, require

from .... import integrity, simulator
from ... import evidence, live, monitor
from . import experiment as ex

INPUTS = "b4a20188404487cda56be513d047777596afe41a85c03aa200abcff0ca6937bd"
COLS = ["signal", "out"]


def interpolate(points, t):
    j = 0
    for x in t:
        while j + 2 < len(points) and points[j + 1][0] < x:
            j += 1
        a, y = points[j]
        b, z = points[j + 1]
        require(a <= x <= b, "time outside stimulus")
        yield y + (x - a) * (z - y) / (b - a)


def inspect(raw, points, view, grid):
    samples = [
        (D(t) * 10**15, D(x), D(y)) for t, x, y in map(str.split, raw.splitlines())
    ]
    max_step = D(ex.SETTINGS[grid][0]) * 1000
    require(
        samples[0][0] == 0
        and abs(samples[-1][0] - ex.STOP) < D("0.01")
        and all(0 < b[0] - a[0] <= max_step + D(".01") for a, b in pairwise(samples)),
        "time grid",
    )
    voltage = D(simulator.VIEWS[view][0])
    worst = D(0)
    for (t, x, y), want in zip(
        samples, interpolate(points, (r[0] for r in samples)), strict=True
    ):
        require(x.is_finite() and y.is_finite(), "nonfinite output")
        worst = max(worst, abs(x - want))
        if t <= 500000 or t >= ex.STOP - 500000:
            bit = int(t <= 500000)
            require(
                abs(x - bit * voltage) <= voltage / 5
                and abs(y - (1 - bit) * voltage) <= voltage / 5,
                "plateau",
            )
    require(worst < D("0.000001"), "different input waveform")
    first = [(t, a) for t, a, _ in samples]
    second = [(t, b) for t, _, b in samples]
    mid, width = ex.falling(first, voltage)
    end = ex.crossing(second, voltage / 2, True)
    _, expected = ex.falling(points, voltage)
    # Input thresholds can fall next to a PWL kink. Require agreement
    # within one printed timestep, and a causal half-supply output transition.
    require(
        abs(mid - ex.ORIGIN) <= max_step
        and abs(width - expected) <= 2 * max_step
        and mid < end,
        "midpoint, slew or polarity",
    )

    def bounds(signal, center):
        a, b = next((p[0], q[0]) for p, q in pairwise(signal) if p[0] < center <= q[0])
        return [
            int(a.to_integral_value(rounding=ROUND_FLOOR)),
            int(b.to_integral_value(rounding=ROUND_CEILING)),
        ]

    lo, hi = bounds(first, mid)
    u, v = bounds(second, end)
    return {
        "input_fs": round(mid),
        "slew_fs": round(width),
        "wanted_slew_fs": round(expected),
        "input_samples_fs": [lo, hi],
        "output_fs": round(end),
        "output_samples_fs": [u, v],
        "delay_fs": round(end - mid),
        "delay_interval_fs": [u - hi, v - lo],
        "rows": len(samples),
    }


def analyze(tag, prepared, params, record):
    deck, (id_, kind, grid), points = prepared
    setting = params["cases"][id_]
    view = setting["view"]
    require(
        record["tag"] == tag
        and record["schema"] == "sv-nor-trace-1"
        and record["physical"] is record["approved"] is False
        and record["decision"] == "HOLD"
        and params["decks"][tag] == digest(deck.encode()),
        "wrong simulation",
    )
    obs = record["observation"]
    data = integrity.traces(obs, COLS, deck)
    text = simulator.unpack(obs["trace"])
    result = inspect(text, points, view, grid)
    half = float(simulator.VIEWS[view][0]) / 2
    (launch,) = simulator.crossing(data, 1, half, False)
    (response,) = simulator.crossing(data, 2, half, True)
    early, late = [simulator.crossing(data, 1, half * f, False)[0] for f in (1.6, 0.4)]
    require(
        [round(z * 1000) for z in (launch, response, response - launch, late - early)]
        == [result[k] for k in ("input_fs", "output_fs", "delay_fs", "slew_fs")],
        "different second reader",
    )
    require(
        abs(result["wanted_slew_fs"] - D(setting["slews_fs"][int(kind[1])])) <= 1,
        "wrong donor",
    )
    info = {
        "log_sha256": record["log_sha256"],
        "solver_messages": obs.get("solver_messages", []),
        "summary": result,
    }
    monitor.verify_startup(info, formatted({"log": record["log"]}))
    return {
        **result,
        "input_sha256": params["decks"][tag],
        "log_sha256": info["log_sha256"],
        "printed_sha256": digest(text.encode()),
        "fallback": bool(info["solver_messages"]),
    }


def execute(tag, job, params):
    deck, _, _ = job
    folder = simulator.BASE / "jobs" / tag
    require(not folder.exists(), "simulation must be fresh")
    try:
        _, raw = simulator.simulate(tag, deck, COLS, timeout=180)
        log = (folder / "log").read_bytes()
        item = {
            "tag": tag,
            "schema": "sv-nor-trace-1",
            **evidence.FLAGS,
            "log_sha256": digest(log),
            "observation": raw,
            "log": simulator.pack(log.decode()),
        }
        live.store(tag, item)
        summary = analyze(tag, job, params, item)
        print(
            tag,
            summary["rows"],
            summary["delay_fs"],
            summary["delay_interval_fs"],
            flush=True,
        )
        return summary
    except Exception as error:
        details = {
            k: simulator.pack((folder / k).read_text(errors="replace"))
            for k in ("log", "raw.dat")
            if (folder / k).is_file()
        }
        if isinstance(error, subprocess.TimeoutExpired) and error.output:
            z = error.output
            details["partial"] = simulator.pack(
                z if isinstance(z, str) else z.decode(errors="replace")
            )
        live.store(
            tag + "-failure",
            {
                **evidence.FLAGS,
                "tag": tag,
                "reason": type(error).__name__,
                "message": str(error)[:2000],
                "files": details,
            },
        )
        raise


def acquire(fetch):
    integrity.versions(simulator.tools())
    evidence.calibrate((simulator.OUT / "pilot.json").read_bytes())
    jobs, params = ex.prepare(fetch)
    require(
        len(jobs) == 120
        and formatted(params) == ex.OUT.read_bytes()
        and digest(formatted(params)) == INPUTS,
        "receiver request changed",
    )
    live.store("receiver-request", params)
    results = {}
    failures = []
    with ThreadPoolExecutor(max_workers=2) as pool:
        tickets = {pool.submit(execute, k, v, params): k for k, v in jobs.items()}
        for future in as_completed(tickets):
            name = tickets[future]
            err = future.exception()
            if err is None:
                results[name] = future.result()
            else:
                failures.append(name)
                print("Rejected", name, str(err)[:250], flush=True)
    live.store(
        "receiver-summary",
        {"observations": results, "failures": sorted(failures), **evidence.FLAGS},
    )
    require(not failures, "incomplete receiver experiment")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    acquire(p.parse_args().fetch)
