"""Transport a complete simulation via short public workflow records.

The binary frames use byte transposition solely for compression. Rebuilding
the text logs from the frames and original trailers must reproduce all hashes.
No tool paths, private files, pin access or calibration data are involved.
"""

import argparse
import base64
import json
import re
import zlib
from pathlib import Path

from ..check import MODES, formatted, need, sha
from . import wire, wire_check, wire_report

TITLE = "PairSerial"
WIDTH = 296
# The original run stored only the first 4,096 characters per notice.
# Leave room for the mode, sequence index, digest and publisher markup.
CHUNK = 3800
LIMIT = 15


def transpose(data):
    need(0 < len(data) <= 2206 * WIDTH and len(data) % WIDTH == 0, "frame population")
    return b"".join(data[j::WIDTH] for j in range(WIDTH))


def inverse(data, n):
    need(0 < n <= 2206 and len(data) == n * WIDTH, "transposed length")
    raw = bytearray(len(data))
    for j in range(WIDTH):
        raw[j::WIDTH] = data[j * n : (j + 1) * n]
    return bytes(raw)


def trailer(log):
    tail = log.decode("ascii").splitlines()[-4:]
    need(
        len(tail) == 4
        and tail[0] == "- pins_tb.sv:126: Verilog $finish"
        and tail[1] == "- S i m u l a t i o n   R e p o r t: Verilator 5.053 devel"
        and re.fullmatch(
            r"- Verilator: \$finish at [0-9.a-z]+; walltime [0-9.]+ s; speed [0-9.]+ [a-z]+/s",
            tail[2],
        )
        and re.fullmatch(
            r"- Verilator: cpu [0-9.]+ s on 1 threads; allocated [0-9.]+ MB", tail[3]
        ),
        "unexpected simulator footer",
    )
    return tail


def rebuild(raw, rows, tail):
    n = len(rows)
    need(len(raw) == n * WIDTH, "incomplete batch")
    lines = [f"START {rows[0]['first']} {rows[0]['second']} {n}"]
    for j in range(0, len(raw), 37):
        lines.append(f"FRAME {raw[j : j + 8].hex()} {raw[j + 8 : j + 37].hex()}")
    lines.extend(
        [
            "CAUGHT 17 reset edges",
            f"PASS {4 * n} bursts, {8 * n} frames, idle fault and reset",
            *tail,
        ]
    )
    log = ("\n".join(lines) + "\n").encode("ascii")
    need(trailer(log) == tail and wire.read(log, rows) == raw, "noncanonical log")
    return log


def encode(raw, trial, tails, results):
    info = formatted(
        {"trial": trial, "tails": tails, "report": sha(formatted(results))}
    )
    return zlib.compress(len(info).to_bytes(4, "big") + info + transpose(raw), 9)


def unpack(mode, data):
    need(mode in MODES and 0 < len(data) <= LIMIT * CHUNK * 3 // 4, "payload size")
    reader = zlib.decompressobj()
    try:
        full = reader.decompress(data, 850001)
    except zlib.error as exc:
        raise ValueError("compressed session") from exc
    need(
        reader.eof
        and len(full) <= 850000
        and not reader.unused_data
        and not reader.unconsumed_tail,
        "trailing or incomplete records",
    )
    n = int.from_bytes(full[:4], "big")
    need(0 < n < 100000, "header length")
    head = full[4 : 4 + n]
    doc = json.loads(head)
    need(
        formatted(doc) == head and set(doc) == {"trial", "tails", "report"},
        "header fields",
    )
    raw = inverse(full[4 + n :], wire_check.SIZES[mode][1])
    return raw, doc


def check(mode, payload, *, full=True):
    raw, doc = unpack(mode, payload)
    record = doc["trial"]
    need(mode == record["mode"], "wrong layout")
    tools = record["tools"]
    need(
        set(tools) == {"verilator", "compiled_test", "compiler_log"}
        and all(re.fullmatch(r"[0-9a-f]{64}", v) for v in tools.values()),
        "tool version fields",
    )
    files, batches = wire.prepare(mode)
    receipts = []
    offset = 0
    for (i, rows), tail in zip(batches.items(), doc["tails"], strict=True):
        segment = raw[offset : offset + WIDTH * len(rows)]
        offset += len(segment)
        log = rebuild(segment, rows, tail)
        receipts.append(
            {
                "batch": i,
                "bytes": len(segment),
                "log": sha(log),
                "status": 0,
                "wire": sha(segment),
            }
        )
    expected = {
        **wire.identity(mode, files, batches, tools),
        "results": receipts,
        "wire": sha(raw),
        "bytes": len(raw),
    }
    need(
        offset == len(raw) and formatted(record) == formatted(expected),
        "receipt mismatch",
    )
    report = (wire_report.grade if full else wire_check.score)(mode, raw)
    need(sha(formatted(report)) == doc["report"], "different reader")
    return raw, record, report


def chunks(mode, data):
    text = base64.b64encode(data).decode("ascii")
    need(0 < len(text) <= CHUNK * LIMIT, "record too long")
    return [
        f"{mode} {pos // CHUNK} {sha(data)} " + text[pos : pos + CHUNK]
        for pos in range(0, len(text), CHUNK)
    ]


def join(mode, items):
    lines = {}
    for item in items:
        need(0 < len(item) <= CHUNK + 100, "message size")
        fields = item.split(" ")
        need(
            len(fields) == 4 and fields[0] == mode and fields[1] not in lines,
            "mode or duplicate",
        )
        lines[fields[1]] = item
    need(
        0 < len(lines) <= LIMIT and set(lines) == set(map(str, range(len(lines)))),
        "missing fragments",
    )
    ordered = [lines[str(k)] for k in range(len(lines))]
    raw = base64.b64decode("".join(s.split(" ")[-1] for s in ordered), validate=True)
    need(ordered == chunks(mode, raw), "corrupted fragments")
    return raw


def publish(mode, root, notice):
    trial = json.loads((root / "trial.json").read_bytes())
    raw = (root / "pins.bin").read_bytes()
    tails = [trailer((root / f"{i:02d}.log").read_bytes()) for i in wire.groups(mode)]
    result = json.loads((root / "score.json").read_bytes())
    buf = encode(raw, trial, tails, result)
    parts = chunks(mode, buf)
    need(join(mode, parts) == buf, "packing")
    data, rebuilt, verified = check(mode, buf, full=False)
    need(
        data == raw
        and formatted(rebuilt) == (root / "trial.json").read_bytes()
        and formatted(verified) == (root / "score.json").read_bytes(),
        "altered score",
    )
    for a in rebuilt["results"]:
        need(
            sha((root / f"{a['batch']:02d}.log").read_bytes()) == a["log"],
            "changed log",
        )
    with (root / "wire.z").open("xb") as f:
        f.write(buf)
    if notice:
        for part in parts:
            print(f"::notice title={TITLE}::{part}")
    print(mode, len(data), sha(data), len(parts), len(buf), sha(buf), "simulation only")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=MODES)
    cli.add_argument("root", type=Path)
    cli.add_argument("--notice", action="store_true")
    opts = cli.parse_args()
    publish(opts.mode, opts.root, opts.notice)
