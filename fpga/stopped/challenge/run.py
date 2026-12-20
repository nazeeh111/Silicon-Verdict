"""Send the fixed program through the external pins in Icarus. Never program a device."""

import argparse
import base64
import json
import os
import re
import subprocess
import zlib
from pathlib import Path

from manufacturing.records import digest, formatted, require

from .. import build
from . import program as p

RUNS = tuple(f"{mode}-{kind}" for mode in p.MODES for kind in p.KINDS)
PULSE = ["CAUGHT 17 reset edges", "PASS 144 bursts, 288 frames, idle fault and reset"]


def parse(log):
    data = bytearray()
    lines = log.splitlines()
    require(
        lines[288:290] == PULSE
        and len(lines) == 291
        and re.fullmatch(r"pins_tb\.sv:\d+: \$finish called at \d+ \(1ps\)", lines[-1]),
        "unfinished simulation",
    )
    for line in lines[:288]:
        m = re.fullmatch(r"FRAME ([0-9a-f]{16}) ([0-9a-f]{58})", line)
        require(m is not None, "missing pin response")
        data.extend(bytes.fromhex(m[1] + m[2]))
    return bytes(data)


def run(name, path):
    require(name in RUNS, "unknown case")
    controller, kind = name.split("-")
    bank = p.pairing(controller, kind)
    src, image = p.assets(controller)
    if bank != controller:
        src["core.v"] = p.assets(bank)[0]["core.v"]
    vectors = p.stimulus(controller, bank)
    fixture = p.fixture(src["pins_tb.sv"])
    path.mkdir(parents=True, exist_ok=False)
    (path / "pins.txt").write_bytes(vectors)
    (path / "pins_tb.sv").write_bytes(fixture)
    (path / "home").mkdir()
    env = {
        **os.environ,
        "LC_ALL": "C",
        "PYTHONHASHSEED": "0",
        "HOME": str((path / "home").resolve()),
    }

    def tool(label, *args, output=None):
        print(name, label, flush=True)
        file = path / (label + ".log")
        with file.open("xb") as sink:
            proc = subprocess.run(
                args,
                cwd=path,
                env=env,
                timeout=28800 if label == "pin" else 2400,
                check=False,
                stdout=subprocess.PIPE if output else sink,
                stderr=sink,
            )
        body = file.read_text(errors="replace")
        require(proc.returncode == 0, label + " failed\n" + body[-600:])
        if output:
            (path / output).write_bytes(proc.stdout)
        return body

    if kind == "decoded":
        (path / build.IMAGE).write_bytes(image)
        (path / "burst.pcf").write_bytes(src["burst.pcf"])
        tool("unpack", "iceunpack", build.IMAGE, "recovered.asc")
        tool("pack", "icepack", "recovered.asc", "repacked.bin")
        require((path / "repacked.bin").read_bytes() == image, "roundtrip failed")
        tool(
            "decode",
            "icebox_vlog",
            "-s",
            "-d",
            "sg48",
            "-p",
            "burst.pcf",
            "-n",
            build.TOP,
            "recovered.asc",
            output="image.v",
        )
        reconstructed = build.header((path / "image.v").read_text())
        (path / "post.v").write_text(reconstructed)
        inputs = ["post.v"]
    else:
        inputs = ["core.v", "uart.v", "session.v"]
        for key in inputs:
            (path / key).write_bytes(src[key])

    tool(
        "compile",
        "iverilog",
        "-g2012",
        "-s",
        "tb_pins",
        "-o",
        "run.vvp",
        *inputs,
        "pins_tb.sv",
    )
    content = tool("pin", "vvp", "-i", "run.vvp", "+vectors=pins.txt")
    observed = parse(content)
    with (path / "uart.bin").open("xb") as out:
        out.write(observed)
    receipt = {
        "case": name,
        "bank": bank,
        "controller": controller,
        "plan": p.PLAN,
        "controller_build": p.BUILD[controller],
        "bank_build": p.BUILD[bank],
        "image": digest(image) if kind == "decoded" else None,
        "fixture": digest(fixture),
        "stimulus": digest(vectors),
        "inputs": {key: digest((path / key).read_bytes()) for key in inputs},
        "controls": PULSE,
        "uart": digest(observed),
        "frames": len(observed) // 37,
        "evidence": "fpga_simulation",
        "physical": False,
        "approved": False,
        "decision": "HOLD",
    }
    (path / "run.json").write_bytes(formatted(receipt))
    print(name, len(observed), digest(observed), "HOLD", flush=True)
    return receipt


def notices(receipt, data):
    require(len(data) == 10656 and digest(data) == receipt["uart"], "serial length")
    packet = base64.b64encode(zlib.compress(data, 9)).decode("ascii")
    split = len(packet) // 2
    rows = [("Arithmetic pin challenge", receipt)]
    for i, part in enumerate((packet[:split], packet[split:])):
        rows.append(
            (
                "Arithmetic pin bytes",
                {
                    "case": receipt["case"],
                    "uart": receipt["uart"],
                    "part": i,
                    "text": part,
                },
            )
        )
    for title, record in rows:
        msg = json.dumps(record, sort_keys=True, separators=(",", ":"))
        require(len(msg.encode("ascii")) <= 3500, "oversized notice")
        yield f"::notice title={title}::{msg}"


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("case", choices=RUNS)
    cli.add_argument("directory", type=Path)
    cli.add_argument("--attest", action="store_true")
    args = cli.parse_args()
    receipt = run(args.case, args.directory)
    if args.attest:
        # This is a short, fixed-size, public simulation record. Emit no filenames
        # or logs. Future readers can reopen it after the workflow artifacts expire.
        data = (args.directory / "uart.bin").read_bytes()
        for line in notices(receipt, data):
            print(line)


if __name__ == "__main__":
    main()
