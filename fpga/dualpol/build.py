"""Compile four functional iCEBreaker images. No programming or device access."""

import argparse
import json
from functools import lru_cache
from pathlib import Path

from asic.carrytile.bypass import corpus, design, project
from fpga import serial_image
from manufacturing.records import digest, require

from . import endpoints
from . import protocol as wire

PARENT = Path(__file__).resolve().parent.parent / "carrytile"
LOCK = "8cdaa40565a92c5a0aff37ec83d9c92f1c70c393586829d44aafeecf7983cc20"
PROBES = 7
ENDPOINTS = 30
QUARTETS = 529
FRAMES = PROBES + ENDPOINTS + 4 * QUARTETS + 256


@lru_cache(maxsize=1)
def historical():
    groups = {}
    for target, shots in corpus.cases():
        groups.setdefault(shots, []).append(target)
    require(
        len(groups) == QUARTETS and sum(map(len, groups.values())) == 4536,
        "historical stimulus population",
    )
    return groups


@lru_cache(maxsize=4)
def requests(mode):
    body = []

    def add(*args, **kw):
        body.append(wire.request(mode, len(body), *args, **kw))

    # 9F distinguishes both variants before the rest of the tests.
    for setting in (0x9F, 0xAF, 0xBF, 0x8F):
        add(0, 0, 0, 1, setting)
    for setting in (0x01, 0x02, 0xCF):
        add(3, 0x12345678, 0x12345679, 0, setting, private=True)
    require(len(body) == PROBES, "probe count")
    for _, shots in endpoints.schedule(mode):
        for shot in shots:
            add(*shot)
    require(len(body) == PROBES + ENDPOINTS, "endpoint count")
    # Typical falling selected sum and bypass. One unequal high byte
    # identifies the private-word control in the exchanged tagged image.
    i = PROBES + 15
    pins = body[:PROBES] + [body[i + 1], body[i + 3]]
    for quartet in historical():
        for a, q, c, m in quartet:
            add(a, q, q, c, m)
    for j in range(256):
        x = (0x12345678 + j * 0x0F1E2D3C) & wire.MASK
        add(
            (x * 7) & wire.MASK,
            x,
            x ^ (1 << (j % 32)),
            j.bit_count() & 1,
            j,
            j ^ 0x6E,
            private=bool(j & 4),
        )
    require(len(body) == FRAMES and len(set(body)) == FRAMES, "coverage")
    return tuple(body), tuple(pins)


def responses(mode, commands):
    return [[r.hex(), wire.expected(mode, r).hex()] for r in commands]


def clocks(mode, packets):
    for raw in packets:
        yield from (0, 0, 0)
        data = wire.bus(mode, raw)
        for i in range(0, len(data), 2):
            yield 65536 + int.from_bytes(data[i : i + 2], "big")
        for addr in wire.READS:
            yield 65536 + 256 * addr


def crosscheck(mode, rows):
    """Compare simulated replies with the distinct two-launch ASIC oracle."""
    requests_sent, returned = zip(*rows, strict=True)
    whole, _ = requests(mode)
    require(tuple(map(bytes.fromhex, requests_sent)) == whole, "different requests")
    replies = tuple(map(bytes.fromhex, returned))
    wire.verify_run(mode, whole, replies)
    tag = mode.endswith("-tagged")
    count = 0
    start = PROBES
    for info, shots in endpoints.schedule(mode):
        endpoints.check_targets(info, shots, replies[start : start + 5])
        start += 5
    for shots, targets in historical().items():
        for cmd in shots:
            effective = cmd._replace(control=cmd.control & ~48) if tag else cmd
            bank = bytearray(corpus.scans(effective)[54:81])
            require(bank[25] == 0, "two-launch overrun")
            bank[21] = cmd.control
            bank[25] = 2  # two additional C1 edges on the free-running FPGA
            require(replies[start][19:-1] == bank[:8] + bank[16:], "scan difference")
            start += 1
        active, held, copied, steady = replies[start - 4 : start]
        for t in targets:
            match = True
            for lane, bit in enumerate((t.left, t.right)):
                offset = 19 + 4 * lane + bit // 8
                old = (shots[0].q >> bit) & 1
                after, before, fire, hold = [
                    (r[offset] >> (bit % 8)) & 1 for r in (active, held, copied, steady)
                ]
                require(
                    after != old == before and hold != fire, "invisible sum or control"
                )
                match &= (after, before) == (fire, hold)
            require(match == (not tag or t.setting == 0), "unexpected visibility")
            count += int(match)
    require(
        start + 256 == len(replies) and count == (174 if tag else 4536), "population"
    )
    return count


def sources(mode):
    base, variant = project.split(mode)
    raw = project.LOCK.read_bytes()
    require(digest(raw) == LOCK and tuple(wire.LAYOUTS) == project.MODES, "E lock")
    core = design.rtl(base, variant).encode()
    require(
        digest(core) == json.loads(raw)["inputs"][mode]["files"]["src/project.v"],
        "wrong E core",
    )
    edges = list(clocks(mode, requests(mode)[0]))

    def controller(name):
        text = (PARENT / name).read_text()
        require("_carrytile_" in text, "controller symbols")
        return text.replace("_carrytile_", "_dualpol_")

    session = controller("session.v")
    require(session.count("DESIGN=8'hb0") == 2, "design parameter")
    session = session.replace("DESIGN=8'hb0", f"DESIGN=8'h{wire.LAYOUTS[mode]:02x}")
    bench = controller("bank_tb.sv")
    require(
        bench.count("NFRAMES") == 2 and bench.count("NCLOCKS") == 1, "bench symbols"
    )
    bench = bench.replace("NFRAMES", str(FRAMES)).replace("NCLOCKS", str(len(edges)))
    return {
        "core.v": core,
        "session.v": session.encode(),
        "bus.txt": "".join(f"{k:05x}\n" for k in edges).encode(),
        "pins_tb.sv": controller("pins_tb.sv").encode(),
        "bank_tb.sv": bench.encode(),
        "uart.v": (PARENT.parent / "uart.v").read_bytes(),
        "offset.pcf": (PARENT.parent / "offset/offset.pcf").read_bytes(),
    }


def build(mode, folder, session_only=False):
    pop, _ = requests(mode)
    crosscheck(mode, responses(mode, pop))
    serial_image.build(
        mode=mode,
        folder=folder,
        session_only=session_only,
        family="dualpol",
        symbol="SV_CARRY_LOGIC",
        wire=wire,
        sources=sources,
        requests=requests,
        responses=responses,
        session_controls=9,
    )
    if not session_only:
        path = folder / "offset-reports" / mode / "frames.json"
        print(
            "Historical positions matching both target writes:",
            crosscheck(mode, json.loads(path.read_bytes())["sessions"]),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("layout", choices=(*wire.LAYOUTS, "all"))
    parser.add_argument("--session-only", action="store_true")
    parser.add_argument("--base", type=Path, default=Path("build"))
    args = parser.parse_args()
    for image in wire.LAYOUTS if args.layout == "all" else [args.layout]:
        build(image, args.base, args.session_only)
