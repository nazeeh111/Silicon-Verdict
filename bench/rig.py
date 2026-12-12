"""POSIX USB CDC board transport and interlocked, independent pulse-instrument transport."""

import os
import secrets
import select
import subprocess
import sys
import time

from .model import TOP, dumps, loads, names, require, sha, stimulus


class Lines:
    def __init__(self, reader, writer, timeout):
        self.reader = reader
        self.writer = writer
        self.timeout = timeout
        self.buffer = b""

    def put(self, message, sep="\n"):
        payload = (message + sep).encode("ascii")
        require(len(payload) <= 4096, "command too long")
        if not select.select([], [self.writer], [], self.timeout)[1]:
            raise TimeoutError("write timeout")
        require(os.write(self.writer, payload) == len(payload), "short write")

    def get(self, prefix=""):
        deadline = time.monotonic() + self.timeout
        while True:
            if b"\n" in self.buffer:
                line, self.buffer = self.buffer.split(b"\n", 1)
                line = line.decode("ascii").strip()
                if line.startswith(prefix):
                    return line[len(prefix):]
                if time.monotonic() >= deadline:
                    raise TimeoutError("message not received")
                continue  # SDK echo or log line
            require(len(self.buffer) < 8192, "unterminated response")
            if not select.select([self.reader], [], [], max(0, deadline - time.monotonic()))[0]:
                raise TimeoutError("read timeout")
            chunk = os.read(self.reader, 4096)
            if not chunk:
                raise EOFError("disconnected")
            self.buffer += chunk


class Rig:
    evidence = "asic_silicon"

    def __init__(self, port, bridge, procedure, setup_file, setup, timeout):
        from pathlib import Path
        firmware = Path(__file__).resolve().parents[1] / "firmware" / "sv_board.py"
        require(sha(firmware) == setup["firmware_sha256"], "firmware digest mismatch")
        require(sha(bridge) == setup["bridge_sha256"], "adapter digest mismatch")
        require(sha(procedure) == setup["procedure_sha256"], "procedure digest mismatch")
        self.port, self.bridge, self.timeout = port, bridge.resolve(), timeout
        self.setup_hash = sha(setup_file)
        self.procedure_hash = sha(procedure)
        self.process = self.instrument = self.board = self.fd = self.attrs = None
        self.session = secrets.token_hex(8)
        self.id = 0

    def ask(self, op, **params):
        self.id += 1
        tag = f"{self.session}-{self.id}"
        self.instrument.put(dumps(dict(id=tag, op=op, **params)))
        reply = loads(self.instrument.get())
        require(reply["id"] == tag, "instrument tag mismatch")
        if op in ("begin", "reference", "isolate"):
            names(reply, "id state")
            require(reply["state"] == "isolated", "expected isolated ASIC clock")
            return {}
        names(reply, "id state edges" + (" voltage_mv temperature_c" if op == "pair" else ""))
        require(reply["state"] == "low" and type(reply["edges"]) is int and
                reply["edges"] == (2 if op == "pair" else 1), "unexpected clock state or count")
        return {key: reply[key] for key in ("voltage_mv", "temperature_c") if key in reply}

    def __enter__(self):
        import termios
        import tty
        try:
            self.process = subprocess.Popen([sys.executable, "-u", str(self.bridge)],
                                            stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            self.instrument = Lines(self.process.stdout.fileno(), self.process.stdin.fileno(),
                                    self.timeout)
            self.ask("begin", setup_sha256=self.setup_hash, procedure_sha256=self.procedure_hash)
            self.fd = os.open(self.port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
            self.attrs = termios.tcgetattr(self.fd)
            tty.setraw(self.fd)
            self.board = Lines(self.fd, self.fd, min(self.timeout, 10.0))
            prefix = "SV1 " + self.session + " "
            self.board.put(prefix + "hello", "\r")
            require(self.board.get(prefix + "ready ") == TOP, "wrong board")
            return self
        except BaseException:
            self.__exit__(*sys.exc_info())
            raise

    def observe(self, event, path, plan, setup):
        if event[0] == "reference":
            return self.ask("reference", side=event[1], path=str(path.resolve()),
                            period_ps=setup["calibration"]["reference_ps"])
        kind, _, _, requested, lane = event
        vector = stimulus(plan, event)
        prefix = f"SV1 {self.session}-{self.id} "
        self.board.put(prefix + "trial " + " ".join(map(str, vector + [lane])), "\r")
        for step in range(8):
            require(self.board.get(prefix + "edge ") == str(step), "wrong firmware step")
            if step < 7:
                self.ask("single", step=step)
            else:
                sensors = self.ask("pair", kind=kind, lane=lane, period_ps=requested,
                                   path=str(path.resolve()))
            self.board.put(prefix + "ack " + str(step), "\r")
        dut = loads(self.board.get(prefix + "raw "))
        return dict(dut=dut, **sensors)

    def __exit__(self, exc_type, exc, traceback):
        import termios
        try:
            if self.instrument is not None:
                require(self.process.poll() is None, "adapter lost before isolation")
                self.ask("isolate")
            if self.board is not None and exc_type is None:
                prefix = "SV1 " + self.session + " "
                self.board.put(prefix + "stop", "\r")
                require(self.board.get(prefix + "stopped") == "", "stop failed")
        finally:
            try:
                if self.fd is not None:
                    try:
                        if self.attrs is not None:
                            termios.tcsetattr(self.fd, termios.TCSANOW, self.attrs)
                    finally:
                        os.close(self.fd)
            finally:
                if self.process is not None:
                    self.process.stdin.close()
                    self.process.stdout.close()
                    try:
                        self.process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        self.process.kill()
                        self.process.wait()
                    require(self.process.returncode == 0, "instrument adapter failed")
