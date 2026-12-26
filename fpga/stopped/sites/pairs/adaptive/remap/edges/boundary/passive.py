"""Observe the registered isolation condition on all healthy protocol intervals."""

import argparse
import json
import re
import subprocess
from pathlib import Path

from ......check import formatted, need, sha
from ..... import wire
from ... import synthesis
from ..precheck import drive
from . import images as im

# All times in the unchanged fixture are integral ps. ARM returns at a
# falling edge of the clock (a half period of 41667). No ties are allowed.
SAMPLE = 41667


def agenda(mode):
    rows = drive.program_for(mode)
    out = []
    for j, (_, packets, _) in enumerate(rows):
        frame = packets.splitlines()[3].split()
        n, period = map(int, frame[-2:])
        address = drive.INPUTS[j // 3]
        a, q = address % 256, address // 256
        header = bytes.fromhex(frame[0].decode("ascii"))
        need(header[3:5] == bytes([47, a]) and n == j % 3 + 1, "probe request")
        clocks, tail = divmod(25783 + n * period + SAMPLE, 2 * SAMPLE)
        need(
            clocks
            and tail
            and all((25783 + i * period + SAMPLE) % (2 * SAMPLE) for i in range(n)),
            "clock tie",
        )
        out.append([a, q, n, clocks])
    return out


def group(keys):
    return "{" + ",".join("dut." + q for q in keys) + "}"


def probe(name, tr, src):
    bits = im.controls(tr)
    active = group(bits)
    value = "".join(str(k) for k in bits.values())
    guard = group(im.separated(name, tr)[0])
    operands = {v: k for k, v in tr.inputs.items()}
    a = group(operands["a" + str(i)] for i in reversed(range(8)))
    words = group(reversed(tr.regs))
    # Require the actual A, Q and arithmetic word before every selected edge.
    checks = []
    seen = 0
    for j, (a0, q, n, _) in enumerate(agenda(tr.mode)):
        body = [
            f"              {j}: begin",
            f'                if(observed_operand !== 8\'d{a0}) $fatal(1,"operand");',
        ]
        for i in range(n):
            body.append(
                f'                if(pulses=={seen + i} && observed_state!=={{8{{8\'d{q}}}}}) $fatal(1,"pre-edge state");'
            )
            q = (21 * a0 + 25 * q) % 256
        body.append("              end")
        checks.extend(body)
        seen += n
    need(seen == 18, "edge coverage")
    monitor = f"""
    // Non-driving probes, active only in the all-lane interval and flush.
    integer opened=0, closed=0, flushed=0, pulses=0, ticks=0;
    wire [12:0] active_bits = {active};
    wire [2:0] isolation = {guard};
    wire [7:0] observed_operand = {a};
    wire [63:0] observed_state = {words};
    task automatic check_control;
        begin
            if(active_bits !== 13'b{value} || (^isolation)===1'bx || isolation==3'b110)
                $fatal(1,"guard failed at interval %0d ctrl=%b mask=%b",opened,active_bits,isolation);
        end
    endtask
    always @(posedge pulse) if(opened>closed) begin
        check_control();
        case(closed)
{chr(10).join(checks)}
              default: $fatal(1,"extra interval");
        endcase
        pulses=pulses+1;
    end
    always @(posedge clk) begin
        if(opened>closed) begin
            check_control();
            ticks=ticks+1;
        end else if(closed>flushed) begin
            check_control();
            flushed=flushed+1;
            $display("ISOLATION %0d %0d %0d",flushed,pulses,ticks);
        end
    end
"""
    text = wire.replace_once(
        src.decode("ascii"),
        [
            ("    integer file, got,", monitor + "    integer file, got,"),
            (
                "select_line=setting[5:0]; other_line=other[5:0];",
                "select_line=setting[5:0]; other_line=other[5:0]; opened=opened+1;",
            ),
            (
                "select_line=0; other_line=0;",
                "select_line=0; other_line=0; closed=opened;",
            ),
            (
                '        $display("CAUGHT 17 reset edges");',
                '        if(opened!=9 || closed!=9 || flushed!=9) $fatal(1,"intervals");\n        $display("CAUGHT 17 reset edges");',
            ),
        ],
    )
    return text.encode("ascii")


def source(name):
    tr, taps = im.load(name)
    files = im.fixture(name, tr, taps)
    files["pins_tb.sv"] = probe(name, tr, files["pins_tb.sv"])
    script = b"".join(r[1] for r in drive.program_for(tr.mode))
    return tr.mode, {**files, "script.txt": script}


def sample_source(name):
    # Keep the earlier fixture reproducible. Add only non-driving reads of
    # the same operand at each receiver edge, including the first flush.
    mode, files = source(name)
    tb = files["pins_tb.sv"].decode("ascii")
    updated = wire.replace_once(
        tb,
        [
            (
                "            ticks=ticks+1;",
                '            $display("HELD %0d %0d %02x",opened,ticks,observed_operand);\n            ticks=ticks+1;',
            ),
            (
                "            flushed=flushed+1;",
                '            $display("FLUSH %0d %0d %02x",opened,ticks,observed_operand);\n            flushed=flushed+1;',
            ),
        ],
    )
    files["pins_tb.sv"] = updated.encode("ascii")
    return mode, files


def verify(mode, name, data, *, samples=True):
    lines = data.splitlines()
    need(
        lines[0] == b"START 0 0"
        and lines.count(b"CAUGHT 17 reset edges") == 1
        and lines.count(b"PASS 36 bursts, 72 frames, idle fault and reset") == 1,
        "pin controls",
    )
    out = bytearray()
    total = 0
    count = 0
    intervals = []
    sampled = []
    windows = agenda(mode)
    for row in lines:
        if row.startswith(b"FRAME "):
            match = re.fullmatch(rb"FRAME ([0-9a-f]{16}) ([0-9a-f]{58})", row)
            need(match is not None, "frame syntax")
            out.extend(bytes.fromhex((match[1] + match[2]).decode("ascii")))
        elif row.startswith((b"HELD ", b"FLUSH ")):
            need(
                samples and len(out) == 296 * len(intervals) + 259,
                "unexpected operand read",
            )
            sampled.append(row)
        elif row.startswith(b"ISOLATION "):
            j = len(intervals)
            need(j < len(windows), "extra comparison")
            a, q, n, k = windows[j]
            if samples:
                expected = [
                    f"HELD {j + 1} {idx} {a:02x}".encode()
                    for idx in range(count, count + k)
                ]
                expected.append(f"FLUSH {j + 1} {count + k} {a:02x}".encode())
                need(sampled == expected, "operand changed or missing receiver sample")
                sampled = []
            total += n
            count += k
            need(
                row == f"ISOLATION {j + 1} {total} {count}".encode("ascii")
                and len(out) == 296 * j + 259,
                "sample count or order",
            )
            intervals.append([a, q, n, k])
    healthy = b"".join(row[2] for row in drive.program_for(mode))
    _, raw, _, _ = im.published(name)
    need(
        len(intervals) == 9
        and not sampled
        and len(out) == 2664
        and raw[: len(out)] == healthy == bytes(out),
        "healthy observation",
    )
    return {
        "wire": sha(out),
        "intervals": intervals,
        "pulses": total,
        "clocks": count,
        "flush": len(intervals),
        **({"operand_reads": count + len(intervals)} if samples else {}),
    }


def run(name, folder):
    mode, files = sample_source(name)
    folder.mkdir(parents=True, exist_ok=False)
    for k, v in files.items():
        synthesis.put(folder, k, v)
    tools = wire.compile_model(files, folder)
    tests = {
        "verilator": drive.engine.command(0, 0),
        "iverilog": ["vvp", "test.vvp", "+scenario=0", "+second=0"],
    }
    results = {}
    for key, cmd in tests.items():
        if key == "iverilog":
            with (folder / "iverilog-build.log").open("xb") as out:
                subprocess.run(
                    [
                        "iverilog",
                        "-g2012",
                        "-s",
                        "tb_pins",
                        "-o",
                        "test.vvp",
                        "case.sv",
                        "pins_tb.sv",
                    ],
                    cwd=folder,
                    stdout=out,
                    stderr=subprocess.STDOUT,
                    check=True,
                    timeout=1800,
                )
        with (folder / (key + ".log")).open("xb") as out:
            p = subprocess.run(
                cmd,
                cwd=folder,
                input=files["script.txt"],
                check=False,
                stdout=out,
                stderr=subprocess.STDOUT,
                timeout=3600,
            )
        raw = (folder / (key + ".log")).read_bytes()
        if p.returncode:
            print(raw[-1300:].decode(errors="replace"), flush=True)
            raise ValueError("pin run " + key)
        results[key] = verify(mode, name, raw)
        print(key, results[key], flush=True)
    need(results["iverilog"] == results["verilator"], "simulator disagreement")
    result = {
        **im.manifest(),
        "name": name,
        "tools": tools,
        "inputs": {k: sha(v) for k, v in files.items()},
        "results": results,
    }
    synthesis.put(folder, "pins.json", formatted(result))
    print(
        "CheckedInterval",
        json.dumps(result, sort_keys=True, separators=(",", ":")),
        flush=True,
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("name", choices=im.NAMES)
    ap.add_argument("folder", type=Path)
    args = ap.parse_args()
    run(args.name, args.folder)
