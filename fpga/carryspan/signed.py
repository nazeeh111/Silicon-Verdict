"""Replay the locked 32-bit schedule over simulated pins decoded from the exact public image."""

import argparse
import subprocess
from pathlib import Path

from asic.carryspan import scheduled, stimulus, timing
from firmware import carryspan as wire
from manufacturing.records import digest, formatted, require

from . import build, check


def vectors(mode):
    item = stimulus.trials()[mode]
    rows = []
    for j, op in enumerate(item["transactions"]):
        block = item["signs"][op["launch"]]
        q = block[op["policy"]]["q"][op["trial"]]
        p = wire.request(mode, j, block["a"], q, block["initial_carry"], op["setting"])
        r = wire.expected(mode, p)
        require(
            op["index"] == j and r[26:53] == scheduled.expectation(item, op),
            "bank disagreement",
        )
        rows.append([p.hex(), r.hex()])
    require(
        len(rows) == {"carryspan": 164, "carryflipspan": 126}[mode], "frozen corpus"
    )
    return rows


def testbench(count):
    original = (build.HERE / "pins_tb.sv").read_text()
    edits = {
        "if(count!=9)": f"if(count!={count})",
        "PASS pins=10 controls=5": f"PASS pins={count + 1} controls=5",
        "repeat(1260000)": f"repeat({(count + 6) * 90000})",
    }
    for s, t in edits.items():
        require(original.count(s) == 1, "pin harness")
        original = original.replace(s, t)
    return original.encode()


def expected(mode, rows, actual):
    desired = rows + [rows[-1]]
    require(desired == actual, "decoded pin bytes")
    for sent, reply in actual:
        wire.verify(mode, bytes.fromhex(sent), bytes.fromhex(reply))
    return {
        "schema": "sv-carry-serial-cover-1",
        "mode": mode,
        "physical": False,
        "approved": False,
        "board_attached": False,
        "timing_evidence": False,
        "evidence": "decoded_image_simulation",
        "image": check.PINS[mode],
        "inputs": stimulus.LOCK,
        "test": digest(testbench(len(rows))),
        "serial_fault_controls": 5,
        "repeat_after_reset": True,
        "replies": actual,
    }


def run(mode, folder, output):
    root = check.ROOT / mode
    raw = {k: (root / k).read_bytes() for k in build.ARTIFACTS}
    check.audit(mode, raw)
    cases = vectors(mode)
    actual = replay_image(mode, folder, cases, raw["controller.bin"])
    record = expected(mode, cases, actual)
    output.mkdir(parents=True, exist_ok=True)
    with (output / (mode + "-uart.json")).open("xb") as f:
        f.write(formatted(record))
    print(
        "::notice title=Decoded scheduled frames::",
        mode,
        len(actual),
        digest(formatted(record)),
    )


def replay_image(mode, folder, cases, image):
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "pins.txt").write_text("".join(" ".join(x) + "\n" for x in cases))
    (folder / "pins_tb.sv").write_bytes(testbench(len(cases)))
    (folder / "frozen.bin").write_bytes(image)
    (folder / "offset.pcf").write_bytes(build.sources(mode)["offset.pcf"])

    def start(*args):
        p = subprocess.run(
            args, cwd=folder, capture_output=True, text=True, check=False, timeout=7200
        )
        require(p.returncode == 0, " ".join((p.stdout + p.stderr).split())[-480:])
        return p.stdout

    start("iceunpack", "frozen.bin", "decoded.asc")
    start("icepack", "decoded.asc", "check.bin")
    require(
        (folder / "check.bin").read_bytes() == image,
        "changed bitstream",
    )
    decoded = start(
        "icebox_vlog",
        "-s",
        "-d",
        "sg48",
        "-p",
        "offset.pcf",
        "-n",
        build.TOP,
        "decoded.asc",
    )
    (folder / "gates.v").write_text(build.header(decoded))
    start(
        "iverilog",
        "-g2012",
        "-s",
        "tb_carryspan_pins",
        "-o",
        "serial.vvp",
        "gates.v",
        "pins_tb.sv",
    )
    log = start("vvp", "serial.vvp")
    actual = build.parsed(
        log, [*cases, cases[-1]], f"PASS pins={len(cases) + 1} controls=5"
    )
    return actual


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=wire.LAYOUTS)
    parser.add_argument("--base", type=Path, default=Path("build/signed-serial"))
    parser.add_argument("--out", type=Path, default=timing.REPORTS)
    a = parser.parse_args()
    try:
        run(a.mode, a.base / a.mode, a.out)
    except Exception as err:
        print("::error title=Scheduled image::", " ".join(str(err).split())[-420:])
        raise
