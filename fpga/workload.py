# SPDX-License-Identifier: Apache-2.0
"""Replay the 33 directed pairs, 387-pair extension or minimum 11-pair diagnostic.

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


COMMON = ROOT / "manufacturing/predictions/workload.json"
SUPPLEMENT = ROOT / "characterization/exercise/supplement.json"
EXTENDED = ROOT / "fpga/extended-frames.jsonl"
COMMON_SHA = "150c74f3d438824861d8437394bf37db71af945f874eb1e98760a2c0e1eb0074"
SUPPLEMENT_SHA = "7a49af43036b9844055012785721fc94879bbaff76ab51cbf084577607f6dccd"
EXTENDED_SHA = "031e195e714ec7eb5bc8e43eeb3eb9b59846f2832973db2652a2f69ee1c4abbe"


PROOF = ROOT / "characterization/exercise/diagnostic.json"
PROOF_SHA = "3989223a07343630c36b35139d09a1662b6cd78e390583c012d69dd7d5e62ff0"
DIAGNOSTIC = ROOT / "fpga/diagnostic-frames.jsonl"
DIAGNOSTIC_SHA = "216f116dacd68bf83a5fc5883e6675718396719c983bc6acdb5f078683a90577"
OPTIONS = {
    "directed": (RECORD, SHA, "VERIFIED_FRAME"),
    "extended": (EXTENDED, EXTENDED_SHA, "EXTENDED_FRAME"),
    "diagnostic": (DIAGNOSTIC, DIAGNOSTIC_SHA, "DIAGNOSTIC_FRAME"),
}


def stimuli(mode="directed"):
    require(mode in OPTIONS, "unknown schedule")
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
    directed = [r["inputs"] for r in records]
    if mode == "directed":
        return directed
    if mode == "diagnostic":
        require(digest(PROOF) == PROOF_SHA, "diagnostic proof changed")
        receipt = json.loads(PROOF.read_bytes())
        require(
            receipt["hardware"] is False and receipt["authorization"] is False,
            "wrong diagnostic evidence",
        )
        short = receipt["diagnostic"]["any_pair"]
        pairs = [list(bytes.fromhex(t)) for t in short["hex"]]
        require(
            len(pairs) == len({tuple(t) for t in pairs}) == short["minimum"] == 11
            and len(short["coverage"]) == 77
            and len(short["incompatible_indices"]) == 11
            and sha256(b"".join(bytes(t) for t in pairs)).hexdigest() == DIAGNOSTIC_SHA,
            "invalid diagnostic workload",
        )
        return pairs
    require(
        digest(COMMON) == COMMON_SHA and digest(SUPPLEMENT) == SUPPLEMENT_SHA,
        "extended sources changed",
    )
    more = json.loads(SUPPLEMENT.read_text())
    require(
        more["schedule_sha256"] == COMMON_SHA and more["physical"] is False,
        "incompatible supplement",
    )
    pairs = json.loads(COMMON.read_text())
    require(len(pairs) == 383 and pairs[:33] == directed, "base schedule drift")
    pairs.extend(list(bytes.fromhex(t)) for t in more["single"]["added_hex"])
    require(
        len(pairs) == len({tuple(t) for t in pairs}) == 387
        and sha256(b"".join(bytes(t) for t in pairs)).hexdigest() == EXTENDED_SHA,
        "bad extended input stream",
    )
    return pairs


def verify(path, source, mode="directed"):
    commitment = OPTIONS[mode][1]
    require(source in {"fpga_simulation", "fpga_uart"}, "unsupported source")
    receipt = demo.check_log(path)
    require(receipt["evidence"] == source, "wrong medium")
    lines = path.read_text().splitlines()
    vectors = stimuli(mode)
    require(len(lines) == len(vectors), "wrong number of frames")
    for i, (line, vector) in enumerate(zip(lines, vectors, strict=True)):
        row = json.loads(line)
        expected = demo.request(i % 256, demo.BROADCAST, vector)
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
                and row.get("stimulus_sha256") == commitment,
                "evidence drift",
            )
            require(
                not set(row) & {"device_id", "operator_image_sha256", "utc"},
                "board fields present in simulation",
            )
    print(
        json.dumps(
            {**receipt, "workload": commitment, "frames_sha256": digest(path)},
            sort_keys=True,
        )
    )


def generate(vectors):
    source = (ROOT / "fpga/tb_uart.sv").read_text()
    start = "    initial begin\n        repeat (1_200_000)"
    require(source.count(start) == 1, "unexpected UART testbench")
    parts = [
        source.split(start)[0],
        f"""    initial begin
        repeat ({max(2_000_000, 40000 * len(vectors))}) @(posedge clk);
        $fatal(1,"timed out");
    end
    initial begin
        button_reset();""",
    ]
    for i, v in enumerate(vectors):
        parts.append(f"        exchange({i % 256},16,32'h{bytes(v).hex()});")
    parts += [
        '        $display("PASS %0d directed requests",frame_count);',
        "        $finish;",
        "    end",
        "endmodule",
        "\u0060default_nettype wire",
        "",
    ]
    return "\n".join(parts)


def replay(tag, files, trace, root, count, commitment):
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
    require(f"PASS {count} directed requests" in lines, "incomplete serial test")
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
                    stimulus_sha256=commitment,
                )
            )
    require(len(rows) == count, "wrong number of accepted frames")
    return rows


def simulate(record, emit, mode="directed"):
    vectors = stimuli(mode)
    folder = OUT / mode
    published = OPTIONS[mode][0]
    commitment = OPTIONS[mode][1]
    folder.mkdir(exist_ok=True, parents=True)
    subprocess.run([sys.executable, "fpga/build.py", "--verify"], cwd=ROOT, check=True)
    (folder / "workload.sv").write_text(generate(vectors))
    asc = folder / "board.asc"
    verilog = folder / "packed.v"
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
        folder,
        len(vectors),
        commitment,
    )
    packed = replay(
        "packed",
        [build.compatible_netlist(verilog)],
        False,
        folder,
        len(vectors),
        commitment,
    )
    require(rtl == packed, "serial stream differs after packing")
    path = folder / "frames.jsonl"
    path.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in packed))
    verify(path, "fpga_simulation", mode)
    if record:
        published.write_bytes(path.read_bytes())
    else:
        require(
            path.read_bytes() == published.read_bytes(), "published simulation changed"
        )
    if emit:
        for r in packed:
            print(
                OPTIONS[mode][2],
                r["request_hex"],
                r["reply_hex"],
            )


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
    for v in stimuli(args.mode):
        command.extend(["--vector", *map(str, v)])
    subprocess.run(command, check=True)
    verify(args.out, "fpga_uart", args.mode)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.set_defaults(mode="directed")
    pick = p.add_mutually_exclusive_group()
    pick.add_argument(
        "--extended",
        dest="mode",
        action="store_const",
        const="extended",
        help="check the frozen 383 followed by four supplemental trials",
    )
    pick.add_argument(
        "--diagnostic",
        dest="mode",
        action="store_const",
        const="diagnostic",
        help="check the separate minimum suite of 11 pairs",
    )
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
        simulate(args.record, args.emit, args.mode)
    elif args.check_board:
        verify(args.check_board, "fpga_uart", args.mode)
    else:
        verify(OPTIONS[args.mode][0], "fpga_simulation", args.mode)


if __name__ == "__main__":
    main()
