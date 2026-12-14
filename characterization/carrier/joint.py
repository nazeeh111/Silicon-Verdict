"""Direct electrical connection of an older clock tree and an SV5 register closure."""

import argparse
import math
import re
import time

from asic.recurrence import stage
from characterization.library import verify
from characterization.transient import capture, cone
from characterization.transient import simulator as sim
from manufacturing.records import digest, formatted, require

from . import cascade, delivery, drive, moment
from . import references as ref

PLAN = moment.BASE / "joint.md"
LOCATION = "high"
REVISION = "current"
WINDOW = [1500, 14900, 28300]
LATE = [6900, 20300, 33700]
BEGIN = 41700
SIZES = {"slice": (36, 458, 3296), "bank": (124, 2247, 17358)}
CONDITIONS = ("guard", "probe", "refined")
TARGETS = sorted(capture.SOURCES + cone.TARGET)
REFS = list(range(16)) + list(range(112, 124))
LABEL = "composite_circuit_simulation"


def circuit(record, size):
    require(record[0]["netlist"] == cone.replay.frozen()["two"]["net"], "SV5 core")
    design = cone.Circuit(record, capture.ALL if size == "slice" else list(range(124)))
    m = design.stats
    require(
        (len(m["registers"]), m["cells"], m["transistor_calls"]) == SIZES[size]
        and set(REFS + TARGETS) <= set(m["registers"]),
        "changed closure",
    )
    return design


def commands():
    # All non-clock ports retain their earlier logical sequences.
    table, _ = cone.table(250, 5000, False, cone.PATIENT)
    table.pop("clk")
    translate = dict(zip(cone.preparation(cone.PATIENT)[1], LATE, strict=True))
    result = {
        k: [(translate.get(t, t), v) for t, v in steps] for k, steps in table.items()
    }
    require(
        {t for seq in result.values() for t, _ in seq} == {0, *LATE},
        "non-clock transition",
    )
    return result


def source(period):
    pulses = [(t, 1000) for t in WINDOW] + [
        (t, min(period / 2, 1000)) for t in (BEGIN, BEGIN + period)
    ]
    return [(0, 0)] + [e for t, w in pulses for e in ((t, 1), (t + w, 0))]


def connect(core, corner, pitch):
    """Remove exactly one project capacitor. Preserve the inactive terminations."""
    site = drive.locations()[LOCATION]
    require(site["wire"] == "stub34", "different site")
    dut = drive.Build(drive.panel(pitch), False)
    dut.probe("pad", "inputpin")
    bus = dut.transistors(REVISION, corner, site, 1)
    dut.terminate(bus, site, corner, 1)
    term = dut.watch.pop("project")[2:-1]
    node = core.bindings["clk"]
    removed = []
    connected = []
    for row in dut.body:
        parts = row.split()
        if (
            row.startswith("C")
            and parts[1] == term
            and parts[-1] == f"{drive.load_ff(corner):.12g}f"
        ):
            removed.append(row)
            continue
        if row[0] in "RC":
            parts[0] = row[0] + "line" + parts[0][1:]
        connected.append(
            " ".join(
                node if t == term else "clockrail" if t == "rail" else t for t in parts
            )
        )
    require(
        len(removed) == 1
        and not any(term in r.split() for r in connected)
        and any(r[0] == "R" and node in r.split()[1:3] for r in connected),
        "clock termination or splice",
    )
    require(
        all("(" + term + ")" != v for v in dut.watch.values()),
        "probe at replaced terminal",
    )
    types = {drive.GP + k for k in dut.instances}
    metadata = {
        "removed": removed[0],
        "clock_node": node,
        "instance_counts": dict(dut.instances),
        "carrier_elements": len(connected),
        "site": site["wire"],
        "revision": REVISION,
        "clock_selection": drive.LOCATIONS,
        "pitch_nm": pitch,
    }
    return connected, types, dut.watch, metadata


def configure(core, corner, size, mode):
    require(
        size in SIZES and mode in CONDITIONS and corner in moment.PREDICT, "joint case"
    )
    quality = "fine" if mode == "refined" else "base"
    pitch, tol, step = drive.SETTINGS[quality]
    p = 5000 if mode == "guard" else moment.PREDICT[corner]
    v, temp = sim.VIEWS[corner]
    io = ref.IO[corner]
    stop = math.ceil(BEGIN + p + 6500)
    voltages = commands()
    input_driver = cone.drive("pad", "pad", "inputpin", source(p), io, 150)
    drivers = [
        cone.drive(i, k, n, voltages[k], v, 50)
        for i, (k, n) in enumerate(core.bindings.items())
        if k != "clk"
    ]
    wiring, types, carrier, info = connect(core, corner, pitch)
    extra = sim.selected_library(types - core.types) if types - core.types else ""
    block, meta = core.wires(corner)
    pins = {
        "clk": f"v({core.bindings['clk']})",
        "current": "i(Vdd)",
        "clock_current": "i(Vclk)",
        "io_current": "i(Vio)",
        **carrier,
    }
    for k, gate in sorted(core.state.items()):
        for pin in ("CLK", "Q", "D") if k in TARGETS else ("CLK", "Q"):
            pins[f"{k}_{pin}"] = f"v({core.pin[gate, pin]})"
    require(
        len(pins) == len(set(pins.values())) and len(core.state) == SIZES[size][0],
        "missing probe or state",
    )
    meta.update(
        join=info,
        period_ps=p,
        limit_ps=stop,
        corner=corner,
        size=size,
        mode=mode,
        quality=quality,
        observables=pins,
    )
    deck = f"""SV5 direct clock connection {corner} {size} {mode}
{ref.preamble(corner)}
.temp {temp}
.option reltol={tol} abstol=1e-14 vntol=1e-7
{ref.schematic(REVISION)[0]}
{extra}
{block}
Vdd rail 0 {v}
Vclk clockrail 0 {v}
Vio io 0 {io}
{input_driver}
{chr(10).join(drivers)}
{chr(10).join(wiring)}
.control
set wr_singlescale
set numdgt=10
tran {step}p {stop}p 0 {step}p
wrdata raw.dat {" ".join(pins.values())}
echo SV_TRANSIENT_COMPLETE
quit
.endc
.end
"""
    models = re.findall(r"(?im)^\.subckt +(\S+)", deck.lower())
    require(
        len(models) == len(set(models)) and core.types | types <= set(models),
        "duplicate or missing transistor library",
    )
    return deck, list(pins), meta


def clock(rows, j, v, stop):
    rises = cone.edges(rows, j, v, True, 0, stop)
    falls = cone.edges(rows, j, v, False, 0, stop)
    events = [x for pair in zip(rises, falls) for x in pair]
    return {
        "rises_fs": [round(1000 * x) for x in rises],
        "falls_fs": [round(1000 * x) for x in falls],
        "ordered": len(rises) == len(falls) == 5 and events == sorted(set(events)),
    }


def oracle(bit, count):
    """Independent closed form. Compare against the bus oracle for every state."""
    lane, j = divmod(bit, 8)
    if lane == 15:
        word = 159 + 2**count
    elif lane == 0:
        word = 2 if not count else 205
    elif lane in (1, 14):
        word = 207 if count % 2 else 2
    else:
        m, k = ((3, 27), (19, 25), (21, 25))[(lane - 2) // 4]
        word = (k**count * 2 + m * 205 * sum(k**u for u in range(count))) % 256
    answer = (word >> j) & 1
    require(
        answer == ((stage.words(205, 2, count)[lane] >> j) & 1), "oracle disagreement"
    )
    return answer


def decision(summary, bits):
    top = summary["nets"]["clk"]
    expected = set(map(str, bits))
    require(
        set(summary["states"]) == expected
        and set(summary["nets"]) == expected | {"clk", "pad"}
        and all(len(s) == 4 for s in summary["states"].values()),
        "joint coverage",
    )
    p = summary["period_ps"]
    ext = summary["nets"]["pad"]
    require(
        ext["ordered"]
        and all(
            abs(q * 1000 - z) <= 1
            for (q, _), z in zip(
                source(p)[1:],
                [t for row in zip(ext["rises_fs"], ext["falls_fs"]) for t in row],
                strict=True,
            )
        ),
        "wrong external pulse",
    )
    malformed = [k for k, v in summary["nets"].items() if not v["ordered"]]
    prepared = top["ordered"] and all(
        t * 1000 < top["rises_fs"][j] < top["falls_fs"][j] < LATE[j] * 1000
        for j, t in enumerate(WINDOW)
    )
    delivered = (
        prepared
        and summary["terminal"]["status"] == "pair"
        and max(summary["idle"].values()) <= 200
        and summary["coverage"]
        and not malformed
    )
    early = []
    refs = []
    errors = []
    ambiguous = []
    for bit in bits:
        x, y, a, b = summary["states"][str(bit)]
        if x != oracle(bit, 0) or y != oracle(bit, 1):
            early.append(bit)
        if bit in REFS and (a != oracle(bit, 2) or b != a):
            refs.append(bit)
        if a is None or a != b:
            ambiguous.append(bit)
        elif a != oracle(bit, 2):
            errors.append(bit)
    ok = delivered and not early and not refs

    def label(k):
        if not ok:
            return "invalid"
        if k in ambiguous:
            return "ambiguous"
        return "wrong" if k in errors else "good"

    observed = {}
    for lane in cone.LANES:
        low, target = label(8 * lane), label(8 * lane + 1)
        observed[str(lane)] = {
            "low": low,
            "target": target,
            "both": low == target == "good",
        }
    out = {"qualified": bool(ok), "observed": observed}
    return {
        **out,
        "classification": cascade.classification(out),
        "prepared": prepared,
        "delivered": bool(delivered),
        "malformed": malformed,
        "initial_errors": early,
        "control_errors": refs,
        "ambiguous": ambiguous,
        "wrong": errors,
        "all_bits": bool(ok and not errors and not ambiguous),
    }


def score(data, cols, meta):
    idx = {k: j + 1 for j, k in enumerate(cols)}
    corner = meta["corner"]
    v = float(sim.VIEWS[corner][0])
    io = float(ref.IO[corner])
    end = meta["limit_ps"]
    require(
        data[0][0] == 0 and abs(data[-1][0] * 1e12 - end) < 0.01,
        "incomplete joint waveform",
    )
    clocks = {
        k: clock(data, idx[k], level, end) for k, level in (("pad", io), ("clk", v))
    }
    for bit in meta["registers"]:
        clocks[str(bit)] = clock(data, idx[f"{bit}_CLK"], v, end)
    phases = {
        key: delivery.segment(
            data, idx[key], io if key == "pad" else v, LATE[-1] + 1800, end
        )
        for key in ("pad", "p2c", "ctrl_input", "ctrl_gate", "slot_gate", "clk")
    }
    terminal = phases["clk"]
    idle = {
        key: round(1000 * max(abs(r[idx[key]]) for r in data) / v)
        for key in ("idle_half", "idle_project")
    }
    coverage = (
        terminal["status"] == "pair" and terminal["rises_fs"][-1] / 1000 + 3300 < end
    )
    states = {}
    for bit in meta["registers"]:
        local = clocks[str(bit)]
        before = first = a = b = None

        def level(ps, bit=bit):
            return cone.level(data, idx[f"{bit}_Q"], v, ps)

        if coverage:
            t0, t1 = (t / 1000 for t in terminal["rises_fs"])
            before = level(t0 - 400)
            if local["ordered"]:
                first = level(local["rises_fs"][4] / 1000 - 100)
            a, b = level(t1 + 2700), level(t1 + 3300)
        states[str(bit)] = [before, first, a, b]
    samples = {
        "nets": clocks,
        "states": states,
        "terminal": terminal,
        "path": phases,
        "idle": idle,
        "coverage": coverage,
        "period_ps": meta["period_ps"],
        "integral_aj": {
            name: cone.charge(data, idx[name], level, BEGIN - 500, end - 200)
            for name, level in (
                ("current", v),
                ("clock_current", v),
                ("io_current", io),
            )
        },
        "window_ps": [BEGIN - 500, end - 200],
    }
    return {"checkpoints": samples, "decision": decision(samples, meta["registers"])}


def tag(corner, size, mode):
    return f"joint-{corner}-{size}-{mode}"


def restrict_recording(deck, cols, meta):
    """Record exactly the output vectors. No change to the transient calculation."""
    probes = [meta["observables"][name] for name in cols]
    fields = " ".join(probes)
    marker = "set numdgt=10\n"
    require(
        len(probes) == len(set(probes)) == len(meta["observables"])
        and all(re.fullmatch(r"[vi]\(\w+\)", term) for term in probes)
        and deck.count(marker) == 1
        and deck.count("\nwrdata raw.dat " + fields + "\n") == 1
        and deck.count(marker + "tran ") == 1
        and not re.search(r"(?im)^\s*\.?save\b", deck),
        "incomplete or altered probe list",
    )
    return deck.replace(marker, marker + "save " + fields + "\n")


def run(corner, size, mode, fetch, selective=False, solver="sparse"):
    from characterization.transient.journal import Journal

    name = tag(corner, size, mode)
    progress = Journal(name, [name])
    with progress.call(name):
        simulate(corner, size, mode, fetch, selective, solver)
    progress.complete()


def simulate(corner, size, mode, fetch, selective=False, solver="sparse"):
    t = time.monotonic()
    verify(fetch)
    ref.verify(fetch)
    drive.surface.verify()
    primary = cone.evidence.record("two", fetch)
    core = circuit(primary, size)
    tools = sim.tools()
    models = {
        k: digest((sim.BIN / (k + ".osdi")).read_bytes()) for k in ("r3_cmc", "mosvar")
    }
    sim.OUT.mkdir(parents=True, exist_ok=True)
    name = tag(corner, size, mode)
    deck, cols, meta = configure(core, corner, size, mode)
    original = digest(deck.encode())
    if selective:
        deck = restrict_recording(deck, cols, meta)
        print("Requested columns only. Original input", original, flush=True)
    print(
        "Begin",
        name,
        digest(PLAN.read_bytes()),
        digest(deck.encode()),
        len(cols),
        meta["join"],
        flush=True,
    )
    if solver == "direct-gmin":
        from . import startup

        require(selective, "direct initialization needs controlled recording")
        data, raw = startup.simulate(name, deck, cols)
    elif solver == "klu":
        from . import matrix

        require(selective, "KLU needs the verified output-only recording")
        data, raw = matrix.simulate(name, deck, cols)
    else:
        require(solver == "sparse", "unknown matrix solver")
        data, raw = sim.simulate(name, deck, cols, timeout=17600, io_models=True)
    print(
        "Complete", name, round(time.monotonic() - t, 2), len(data), "steps", flush=True
    )
    if selective:
        raw["recording"] = {"mode": "output-columns-only", "original": original}
    blob = formatted(
        dict(raw, network=meta, physical=False, approved=False, evidence=LABEL)
    )
    with (sim.OUT / (name + ".json")).open("xb") as f:
        f.write(blob)
    check = score(data, cols, meta)
    print(check["decision"], check["checkpoints"]["terminal"], flush=True)
    result = {
        "schema": "sv-joint-clock-1",
        "prior": digest(PLAN.read_bytes()),
        "name": name,
        "corner": corner,
        "size": size,
        "mode": mode,
        "physical": False,
        "approved": False,
        "evidence": LABEL,
        "tools": tools,
        "other": models,
        "raw_sha256": digest(blob),
        "rows": len(data),
        **check,
    }
    with (sim.OUT / (name + "-score.json")).open("xb") as f:
        f.write(formatted(result))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("corner", choices=moment.PREDICT)
    p.add_argument("size", choices=SIZES)
    p.add_argument("mode", choices=CONDITIONS)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--selective", action="store_true")
    p.add_argument(
        "--solver", choices=("sparse", "klu", "direct-gmin"), default="sparse"
    )
    args = p.parse_args()
    run(args.corner, args.size, args.mode, args.fetch, args.selective, args.solver)
