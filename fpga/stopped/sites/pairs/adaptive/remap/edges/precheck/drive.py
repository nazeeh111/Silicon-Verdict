"""A fresh Verilator process per label. No outcomes or expected stop lengths."""

import argparse
import subprocess
from functools import lru_cache
from pathlib import Path

from ....... import driver
from ...... import check, program
from ......check import MODES, formatted, need, sha
from ..... import simulate, wire
from ....live import engine, packet
from ... import model, pins, synthesis
from .. import panel

HERE = Path(__file__).resolve().parent
IMAGES = ("original", "exchanged", "remap", "remap_exchange")
REV = "045c8efba939fd2cf2d36cf2644d7813fdcbcd37"
PLAN = "615ca4c94aca98560c2bcbe62d68a707919ec49beace8ddd088a69ba66e20705"
INPUTS = (13580, 351, 8251)


def image_spec(name):
    j = IMAGES.index(name)
    return MODES[j % 2], (41, 41, 38, 37)[j], j >= 2


def fixture(name):
    mode, sites, new = image_spec(name)
    need(sha((HERE.parent / "trial-plan.md").read_bytes()) == PLAN, "changed design")
    # The adaptive experiment provides a streaming UART testbench. Allow up
    # to 36 command steps (nine tests) instead of its six-test limit.
    early = engine.sources(mode)
    files = pins.instrument(mode) if new else early
    src = wire.replace_once(
        early["pins_tb.sv"].decode("ascii"), [("total>24", "total>36")]
    )
    need(
        "transactions" not in src and "$fgets" in src and sites <= 41,
        "streaming contract",
    )
    return {**files, "pins_tb.sv": src.encode("ascii")}


@lru_cache(maxsize=2)
def program_for(mode):
    # All expected payloads are for the unchanged circuit. No fault labels
    # enter the packets or the first-rejection classifier.
    sent = []
    for j, x in enumerate(INPUTS):
        paired = driver.p.fw.packet(mode, 3 * j, x % 256, x // 256, 2, 15)
        sent.extend(list(driver.preflight(mode, paired))[:3])
    wire_bytes = check.history(
        mode, [[x % 256, x // 256, n, 15] for x in INPUTS for n in range(1, 4)]
    )[2]
    sequence = list(program.sequence(mode, sent))
    need(
        len(sent) == 9
        and len(sequence) == 36
        and b"".join(t + a + s + v for _, t, a, s, v, _ in sequence) == wire_bytes,
        "independent protocol",
    )
    rows = []
    for j, (step, t, a, s, v, _) in enumerate(sequence):
        delay = (109313, 177137, 51383, 238841, 139927)[j % 5]
        rows.append(f"{t.hex()} {a.hex()} {s.hex()} {v.hex()} {step.count} {delay}\n")
    return tuple(
        (
            p,
            "".join(rows[4 * j : 4 * j + 4]).encode("ascii"),
            wire_bytes[296 * j : 296 * (j + 1)],
        )
        for j, p in enumerate(sent)
    )


def next_word(proc, command):
    proc.stdin.write(command)
    proc.stdin.flush()
    raw = bytearray()
    for _ in range(8):
        row = engine.FRAME.fullmatch(proc.stdout.readline())
        need(row is not None, "short or invalid frame")
        raw.extend(bytes.fromhex((row[1] + row[2]).decode("ascii")))
    need(len(raw) == 296, "wire length")
    return bytes(raw)


def play(mode, request, out):
    state = (0, 0, 0)
    for j, (pkt, message, healthy) in enumerate(program_for(mode), 1):
        block = request(message)
        out.write(block)
        out.flush()
        state, obs = panel.inspect(mode, pkt, block, healthy, state, 1 + (j - 1) % 3)
        if obs["status"] != "pass":
            return j
    return 9


def run_one(root, mode, left, right, out, log):
    with (
        engine.bounded(),
        subprocess.Popen(
            engine.command(left, right),
            cwd=root,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=log,
        ) as proc,
    ):
        try:
            header = proc.stdout.readline()
            log.write(header)
            need(
                header == f"START {left} {right}\n".encode("ascii"), "wrong selections"
            )
            n = play(mode, lambda cmd: next_word(proc, cmd), out)
            proc.stdin.close()
            tail = proc.stdout.read()
            log.write(tail)
            log.flush()
            need(proc.wait() == 0, "simulator exit")
            from ....live.score import log_check

            log_check(header + tail, left, right, n)
            return n
        except BaseException:
            if proc.poll() is None:
                proc.kill()
            proc.wait()
            raise


def receipt(name, tools, raw, logs, ends, files):
    mode, sites, new = image_spec(name)
    return {
        "experiment": "strict-three",
        "freeze": REV,
        "plan": PLAN,
        "name": name,
        "mode": mode,
        "part": int(new),
        "program": sha(b"".join(b for _, b, _ in program_for(mode))),
        "order": list(INPUTS),
        "sites": sites,
        "labels": len(model.population(sites)),
        "bytes": len(raw),
        "transactions": len(raw) // 296,
        "pins": sha(raw),
        "log": sha(logs),
        "boundaries": sha(ends),
        "tools": tools,
        "files": simulate.hashes(files),
        "version": simulate.VERSION,
        "build": wire.BUILD,
        "approved": False,
        "physical": False,
        "decision": "HOLD",
    }


def run(name, root):
    mode, sites, _ = image_spec(name)
    sources = fixture(name)
    root.mkdir(parents=True, exist_ok=False)
    for k, v in sources.items():
        synthesis.put(root, k, v)
    tools = wire.compile_model(sources, root)
    print(name, tools, flush=True)
    with (
        (root / "pins.bin").open("xb") as f,
        (root / "sim.log").open("xb") as log,
        (root / "paths.csv").open("xb") as table,
    ):
        for i, (a, b) in enumerate(model.population(sites)):
            try:
                n = run_one(root, mode, a, b, f, log)
            except BaseException:
                print("INCOMPLETE", name, i, a, b, f.tell(), log.tell(), flush=True)
                raise
            table.write(f"{i},{a},{b},{n},{f.tell()},{log.tell()},0\n".encode("ascii"))
            table.flush()
            if i % 32 == 0:
                print(name, "paths", i + 1, "transactions", f.tell() // 296, flush=True)
    need(
        simulate.digest(root / "test") == tools["compiled_test"]
        and simulate.digest(root / "build.log") == tools["compiler_log"],
        "build changed",
    )
    raw, log, table = [
        (root / k).read_bytes() for k in ("pins.bin", "sim.log", "paths.csv")
    ]
    meta = receipt(name, tools, raw, log, table, sources)
    doc = (meta, raw, log, table)
    blob = packet.encode(doc)
    need(packet.decode(blob) == doc, "archive replay")
    synthesis.put(root, "receipt.json", formatted(meta))
    synthesis.put(root, "precheck.xz", blob)
    print(name, len(raw), sha(raw), sha(blob), "simulation only", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("image", choices=IMAGES)
    ap.add_argument("root", type=Path)
    args = ap.parse_args()
    run(args.image, args.root)
