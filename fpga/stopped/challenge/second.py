"""Replay the same decoded image through a second event scheduler (Verilator)."""

import argparse
import os
import re
import subprocess
import tempfile
from pathlib import Path

from manufacturing.records import digest, require

from . import evidence, run
from . import program as p


def expected_inputs(mode):
    src, _ = p.assets(mode)
    return {
        "pins_tb.sv": p.fixture(src["pins_tb.sv"]),
        "pins.txt": p.stimulus(mode, mode),
    }


def verify(mode, folder):
    for k, v in expected_inputs(mode).items():
        require((folder / k).read_bytes() == v, "unexpected test " + k)
    require(
        digest((folder / "post.v").read_bytes()) == evidence.DECODED[mode],
        "different decoded model",
    )
    rows = (folder / "transcript.log").read_text().splitlines()
    require(
        len(rows) >= 291
        and rows[288:290] == run.PULSE
        and re.fullmatch(r"- pins_tb\.sv:\d+: Verilog \$finish", rows[290]),
        "missing controls",
    )
    pairs = []
    for line in rows[:288]:
        m = re.fullmatch("FRAME ([0-9a-f]{16}) ([0-9a-f]{58})", line)
        require(m is not None, "unexpected record")
        pairs.append(bytes.fromhex(m[1] + m[2]))
    data = b"".join(pairs)
    name = mode + "-decoded"
    expected = evidence.read(evidence.STORE, name, False)[1]
    require(expected == data, "different Icarus and Verilator records")
    print(name, len(data), digest(data), "Verilator matched Icarus. HOLD")


def simulate(mode, netlist, dest):
    # Use an explicit new work directory. GNU Make needs a space-free object path.
    rtl = netlist.read_bytes()
    require(digest(rtl) == evidence.DECODED[mode], "wrong input")
    dest.mkdir(parents=True, exist_ok=False)
    for k, v in {**expected_inputs(mode), "post.v": rtl}.items():
        (dest / k).write_bytes(v)
    with tempfile.TemporaryDirectory(
        prefix="sv-pins-", ignore_cleanup_errors=True
    ) as objects:
        require(
            all(not c.isspace() for c in objects), "set TMPDIR to a path without spaces"
        )
        env = {**os.environ, "TMPDIR": objects}
        with (dest / "build.log").open("xb") as log:
            subprocess.run(
                [
                    "verilator",
                    "--binary",
                    "--timing",
                    "--sched-zero-delay",
                    "-j",
                    "1",
                    "--top-module",
                    "tb_pins",
                    "--Mdir",
                    objects,
                    "--output-split",
                    "8000",
                    "--output-split-cfuncs",
                    "400",
                    "-CFLAGS",
                    "-O1",
                    "-Wno-fatal",
                    "-Wno-TIMESCALEMOD",
                    "post.v",
                    "pins_tb.sv",
                ],
                cwd=dest,
                env=env,
                check=True,
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=10800,
            )
        print("Compiled", mode, flush=True)
        with (dest / "transcript.log").open("xb") as log:
            subprocess.run(
                [str(Path(objects) / "Vtb_pins"), "+vectors=pins.txt"],
                cwd=dest,
                env=env,
                check=True,
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=10800,
            )
    verify(mode, dest)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=p.MODES)
    cli.add_argument("directory", type=Path)
    cli.add_argument("--from-netlist", type=Path)
    args = cli.parse_args()
    if args.from_netlist:
        simulate(args.mode, args.from_netlist, args.directory)
    else:
        verify(args.mode, args.directory)
