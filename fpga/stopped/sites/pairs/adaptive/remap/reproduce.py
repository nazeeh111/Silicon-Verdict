"""Rebuild, reroute and rerun a complete remap from an empty directory."""

import argparse
import json
from pathlib import Path

from ....check import MODES, formatted, need, sha
from . import (
    acquire,
    audit,
    columns,
    formal,
    model,
    pin_record,
    pins,
    record,
    synthesis,
)


def repeat(mode, root, *, archived=False):
    root.mkdir(parents=True, exist_ok=False)
    truth = record.BASE / mode
    traces = record.read((truth / "experiment.tar.gz").read_bytes())
    design = root / "mapping"
    if archived:
        design.mkdir()
        (design / "home").mkdir()
        for name in ("image.bin", "burst.pcf", "mapped-record.json"):
            synthesis.put(design, name, traces[name])
        need(sha(traces["image.bin"]) == model.IMAGES[mode], "reference bitstream")
        need(
            traces["burst.pcf"] == synthesis.build.sources(mode)["burst.pcf"],
            "reference pins",
        )
        image, source = synthesis.decode(design)
        need(
            image == traces["image.bin"] and source == traces["post.v"],
            "archive decode",
        )
    else:
        synthesis.hardware(mode, design)
        for name in ("image.bin", "post.v", "burst.pcf", "clocks.json"):
            need(traces[name] == (design / name).read_bytes(), "different map " + name)
        need(
            synthesis.build.timing(json.loads((design / "route.json").read_bytes()))
            == synthesis.build.timing(json.loads(traces["route.json"])),
            "route estimates",
        )
    synthesis.observe(mode, design)
    for name in (
        "pins_tb.sv",
        "pins.txt",
        "arm.bin",
        "held.bin",
        "serial.bin",
        "inputs.json",
        "clock.json",
        "burst.json",
        "arithmetic.json",
    ):
        need(
            traces[name] == (design / name).read_bytes(),
            "different serial replay " + name,
        )

    formal.exercise(mode, design, root / "formal")
    trial = model.Trial(mode, design)
    capture = acquire.run(trial, root / "capture")
    need(capture == acquire.verify(trial, root / "capture"), "sequential receipt")
    actual = columns.verify(trial, truth, cap=root / "capture")
    need((truth / "readback.json").read_bytes() == formatted(actual), "direct response")
    audit.verify(mode, truth)
    for engine in pins.ENGINES:
        dest = root / engine
        pins.run(mode, engine, dest)
        expected = pin_record.verify(mode, engine)
        need(
            formatted(expected) == (dest / "score.json").read_bytes()
            and (dest / "wire.bin").read_bytes()
            == (pin_record.BASE / mode / engine / "wire.bin").read_bytes(),
            "preflight mismatch",
        )
        print(mode, engine, "driver results agree", expected["wire"], flush=True)
    completed = {
        "mode": mode,
        "image": sha((design / "image.bin").read_bytes()),
        "raw": actual["responses_sha256"],
        "bytes": actual["bytes"],
        "implementation": "archived" if archived else "rerouted",
        "digital": True,
        "physical": False,
        "approved": False,
        "decision": "HOLD",
    }
    synthesis.put(root, "verified.json", formatted(completed))
    print(formatted(completed).decode("ascii"), flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode", choices=MODES)
    ap.add_argument("root", type=Path)
    ap.add_argument(
        "--archived",
        action="store_true",
        help="unpack and decode the registered image without rerouting",
    )
    opt = ap.parse_args()
    repeat(opt.mode, opt.root, archived=opt.archived)
