"""Unpack an archived image and watch every bank flop only after a valid SEAL."""

import argparse
import json
import os
import re
import subprocess
from pathlib import Path

from manufacturing.records import digest, formatted, require

from .. import build
from ..challenge import program as uart
from . import program as p

SOLUTION = "274b075ecfba63c16d4f6c9b9680a31fd79015ee"
WITNESS = "b818065de4e7aa18368023493c58416b3b5afaeb8789226e878aa935801d47ac"
IMAGES = {
    "four": "f829cd586fbea6faac5341769bd643e4e10efef6d1ce117b33447aa6052be916",
    "exchange4": "a709f88fc87121a53221da03c374d75b890338fe4f67d9a41556742c7a28e3ab",
}
FF = re.compile(
    r"/\* FF +(\d+) +(\d+) +(\d+) \*/ always @\(posedge BURST\) if \([^)]*\) (n[0-9]+) <="
)


def locations(source):
    entries = sorted(
        (int(x), int(y), int(z), name) for x, y, z, name in FF.findall(source)
    )
    require(
        len(entries) == 144
        and source.count("posedge BURST") == 144
        and len({e[3] for e in entries}) == len({e[:3] for e in entries}) == 144,
        "burst sites",
    )
    return entries


def probe(base, entries):
    fixture = base.decode("ascii")
    bits = ",\n".join("                dut." + item[3] for item in reversed(entries))
    anchor = '$display("FRAME %016h %058h",message,received);'
    edits = {
        "if(total!=9)": "if(total!=20)",
        "repeat(950000)": "repeat(2100000)",
        anchor: anchor
        + '\n            if(!armed) $display("HELD %036h",{\n'
        + bits
        + "\n            });",
    }
    for original, repl in edits.items():
        require(fixture.count(original) == 1, "testbench changed")
        fixture = fixture.replace(original, repl)
    return fixture.encode("ascii")


def stimulus(mode):
    body = (p.HERE / "program.json").read_bytes()
    require(
        digest(body) == WITNESS and digest((p.HERE / "plan.md").read_bytes()) == p.PLAN,
        "wrong design",
    )
    trials = json.loads(body)["steps"]
    lines = []
    for j, (step, t, a, s, r, _) in enumerate(p.sequence(mode, p.encode(mode, trials))):
        period = (109313, 177137, 51383, 238841, 139927)[j % 5]
        lines.append(f"{t.hex()} {a.hex()} {s.hex()} {r.hex()} {step.count} {period}\n")
    require(len(lines) == 20, "command count")
    return "".join(lines).encode("ascii")


def read(log):
    words = bytearray()
    serial = bytearray()
    rows = log.splitlines()
    require(
        len(rows) == 63
        and rows[60:62]
        == ["CAUGHT 17 reset edges", "PASS 20 bursts, 40 frames, idle fault and reset"]
        and re.fullmatch(r"pins_tb\.sv:\d+: \$finish called at \d+ \(1ps\)", rows[62]),
        "incomplete replay",
    )
    for j, row in enumerate(rows[:60]):
        if j % 3 == 2:
            m = re.fullmatch("HELD ([0-9a-f]{36})", row)
            require(m is not None, "unknown state")
            words.extend(bytes.fromhex(m[1])[::-1])
        else:
            m = re.fullmatch("FRAME ([0-9a-f]{16}) ([0-9a-f]{58})", row)
            require(m is not None, "unknown response")
            serial.extend(bytes.fromhex(m[1] + m[2]))
    require(len(words) == 360 and len(serial) == 1480, "wrong sizes")
    return bytes(words), bytes(serial)


def simulate(mode, folder, decode_only=False, controller=False):
    src, image = uart.assets(mode)
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "home").mkdir()
    env = {
        **os.environ,
        "HOME": str((folder / "home").resolve()),
        "LC_ALL": "C",
        "PYTHONHASHSEED": "0",
    }

    def tool(label, *arguments, output=None):
        where = folder / (label + ".log")
        print(mode, label, flush=True)
        with where.open("xb") as f:
            task = subprocess.run(
                arguments,
                cwd=folder,
                env=env,
                stdout=subprocess.PIPE if output else f,
                stderr=f,
                check=False,
                timeout=28800 if label == "observe" else 3600,
            )
        require(
            task.returncode == 0,
            "failed " + label + "\n" + where.read_text(errors="replace")[-420:],
        )
        if output:
            (folder / output).write_bytes(task.stdout)

    (folder / "image.bin").write_bytes(image)
    (folder / "burst.pcf").write_bytes(src["burst.pcf"])
    tool("unpack", "iceunpack", "image.bin", "lines.asc")
    tool("pack", "icepack", "lines.asc", "repacked.bin")
    require(image == (folder / "repacked.bin").read_bytes(), "image mismatch")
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
        "lines.asc",
        output="image.v",
    )
    text = build.header((folder / "image.v").read_text())
    require(digest(text.encode()) == IMAGES[mode], "unrecognized logic")
    (folder / "post.v").write_text(text)
    entries = locations(text)
    fixture = probe(src["pins_tb.sv"], entries)
    if controller:
        from . import control

        inputs = control.controls(text)
        fixture = control.insert(fixture, inputs)
    vectors = stimulus(mode)
    (folder / "pins_tb.sv").write_bytes(fixture)
    (folder / "pins.txt").write_bytes(vectors)
    if decode_only:
        print("Checked image", IMAGES[mode], "prepared inputs only")
        return
    tool(
        "compile",
        "iverilog",
        "-g2012",
        "-s",
        "tb_pins",
        "-o",
        "check",
        "post.v",
        "pins_tb.sv",
    )
    tool("observe", "vvp", "-i", "check", "+vectors=pins.txt")
    observed = (folder / "observe.log").read_text()
    if controller:
        observed, values = control.split(observed)
        (folder / "arm.bin").write_bytes(values)
    words, serial = read(observed)
    (folder / "held.bin").write_bytes(words)
    (folder / "serial.bin").write_bytes(serial)
    receipt = {
        "mode": mode,
        "image": digest(image),
        "netlist": IMAGES[mode],
        "fixture": digest(fixture),
        "sites": digest(formatted(entries)),
        "stimulus": digest(vectors),
        "serial": digest(serial),
        "held": digest(words),
        "solution": SOLUTION,
        "physical": False,
        "approved": False,
        "evidence": "fpga_simulation",
        "decision": "HOLD",
    }
    if controller:
        receipt.update(control.receipt(inputs, values))
    (folder / "run.json").write_bytes(formatted(receipt))
    print(
        "::notice title=Stopped register probe::"
        + json.dumps(receipt, sort_keys=True, separators=(",", ":"))
    )
    print(mode, len(words), len(serial), "HOLD")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=p.MODES)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--decode-only", action="store_true")
    parser.add_argument("--controller", action="store_true")
    args = parser.parse_args()
    simulate(args.mode, args.folder, args.decode_only, args.controller)
