"""Replay the real controller on RTL and the uncut IHP model. All clocks are simulated.

A separate fixture deliberately invents UI0 and clock waveform samples and
bit failures to exercise the signed-interval measurement reducer.
"""

import argparse
import json
from pathlib import Path
import subprocess

from firmware.accumulator import run
from . import accumulator as lab
from .grid_demo import settings, waveform
from .model import digest, dumps, sha, require
from .reach import minimum, above, below, check_intervals
from .rtl import TB

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "asic/accumulator"
STUDY = BASE / "area"
BUS = BASE / "feedback-bus.json"
CORNERS = ("ff", "tt", "ss")


def script():
    lines = []
    samples = []
    for vector in lab.specification()["vectors"]:
        for old in (True, False):
            b = lab.Recorder(vector[1])
            run(b, vector, -1000 if old else 5000)
            require(
                b.actions[0] == ["begin"] and b.actions[-1] == ["isolate"],
                "controller ownership",
            )
            ui = None
            pulses = reads = 0
            for op in b.actions[1:-1]:
                action, *args = op
                if action == "slow":
                    rst, cmd, ui = args
                    lines.append([1, int(rst), ui, cmd])
                    pulses += 1
                elif action == "read":
                    lines.append([0, 1, ui, args[0]])
                    reads += 1
                else:
                    cmd, start, end, delay = args
                    require(
                        action == "capture"
                        and cmd == 47
                        and ui == start
                        and start ^ end == 1
                        and pulses == 3
                        and reads == 16
                        and (delay < 0) == old,
                        "unqualified pulse",
                    )
                    # Explicitly present both UI levels, with the command unchanged.
                    lines.append([1 if old else 2, 1, start, cmd])
                    lines.append([2 if old else 1, 1, end, cmd])
                    ui = end
                    pulses += 1
            require((reads, pulses) == (48, 4), "incomplete trial")
            samples.append([vector, "early" if old else "late"])
    return samples, "".join(" ".join(map(str, line)) + "\n" for line in lines)


def decode(samples, data):
    require(len(data) == 48 * len(samples), "wrong response length")
    answer = []
    for i, (vector, order) in enumerate(samples):
        raw = data[48 * i : 48 * (i + 1)]
        d = dict(
            vector=vector,
            before=list(raw[:16]),
            after=list(raw[16:32]),
            again=list(raw[32:]),
        )
        require(not lab.readback(d, vector, order), "gate model differs")
        answer.append(d)
    return answer


def capture(dest, fetch, *, pattern=script, validate=decode):
    from asic.accumulator.evidence import record
    from asic.accumulator.stage import stage
    from characterization.library import CMOS, verify

    verify()
    design, net, *_ = record("area", fetch)
    dest.mkdir(parents=True, exist_ok=False)
    samples, steps = pattern()
    bench = TB.replace(
        'end else $display("SVBYTE %d", observed);',
        'end else if (tick == 0) $display("SVBYTE %d", observed);',
    )
    require(bench != TB, "stimulus template changed")
    (dest / "driver.sv").write_text(bench)
    (dest / "steps.txt").write_text(steps)
    (dest / "chip.v").write_bytes(net)
    models = CMOS / "verilog"
    frames = []
    for tag, source in (
        ("rtl", [stage("area") / "src/project.v"]),
        (
            "asic",
            [models / "sg13cmos5l_udp.v", models / "sg13cmos5l_stdcell.v", "chip.v"],
        ),
    ):
        subprocess.run(
            [
                "iverilog",
                "-g2012",
                "-s",
                "sv_bench_replay",
                "-o",
                tag + ".vvp",
                *source,
                "driver.sv",
            ],
            cwd=dest,
            check=True,
            timeout=300,
        )
        out = subprocess.check_output(
            ["vvp", tag + ".vvp"], text=True, cwd=dest, timeout=300
        )
        data = bytes(
            int(x.split()[1]) for x in out.splitlines() if x.startswith("SVBYTE ")
        )
        validate(samples, data)
        frames.append(data)
    require(frames[0] == frames[1], "gate readback differs")
    return dict(
        schema="sv-one-tile-bus-v1",
        evidence="functional_gate_simulation",
        physical=False,
        gds_sha256=design["gds_sha256"],
        netlist_sha256=design["netlist"],
        rtl_sha256=design["rtl_sha256"],
        driver_sha256=digest(bench.encode()),
        command_sha256=digest(steps.encode()),
        cases=samples,
        bytes=len(frames[0]),
        rtl_hex=frames[0].hex(),
        gate_hex=frames[1].hex(),
    )


def read():
    data = json.loads(BUS.read_bytes())
    panel = lab.specification()
    design = json.loads((STUDY / "design.json").read_bytes())
    samples, steps = script()
    require(
        data["physical"] is False
        and data["evidence"] == "functional_gate_simulation"
        and data["gds_sha256"] == panel["gds_sha256"]
        and data["cases"] == samples
        and data["netlist_sha256"] == design["netlist"]
        and data["rtl_sha256"] == design["rtl_sha256"]
        and data["command_sha256"] == digest(steps.encode())
        and data["rtl_hex"] == data["gate_hex"]
        and len(bytes.fromhex(data["gate_hex"])) == data["bytes"],
        "wrong bus trace",
    )
    frames = decode(samples, bytes.fromhex(data["gate_hex"]))
    # Exercise a corruption of the actual returned status, separately from the
    # deliberate changes to the synthetic target bits.
    broken = bytearray.fromhex(data["gate_hex"])
    broken[31] ^= 2
    try:
        decode(samples, broken)
    except ValueError:
        pass
    else:
        raise ValueError("accepted wrong capture count")
    return frames


def cases():
    panel = lab.specification()
    record = json.loads((STUDY / "selection.json").read_bytes())
    paths = json.loads((STUDY / "paths.json").read_bytes())
    lead = {}
    for arm, spec in panel["arms"].items():
        choice = record["outcomes"]["development"][arm]["selected"]
        require(
            choice["stimulus"] == panel["vectors"][spec["vector"]]
            and choice["target"] == spec["bit"]
            and choice["direction"] == spec["shorter"],
            "selection",
        )
        for c in CORNERS:
            lead[c, arm] = [
                paths[queries[c]]["required_fs"] for queries in choice["queries"]
            ]
    return panel, record["reference_fs"], lead


def plan(data, views, r=25, e=10, anchor=None):
    # A separation experiment uses a signed lead, never a period.
    panel, limits, lead = data
    require(
        set(views) <= set(CORNERS)
        and views
        and all(type(x) is int and x >= 0 for x in (r, e))
        and (anchor is None or type(anchor) is int and anchor >= 0),
        "invalid timing model",
    )
    contrasts = []
    for c in views:
        for arm, spec in panel["arms"].items():
            direct = spec["shorter"] == "direct"
            times = lead[c, arm]
            offset = 0 if anchor is None else limits[c]
            for j in (0, 1):
                x, y = times[j] - offset, times[j + 2] - offset
                contrasts.append((c, arm, j, x if direct else y, y if direct else x))
    ceiling = max(limits[c] for c in views) if anchor is None else 0
    first = min(t[3] for t in contrasts)
    last = max(t[4] for t in contrasts)
    margin = (r + e + (anchor or 0)) * 1000
    lo = above(ceiling + margin)
    hi = below(first - margin)
    final = above(last + margin)
    space = 2 * e + 1
    meta = dict(
        views=list(views),
        radius_ps=r,
        delivery_ps=e,
        anchor_ps=anchor,
        ceiling_fs=ceiling,
        first_target_fs=first,
        feasible=False,
    )
    if hi < lo:
        return dict(meta, reason="control_and_target_overlap")
    windows = [(lo, hi, 1), (final, final + space, 1)]
    for c, key, rep, f, s in contrasts:
        left, right = above(f + margin), below(s - margin)
        if right - left < space:
            return dict(
                meta, reason="no_two_strict_levels", limiting=[c, key, rep, left, right]
            )
        windows.append((left, right, 2))
    grid = minimum(lo, final + space, space, windows)
    if not grid:
        return dict(meta, reason="incompatible_levels")
    checks = check_intervals(grid, contrasts, r + (anchor or 0), e)
    return dict(
        meta,
        feasible=True,
        grid_ps=grid,
        model_extremes=checks,
        sample_events_per_sweep=2 * len(grid) * len(panel["vectors"]),
    )


def maximum(data, parameter):
    lo, hi = -1, 401
    while hi - lo > 1:
        x = (lo + hi) // 2
        if plan(data, CORNERS, **{parameter: x})["feasible"]:
            lo = x
        else:
            hi = x
    return None if lo < 0 else lo


def schedules():
    data = cases()
    a = maximum(data, "anchor")
    return dict(
        physical=False,
        endpoint=lab.ENDPOINT,
        commitment=data[0]["commitment_sha256"],
        individual=[plan(data, (c,)) for c in CORNERS],
        common=plan(data, CORNERS),
        zero=plan(data, CORNERS, r=0, e=0),
        best_common_delivery_ps=maximum(data, "e"),
        additional_anchor_ps=a,
        relative=plan(data, CORNERS, anchor=a or 0),
        next_relative=plan(data, CORNERS, anchor=a + 1) if a is not None else None,
    )


def demo(folder):
    # These traces and error locations are invented for the parser. Only
    # the underlying *slow logic* words originate from an HDL simulator.
    frames = read()
    data = cases()
    panel, limits, lead = data
    summary = schedules()
    for view in CORNERS:
        out = folder / view
        out.mkdir(parents=True, exist_ok=False)
        if summary["relative"]["feasible"]:
            center = round(limits[view] / 1000)
            grid = [x + center for x in summary["relative"]["grid_ps"]]
        else:
            grid = plan(data, (view,))["grid_ps"]
        config = settings(view, grid)
        scope = config.pop("scope")
        config["scope"] = {p: scope for p in lab.polarities(panel)}
        config["early_ps"] = -500
        policy = out / "fixture.txt"
        policy.write_text(
            "Synthetic threshold and waveform fixture. No physical tests.\n"
        )
        (out / "settings.json").write_text(dumps(config) + "\n")
        plan_file = out / "freeze.json"
        f = lab.bind(config, policy.read_bytes(), True)
        plan_file.write_text(dumps(f) + "\n")
        locked = sha(plan_file)
        raw = out / "synthetic.jsonl"
        with raw.open("x") as stream:
            print(dumps(lab.header(f, locked)), file=stream)
            for command in lab.compile_plan(plan_file):
                event = command["event"]
                kind, i, rep, d, sign = event
                traces = waveform(d)
                if sign == "fall":
                    traces = [[t, 900 - v, c] for t, v, c in traces]
                row = dict(utc="2000-01-01T12:00:00Z", event=event, samples=traces)
                if i != -1:
                    frame = frames[2 * i + int(kind != "early")]
                    result = frame["after"].copy()
                    if kind == "sample":
                        # Cross the two copies in the adverse direction by
                        # moving each fast/slow threshold inwards by 25 ps.
                        for key, spec in panel["arms"].items():
                            if spec["vector"] != i:
                                continue
                            for j, lane in enumerate(spec["lanes"]):
                                fast = (j < 2) == (spec["shorter"] == "direct")
                                threshold = lead[view, key][j] + (
                                    25000 if fast else -25000
                                )
                                if d * 1000 <= threshold:
                                    result[lane] ^= 1 << spec["bit"]
                    row.update(
                        dut=dict(frame, after=result, again=result),
                        voltage_mv=config["voltage_mv"],
                        temperature_c=config["temperature_c"],
                    )
                print(dumps(row), file=stream)
        report = lab.replay(plan_file, raw, locked, policy)
        require(
            report["evidence"] == "accumulator_fixture"
            and all(
                row["status"] == "agrees" for row in report["comparisons"].values()
            ),
            "fixture decision",
        )
        (out / "analysis.json").write_text(dumps(report) + "\n")
        print(
            view,
            len(grid),
            "levels",
            report["events"],
            "synthetic events",
            sha(raw),
            flush=True,
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    m = p.add_mutually_exclusive_group()
    m.add_argument("--simulate", type=Path)
    m.add_argument("--demo", type=Path)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--record", action="store_true")
    args = p.parse_args()
    record = BASE / "schedule.json"
    if args.simulate:
        verified = capture(args.simulate, args.fetch)
        if args.record:
            with BUS.open("x") as out:
                out.write(json.dumps(verified, sort_keys=True, indent=2) + "\n")
        require(
            verified == json.loads(BUS.read_bytes()), "different controller evidence"
        )
    elif args.demo:
        demo(args.demo)
    else:
        require(
            not args.fetch and not args.record, "use --simulate to generate a trace"
        )
    result = schedules()
    if args.record and args.simulate:
        with record.open("x") as out:
            out.write(json.dumps(result, sort_keys=True, indent=2) + "\n")
    require(result == json.loads(record.read_bytes()), "changed sensitivity result")
    print(len(read()) * 48, "functional reads. Simulation only.", dumps(result))
