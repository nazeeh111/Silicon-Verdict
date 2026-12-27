"""Run byte-margin menus on the original two-state routed cell graphs.

One Boolean bit per reset-isolated command, then an independent symbolic
read of every output for every possible state with the clock stopped low.
"""

import argparse
import json
from collections import Counter
from pathlib import Path

from benchmark.trace.bitproof import Diagram
from manufacturing.records import digest, formatted, require

from . import archive, routes
from . import simultaneous_bus as bus
from . import simultaneous_packed as gates

ROOT = Path(__file__).resolve().parent / "records"
SOURCE = "a96da0ba3197bd474691aeae52ce8a4bd5aad809"
LOCK = "dbf85ebf212e31bcc7d8c170c1e674127c268c75be3765eb248bbbaeb7ff8873"
NAMES = ("six", "eight", "universal")


class Symbolic:
    """Use decision-diagram roots with the gate evaluator's Boolean interface."""

    mask = 1

    def __init__(self):
        self.d = Diagram()

    @staticmethod
    def expand(value):
        return int(value)

    def gate(self, op, left, right):
        return self.d.gate(op, int(left), int(right))


def byte(n):
    return [(n >> b) & 1 for b in range(8)]


def scan_proof(graph):
    """No operand, protocol, reachability or equality assumptions on state."""
    s = Symbolic()
    q = [s.d.node(j) for j in range(142)]
    expected = (
        q[:64] + [0] * 64 + q[64:98] + byte(0xA4)[2:] + q[98:142] + byte(0xD0)[4:]
    )
    require(len(expected) == 216 and len(set(q)) == 142, "readout model")
    matched = 0
    for address in range(27):
        at = gates.drive(graph, s, q, 1, byte(address), byte(0))
        observed = [
            at(f"{port}[{j}]")
            for port in ("uo_out", "uio_out", "uio_oe")
            for j in range(8)
        ]
        require(
            observed == expected[8 * address : 8 * address + 8] + [0] * 16,
            f"readout identity {address}",
        )
        matched += len(observed)
        at.cache_clear()
    return {
        "free_state_bits": len(q),
        "fixed_read_addresses": 27,
        "output_identities": matched,
    }


def suite():
    """Each primary row and each alternative is charged once for the replay.

    Only identical complete command streams share a Boolean column.
    """
    content = (ROOT / "margin.json").read_bytes()
    require(digest(content) == LOCK, "unregistered schedule")
    doc = json.loads(content)
    unique = {}
    requested = Counter()
    active = set()
    shared_flags = None
    for name in NAMES:
        spec = doc["schedules"][name]
        bank = [list(qs) for qs in spec["primary"]]
        for addition in spec["upgrades"]:
            bank[addition["row"]].extend(addition["words"])
        flags, writes, expected = gates.flatten(bus.cases(bank))
        if shared_flags is None:
            shared_flags = flags
        require(flags == shared_flags, "reset or launch change")
        for ops, response in zip(writes, expected, strict=True):
            require(
                unique.setdefault(ops, response) == response,
                "identical command, conflicting scans",
            )
            requested[name] += 1
            if not ops[25] & 64:
                active.add(ops)
    require(sum(requested.values()) == 12720, "transaction census")
    ops = list(unique)
    ordinary = list(unique.values())
    possible = 0
    for program, scan in unique.items():
        if program in active:
            left, right = (
                int.from_bytes(scan[j : j + 4], "little")
                ^ int.from_bytes(scan[j + 54 : j + 58], "little")
                for j in (0, 4)
            )
            possible += left.bit_count() * right.bit_count()
    summary = {
        "by_menu": dict(requested),
        "scheduled": sum(requested.values()),
        "distinct": len(ops),
        "active": len(active),
        "command_sha256": digest(b"".join(ops)),
        "reference_scan_sha256": digest(b"".join(ordinary)),
        "observable_lane_pairs_active": possible,
    }
    return (shared_flags, ops, ordinary), summary


def force_and_restore(graph, before, after, scans):
    """Simultaneously put all 64 result bits back. Leave other bits intact."""
    count = len(scans)
    d = gates.Packed(count)
    for offset, state in ((0, before), (54, after)):
        for i in range(8):
            require(
                tuple(state[8 * i : 8 * i + 8])
                == gates.columns(bytes(s[offset + i] for s in scans)),
                "stored lane differs",
            )
    held = before[:64] + after[64:]
    for tag, state in (("retain", held), ("restore", after)):
        for a in (*range(27), *range(26, -1, -1)):
            at = gates.drive(graph, d, state, 1, [d.mask * b for b in byte(a)], byte(0))
            pos = a if tag == "retain" and a < 8 else 54 + a
            gates.read(at, bytes(scan[pos] for scan in scans), (tag, a))
            at.cache_clear()
    return 108 * count


def layout(group, mode, net, items, flat, summary):
    graph, basis, doc = gates.model(group, mode, net, items)
    proof = scan_proof(graph)
    pre, post, _ = gates.simulate(graph, basis["names"], flat)
    extra = force_and_restore(graph, pre, post, flat[2])
    return {
        "schema": "sv-strong-byte-replay-1",
        "layout": group + "/" + mode,
        "approved": False,
        "physical": False,
        "decision": "HOLD",
        "timing_measurements": 0,
        "evidence": "settled_two_state_cells",
        "forecast": SOURCE,
        "schedule_sha256": LOCK,
        "commands": summary,
        "net": digest(net),
        "basis": doc["basis"],
        "readout": proof,
        "nominal_read_bytes": 108 * len(flat[2]),
        "retention_and_release_bytes": extra,
    }


def run(opt):
    gates.verify(opt.fetch)
    layouts = [(group, m) for group, modes in routes.GROUPS.items() for m in modes]
    require(
        not opt.layout or opt.layout in {g + "/" + m for g, m in layouts},
        "unknown layout",
    )
    flat, summary = suite()
    print("Workload", json.dumps(summary, sort_keys=True), flush=True)
    destination = opt.out if opt.out else ROOT / "margin_gates"
    if opt.out:
        require(
            destination.resolve() == destination.absolute(), "unexpected output path"
        )
        destination.mkdir(parents=True, exist_ok=True)
    for group, mode in layouts:
        key = group + "/" + mode
        if opt.layout and key != opt.layout:
            continue
        net = (
            gates.transfer_net(opt.transfer_root, mode)
            if group == "transfer" and opt.transfer_root
            else routes.source(group, mode, opt.fetch)
        )
        print("checking", key, flush=True)
        data = layout(group, mode, net, archive.read(group), flat, summary)
        path = destination / (key.replace("/", "-") + ".json")
        if opt.out and not path.exists():
            with path.open("xb") as f:
                f.write(formatted(data))
        require(path.read_bytes() == formatted(data), "result changed " + key)
        print(
            "checked",
            key,
            data["readout"]["output_identities"],
            data["nominal_read_bytes"],
            data["retention_and_release_bytes"],
            flush=True,
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, help="write new records under this directory")
    cli.add_argument("--layout", help="one published layout key")
    cli.add_argument("--transfer-root", type=Path)
    cli.add_argument("--fetch", action="store_true")
    run(cli.parse_args())
