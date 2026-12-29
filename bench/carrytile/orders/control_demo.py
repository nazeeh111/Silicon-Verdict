"""Replay independent bypass commands with the archived decoder settings.

The simulated times carry no physical meaning. Only the arithmetic intervals
in controls.json use the nominal requests.
"""

import argparse
import json
import zlib
from collections import defaultdict
from pathlib import Path

from asic.carrytile.bypass.design import write
from asic.carrytile.encoded.layout import stage
from manufacturing.records import digest, formatted, require

from . import controls, guards, rehearse
from . import schedule as s

PATH = s.ROOT / "controls-demo"
INPUTS = s.ROOT / controls.FILE


def commands():
    results = json.loads(INPUTS.read_bytes())
    output = defaultdict(dict)
    selected = 0
    changed = 0
    for (w, t, m), tests, _ in controls.groups():
        panel = f"{w}/{t}/{m}"
        for kind in ("common", "separate"):
            for level in ("arithmetic", "targets", "word"):
                decision = results["panels"][panel][kind][level]
                ticks = decision["ticks_ps"]
                ids = guards.hits(tests, level, ticks)
                require(
                    ids == decision["hits"]
                    and sum(tests[i].mass for i in ids) == decision["mass"],
                    "wrong predicted coverage",
                )
                for i in ids:
                    item = tests[i]
                    selected += 1
                    for branch in item.case["orders"]:
                        corrected = guards.command(item.case, branch)
                        changed += int(corrected.control != branch["setting"])
                        for phase in ("bypass", "bypass_held"):
                            steps, data = corrected.transaction(phase)
                            cmd = (
                                f"{corrected.indices[0]} {corrected.indices[1]}\n"
                                + "".join(f"{z:05x}\n" for z in steps)
                            ).encode()
                            mode = branch["mode"]
                            entry = output[mode].setdefault(
                                cmd,
                                {
                                    "expected": data,
                                    "bits": corrected.indices,
                                    "labels": [],
                                },
                            )
                            require(entry["expected"] == data, "control collision")
                            entry["labels"].append(
                                f"{panel}/{kind}/{level}/{i}/{phase}"
                            )
    require(set(output) == set(stage.MODES), "missing bypass design")
    return output, selected, changed


def archive(batches, path, *, build=False, simulate=False):
    """One compressed stream with an independent digest per layout and tier."""
    require(not (build and simulate), "choose creation or comparison")
    total = sum(map(len, batches.values()))
    limit = total * (108 + 2 * 324)
    data = b""
    meta = {}
    if not build:
        info = json.loads((path / "record.json").read_bytes())
        reader = zlib.decompressobj()
        data = reader.decompress((path / "pins.bin.z").read_bytes(), limit + 1)
        require(
            reader.eof and not reader.unused_data and len(data) == limit,
            "pins inventory",
        )
    pos = 0
    raw = []
    for mode in stage.MODES:
        entries = batches[mode]
        n = len(entries)
        cmd = b"".join(entries)
        status = {"commands": digest(cmd), "trials": n, "steps": {}}
        for phase in rehearse.PHASES:
            size = n * (108 if phase == "rtl" else 324)
            if build or simulate:
                result, files = rehearse.run(mode, phase, cmd, n)
            if not build:
                expected = data[pos : pos + size]
                if simulate:
                    require(result == expected, "changed bypass simulation")
                else:
                    files = info["layouts"][mode]["steps"][phase]["input_digest"]
                result = expected
            visible = rehearse.verify(result, entries, phase)
            require(visible == (0 if phase == "rtl" else n), "held controls")
            if phase == "routed":
                require(result == raw[-1], "mapped and routed response")
            status["steps"][phase] = {
                "bytes": len(result),
                "sha256": digest(result),
                "input_digest": (
                    digest(formatted(files)) if build or simulate else files
                ),
                "injections": 0 if phase == "rtl" else n * 2,
                "visible": visible,
            }
            raw.append(result)
            pos += size
        meta[mode] = status
        print(mode, n, "control transactions per tier", flush=True)
    return meta, b"".join(raw)


def run(path, build, simulate):
    batches, selected, changed = commands()
    records, body = archive(batches, path, build=build, simulate=simulate)
    stats = {
        "schema": "sv-order-reference-demo-1",
        "evidence": "digital_simulation",
        "physical": False,
        "approved": False,
        "measurements": 0,
        "decision": "HOLD",
        "controls_sha256": digest(INPUTS.read_bytes()),
        "pin_bytes": len(body),
        "paired_components": selected,
        "unique_transactions_per_tier": sum(map(len, batches.values())),
        "changed_decoder_commands_among_paired_components": changed,
        "layouts": records,
    }
    if build:
        write(
            path,
            {"pins.bin.z": zlib.compress(body, 9), "record.json": formatted(stats)},
        )
    require(
        (path / "record.json").read_bytes() == formatted(stats), "simulation record"
    )
    print(selected, "paired components", changed, "decoder changes", len(body), "bytes")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path)
    cli.add_argument("--simulate", action="store_true")
    opt = cli.parse_args()
    run(opt.out or PATH, bool(opt.out), opt.simulate)
