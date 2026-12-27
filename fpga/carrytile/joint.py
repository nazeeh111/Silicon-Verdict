"""Map the joint-visibility corpus to the six released FPGA controllers.

This is a functional projection. It does not open a port. The controller
takes four FIRE edges and returns only the final 19 implemented bytes.
"""

import json
from functools import lru_cache

from bench.carrytile.complement import check_event as event
from firmware import tile_link as wire
from manufacturing.records import digest, require

from . import check

NORMAL = "6d4d20a3b17ac285364c86d234e1c604657cdac1e316bfe362efde772c893754"
OFFSETS = {"original": 0, "six": 1584, "eight": 4624, "universal": 7664}
# Two examples in Fig. 1, both controls, both directions and branches, and the last row.
PINS = (
    45,
    1584 + 77,
    4624 + 1605,
    4624 + 1604,
    4624 + 1607,
    4624 + 1606,
    7664,
    7665,
    13647,
)
COUNT = 13648
EXTRA = 25


@lru_cache(1)
def inputs():
    schedule = json.loads((event.ROOT / "simultaneous.json").read_bytes())
    require(
        schedule["posthoc"] is True
        and schedule["physical"] is False
        and schedule["decision"] == "HOLD",
        "unexpected scope",
    )
    start = 0
    for label, offset in OFFSETS.items():
        require(offset == start, "changed menu order")
        start += schedule["coverage"][label]["transactions_per_layout"]
    commands, scans, _ = event.procedures(schedule)
    records = event.source(json.loads(event.EVENTS.read_bytes()))
    require(start == len(commands) == len(scans) == COUNT, "wrong corpus size")
    require(
        digest(b"".join(scans)) == NORMAL
        and all(v["returned"]["normal.bin"] == NORMAL for v in records.values()),
        "different gate-model response",
    )
    return tuple((bytes.fromhex(c), r) for c, r in zip(commands, scans, strict=True))


def frame(mode, index, loads):
    require(len(loads) == 22, "load length")
    a = int.from_bytes(loads[1:8:2], "little")
    q = int.from_bytes(loads[9:16:2], "little")
    request = wire.request(mode, index, a, q, q, loads[17], loads[19])
    require(
        wire.bus(mode, request) == loads + bytes((193, 173)) * 4,
        "load order or arm mismatch",
    )
    return request


def projection(scans):
    require(
        len(scans) == 108
        and scans[:27] == scans[53:26:-1]
        and scans[54:81] == scans[107:80:-1],
        "stopped scan mismatch",
    )
    # All final ASIC readouts use the second FIRE edge. The FPGA sends two
    # extra firing commands before reading. Its counter must be exactly two.
    require(
        scans[54 + EXTRA] == 0 and wire.READS == (*range(8), *range(16, 27)),
        "unexpected extra edge or register map",
    )
    return bytes(2 if a == EXTRA else scans[54 + a] for a in wire.READS)


def cases(mode):
    for i, (loads, scans) in enumerate(inputs()):
        packet = frame(mode, i, loads)
        reply = wire.expected(mode, packet)
        require(reply[19:-1] == projection(scans), "host and gate projection differ")
        yield packet, reply


def bind(mode):
    files = check.material(mode)
    src = json.loads(files["summary.json"])
    require(
        src["layout"] == mode
        and src["device_tested"] is False
        and src["approved"] is False
        and src["evidence"] == "fpga_simulation",
        "wrong image scope",
    )
    return files["controller.bin"], src


def manifest(mode, rows):
    image, record = bind(mode)
    require(
        len(rows) == COUNT and all(len(a) == 20 and len(b) == 39 for a, b in rows),
        "frame count",
    )
    result = {
        "schema": "sv-joint-uart-1",
        "layout": mode,
        "image": digest(image),
        "session_rtl": record["sources"]["session.v"],
        "source_gate_reads": NORMAL,
        "physical": False,
        "timing_measurements": 0,
        "approved": False,
        "decision": "HOLD",
        "evidence": "fpga_protocol_prediction",
        "count": len(rows),
        "commands": digest(b"".join(r for r, _ in rows)),
        "responses": digest(b"".join(v for _, v in rows)),
        "bank_addresses": list(wire.READS),
        "expected_extra_edges": 2,
        "offsets": OFFSETS,
        "pin_sequences": [*PINS, PINS[-1]],
    }
    return result


def validate(mode, rows, captured):
    """Verify the raw response stream, including order, CRC, payload echo and counter."""
    require(len(captured) == 39 * len(rows), "missing or extra bytes")
    seen = set()
    for n, (req, expected) in enumerate(rows):
        reply = captured[39 * n : 39 * (n + 1)]
        report = wire.inspect(mode, req, reply)
        seq = report["sequence"]
        require(seq not in seen and 0 <= seq < COUNT, "duplicate or unknown sequence")
        seen.add(seq)
        require(reply[19 + wire.READS.index(EXTRA)] == 2, "wrong extra-edge count")
        require(
            not report["mismatches"]
            and expected == reply
            and reply[19:-1] == projection(inputs()[seq][1]),
            "bad final bank",
        )
    return len(seen)


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=wire.LAYOUTS)
    cli.add_argument("--sequence", type=int)
    opt = cli.parse_args()
    all_rows = list(cases(opt.mode))
    plan = manifest(opt.mode, all_rows)
    if opt.sequence is not None:
        if not 0 <= opt.sequence < COUNT:
            cli.error("sequence must be in 0..13647")
        sent, want = all_rows[opt.sequence]
        plan.update(
            sequence=opt.sequence, request=sent.hex(), expected_reply=want.hex()
        )
    print(json.dumps(plan, sort_keys=True, indent=2))
