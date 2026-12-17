"""Exercise the POSIX wire driver against a live Icarus UART, with no device I/O."""

import argparse
import json
import os
import select
import subprocess
import tempfile
import termios
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path

import four_platforms as builds

rtl, serial = builds.build, builds.serial
fw = serial.packet
require = fw.check
HERE = Path(__file__).resolve().parent
STORE = HERE / "four-evidence" / "link"
COUNT = 68
EVIDENCE = "rtl_pseudoterminal_simulation"
# Wall-clock limits for a simulator under load, never a latency measurement.
WAIT = 300
LOCKS = {
    "four": "22dbcefc8bf6fc1b6c884d334ea63aee400de5b000fb581f5061e624c7788c36",
    "exchange4": "c94b2707b94e87445f9e5433618f1a3c724fb30f928ac08671a414ad9c19dda5",
}


def testbench(mode):
    original = rtl.bench(mode).decode("ascii")
    marker = "        // Inserted by fpga/fourway.py"
    require(original.count(marker) == 1, "unrecognized UART testbench")
    prefix = original.split(marker)[0]
    prefix = rtl.replace(
        prefix,
        "    initial begin\n        reset();",
        "    reg [95:0] message;\n    integer got, trial;\n    initial begin\n        reset();",
    )
    return (
        prefix
        + r"""
        // Stop one frame in the middle of its start bit.
        silent=1;
        rx=0; repeat(52) @(negedge clk);
        reset();
        repeat(1600) @(negedge clk);
        silent=0;
        // Interrupt a real reply before the first byte completes.
        reads=0;
        fork
            drive(96'hABORT_VECTOR);
            begin
                @(negedge tx);
                repeat(160) @(negedge clk);
                reset();
            end
        join
        silent=1;
        repeat(1800) @(negedge clk);
        if(tx!==1 || red_n!==1 || green_n!==1) $fatal(1,"uncleared reply");
        silent=0;
        $display("READY reset RX TX");
        $fflush();
        for(trial=0;trial<68;trial=trial+1) begin
            got=$fscanf(32'h80000000,"%h",message);
            if(got!=1 || (^message)===1'bx) $fatal(1,"bad host input");
            exchange(message,102+2*(trial%3));
            $fflush();
        end
        $display("DONE %0d",frames);
        $finish;
    end
endmodule
`default_nettype wire
""".replace("ABORT_VECTOR", fw.requests(mode)[6].hex())
    )


def challenge(mode, index, previous):
    """The next 16 packets cannot be sent until the previous reply arrives."""
    require(52 <= index < COUNT and len(previous) == 28, "challenge index")
    draw = sha256(
        b"sv-four-link-v1" + mode.encode() + bytes([index]) + previous
    ).digest()
    j = index - 52
    return fw.packet(mode, index, draw[0], draw[1], j % 4, j, 6 + draw[2] % 8, draw[3])


def metadata(mode):
    return {
        "schema": "sv-live-uart-1",
        "evidence": EVIDENCE,
        "physical": False,
        "timing_measurement": False,
        "hardware_authenticated": False,
        "layout": mode,
        "reference_frames": 52,
        "reply_dependent_frames": 16,
        "reset_during": ["rx", "tx"],
        "source_sha256": {
            name: sha256(v).hexdigest() for name, v in sources(mode).items()
        },
    }


def sources(mode):
    return {
        "bridge.v": rtl.bridge(mode),
        "design.v": rtl.controller(mode),
        "uart.v": (HERE / "uart.v").read_bytes(),
        "tb.sv": testbench(mode).encode(),
    }


def validate(mode, record):
    expected = metadata(mode)
    require(
        type(record) is dict and set(record) == set(expected) | {"frames"},
        "wrong fields",
    )
    require(
        builds.formatted({k: record[k] for k in expected})
        == builds.formatted(expected),
        "wrong evidence or program",
    )
    frames = record["frames"]
    require(type(frames) is list and len(frames) == COUNT, "incomplete wire run")
    reference = fw.requests(mode)
    previous = None
    for index, row in enumerate(frames):
        tx = reference[index] if index < 52 else challenge(mode, index, previous)
        require(
            type(row) is list and len(row) == 2 and row[0] == tx.hex(), "wrong stimulus"
        )
        rx = bytes.fromhex(row[1])
        require(rx.hex() == row[1], "noncanonical response")
        fw.verify(mode, tx, rx)
        previous = rx
    for host in builds.HOSTS:
        require(
            frames[:52]
            == [[a.hex(), b.hex()] for a, b in serial.transcript(mode, host)],
            "prefix differs from packed simulation",
        )
    return builds.digest(builds.formatted(record))


def read_block(fd, count, wait):
    until = time.monotonic() + wait
    raw = bytearray()
    while len(raw) < count:
        delta = until - time.monotonic()
        if delta <= 0 or not select.select([fd], [], [], delta)[0]:
            raise TimeoutError("stalled virtual wire")
        part = os.read(fd, count - len(raw))
        require(part, "virtual wire closed")
        raw.extend(part)
    return bytes(raw)


@contextmanager
def simulated_port():
    # Always allocate both ends here. No --port option or physical path is accepted.
    master, slave = os.openpty()
    try:
        attrs = termios.tcgetattr(slave)
        with serial.port(os.ttyname(slave)) as fd:
            yield fd, master
        # On Darwin, returning to canonical input sets PENDIN until the next
        # queue inspection, even if there was no traffic. Poll without
        # consuming input. Require an empty queue and every original bit.
        require(not select.select([slave], [], [], 0)[0], "unread terminal bytes")
        require(termios.tcgetattr(slave) == attrs, "serial configuration leaked")
        sentinel = b"terminal-restored\n"
        require(os.write(master, sentinel) == len(sentinel), "short sentinel")
        require(
            read_block(slave, len(sentinel), WAIT) == sentinel, "terminal mode drift"
        )
    finally:
        os.close(master)
        os.close(slave)


def message(proc):
    line = proc.stdout.readline()
    require(line and len(line) < 512, "missing simulator response")
    return line.decode("ascii").strip()


def relay(master, proc):
    # Return only what the simulated TX pin produced. Keep the oracle out of this path.
    wire = read_block(master, 12, WAIT)
    proc.stdin.write(wire.hex().encode() + b"\n")
    proc.stdin.flush()
    reply = message(proc).split()
    require(
        len(reply) == 3 and reply[:2] == ["FRAME", wire.hex()], "lost receive frame"
    )
    raw = bytes.fromhex(reply[2])
    require(len(raw) == 28, "bad virtual TX length")
    for chunk in (raw[:1], raw[1:7], raw[7:]):
        require(os.write(master, chunk) == len(chunk), "short virtual TX")
    return wire, raw


def run(mode):
    rows = []
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        code = sources(mode)
        for name, body in code.items():
            (folder / name).write_bytes(body)
        subprocess.run(
            [
                "iverilog",
                "-g2012",
                "-DTRACE_CORE",
                "-s",
                "tb_uart",
                "-o",
                "wire.vvp",
                *code,
            ],
            check=True,
            cwd=folder,
            timeout=WAIT,
        )
        with (
            simulated_port() as (fd, master),
            ThreadPoolExecutor(1) as pool,
            subprocess.Popen(
                ["vvp", "-n", "-i", "wire.vvp"],
                cwd=folder,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
            ) as proc,
        ):
            try:
                ready = pool.submit(message, proc).result(timeout=WAIT)
                require(ready == "READY reset RX TX", "reset or UART startup failed")
                print(mode, ready, flush=True)
                stimuli = fw.requests(mode)
                previous = None
                for index in range(COUNT):
                    tx = (
                        stimuli[index]
                        if index < 52
                        else challenge(mode, index, previous)
                    )
                    task = pool.submit(relay, master, proc)
                    rx = serial.transact(fd, tx, timeout=WAIT)
                    require(
                        task.result(timeout=WAIT) == (tx, rx), "pseudoterminal drift"
                    )
                    fw.verify(mode, tx, rx)
                    rows.append([tx.hex(), rx.hex()])
                    previous = rx
                    if index in (0, 15, 31, 51, 67):
                        print(mode, len(rows), "verified UART transactions", flush=True)
                proc.stdin.close()
                require(
                    pool.submit(message, proc).result(timeout=WAIT) == f"DONE {COUNT}",
                    "unexpected completion",
                )
                require(proc.wait(timeout=WAIT) == 0, "Icarus simulation failed")
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
    return {**metadata(mode), "frames": rows}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=builds.MODES)
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--simulate", action="store_true")
    group.add_argument("--record", action="store_true")
    args = cli.parse_args()
    name = args.mode
    path = STORE / f"{name}.json"
    result = (
        run(name)
        if args.simulate or args.record
        else json.loads(path.read_bytes(), object_pairs_hook=serial.unique)
    )
    key = validate(name, result)
    blob = builds.formatted(result)
    if args.record:
        require(LOCKS[name] is None, "already retained")
        STORE.mkdir(exist_ok=True, parents=True)
        with path.open("xb") as out:
            out.write(blob)
    else:
        require(LOCKS[name] == key, "unrecognized result")
    require(path.read_bytes() == blob, "changed wire record")
    print("LIVE_WIRE", name, COUNT, key, EVIDENCE, flush=True)


if __name__ == "__main__":
    main()
