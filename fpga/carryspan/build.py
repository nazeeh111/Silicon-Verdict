"""Build and decode the functional carryspan controller. Never access any device."""

import argparse
from pathlib import Path

from asic.carryspan import delivery, stage
from firmware import carryspan as wire
from fpga import serial_image
from manufacturing.records import digest, require

HERE = Path(__file__).resolve().parent
TOP = "sv_carryspan_board"
PINS = serial_image.PINS
ARTIFACTS = serial_image.ARTIFACTS
SEED = serial_image.SEED
timing = serial_image.timing
inspect_top = serial_image.inspect_top
parsed = serial_image.parsed


def header(text):
    return serial_image.header(text, TOP)


def requests(mode):
    variants = [
        (a, [b] * 4, carry, setting)
        for a, b in stage.stimuli()
        for setting in (0x0F, 0x8F)
        for carry in (0, 1)
    ]
    for k in range(128):
        initial = [(0xFEDCBA98 - k + j * 0x2391FA37) & wire.MASK for j in range(4)]
        variants.append(
            (0x12345678 + k, initial, k >> 6, 0x10 | (k & 15) | ((k & 48) << 2))
        )
    corpus = [wire.request(mode, j, *v) for j, v in enumerate(variants)]
    require(len(corpus) == len(set(corpus)) == stage.CASES == 544, "stimuli")
    # Reference, high-bit inversion, bypass, unique Q, masks and both static levels.
    pins = [corpus[j] for j in [0, 256, 257, 400, 403, 421, 447, 482, 543]]
    return corpus, pins


def sources(mode):
    require(
        mode in wire.LAYOUTS
        and stage.manifest() == stage.LOCK.read_bytes()
        and digest(stage.manifest()) == delivery.LOCK,
        "target",
    )
    session = (HERE / "session.v").read_text()
    require(session.count("DESIGN=8'he6") == 2, "assignment")
    session = session.replace("DESIGN=8'he6", f"DESIGN=8'h{wire.LAYOUTS[mode]:02x}")
    return {
        "core.v": stage.rtl(mode).encode(),
        "session.v": session.encode(),
        "uart.v": (HERE.parent / "uart.v").read_bytes(),
        "offset.pcf": (HERE.parent / "offset" / "offset.pcf").read_bytes(),
        **{p: (HERE / p).read_bytes() for p in ("pins_tb.sv", "bank_tb.sv")},
    }


def responses(mode, commands):
    return [[x.hex(), wire.expected(mode, x).hex()] for x in commands]


def build(mode, folder, session_only=False):
    serial_image.build(
        mode=mode,
        folder=folder,
        session_only=session_only,
        family="carryspan",
        symbol="SV_CARRY_LOGIC",
        wire=wire,
        sources=sources,
        requests=requests,
        responses=responses,
        session_controls=9,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--mode", choices=tuple(wire.LAYOUTS))
    cli.add_argument("--session-only", action="store_true")
    cli.add_argument("--base", type=Path, default=Path("build"))
    args = cli.parse_args()
    for version in [args.mode] if args.mode else wire.LAYOUTS:
        try:
            build(version, args.base, args.session_only)
        except Exception as e:
            print("::error title=Carry image::" + " ".join(str(e).split())[-500:])
            raise
