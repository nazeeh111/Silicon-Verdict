"""Reconstruct the byte-margin stimulus and check eight functional gate receipts.

This reader uses the integer specification and earlier netlist identities. It
does not import the constructor, cell evaluator or decision diagram.
"""

import argparse
import hashlib
import json
from pathlib import Path

from . import check_event as event

ROOT = Path(__file__).resolve().parent / "records"
SOURCE = "a96da0ba3197bd474691aeae52ce8a4bd5aad809"
LOCK = "dbf85ebf212e31bcc7d8c170c1e674127c268c75be3765eb248bbbaeb7ff8873"


def need(ok, why):
    if not ok:
        raise ValueError(why)


def rebuild():
    raw = (ROOT / "margin.json").read_bytes()
    need(hashlib.sha256(raw).hexdigest() == LOCK, "new margin inputs")
    doc = json.loads(raw)
    captured = {}
    groups = {}
    scan = bytes(c for a in (*range(27), *range(26, -1, -1)) for c in (a, 0))
    possible = active = 0
    for label in ("six", "eight", "universal"):
        item = doc["schedules"][label]
        collect = {u["row"]: u["words"] for u in item["upgrades"]}
        charge = 0
        for inv in (0, 2**32 - 1):
            for index, old in enumerate(item["primary"]):
                f, k = divmod(index, 33)
                p = ((1 << k) - 1) | ((0, 0xAAAAAAAA, 0xFFFFFFFF)[f] & ~((2 << k) - 1))
                for rep in old + collect.get(index, []):
                    q = rep ^ inv
                    for i in range(8):
                        loads, reads = event.event(
                            p ^ q, q, i >> 2, (i >> 1) & 1, i & 1
                        )
                        cmd = (
                            bytes(6)
                            + bytes.fromhex(loads)
                            + scan
                            + bytes([193, 173]) * 2
                            + scan
                        )
                        need(len(cmd) == 248 and len(reads) == 108, "trial width")
                        charge += 1
                        if cmd in captured:
                            need(captured[cmd] == reads, "conflicting replies")
                            continue
                        captured[cmd] = reads
                        if i & 1:
                            active += 1
                            changed = int.from_bytes(reads[54:58], "little") ^ q
                            need(reads[54:58] == reads[58:62], "different sums")
                            possible += changed.bit_count() ** 2
        groups[label] = charge
    need(groups == {"six": 3280, "eight": 3328, "universal": 6112}, "menu count")
    return {
        "by_menu": groups,
        "scheduled": sum(groups.values()),
        "distinct": len(captured),
        "active": active,
        "command_sha256": hashlib.sha256(b"".join(captured)).hexdigest(),
        "reference_scan_sha256": hashlib.sha256(
            b"".join(captured.values())
        ).hexdigest(),
        "observable_lane_pairs_active": possible,
    }


def verify(folder):
    workload = rebuild()
    cells = json.loads((ROOT / "simultaneous_logic.json").read_bytes())
    nets = event.source(json.loads(event.EVENTS.read_bytes()))
    require_names = {key.replace("/", "-") + ".json" for key in nets}
    need(
        {p.name for p in folder.glob("*.json")} == require_names,
        "incomplete layout set",
    )
    count = 0
    for key, receipt in nets.items():
        ref = cells["layouts"][key]
        need(ref["net"] == receipt["net"], "old gate identity")
        n = workload["distinct"] * 108
        expected = {
            "schema": "sv-strong-byte-replay-1",
            "layout": key,
            "approved": False,
            "physical": False,
            "decision": "HOLD",
            "timing_measurements": 0,
            "evidence": "settled_two_state_cells",
            "forecast": SOURCE,
            "schedule_sha256": LOCK,
            "commands": workload,
            "net": ref["net"],
            "basis": ref["basis"],
            "readout": {
                "free_state_bits": 142,
                "fixed_read_addresses": 27,
                "output_identities": 648,
            },
            "nominal_read_bytes": n,
            "retention_and_release_bytes": n,
        }
        actual = json.loads((folder / (key.replace("/", "-") + ".json")).read_bytes())
        need(
            json.dumps(actual, sort_keys=True) == json.dumps(expected, sort_keys=True),
            "different receipt " + key,
        )
        count += 1
    return {
        "layouts": count,
        "per_layout": workload,
        "output_identities": count * 648,
        "total_read_bytes": count * 216 * workload["distinct"],
        "evidence": "settled_two_state_cells",
        "physical": False,
        "approved": False,
        "decision": "HOLD",
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--folder", type=Path, default=ROOT / "margin_gates")
    cli.add_argument("--inputs-only", action="store_true")
    options = cli.parse_args()
    print(
        json.dumps(
            rebuild() if options.inputs_only else verify(options.folder), indent=2
        )
    )
