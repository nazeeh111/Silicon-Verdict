"""One-way replay into the 36-state DSP closure, with direct source controls."""

import argparse
import math
import time
from concurrent.futures import ThreadPoolExecutor

from characterization.transient import capture, decisions
from characterization.transient import cone as c
from characterization.transient import simulator as sim
from manufacturing.records import digest, formatted, require

from . import audit, delivery, moment

PLAN = moment.BASE / "cascade.md"
SOURCE = digest(audit.SOURCES.read_bytes())
LABEL = "reduced_circuit_simulation"


def plan(corner, study):
    direct = "direct-" + corner
    paths = [
        k
        for k, v in sorted(study["contrasts"].items())
        if k.endswith("-" + corner) and v["eligible"]
    ]
    require(
        corner in moment.PREDICT and len(paths) == (4 if corner == "ss" else 2),
        "changed usable routes",
    )
    return [(k, q) for q in c.SETTINGS for k in [direct, *paths]]


def target(key, quality, study):
    corner = key.split("-")[-1]
    requested = moment.PREDICT[corner]
    if key == "direct-" + corner:
        return requested, [min(1000, requested / 2)] * 2, None
    require(study["contrasts"][key]["eligible"], "undelivered source")
    tag = "route-" + key + "-" + quality
    item = study["cases"][tag]
    wave = study["sources"][tag]
    require(
        wave["source"] == item["raw_sha256"] and item["status"] == "pair",
        "unstable clock source",
    )
    case = item["stages"]["project"]["probe"]
    return case["period_fs"] / 1000, [x / 1000 for x in case["highs_fs"]], tag


def line(number, node, corner, period, highs, source, study):
    """Use the original physical units at every saved terminal sample."""
    v = sim.VIEWS[corner][0]
    pattern = c.table(250, 5000, False, c.PATIENT)[0]["clk"][:7]
    require(pattern[-1] == (21500, 0), "preparation guard")
    if source is None:
        pulses = [
            (c.PATIENT, 1),
            (c.PATIENT + highs[0], 0),
            (c.PATIENT + period, 1),
            (c.PATIENT + period + highs[1], 0),
        ]
        return c.drive(number, "clk", node, pattern + pulses, v, 250)
    levels = sim.unpack(study["sources"][source]["voltage_seconds"])
    t0, t1 = [r[0] * 1e12 for r in (levels[0], levels[-1])]
    test = delivery.segment(levels, 1, float(v), 14000, round(t1))
    require(
        test == study["cases"][source]["stages"]["project"]["probe"], "terminal replay"
    )
    offset = c.PATIENT - sim.crossing(levels, 1, float(v) * 0.5)[0]
    require(
        21625 < t0 + offset < c.PATIENT - 400
        and t1 + offset > c.PATIENT + period + 3500
        and abs(levels[0][1]) < float(v) * 0.02,
        "terminal sample range",
    )
    text = c.drive(number, "clk", node, pattern, v, 250)
    require(text.endswith("p 0)"), "preparation clock")
    points = [f"{t * 1e12 + offset:.15g}p {value:.15g}" for t, value in levels]
    lines = ["+ " + " ".join(points[k : k + 5]) for k in range(0, len(points), 5)]
    return "\n".join([text[:-1], *lines]) + ")"


def configure(design, key, quality, study):
    corner = key.split("-")[-1]
    p, highs, tag = target(key, quality, study)
    # Reuse every original source and all other solver controls without
    # silently rounding a half-ps or measured period in the clock trace.
    initial = math.ceil(p)
    deck, cols, meta = c.configuration(
        design, corner, quality, clock=250, period=initial, launch=c.PATIENT
    )
    number = list(design.bindings).index("clk")
    node = design.bindings["clk"]
    old = c.drive(
        number,
        "clk",
        node,
        c.table(250, initial, False, c.PATIENT)[0]["clk"],
        sim.VIEWS[corner][0],
        250,
    )
    new = line(number, node, corner, p, highs, tag, study)
    step = c.SETTINGS[quality][1]
    tran = f"tran {step}p {meta['limit_ps']}p 0 {step}p"
    stop = c.PATIENT + p + 3500
    require(deck.count(old + "\n") == deck.count(tran + "\n") == 1, "clock replacement")
    deck = deck.replace(old + "\n", new + "\n").replace(
        tran, f"tran {step}p {stop:.15g}p 0 {step}p"
    )
    meta.update(
        period_ps=p,
        limit_ps=stop,
        replay_source=tag or "direct",
        highs_ps=highs,
        requested_ps=moment.PREDICT[corner],
        delivery=study["cases"][tag]["raw_sha256"] if tag else None,
    )
    return deck, cols, meta


def evaluate(rows, cols, meta):
    result = capture.sample(rows, cols, meta, declared_highs=meta["highs_ps"])
    decisions.check_row(
        result, c.PATIENT, meta["period_ps"], declared_highs=meta["highs_ps"]
    )
    return result


def classification(result):
    obs = result["observed"]
    if not result["qualified"]:
        return "invalid"
    target = [obs[str(k)]["target"] for k in c.LANES]
    low = [obs[str(k)]["low"] for k in c.LANES]
    if "ambiguous" in target + low:
        return "ambiguous"
    if low != ["good"] * 4:
        return "mixed"
    g = ["good"] * 2
    b = ["wrong"] * 2
    if target == b + g:
        return "skew"
    if target == g + b:
        return "binary"
    if target == g + g:
        return "both"
    if target == b + b:
        return "neither"
    return "mixed"


def assess(a, b):
    if (a["qualified"], a["observed"]) != (b["qualified"], b["observed"]):
        return "disagreement"
    return classification(a)


def summarize(cases):
    keys = sorted({k.rsplit("-", 1)[0] for k in cases})
    return {key: assess(cases[key + "-base"], cases[key + "-fine"]) for key in keys}


def run(corner, fetch, jobs):
    from characterization.transient.journal import Journal

    study = audit.load()
    configs = plan(corner, study)
    progress = Journal(
        "cascade-" + corner, ["couple-" + k + "-" + q for k, q in configs]
    )
    c.verify(fetch)
    tools = sim.tools()
    record = c.evidence.record("two", fetch)
    require(record[0]["netlist"] == c.replay.frozen()["two"]["net"], "wrong core")
    circuit = c.Circuit(record, capture.ALL)
    print("Frozen", digest(PLAN.read_bytes()), SOURCE, corner, configs, flush=True)

    def solve(spec):
        with progress.call("couple-" + "-".join(spec)):
            return simulated(spec)

    def simulated(spec):
        start = time.monotonic()
        key, q = spec
        code = f"{key}-{q}"
        filename = "couple-" + code
        deck, cols, meta = configure(circuit, key, q, study)
        print(
            "Begin",
            filename,
            digest(deck.encode()),
            meta["period_ps"],
            meta["highs_ps"],
            len(deck),
            flush=True,
        )
        data, raw = sim.simulate(filename, deck, cols, timeout=6200)
        blob = formatted(
            dict(raw, network=meta, physical=False, approved=False, evidence=LABEL)
        )
        with (sim.OUT / (filename + ".json")).open("xb") as f:
            f.write(blob)
        result = evaluate(data, cols, meta)
        print(
            "Completed",
            filename,
            round(time.monotonic() - start, 1),
            classification(result),
            result["top_ok"],
            result["initial_errors"],
            result["control_errors"],
            result["malformed"],
            result["observed"],
            flush=True,
        )
        return code, dict(result, raw_sha256=digest(blob))

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        cases = dict(pool.map(solve, configs))
    progress.complete()
    study = {
        "schema": "sv-oneway-clock-1",
        "prior": digest(PLAN.read_bytes()),
        "sources": SOURCE,
        "corner": corner,
        "evidence": LABEL,
        "approved": False,
        "physical": False,
        "tools": tools,
        "cases": cases,
        "outcomes": summarize(cases),
    }
    print(study["outcomes"], flush=True)
    with (sim.OUT / (corner + "-cascade.json")).open("xb") as f:
        f.write(formatted(study))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("corner", choices=moment.PREDICT)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--jobs", type=int, choices=range(1, 4), default=3)
    a = p.parse_args()
    run(a.corner, a.fetch, a.jobs)
