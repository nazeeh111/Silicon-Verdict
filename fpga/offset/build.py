"""Build and decode the functional offset controller. Never access any device."""

import argparse
from pathlib import Path

from asic.offset import delivery, stage
from firmware import offset as wire
from fpga import serial_image
from manufacturing.records import digest, require

HERE = Path(__file__).resolve().parent
TOP = "sv_offset_board"
PINS = serial_image.PINS
ARTIFACTS = serial_image.ARTIFACTS
SEED = serial_image.SEED
timing = serial_image.timing
inspect_top = serial_image.inspect_top
parsed = serial_image.parsed


def header(text):
    return serial_image.header(text, TOP)


def requests(mode):
    variants = [(a | edge, q, 15) for a, q in stage.trials() for edge in (0, 1)]
    variants.extend(
        (228 | (k >> 6), 79 ^ k, 32 | (k & 15) | ((k & 48) << 2)) for k in range(128)
    )
    corpus = [wire.request(mode, j, *v) for j, v in enumerate(variants)]
    require(len(corpus) == 194 and len(set(corpus)) == 194, "stimuli")
    pins = [corpus[j] for j in [0, 1, 12, 57, 66, 71, 91, 108, 193]]
    return corpus, pins


def sources(mode):
    require(mode in wire.LAYOUTS and digest(stage.freeze()) == delivery.LOCK, "target")
    session = (HERE / "session.v").read_text()
    require(session.count("DESIGN=8'he4") == 2, "assignment")
    session = session.replace("DESIGN=8'he4", f"DESIGN=8'h{wire.LAYOUTS[mode]:02x}")
    return {
        "core.v": stage.rtl(mode).encode(),
        "session.v": session.encode(),
        "uart.v": (HERE.parent / "uart.v").read_bytes(),
        **{
            p: (HERE / p).read_bytes()
            for p in ("offset.pcf", "pins_tb.sv", "bank_tb.sv")
        },
    }


def responses(mode, commands):
    return [[x.hex(), wire.expected(mode, x).hex()] for x in commands]


def build(mode, folder, session_only=False):
    serial_image.build(
        mode=mode,
        folder=folder,
        session_only=session_only,
        family="offset",
        symbol="SV_OFFSET_LOGIC",
        wire=wire,
        sources=sources,
        requests=requests,
        responses=responses,
        session_controls=8,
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
            print("::error title=Offset image::" + " ".join(str(e).split())[-500:])
            raise
