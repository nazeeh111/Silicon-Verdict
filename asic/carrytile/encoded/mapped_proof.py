"""Compare every F gate-level next-state and output bit with an integer carry recurrence."""

import argparse
from pathlib import Path

from benchmark.trace.bitproof import Diagram
from characterization.library import LIB
from manufacturing.records import digest, formatted, require

from .. import proof, stage
from ..bypass import verify
from ..bypass.design import write
from . import mapping
from .design import MODES, WIDTHS


def selected(d, pins, value):
    yes = pins["ena"]
    for i in range(8):
        bit = pins[f"uio_in[{i}]"]
        yes = d.gate("&", yes, bit if value & (1 << i) else d.gate("^", bit, 1))
    return yes


def reference(d, pins, old, mode, width):
    # Reuse only the unchanged E protocol. For arithmetic capture replace each
    # written word with a separately computed 32-bit sum using decoded Q.
    after, pads = verify.reference(d, mode, pins, old, "matched")
    pads[4] = d.gate("|", pads[4], selected(d, pins, 26))
    commit = selected(d, pins, 0xC1)
    for required in (pins["rst_n"], old[139], d.gate("^", old[105], 1)):
        commit = d.gate("&", commit, required)
    for lane, method in enumerate(stage.methods(mode)):
        active = d.gate("&", commit, old[98 + method])
        flip = d.gate("^", 1, old[100 + lane])
        carry = old[96]
        for bit in range(32):
            i = 32 * lane + bit
            a = old[64 + bit]
            b = old[i] if bit >= width else d.gate("^", old[i], flip)
            prop = d.gate("^", a, b)
            total = d.gate("^", prop, carry)
            # Select the sum only when that method's write is enabled.
            after[i] = d.gate(
                "^", after[i], d.gate("&", active, d.gate("^", after[i], total))
            )
            carry = d.gate("|", d.gate("&", a, b), d.gate("&", prop, carry))
    return after, pads


def check_one(net, mode, width):
    library = mapping.lib.LIB.read_bytes()
    require(
        digest(library) == mapping.lib.LIBERTY
        and library.replace(b"sg13cmos5l", b"sg13g2") == LIB["tt"].read_bytes(),
        "cell library",
    )
    graph = proof.Network(net.decode())
    topology = graph.structure()
    require(topology["tap_indices"] == list(stage.TAPS), "reference path")
    d = Diagram()
    pins, old = verify.variables(d)
    want, pads = reference(d, pins, old, mode, width)
    after, out = graph.actual(d, pins, old)
    require(
        len(after) == len(want) == 142 and len(pads) == len(out) == 24, "state count"
    )
    differences = [
        i
        for i, (a, b) in enumerate(zip(after + out, want + pads, strict=True))
        if a != b
    ]
    require(
        not differences, "different next-state or pad bits " + str(differences[:12])
    )
    alternatives = {
        "omitted_left": (after[0], old[0]),
        "omitted_right": (after[32], old[32]),
        "old_status": (out[4], verify.reference(d, mode, pins, old, "matched")[1][4]),
        "wrong_slot": (after[0], after[32]),
    }
    for label in ("arithmetic_gate", "bypass_gate"):
        connections = graph.cells[label][2]
        save = connections["B"]
        try:
            connections["B"] = "1'h0"
            broken, _ = graph.actual(d, pins, old)
        finally:
            connections["B"] = save
        alternatives["suppress_" + label] = (after[31], broken[31])
    for other in WIDTHS:
        if other != width:
            different, _ = reference(d, pins, old, mode, other)
            i = min(width, other)
            for lane in range(2):
                j = 32 * lane + i
                alternatives[f"substitute_{other}_lane_{lane}"] = (
                    after[j],
                    different[j],
                )
    witnesses = {}
    for k, (x, y) in alternatives.items():
        w = d.witness(d.gate("^", x, y))
        require(d.evaluate(x, w) != d.evaluate(y, w), "surviving control " + k)
        witnesses[k] = hex(w)
    return {
        "free_bits": len(pins) + len(old),
        "next_bits": len(after),
        "outputs": len(out),
        "topology_sha256": digest(formatted(topology)),
        "tap_count": len(stage.TAPS),
        "counterexamples": witnesses,
    }


def report(folder):
    rows = {}
    for mode in MODES:
        for width in WIDTHS:
            name = mapping.name(mode, width)
            net, item = mapping.recover(folder, mode, width)
            body = check_one(net, mode, width)
            rows[name] = {
                "net": item["net"],
                "map_receipt": digest(formatted(item)),
                "proof": body,
            }
            print(
                name,
                "proved",
                body["next_bits"],
                body["outputs"],
                len(body["counterexamples"]),
                "counterexamples",
                flush=True,
            )
    return formatted(
        {
            "schema": "sv-encoded-transition-1",
            "physical": False,
            "approved": False,
            "decision": "HOLD",
            "evidence": "mapped_boolean_functions",
            "registration": mapping.REGISTRATION,
            "rows": rows,
        }
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--folder", type=Path, default=mapping.RECORDS)
    p.add_argument("--record", action="store_true")
    args = p.parse_args()
    data = report(args.folder)
    if args.record:
        write(args.folder, {"proof.json": data})
    require((args.folder / "proof.json").read_bytes() == data, "proof record")
    print("Verified", digest(data))
