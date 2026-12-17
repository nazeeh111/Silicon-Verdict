"""Reopen every retained file and verify every returned byte and edge witness."""

import argparse
import csv
import json
from io import StringIO

from asic.recurrence import archives
from manufacturing.records import digest, formatted, require

from . import build
from . import protocol as p

STAGE = "stopped-board"
ROOT = build.HERE / "records"
PROGRAM = "68062af251064078ab52398e1e0fe3e2451260d4"
PINS = {
    "four": "59200424e8ffce190f71a2840e00c192f5afc0943e311aaa3aa19c7785e526d6",
    "exchange4": "662b86ea1d28e984a04beba95b8e68d2db8f039f96889977df146fa72ca4281f",
}


def verify_trace(raw, mode):
    require(raw == build.readback(mode), "different stage response or stimulus")
    rows = csv.DictReader(StringIO(raw.decode("ascii")))
    before = None
    n = 0
    for key, packet in p.trials(mode, "all"):
        for step, expected in p.expected(mode, packet):
            row = next(rows)
            require(
                row["case"] == key
                and row["arm"] == step.request(p.ARM).hex()
                and row["seal"] == step.request(p.SEAL).hex(),
                "transaction order",
            )
            frame = bytes.fromhex(row["returned_frame"])
            if before is None:
                before = (0, 0, 0)
            before, values = step.inspect(p.SEAL, frame, before)
            require(values == expected, "different data")
            n += 1
    require(n == 4139 and next(rows, None) is None, "stage inventory")


def verify_pins(raw, mode):
    entry = json.loads(raw)
    expected = build.pin_oracle(mode)
    require(
        entry == {"rtl": expected, "decoded": expected} and len(expected) == 18,
        "pin replay",
    )
    before = None
    index = 0
    for name, packet in p.trials(mode, "pins"):
        for step, expected in p.expected(mode, packet):
            for kind in (p.ARM, p.SEAL):
                sent, returned = entry["decoded"][index]
                require(sent == step.request(kind).hex(), "wrong command " + name)
                before, state = step.inspect(kind, bytes.fromhex(returned), before)
                require(
                    state == (expected if kind == p.SEAL else bytes(16)), "pin response"
                )
                index += 1


def check(mode, raw=False, fetch=False):
    folder = ROOT / mode
    lock = (folder / (STAGE + ".json")).read_bytes()
    require(digest(lock) == PINS[mode], "unrecognized build")
    record = json.loads(lock)
    header = archives.check(record, STAGE)
    buffers = {k: (folder / k).read_bytes() for k in build.FILES}
    require(
        header["head_sha"] == PROGRAM
        and header["files"]
        == {f"audit/stopped/{mode}/" + k: digest(v) for k, v in buffers.items()},
        "wrong build",
    )
    if raw or fetch:
        files = archives.raw(record, STAGE, fetch)
        require(
            all(files[f"audit/stopped/{mode}/" + k] == v for k, v in buffers.items()),
            "archival drift",
        )
    info = json.loads(buffers["summary.json"])
    require(
        info["schema"] == "sv-stopped-2"
        and info["layout"] == mode
        and info["inputs"] == p.catalog.KEY
        and info["seed"] == build.SEED
        and info["approved"] is info["device_tested"] is info["physical"] is False
        and info["evidence"] == "fpga_simulation"
        and (info["cases"], info["stages"], info["controls"], info["pin_frames"])
        == (1031, 4139, 16, 18),
        "scope or physical claim",
    )
    require(
        info["sources"] == {k: digest(v) for k, v in build.sources(mode).items()}
        and info["files"]
        == {k: digest(v) for k, v in buffers.items() if k != "summary.json"},
        "different implementation",
    )
    clocks = json.loads(buffers["clocks.json"])
    chains = clocks["monitor_pairs"] + list(clocks["async_inputs"].values())
    require(
        clocks["burst"] == {"core": 124, "total": 7, "phase": 8, "stamp": 5}
        and clocks["flops"]["BURST"] == 144
        and clocks["flops"]["CLK"] > 200
        and set(clocks["async_inputs"]) == {"RX", "BTN_N"}
        and len(chains) == 23
        and all(len(set(r)) == len(r) == 3 for r in chains)
        and len({v for c in chains for v in c}) == 69,
        "clock topology",
    )
    require(
        formatted(info["implementation"])
        == formatted(build.timing(json.loads(buffers["route.json"]))),
        "timing or utilization",
    )
    verify_trace(buffers["readback.csv"], mode)
    verify_pins(buffers["uart.json"], mode)
    print(
        "STOPPED",
        mode,
        info["files"][build.IMAGE],
        info["implementation"],
        "NO_BOARD",
        flush=True,
    )
    return info


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--layout", choices=p.MODES)
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    a = cli.parse_args()
    for mode in (a.layout,) if a.layout else p.MODES:
        check(mode, a.raw, a.fetch)


if __name__ == "__main__":
    main()
