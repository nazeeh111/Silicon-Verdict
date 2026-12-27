"""Read raw paired UART captures without importing the encoder or RTL harness.

Reconstruct both the packets and expected bus clocks from the archived
operand words and integer arithmetic. Validate each simulation separately.
"""

import argparse
import hashlib
import json
import struct
import zlib
from functools import lru_cache
from pathlib import Path

HOME = Path(__file__).resolve().parent
RECORDS = HOME / "records"
WORDS = HOME.parents[1] / "bench/carrytile/complement/records/simultaneous.json"
BANKS = (
    "carrytile",
    "carryfliptile",
    "carryrace",
    "carryfliprace",
    "carrybase",
    "carryflipbase",
)
PINS = (45, 1661, 6229, 6228, 6231, 6230, 7664, 7665, 13647)
MASK = 2**32 - 1
COUNT = 13648
READS = (*range(8), *range(16, 27))
STARTS = {"original": 0, "six": 1584, "eight": 4624, "universal": 7664}
TARGET = "6d4d20a3b17ac285364c86d234e1c604657cdac1e316bfe362efde772c893754"


def need(ok, label):
    if not ok:
        raise ValueError(label)


def digest(b):
    return hashlib.sha256(b).hexdigest()


def step(x):
    for _ in range(8):
        x = (x << 1) ^ (0x107 if x >= 128 else 0)
    return x


TABLE = tuple(map(step, range(256)))


def protect(raw):
    residue = 0
    for v in raw:
        residue = TABLE[residue ^ v]
    return raw + bytes([residue])


def schedules():
    raw = WORDS.read_bytes()
    need(
        digest(raw)
        == "7d2eb549e11da6216a0a50a33f3158a8286deaaae57c9c7f0ff0e182ef765219",
        "unrecognized input words",
    )
    words = json.loads(raw)["representatives"]
    index = 0
    for name, begins in STARTS.items():
        need(index == begins, "schedule boundary")
        for inverse in (0, MASK):
            for i, choices in enumerate(words[name]):
                family, k = divmod(i, 33)
                p = (2**k - 1) | ((0, 0xAAAAAAAA, MASK)[family] & ~(2 ** (k + 1) - 1))
                for fixed in choices:
                    q = fixed ^ inverse
                    for carry in (0, 1):
                        for bypass in (0, 1):
                            for active in (0, 1):
                                yield index, p ^ q, q, carry, bypass, active
                                index += 1
    need(index == COUNT, "population")


@lru_cache(1)
def common():
    # The six layouts share nominal responses after the header and before CRC.
    events = hashlib.sha256()
    clocks = hashlib.sha256()
    bodies = []
    for index, a, q, c, bypass, active in schedules():
        t = c ^ active
        x = MASK * t if bypass else (a + q + t) & MASK
        mode = 15 + 128 * bypass + 64 * (1 - active)
        b0 = struct.pack("<II8xI7B", q, q, a, 164 + c, mode, 0, 0, 0, 0, 209)
        b1 = struct.pack(
            "<II8xI7B", x, x, a, 164 + 2 * c + t, mode, 255 * t, 255 * t, 173, 0, 212
        )
        events.update(b0 + b0[::-1] + b1 + b1[::-1])
        final = b1[:8] + b1[16:25] + bytes([2, b1[26]])
        bodies.append((struct.pack("<HIIIBBB", index, a, q, q, c, mode, 173), final))
        bus = [0, 0, 0]
        for off, word in ((148, a), (144, q)):
            bus.extend(
                65536 + 256 * (off + j) + v
                for j, v in enumerate(word.to_bytes(4, "little"))
            )
        bus.extend([0x19800 + c, 0x1C000 + mode, 0x1C000 + mode])
        bus.extend([0x1C1AD] * 4)
        bus.extend(65536 + 256 * j for j in READS)
        need(len(bus) == 37, "controller clocks")
        clocks.update("".join(f"{v:05x}\n" for v in bus).encode())
    need(events.hexdigest() == TARGET, "stopped scan projection")
    return bodies, clocks.hexdigest()


def vectors(mode):
    tag = 176 + BANKS.index(mode)
    src, bus = common()
    rows = []
    for body, after in src:
        header = bytes([tag]) + body
        request = protect(b"\xa5" + header)
        reply = protect(b"\x5a" + header + after)
        need(len(request) == 20 and len(reply) == 39, "frame width")
        rows.append((request, reply))
    return rows, bus


def inputs(mode, rows, bus):
    path = RECORDS / mode
    base = json.loads((path / "summary.json").read_bytes())
    image = digest((path / "controller.bin").read_bytes())
    need(
        base["layout"] == mode
        and base["files"]["controller.bin"] == image
        and base["device_tested"] is base["approved"] is False,
        "source image",
    )
    sources = base["sources"]
    stable = {
        k: sources[k]
        for k in ("core.v", "pins_tb.sv", "session.v", "uart.v", "offset.pcf")
    }
    plan = {
        "schema": "sv-joint-uart-1",
        "layout": mode,
        "image": image,
        "session_rtl": stable["session.v"],
        "source_gate_reads": TARGET,
        "physical": False,
        "timing_measurements": 0,
        "approved": False,
        "decision": "HOLD",
        "evidence": "fpga_protocol_prediction",
        "count": COUNT,
        "commands": digest(b"".join(q for q, _ in rows)),
        "responses": digest(b"".join(r for _, r in rows)),
        "bank_addresses": list(READS),
        "expected_extra_edges": 2,
        "offsets": STARTS,
        "pin_sequences": [*PINS, PINS[-1]],
    }

    def frames(indices):
        return digest(
            b"".join(
                rows[i][0].hex().encode() + b" " + rows[i][1].hex().encode() + b"\n"
                for i in indices
            )
        )

    bench = (HOME / "bank_tb.sv").read_text()
    bench = (
        bench.replace("NFRAMES", "13648")
        .replace("NCLOCKS", str(COUNT * 37))
        .replace("repeat(900000)", f"repeat({900000 + 400 * COUNT})")
    )
    return plan, {
        "session": {
            **stable,
            "bus.txt": bus,
            "frames.txt": frames(range(COUNT)),
            "bank_tb.sv": digest(bench.encode()),
        },
        "pins": {**stable, "pins.txt": frames(PINS), "controller.bin": image},
    }


def inflate(payload, size):
    stream = zlib.decompressobj()
    data = stream.decompress(payload, size + 1)
    need(
        len(data) == size and stream.eof and not stream.unused_data,
        "invalid capture length",
    )
    return data


def compare(folder, mode, phase):
    need(mode in BANKS and phase in ("session", "pins"), "unsupported capture")
    rows, bus = vectors(mode)
    plan, sources = inputs(mode, rows, bus)
    raw = (folder / "forecast.json").read_bytes()
    need(
        raw == (json.dumps(plan, indent=2, sort_keys=True) + "\n").encode(),
        "prediction changed",
    )
    response = (
        b"".join(r for _, r in rows)
        if phase == "session"
        else b"".join(rows[i][1] for i in plan["pin_sequences"]) * 2
    )
    receipt = (folder / (phase + ".json")).read_bytes()
    current = json.loads(receipt)
    need(
        isinstance(current.get("simulator"), str)
        and current["simulator"].startswith("Icarus Verilog runtime version "),
        "simulator",
    )
    expected = {
        "schema": "sv-joint-fpga-check-1",
        "evidence": "fpga_simulation",
        "layout": mode,
        "approved": False,
        "physical": False,
        "timing_measurements": 0,
        "decision": "HOLD",
        "phase": phase,
        "forecast": digest(raw),
        "controller_simulations": COUNT if phase == "session" else 0,
        "rtl_pin_simulations": 10 if phase == "pins" else 0,
        "decoded_pin_simulations": 10 if phase == "pins" else 0,
        "controls": 9 if phase == "session" else 10,
        "simulator": current["simulator"],
        "inputs": sources[phase],
        "response_sha256": digest(response),
        "bytes": len(response),
    }
    need(
        receipt == (json.dumps(expected, indent=2, sort_keys=True) + "\n").encode(),
        "capture metadata",
    )
    blob = inflate((folder / (phase + ".z")).read_bytes(), len(response))
    need(blob == response, "UART data mismatch")
    return expected


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--folder", type=Path, default=HOME / "joint-records")
    cli.add_argument("--mode", choices=BANKS)
    cli.add_argument("--phase", choices=("pins", "session"))
    opt = cli.parse_args()
    total = 0
    for name in [opt.mode] if opt.mode else BANKS:
        for phase in [opt.phase] if opt.phase else ["session", "pins"]:
            result = compare(opt.folder / name, name, phase)
            total += result["bytes"]
            print(name, phase, result["bytes"], result["response_sha256"], flush=True)
    print(
        "Verified", total, "functional FPGA simulation bytes. No hardware measurement."
    )
