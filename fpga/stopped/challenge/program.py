"""Compile the frozen 36-exposure challenge against a selected controller."""

import json
from pathlib import Path

from bench.fourway.identity import reader
from firmware import fourway as fw
from manufacturing.records import digest, require

from .. import build, protocol

HERE = Path(__file__).resolve().parent
PLAN = "8a82704ab510448836d44eb88ff8e498df4ac4f0"
PLAN_DIGEST = "bac1749ff4fdbbca6be70603d0a177779a4100876573ea35e27faafefdd49038"
IMAGES = {
    "four": "da5008df5816d48b86007ed5a934e10ca0ac867586b09d4e8fda276254010c08",
    "exchange4": "37f7daf5e3985e2450fa4c19c0dc46e837ca6b8ce4d311f99449f144b1131409",
}
BUILD = {
    "four": "ef564ae0526c0906ac665a373ec48bc4272a26c944f1884dd7c25f10797e0037",
    "exchange4": "2d97940d58ce5b72841d49888ade98cd4d6ae4ab89892a29573ea93625a3c6a6",
}
KINDS = ("source", "decoded", "crossed")
MODES = tuple(IMAGES)
CODES = (15, 3, 3, 12, 5, 10, 6, 9, 12)
LENGTHS = (1, 2, 3, 2)


def assets(mode):
    require(
        digest((HERE / "plan.md").read_bytes()) == PLAN_DIGEST
        and reader.masks() == CODES,
        "different experiment",
    )
    base = build.HERE / "records" / mode
    stamp = (base / "summary.json").read_bytes()
    require(digest(stamp) == BUILD[mode], "unrecognized FPGA build")
    doc = json.loads(stamp)
    src = build.sources(mode)
    data = (base / build.IMAGE).read_bytes()
    require(
        digest(data) == doc["files"][build.IMAGE] == IMAGES[mode]
        and doc["layout"] == mode
        and doc["schema"] == "sv-stopped-2"
        and doc["device_tested"] is doc["physical"] is doc["approved"] is False
        and doc["sources"] == {k: digest(v) for k, v in src.items()},
        "wrong FPGA inputs",
    )
    return src, data


def pairing(mode, kind):
    require(mode in MODES and kind in KINDS, "unknown case")
    return MODES[1 - MODES.index(mode)] if kind == "crossed" else mode


def issue(controller, bank):
    before = (0, 0, 0)
    for i, mask in enumerate(CODES):
        for j, n in enumerate(LENGTHS):
            args = (i * 4 + j, 205, 2, n, mask)
            sent = protocol.sequence(controller, fw.packet(controller, *args))
            vals = protocol.expected(bank, fw.packet(bank, *args))
            for op, (step, (_, data)) in enumerate(zip(sent, vals, strict=True)):
                tx = step.request(protocol.ARM)
                ack = step.response(protocol.ARM, *before, data)
                seal = step.request(protocol.SEAL)
                reply = step.response(protocol.SEAL, *before, data)
                # Identical five digital test spacings and serial skew sequence
                # to the earlier stopped-clock fixture. These are simulation times.
                period = (109313, 177137, 51383, 238841, 139927)[
                    ((i * 4 + j) * 4 + op) % 5
                ]
                yield tx, ack, seal, reply, step.count, period
                before = step.counts(*before)


def stimulus(controller, bank):
    lines = []
    for tx, ack, seal, reply, count, period in issue(controller, bank):
        lines.append(
            f"{tx.hex()} {ack.hex()} {seal.hex()} {reply.hex()} {count} {period}\n"
        )
    require(len(lines) == 144, "burst count")
    return "".join(lines).encode("ascii")


def fixture(source):
    changes = (
        (b"if(total!=9)", b"if(total!=144)"),
        (b"repeat(950000)", b"repeat(15000000)"),
    )
    for before, after in changes:
        require(source.count(before) == 1, "different pin test")
        source = source.replace(before, after)
    return source
