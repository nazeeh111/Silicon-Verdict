"""Compare the first acquisitions with their independent reruns offline."""

import json
import tempfile
from pathlib import Path

from .....check import MODES, need, sha
from .. import pins
from ..ports import serial
from . import panel

HERE = panel.HERE
FIRST = "80d0c51d75dcdfe779d1b79dee605577208767fce1d3ecdb892506426363f819"
REPEAT = "c4d4e8c651e67e76588644a941c6def0a2091f626d15759c1c0c3cbe75f1ddad"


def read(path, digest):
    data = path.read_bytes()
    need(sha(data) == digest, "changed receipt " + path.name)
    return data


def compare(first, again, mode, backend):
    left, right = (folder / backend for folder in (first, again))
    for key in ("wire.bin", "score.json"):
        need((left / key).read_bytes() == (right / key).read_bytes(), key)
    a, b = [json.loads((k / "record.json").read_bytes()) for k in (left, right)]
    # The Icarus program image changed. The Verilator compiler log and
    # terminal resource measurements changed. Preserve both sets of hashes.
    allowed = "compiled_test" if backend == "iverilog" else "compiler_log"
    for item in (a, b):
        item["tools"].pop(allowed)
    for k in range(1, 3 + (mode == "exchange4")):
        key = f"process-{k:02d}.txt"
        logs = [(p / key).read_bytes() for p in (left, right)]
        if backend == "verilator":
            # read_panel already verified the complete logs against each
            # run's receipt and checked the form of the final two lines.
            logs = [v.splitlines(keepends=True)[:-2] for v in logs]
            for item in (a, b):
                item["cases"][k - 1].pop("log")
        need(logs[0] == logs[1], "process transcript")
    need(a == b, "unexplained difference between receipts")


def replay():
    first = json.loads(read(HERE / "first-run.json", FIRST))
    again = json.loads(read(HERE / "repeat/jobs.json", REPEAT))
    count = 0
    for mode in MODES:
        wires = []
        for origin in panel.HOSTS:
            label = f"{mode}-{origin}"
            payload = read(
                HERE / "repeat" / (label + ".txt"), again["jobs"][label]["transport"]
            )
            base = HERE / "returns" / origin / mode
            doc = panel.verify(mode, origin, base)
            need(doc["wire"] == first["jobs"][label]["wire"], "wrong original")
            with tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp) / "restored"
                serial.restore(
                    mode,
                    payload.decode("ascii"),
                    folder,
                    validate=lambda m, f: panel.verify(m, origin, f),
                )
                for backend in pins.ENGINES:
                    compare(base, folder, mode, backend)
                    count += doc["bytes"]
            wires.append((base / "verilator/wire.bin").read_bytes())
            for row in doc["cases"]:
                print(label, row["sites"], row["first_slow_count_by_input"])
        need(wires[0] == wires[1], "different captures after translation")
    need(count == 118400, "incomplete paired replay")
    print(count, "simulated bytes per run, all matched. No timing data. HOLD.")


if __name__ == "__main__":
    replay()
