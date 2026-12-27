"""Run the joint input schedule on the published FPGA controller RTL and images.

Use one output directory for all modes. Each completed phase is checked
before reuse. The testbench never talks to a board.
"""

import argparse
import os
import subprocess
import tempfile
import zlib
from pathlib import Path

from fpga import serial_image
from manufacturing.records import digest, formatted, require

from . import build, joint, joint_read

RTL = ["-DSV_CARRY_LOGIC", "core.v", "uart.v", "session.v"]


def tool(root, command):
    proc = subprocess.run(
        command,
        cwd=root,
        capture_output=True,
        check=False,
        env={**os.environ, "TMPDIR": ".", "LC_ALL": "C"},
        timeout=14400,
    )
    require(
        proc.returncode == 0,
        f"{command[0]} failed: {(proc.stdout + proc.stderr)[-550:]!r}",
    )
    return proc.stdout


def frames(rows):
    return "".join(a.hex() + " " + b.hex() + "\n" for a, b in rows).encode("ascii")


def runbench(root, tag, top, files, rows, signature):
    out = tag + ".vvp"
    tool(root, ["iverilog", "-g2012", "-s", top, "-o", out, *files])
    log = tool(root, ["vvp", out]).decode("ascii")
    expected = [[a.hex(), b.hex()] for a, b in rows]
    returned = serial_image.parsed(log, expected, signature)
    return b"".join(bytes.fromhex(pair[1]) for pair in returned)


def session(root, mode, source, rows):
    # The original timeout covers about 1,000 frames. Allow a conservative
    # 400 clocks per valid frame plus the original fault-test allowance.
    bench = (build.HERE / "bank_tb.sv").read_text()
    require(bench.count("repeat(900000)") == 1, "timeout marker")
    clocks = list(build.expected_clocks(mode, (r for r, _ in rows)))
    require(len(clocks) == 37 * len(rows), "unexpected bus duration")
    bench = (
        bench.replace("NFRAMES", str(len(rows)))
        .replace("NCLOCKS", str(len(clocks)))
        .replace("repeat(900000)", f"repeat({900000 + 400 * len(rows)})")
    )
    source["bank_tb.sv"] = bench.encode()
    source["bus.txt"] = "".join(f"{e:05x}\n" for e in clocks).encode()
    source["frames.txt"] = frames(rows)
    for name, data in source.items():
        (root / name).write_bytes(data)
    returned = runbench(
        root,
        "controller",
        "tb_carrytile_bank",
        [f"-DMODE=8'h{joint.wire.LAYOUTS[mode]:02x}", *RTL, "bank_tb.sv"],
        rows,
        f"PASS session={len(rows)} controls={build.CONTROLS}",
    )
    joint.validate(mode, rows, returned)
    return returned


def pins(root, mode, source, rows):
    selected = [rows[k] for k in joint.PINS]
    expected = [*selected, selected[-1]]
    source["pins.txt"] = frames(selected)
    image, _ = joint.bind(mode)
    source["controller.bin"] = image
    for name, data in source.items():
        (root / name).write_bytes(data)
    from_rtl = runbench(
        root,
        "uart",
        "tb_carrytile_pins",
        [*RTL, "pins_tb.sv"],
        expected,
        "PASS pins=10 controls=5",
    )
    tool(root, ["iceunpack", "controller.bin", "decoded.asc"])
    tool(root, ["icepack", "decoded.asc", "again.bin"])
    require(image == (root / "again.bin").read_bytes(), "image round-trip failed")
    raw = tool(
        root,
        [
            "icebox_vlog",
            "-s",
            "-d",
            "sg48",
            "-p",
            "offset.pcf",
            "-n",
            build.TOP,
            "decoded.asc",
        ],
    )
    decoded = serial_image.header(raw.decode(), build.TOP)
    (root / "decoded.v").write_text(decoded)
    from_image = runbench(
        root,
        "decoded",
        "tb_carrytile_pins",
        ["decoded.v", "pins_tb.sv"],
        expected,
        "PASS pins=10 controls=5",
    )
    require(
        from_image == from_rtl and from_image[-39:] == from_image[-78:-39],
        "UART pin disagreement",
    )
    joint.validate(mode, selected, from_image[:-39])
    return from_rtl + from_image


def readback(phase, mode, rows, data):
    if phase == "session":
        require(joint.validate(mode, rows, data) == joint.COUNT, "controller responses")
    else:
        selected = [rows[k] for k in joint.PINS]
        expected = b"".join(b for _, b in [*selected, selected[-1]])
        require(data == expected * 2, "pin responses")
        joint.validate(mode, selected, data[: 39 * len(selected)])


def save(path, raw):
    if not path.exists():
        with path.open("xb") as dest:
            dest.write(raw)
    require(
        not path.is_symlink() and path.read_bytes() == raw, "existing record differs"
    )


def run(mode, out, phases):
    rows = list(joint.cases(mode))
    forecasts = joint.manifest(mode, rows)
    _, old = joint.bind(mode)
    original = build.sources(mode)
    require(
        {k: digest(v) for k, v in original.items()} == old["sources"],
        "FPGA build inputs changed",
    )
    folder = out / mode
    require(folder.resolve() == folder.absolute(), "unsafe output")
    folder.mkdir(parents=True, exist_ok=True)
    save(folder / "forecast.json", formatted(forecasts))
    for phase in phases:
        path = folder / (phase + ".z")
        receipt = folder / (phase + ".json")
        if path.exists() and receipt.exists():
            validate_record(folder, mode, phase, rows)
            print("rechecked", mode, phase, flush=True)
            continue
        print("simulating", mode, phase, flush=True)
        with tempfile.TemporaryDirectory(dir=folder, ignore_cleanup_errors=True) as tmp:
            root = Path(tmp)
            source = {
                k: v for k, v in original.items() if k not in ("bank_tb.sv", "bus.txt")
            }
            raw = (session if phase == "session" else pins)(root, mode, source, rows)
            require(
                all((root / k).read_bytes() == v for k, v in source.items()),
                "mutated inputs",
            )
        readback(phase, mode, rows, raw)
        v = subprocess.run(["vvp", "-V"], check=True, capture_output=True, text=True)
        result = {
            "schema": "sv-joint-fpga-check-1",
            "evidence": "fpga_simulation",
            "layout": mode,
            "approved": False,
            "physical": False,
            "timing_measurements": 0,
            "decision": "HOLD",
            "phase": phase,
            "forecast": digest(formatted(forecasts)),
            "controller_simulations": joint.COUNT if phase == "session" else 0,
            "rtl_pin_simulations": 10 if phase == "pins" else 0,
            "decoded_pin_simulations": 10 if phase == "pins" else 0,
            "controls": build.CONTROLS if phase == "session" else 10,
            "simulator": (v.stdout + v.stderr).splitlines()[0],
            "inputs": {k: digest(v) for k, v in source.items()},
            "response_sha256": digest(raw),
            "bytes": len(raw),
        }
        save(path, zlib.compress(raw, 9))
        save(receipt, formatted(result))
        validate_record(folder, mode, phase, rows)
        print("checked", mode, phase, len(raw), digest(raw), flush=True)


def validate_record(folder, mode, phase, rows):
    # Check the entire receipt and its inputs using a separately derived
    # oracle. Also require the normal host decoder to accept these bytes.
    receipt = joint_read.compare(folder, mode, phase)
    raw = joint_read.inflate((folder / (phase + ".z")).read_bytes(), receipt["bytes"])
    readback(phase, mode, rows, raw)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out", type=Path)
    cli.add_argument("--mode", choices=joint.wire.LAYOUTS)
    cli.add_argument("--phase", choices=["pins", "session"])
    args = cli.parse_args()
    for layout in [args.mode] if args.mode else joint.wire.LAYOUTS:
        run(layout, args.out, [args.phase] if args.phase else ["pins", "session"])
