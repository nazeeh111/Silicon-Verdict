"""Drive both mixed chips at the external serial pins. No hardware access."""

import argparse
import gzip
import json
import shutil
from itertools import pairwise
from pathlib import Path

import packets as wire
import paired
import run as simulator

from bench.model import digest, require, sha
from firmware import mixed as oracle

HERE = Path(__file__).resolve().parent
CLOCK = 18000
RATES = ((1875000, 6001), (1780380, 17641), (1975860, 1801))
CYCLES = 45000
KINDS = ("rtl", "linux-x64", "darwin-arm64")
IMAGES = HERE.parent / "paired-evidence"


def driver():
    t = (HERE / "pins.cpp").read_text()
    edits = {
        "cycles = 35000": "cycles = 45000",
        "size()!=16": "size()!=24",
        "unsigned,8>": "unsigned,12>",
        "index<8": "index<12",
    }
    for old, new in edits.items():
        require(t.count(old) == 1, "different serial harness")
        t = t.replace(old, new)
    return t.encode()


def vectors():
    doc = json.loads(oracle.LOCK.read_bytes())
    rows = []
    require(digest(oracle.LOCK.read_bytes()) == oracle.IDENTITY, "wrong assembly")
    # Include the full 9 by 16 by 4 command grid plus every override.
    for v in doc["commands"]:
        for mask in range(16):
            for edges in range(4):
                rows.append(
                    oracle.packet(
                        len(rows) % 256,
                        edges,
                        mask,
                        v["product"][0],
                        v["mask"],
                        v["filter"][0],
                        v["A"],
                    )
                )
    rows.extend(oracle.vectors()[-15:])
    require(len(rows) == 591 and len({r[2:-1] for r in rows}) == 591, "requests")
    return rows


def drive(requests):
    return "".join(
        f"{w} {p} {cmd.hex()}\n" for cmd in requests for w, p in RATES
    ).encode()


def reply(mode, line, i, cmd, w, p):
    data = [int(t) for t in line.split()]
    require(data[:3] == [i, w, p] and len(data) > 3, "omitted line")
    changes = data[3:]
    require(
        0 <= changes[0]
        and changes[-1] < 16 * CYCLES
        and all(x // 16 < y // 16 for x, y in pairwise(changes)),
        "event order",
    )
    previous = 15
    ack = []
    tx = []
    rx = []
    for v in changes:
        t, levels = divmod(v, 16)
        diff = previous ^ levels
        require(diff and levels & 2, "fault or duplicate")
        if diff & 1:
            ack.append(t)
        if diff & 4:
            tx.append([t, (levels >> 2) & 1])
        if diff & 8:
            rx.append([t, levels >> 3])
        previous = levels
    bits = [
        value for byte in cmd for value in [0, *[(byte >> n) & 1 for n in range(8)], 1]
    ]
    expect = [
        [(j * w - p + CLOCK - 1) // CLOCK, v]
        for j, v in enumerate(bits)
        if bits[j - 1] != v
    ]
    require(previous == 14 and rx == expect, "RX waveform")
    answer, starts, _ = wire.decode.stream(tx, 104, 28, 1, CYCLES)
    accepted = (110 * w - p + CLOCK - 1) // CLOCK + 52 + 9 * 104 + 3
    require(ack == [accepted] and starts[0] == accepted + 44, "accept or reply timing")
    state = oracle.verify(mode, cmd, answer)
    return state, len(rx), len(tx), accepted, starts[0]


def check(mode, raw):
    rows = raw.decode("ascii").splitlines()
    tasks = vectors()
    total = len(tasks) * len(RATES)
    require(len(rows) == total + 1 and rows[-1] == f"END {total}", "incomplete capture")
    clocks = {}
    rx = tx = 0
    states = []
    for j, cmd in enumerate(tasks):
        for k, (w, p) in enumerate(RATES):
            i = j * len(RATES) + k
            buf, r, t, ack, start = reply(mode, rows[i], i, cmd, w, p)
            rx += r
            tx += t
            if k == 0:
                states.append(buf)
            require(buf == states[j], "rate-dependent read")
            when = [ack, start]
            require(clocks.setdefault(str(w), when) == when, "data-dependent latency")
    return {
        "reads": total,
        "payload_bytes": 16 * total,
        "distinct": len(tasks),
        "state_sha256": digest(b"".join(states)),
        "latency": clocks,
        "rx_edges": rx,
        "tx_edges": tx,
    }


def run(mode, key, root, location=None):
    dest = (root / (mode + "-" + key)).resolve()
    dest.mkdir(exist_ok=False, parents=True)
    (dest / "pins.cpp").write_bytes(driver())
    if key == "rtl":
        (dest / "logic.v").write_bytes(paired.graph(mode))
        for name in ("mixed.v", "uart.v"):
            shutil.copyfile(HERE.parent / name, dest / name)
        files = ["logic.v", "mixed.v", "uart.v"]
        provenance = {"rtl": sha(dest / "logic.v")}
    else:
        original = (location or IMAGES / key) / mode / paired.IMAGE
        shutil.copyfile(original, dest / "packed.bin")
        shutil.copyfile(HERE.parent / "icebreaker.pcf", dest / "board.pcf")
        simulator.invoke(dest, "iceunpack", "packed.bin", "unpacked.asc")
        simulator.invoke(dest, "icepack", "unpacked.asc", "repacked.bin")
        require(sha(dest / "repacked.bin") == sha(original), "image round trip")
        blob = simulator.invoke(
            dest,
            "icebox_vlog",
            "-s",
            "-d",
            "sg48",
            "-p",
            "board.pcf",
            "-n",
            simulator.TOP,
            "unpacked.asc",
        )
        net = dest / "decoded.v"
        net.write_bytes(blob)
        files = [simulator.flow.compatible_netlist(net).name]
        provenance = {"image": sha(original), "pcf": sha(dest / "board.pcf")}
    commands = drive(vectors())
    (dest / "commands.txt").write_bytes(commands)
    print(mode, key, "compile", len(commands.splitlines()), flush=True)
    compiler = simulator.compile_model(dest, files)
    print(mode, key, compiler, "simulate", flush=True)
    raw = simulator.invoke(dest, "./trial", data=commands, timeout=10500)
    (dest / "cycles.txt.gz").write_bytes(gzip.compress(raw, mtime=0))
    receipt = {
        "mode": mode,
        "kind": key,
        "approved": False,
        "physical": False,
        "evidence": "fpga_simulation",
        "compiler": list(compiler),
        "trace": digest(raw),
        "stimulus": digest(commands),
        "inputs": {name: sha(dest / name) for name in ["pins.cpp", *files]},
        "score": check(mode, raw),
        **provenance,
    }
    (dest / "receipt.json").write_text(
        json.dumps(receipt, sort_keys=True, indent=2) + "\n"
    )
    print(mode, key, receipt["score"], flush=True)
    return digest(raw)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--image-root", type=Path)
    p.add_argument("--kind", choices=KINDS, action="append")
    p.add_argument("--mode", choices=oracle.ASSIGNMENTS)
    x = p.parse_args()
    for m in [x.mode] if x.mode else oracle.ASSIGNMENTS:
        trials = [run(m, k, x.folder, x.image_root) for k in (x.kind or KINDS)]
        require(len(set(trials)) == 1, "cycle traces differ")
