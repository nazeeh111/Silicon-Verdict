"""Connect a response-only controller to a fresh digital serial simulation.

A dedicated runner receives the two simulated selects. The query generator
receives only a policy, its library, eight arithmetic bytes or the erasure flag.
No FPGA tool, serial port or board programmer is invoked here.
"""

import re
import signal
import subprocess
from contextlib import contextmanager
from functools import lru_cache

from ... import wire
from ..controller import need

FRAME = re.compile(rb"FRAME ([0-9a-f]{16})(?: )([0-9a-f]{58})\n")


def sources(mode):
    files = wire.sources(mode)
    # Four pairs of serial exchanges per input. Reading one vector per line
    # avoids trailing scanf whitespace waiting for a future query. EOF is
    # sent only by the questioner's decision to stop. No planned length is
    # available inside the simulation.
    tb = files["pins_tb.sv"].decode("ascii")
    start = tb.index('        if(!$value$plusargs("transactions=')
    end = tb.index("        repeat(20)", start)
    tb = wire.replace_once(
        tb,
        [
            (
                "    integer setting, other, transactions;",
                "    integer setting, other;\n    string incoming;",
            ),
            ("    reg [1023:0] path;\n", ""),
            (
                '        if(!$value$plusargs("vectors=%s",path)) $fatal(1,"missing corpus");\n',
                "",
            ),
            (
                tb[start:end],
                '        file=32\'h80000000;\n        $display("START %0d %0d",setting,other); $fflush();\n',
            ),
            (
                "        while(!$feof(file)) begin",
                "        while($fgets(incoming,file)!=0) begin",
            ),
            (
                'got=$fscanf(file,"%h %h %h %h %d %d\\n",',
                'got=$sscanf(incoming,"%h %h %h %h %d %d",',
            ),
            (
                'end else if(got!=-1) $fatal(1,"bad vector");',
                'end else $fatal(1,"bad vector");',
            ),
            (
                '        $fclose(file);\n        if(total!=4*transactions) $fatal(1,"short sequence");',
                '        if(total<4 || total>24 || total%4!=0) $fatal(1,"incomplete probe");',
            ),
        ],
    )
    need(
        "transactions" not in tb and "$fopen" not in tb and "vectors=" not in tb,
        "fixed schedule survived",
    )
    files["pins_tb.sv"] = tb.encode("ascii")
    return files


def questions(lib, policy):
    """A coroutine with no simulator, image, label, forecast or loss index."""
    session = lib.session(policy)
    while (x := session.query()) is not None:
        reply = yield x
        session.consume(x, reply)
    need(session.decided, "undecided stop")


@lru_cache(maxsize=8192)
def request(mode, history):
    # This encodes only inputs already chosen. The expected reset, preload
    # and arm controls come from the serial protocol, independently of faults.
    queries = [{"a": str(i % 256), "q": str(i // 256)} for i in history]
    lines = wire.vectors(mode, queries).splitlines(keepends=True)
    need(len(lines) == 4 * len(history), "stimulus")
    return b"".join(lines[-4:])


def impulse(pipe, mode, history):
    pipe.stdin.write(request(mode, tuple(history)))
    pipe.stdin.flush()
    raw = bytearray()
    for _ in range(8):
        line = pipe.stdout.readline()
        match = FRAME.fullmatch(line)
        need(match is not None, "incomplete frame " + str(line[:100]))
        raw.extend(bytes.fromhex((match[1] + match[2]).decode("ascii")))
    need(len(raw) == 296, "wire length")
    return bytes(raw)


@contextmanager
def bounded():
    def timeout(*_):
        raise TimeoutError("adaptive serial path timeout")

    prior = signal.signal(signal.SIGALRM, timeout)
    signal.alarm(3600)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, prior)


def command(first, second):
    return ["./test", f"+scenario={first}", f"+second={second}"]


def acquire(root, mode, first, second, lib, policy, lost, fp, log):
    """Acquire one path, stating the erasure only at the observation boundary."""
    ask = questions(lib, policy)
    x = next(ask)
    history = []
    with (
        bounded(),
        subprocess.Popen(
            command(first, second),
            cwd=root,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=log,
        ) as p,
    ):
        try:
            opening = p.stdout.readline()
            log.write(opening)
            need(opening == f"START {first} {second}\n".encode("ascii"), "select line")
            while True:
                need(x not in history and len(history) < 6, "length or repeat")
                history.append(x)
                raw = impulse(p, mode, history)
                fp.write(raw)
                fp.flush()
                # Last reply: 12 lead bytes, 16 snapshot bytes, trailing CRC.
                payload = raw[-17:-1]
                visible = None if len(history) == lost else payload[6:14]
                try:
                    x = ask.send(visible)
                except StopIteration:
                    break
            p.stdin.close()
            tail = p.stdout.read()
            log.write(tail)
            log.flush()
            need(p.wait() == 0, "failed simulator process")
        except BaseException:
            if p.poll() is None:
                p.kill()
            p.wait()
            raise
    n = len(history)
    text = tail.splitlines()
    need(
        len(text) >= 3
        and text[0] == b"CAUGHT 17 reset edges"
        and text[1]
        == f"PASS {4 * n} bursts, {8 * n} frames, idle fault and reset".encode("ascii")
        and re.fullmatch(rb"- pins_tb.sv:\d+: Verilog \$finish", text[2])
        and not any(
            re.match(rb"(?:FRAME|START|PASS|CAUGHT|%Error)", line) for line in text[3:]
        ),
        "invalid idle, reset or stop record",
    )
    need(0 <= lost <= n, "loss was unreachable")
    return history
