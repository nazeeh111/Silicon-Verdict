# SPDX-License-Identifier: Apache-2.0
"""Exercise the 33 fixed ASIC stimulus pairs on the iCEBreaker functional prototype.

By default, verify the recorded simulation only. --simulate decodes the published
bitstream. --port is an explicit, separate lab operation and never programs a board.
"""

import argparse
import json
import subprocess
import sys
from hashlib import sha256
from pathlib import Path

import demo

import build

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "characterization/results/transitions.json"
OUT = ROOT / "build/fpga-workload"
IMAGE = ROOT / "fpga/evidence/silicon-verdict.bin"
RECORD = ROOT / "fpga/transition-frames.jsonl"
SHA = "c73f5d5220a54c1096ffe0c418adc52cc5cf0d7cdbf97bb6a89709559fa89627"
IMAGE_SHA = "df1d38dab6d80e213c8e1b1982e1eb48bcad17ae2f3244f68b9fe5a963646fb9"


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def stimuli():
    require(digest(SOURCE) == SHA, "directed vectors changed")
    expected = json.loads(IMAGE.with_name("summary.json").read_text())
    require(
        expected["artifact_sha256"][IMAGE.name] == digest(IMAGE) == IMAGE_SHA,
        "bitstream changed",
    )
    records = json.loads(SOURCE.read_text())["stimuli"]
    require(
        len(records) == 33 and len({tuple(r["inputs"]) for r in records}) == 33,
        "wrong population",
    )
    for r in records:
        a, b, c, d = r["inputs"]
        require(
            demo.expected(demo.BROADCAST, [a, b, c, d]) == r["captured"] + [8]
            and demo.expected(demo.BROADCAST, [c, d, a, b]) == r["primed"] + [8],
            "host oracle mismatch",
        )
    return [r["inputs"] for r in records]


def verify(path, source):
    require(source in {"fpga_simulation", "fpga_uart"}, "unsupported source")
    receipt = demo.check_log(path)
    require(receipt["evidence"] == source, "wrong medium")
    lines = path.read_text().splitlines()
    vectors = stimuli()
    require(len(lines) == len(vectors), "wrong number of frames")
    for i, (line, vector) in enumerate(zip(lines, vectors, strict=True)):
        row = json.loads(line)
        expected = demo.request(i, demo.BROADCAST, vector)
        require(
            bytes.fromhex(row["request_hex"]) == expected,
            "missing, reordered or wrong request",
        )
        if source == "fpga_uart":
            require(row["operator_image_sha256"] == IMAGE_SHA, "wrong operator image")
            require(
                "stimulus_sha256" not in row and "image_sha256" not in row,
                "simulation fields present in board log",
            )
        else:
            require(
                row.get("image_sha256") == IMAGE_SHA
                and row.get("stimulus_sha256") == SHA,
                "evidence drift",
            )
            require(
                not set(row) & {"device_id", "operator_image_sha256", "utc"},
                "board fields present in simulation",
            )
    print(
        json.dumps(
            {**receipt, "workload": SHA, "frames_sha256": digest(path)}, sort_keys=True
        )
    )


def generate(vectors):
    source = (ROOT / "fpga/tb_uart.sv").read_text()
    start = "    initial begin\n        repeat (1_200_000)"
    require(source.count(start) == 1, "unexpected UART testbench")
    parts = [
        source.split(start)[0],
        """    initial begin
        repeat (2_000_000) @(posedge clk);
        $fatal(1,"timed out");
    end
    initial begin
        button_reset();""",
    ]
    for i, v in enumerate(vectors):
        parts.append(f"        exchange({i},16,32'h{bytes(v).hex()});")
    parts += [
        '        $display("PASS %0d directed requests",frame_count);',
        "        $finish;",
        "    end",
        "endmodule",
        "\u0060default_nettype wire",
        "",
    ]
    return "\n".join(parts)


def replay(tag, files, trace):
    root = OUT
    obj = root / (tag + ".vvp")
    cmd = ["iverilog", "-g2012", "-s", "tb_uart"]
    if trace:
        cmd.append("-DTRACE_CORE")
    subprocess.run([*cmd, "-o", str(obj), *files, root / "workload.sv"], check=True)
    log = root / (tag + ".log")
    with log.open("w") as s:
        subprocess.run(
            ["vvp", "-i", obj], stdout=s, stderr=subprocess.STDOUT, check=True
        )
    lines = log.read_text().splitlines()
    require("PASS 33 directed requests" in lines, "incomplete serial test")
    rows = []
    for line in lines:
        if line.startswith("FRAME "):
            _, tx, rx = line.split()
            parsed = demo.evaluate(bytes.fromhex(tx), bytes.fromhex(rx))
            require(parsed["status"] == "ok", "corrupt reply")
            rows.append(
                dict(
                    parsed,
                    evidence="fpga_simulation",
                    image_sha256=IMAGE_SHA,
                    stimulus_sha256=SHA,
                )
            )
    require(len(rows) == 33, "wrong number of accepted frames")
    return rows


def simulate(record, emit):
    vectors = stimuli()
    OUT.mkdir(exist_ok=True, parents=True)
    subprocess.run([sys.executable, "fpga/build.py", "--verify"], cwd=ROOT, check=True)
    (OUT / "workload.sv").write_text(generate(vectors))
    asc = OUT / "board.asc"
    verilog = OUT / "packed.v"
    subprocess.run(["iceunpack", IMAGE, asc], check=True)
    with verilog.open("w") as f:
        subprocess.run(
            [
                "icebox_vlog",
                "-s",
                "-d",
                "sg48",
                "-p",
                ROOT / "fpga/icebreaker.pcf",
                "-n",
                build.TOP,
                asc,
            ],
            stdout=f,
            check=True,
            cwd=ROOT,
        )
    rtl = replay(
        "rtl",
        [ROOT / "src/project.v", ROOT / "fpga/bridge.v", ROOT / "fpga/uart.v"],
        True,
    )
    packed = replay("packed", [build.compatible_netlist(verilog)], False)
    require(rtl == packed, "serial stream differs after packing")
    path = OUT / "frames.jsonl"
    path.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in packed))
    verify(path, "fpga_simulation")
    if record:
        RECORD.write_bytes(path.read_bytes())
    else:
        require(
            path.read_bytes() == RECORD.read_bytes(), "published simulation changed"
        )
    if emit:
        for r in packed:
            print("VERIFIED_FRAME", r["request_hex"], r["reply_hex"])


def board(args):
    if not args.device_id or not args.out:
        raise ValueError("live capture needs --device-id and a new --out file")
    command = [
        sys.executable,
        ROOT / "fpga/demo.py",
        "--image",
        IMAGE,
        "--device-id",
        args.device_id,
        "--port",
        args.port,
        "--out",
        args.out,
    ]
    for v in stimuli():
        command.extend(["--vector", *map(str, v)])
    subprocess.run(command, check=True)
    verify(args.out, "fpga_uart")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    g = p.add_mutually_exclusive_group()
    g.add_argument("--simulate", action="store_true")
    g.add_argument("--port", help="run on a verified programmed board only")
    g.add_argument("--check-board", type=Path)
    p.add_argument("--device-id")
    p.add_argument("--out", type=Path)
    p.add_argument(
        "--record",
        action="store_true",
        help="update simulation evidence after matching both runs",
    )
    p.add_argument("--emit", action="store_true")
    args = p.parse_args()
    if (args.emit or args.record) and not args.simulate:
        p.error("only simulation evidence can be generated here")
    if (args.out or args.device_id) and not args.port:
        p.error("only a real device capture uses --out and --device-id")
    if args.port:
        board(args)
    elif args.simulate:
        simulate(args.record, args.emit)
    elif args.check_board:
        verify(args.check_board, "fpga_uart")
    else:
        verify(RECORD, "fpga_simulation")


if __name__ == "__main__":
    main()
