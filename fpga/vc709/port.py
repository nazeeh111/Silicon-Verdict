"""Rehearse the VC709 digital wrapper. No board access, bitstream or vendor runtime."""

import argparse
import json
import re
import subprocess
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent))
import snapshot

from manufacturing.records import formatted, require

PINS = {
    "SYSCLK_P": "H19",
    "SYSCLK_N": "G18",
    "CPU_RESET": "AV40",
    "UART_RX": "AU33",
    "UART_TX": "AU36",
    "FAULT": "AM39",
    "ACCEPTED": "AN39",
}
BOARD = "xc7vx690tffg1761-2"
WRAPPER = "sv_vc709"
PANELS = ("legacy", "dsp")


def digest(raw):
    return sha256(raw).hexdigest()


def xdc(text):
    reads = []
    for row in text.splitlines():
        if not row.strip() or row.startswith("#"):
            continue
        match = re.fullmatch(
            r"set_property -dict \{PACKAGE_PIN (\w+) IOSTANDARD (\w+)\} \[get_ports (\w+)\]",
            row,
        )
        if match:
            pin, standard, port = match.groups()
            reads.append((port, pin, standard))
        else:
            require(
                row == "create_clock -name sys200 -period 5.000 [get_ports SYSCLK_P]",
                "unexpected constraint",
            )
            reads.append(("clock", "", ""))
    require(
        reads
        == [
            (name, pin, "DIFF_SSTL15" if name.startswith("SYSCLK_") else "LVCMOS18")
            for name, pin in PINS.items()
        ]
        + [("clock", "", "")],
        "pin map",
    )


def bench(panel):
    body = snapshot.bench(panel)
    start = body.index("    sv_icebreaker dut(")
    end = body.index("    always #41667", start)
    adapted = (
        body[:start]
        + """
    reg sysclk=0;
    wire fault,accepted;
    assign red_n=~fault;
    assign green_n=~accepted;
    sv_vc709 dut(.SYSCLK_P(sysclk), .SYSCLK_N(!sysclk),
        .CPU_RESET(!btn_n), .UART_RX(rx), .UART_TX(tx),
        .FAULT(fault), .ACCEPTED(accepted));
    always #2500 sysclk=!sysclk;
    // Asynchronous loss of lock, before the first transaction.
    initial begin
        repeat (7) @(negedge clk);
        if (tx!==1 || fault!==0 || accepted!==0)
            $fatal(1,"output visible without lock");
    end
"""
        + body[end:]
    )
    # Keep the published transaction and error checks. The reference uses a
    # 12 MHz clock model. Only the internal white-box trace is disabled.
    return adapted


def metadata(panel):
    xdc((HERE / "board.xdc").read_text())
    anchors = snapshot.paths(panel)[0]
    paths = {
        k: digest((ROOT / k).read_bytes())
        for k in (
            "fpga/snapshot.v",
            "fpga/uart.v",
            "fpga/snapshot.py",
            "fpga/tb_uart.sv",
            "fpga/vc709/top.v",
            "fpga/vc709/models.v",
            "fpga/vc709/board.xdc",
            "fpga/vc709/port.py",
            "fpga/vc709/clocking.py",
            "fpga/vc709/implement.tcl",
        )
    }
    reference = snapshot.frames(panel)
    for host in ("linux-x64", "darwin-arm64"):
        raw = (ROOT / f"fpga/snapshot-evidence/{host}/{panel}/frames.jsonl").read_text()
        require(
            [json.loads(s) for s in raw.splitlines()] == reference,
            "published reference",
        )
    return {
        "schema": "vc709-functional-1",
        "inputs": paths,
        "legacy_inputs": anchors,
        "panel": panel,
        "target": BOARD,
        "pins": PINS,
        "input_period_ps": 5000,
        "vco_mhz": 900,
        "output_mhz": 12,
        "device_tested": False,
        "bitstream": False,
        "placed": False,
        "calibrated": False,
        "rtl": digest(snapshot.rtl(panel)),
        "testbench": digest(bench(panel).encode()),
        "evidence": "fpga_simulation",
        "accepted": len(reference),
        "malformed": 6,
        "transaction_sha256": digest(formatted(reference)),
    }


def run(path, name, args):
    with (path / (name + ".log")).open("wb") as log:
        status = subprocess.run(
            list(map(str, args)),
            cwd=ROOT,
            stdout=log,
            stderr=subprocess.STDOUT,
            # The digital testbench still stops at the same cycle cap. Slow
            # hosts need longer to evaluate every mapped cell in each cycle.
            timeout=10800 if args[0] == "vvp" else 2000,
            check=False,
        )
    data = (path / (name + ".log")).read_text()
    if status.returncode:
        print(data[-1200:], file=sys.stderr)
        raise RuntimeError(name)
    return data


def compile_one(panel, out):
    info = metadata(panel)
    directory = out / panel
    directory.mkdir(parents=True, exist_ok=False)
    job = directory.relative_to(ROOT)
    (directory / "design.v").write_bytes(snapshot.rtl(panel))
    (directory / "tb.sv").write_text(bench(panel))
    sources = [job / "design.v", "fpga/uart.v", "fpga/snapshot.v", "fpga/vc709/top.v"]
    library = (
        Path(subprocess.check_output(["yosys-config", "--datdir"], text=True).strip())
        / "xilinx/cells_sim.v"
    )
    command = (
        "read_verilog "
        + " ".join(map(str, sources))
        + f"; synth_xilinx -family xc7 -top {WRAPPER} -nodsp -nosrl -flatten; check -assert; write_json {job}/mapped.json; write_verilog -noattr {job}/mapped.v"
    )
    log = run(directory, "synth", ["yosys", "-p", command])
    require("Found and reported 0 problems" in log, "synthesis checks")
    net = json.loads((directory / "mapped.json").read_bytes())["modules"][WRAPPER]
    cells = Counter(v["type"] for v in net["cells"].values())
    require(
        set(net["ports"]) == set(PINS)
        and cells["IBUFDS"] == 1
        and cells["MMCME2_BASE"] == 1
        and cells["BUFG"] == 2
        and cells["CARRY4"] > 0
        and cells["FDRE"] > 124,
        "clocking or mapping",
    )
    info["counts"] = dict(cells)
    print(panel, "mapped to", dict(cells), flush=True)
    answers = [(f["request_hex"], f["reply_hex"]) for f in snapshot.frames(panel)]
    for tag, files in (("rtl", sources), ("mapped", [job / "mapped.v"])):
        binary = job / f"{tag}.vvp"
        run(
            directory,
            tag + "-compile",
            [
                "iverilog",
                "-g2012",
                "-s",
                "tb_uart",
                "-o",
                binary,
                *files,
                "fpga/vc709/models.v",
                library,
                job / "tb.sv",
            ],
        )
        text = run(directory, tag, ["vvp", "-i", binary])
        rows = re.findall(r"^FRAME ([0-9a-f]{16}) ([0-9a-f]{48})$", text, re.MULTILINE)
        require(
            "VC709 clock and lock controls complete" in text
            and f"PASS {len(answers)} requests" in text
            and rows == answers,
            "clock, transaction sequence or serial data mismatch",
        )
        print(panel, tag, len(rows), "exact replies", flush=True)
        with (directory / (tag + "-replies.json")).open("xb") as file:
            file.write(formatted(rows))
    (directory / "receipt.json").write_bytes(formatted(info))
    return info


def verify(rows):
    require(set(rows) == set(PANELS), "incomplete pair")
    for panel, row in rows.items():
        require(
            {k: v for k, v in row.items() if k != "counts"} == metadata(panel),
            "stale sources",
        )
        c = row["counts"]
        require(
            c["IBUFDS"] == c["MMCME2_BASE"] == 1
            and c["BUFG"] == 2
            and c["CARRY4"] > 0
            and c["FDRE"] > 124,
            "mapped topology",
        )
    require(sum(v["accepted"] for v in rows.values()) == 82, "request count")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--build", metavar="FRESH_DIR", help="new directory under build/"
    )
    args = parser.parse_args()
    require(Path.cwd() == ROOT, "run at project root")
    known = HERE / "receipt.json"
    if args.build:
        require(re.fullmatch("[a-zA-Z0-9_-]+", args.build), "output folder")
        dest = ROOT / "build" / args.build
        dest.mkdir(exist_ok=False, parents=True)
        result = {panel: compile_one(panel, dest) for panel in PANELS}
        verify(result)
        payload = formatted(result)
        (dest / "receipt.json").write_bytes(payload)
        if known.exists():
            require(known.read_bytes() == payload, "host synthesis differs")
        print(digest(payload), flush=True)
    else:
        verify(json.loads(known.read_bytes()))
    print("PASS VC709 functional records, without vendor placement or physical testing")
