"""Build a single-clock iCEBreaker transport for two-lane logical measurements."""

import argparse
import gzip
import json
from pathlib import Path

from asic.carrytile import audit, packets, stage
from firmware import tile_link as wire
from fpga import serial_image
from manufacturing.records import require

HERE = Path(__file__).resolve().parent
ROOT = audit.ROOT
FAMILY = "carrytile"
TOP = "sv_carrytile_board"
CONTROLS = 9


def requests(mode):
    """All direct trials, every frozen schedule entry and 64 mask/control sentinels."""
    result = list(wire.matched(mode))
    case = packets.load(mode)
    scheduled = []
    for op in case["transactions"]:
        plan = case["signs"][op["sign"]]
        x, y = plan[op["policy"]]["q"][op["word"]]
        f = wire.request(
            mode,
            len(result),
            plan["a"],
            x,
            y,
            int(op["sign"] == "fall"),
            143 if op["bypass"] else 15,
            193 ^ (op["index"] % 256),
            private=op["policy"] == "private",
        )
        require(
            wire.bus(mode, f).hex() == op["bytes"]
            and len(wire.bus(mode, f)) // 2 + 22 == op["edges"],
            "different frozen transaction",
        )
        result.append(f)
        scheduled.append(f)
    for j in range(64):
        a = (0x88776655 * j + 0x41) & wire.MASK
        a0 = (0x125A10EF + 0x03070F01 * j) & wire.MASK
        a1 = a0 ^ (1 << (j % 32))
        result.append(
            wire.request(
                mode,
                len(result),
                a,
                a0,
                a1,
                (j >> 2) & 1,
                (j & 15) | ((j & 48) << 2),
                j ^ 0x95,
                private=bool(j & 2),
            )
        )
    require(len(result) == len(set(result)) and len(scheduled) > 3, "test population")
    # Both sides of Table 5, two controls, an ordinary pair, and private unequal bytes.
    pins = [result[j] for j in (252, 253, 261, 263, 525, 789, 792, -62, -15)]
    return result, pins


def expected_clocks(mode, packets):
    for raw in packets:
        body = wire.bus(mode, raw)
        for _ in range(3):
            yield 0
        for i in range(0, len(body), 2):
            yield 65536 + int.from_bytes(body[i : i + 2], "big")
        for k in wire.READS:
            yield 65536 + 256 * k


def sources(mode):
    require(
        stage.manifest() == stage.LOCK.read_bytes()
        and list(wire.METHODS[mode]) == stage.methods(mode),
        "bank identity",
    )
    corpus, _ = requests(mode)
    clocks = list(expected_clocks(mode, corpus))
    bench = (HERE / "bank_tb.sv").read_text()
    require(bench.count("NFRAMES") == 2 and bench.count("NCLOCKS") == 1, "test symbols")
    bench = bench.replace("NFRAMES", str(len(corpus))).replace(
        "NCLOCKS", str(len(clocks))
    )
    session = (HERE / "session.v").read_text()
    require(session.count("DESIGN=8'hb0") == 2, "layout parameter")
    session = session.replace("DESIGN=8'hb0", f"DESIGN=8'h{wire.LAYOUTS[mode]:02x}")
    return {
        "core.v": stage.rtl(mode).encode(),
        "session.v": session.encode(),
        "pins_tb.sv": (HERE / "pins_tb.sv").read_bytes(),
        "bank_tb.sv": bench.encode(),
        "bus.txt": "".join(f"{edge:05x}\n" for edge in clocks).encode(),
        "uart.v": (HERE.parent / "uart.v").read_bytes(),
        "offset.pcf": (HERE.parent / "offset" / "offset.pcf").read_bytes(),
    }


def responses(mode, commands):
    return [[x.hex(), wire.expected(mode, x).hex()] for x in commands]


def crosscheck(mode, rows):
    """Use the routed ASIC replies from the independent, pre-FPGA simulation."""
    group = mode.replace("flip", "")
    direct = ROOT / "direct" / group / (mode + "-ports.json.gz")
    staged = ROOT / "pins" / group / (mode + "-banks.json.gz")
    primary = json.loads(gzip.decompress(direct.read_bytes()))
    frozen = json.loads(gzip.decompress(staged.read_bytes()))
    expected = primary["banks"] + [v for _, v in frozen["replies"]["routed"]]
    require(
        primary["mode"] == frozen["mode"] == mode
        and primary["physical"] is frozen["physical"] is False
        and len(rows) == len(expected) + 64
        and len(primary["banks"]) == 792,
        "functional record",
    )
    received = [bytes.fromhex(r)[19:-1].hex() for _, r in rows[:-64]]
    require(received == expected, "ASIC and FPGA simulation banks disagree")
    return len(received)


def build(mode, folder, session_only=False):
    corpus, _ = requests(mode)
    crosscheck(mode, responses(mode, corpus))
    serial_image.build(
        mode=mode,
        folder=folder,
        session_only=session_only,
        family=FAMILY,
        symbol="SV_CARRY_LOGIC",
        wire=wire,
        sources=sources,
        requests=requests,
        responses=responses,
        session_controls=CONTROLS,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=stage.MODES)
    parser.add_argument("--pair", action="store_true")
    parser.add_argument("--session-only", action="store_true")
    parser.add_argument("--base", type=Path, default=Path("build"))
    args = parser.parse_args()
    if args.pair and args.mode not in audit.PAIRS:
        parser.error("pair key must be the primary layout")
    for m in audit.PAIRS[args.mode] if args.pair else (args.mode,):
        build(m, args.base, args.session_only)
