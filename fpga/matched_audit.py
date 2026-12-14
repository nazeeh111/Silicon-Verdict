"""Exercise or check a declared UART log. Never programs a device or estimates ASIC timing."""

import argparse
import contextlib
import json
import re
from pathlib import Path

import matched
import snapshot_audit

from asic.recurrence import archives
from manufacturing.records import digest, require

HERE = Path(__file__).resolve().parent / "matched-evidence"
PINS = {
    "linux-x64": {
        "base": "a1d57044c666964c93c4d4a0a8abbe41e17a80dfbdd72795eb3df70412f1d95b",
        "exchange": "c7e653d5c8b1e2a85425cf04b3805447ad42188be94580a787d103688fa2641a",
    },
    "darwin-arm64": {
        "base": "172d44ec301d38abc081dec782c126aa0a708200a77de6115965bfc487f10c78",
        "exchange": "5fdf821039dbbeab73f8402b1e6b7f4db4676c089601afc29442cdc86a394d63",
    },
}
RECEIPT = "1d5507f604c3147ce581d310db987cf1b6924e80e16a7764e8c6e162bf51116d"
CLASS = "declared_matched_fpga_serial"
DEMO = matched.board.demo


def validate(i, mode, payload, tx, rx):
    require(
        len(tx) == 8
        and len(rx) == 24
        and tx[:7] == bytes([211, i, mode, *payload])
        and rx[:7] == bytes([92, *tx[1:7]])
        and snapshot_audit.crc(tx)
        and snapshot_audit.crc(rx),
        "frame, echoed transaction or checksum",
    )
    a, b, copy, alt = payload
    require(
        mode in matched.board.MODES and a == copy and (mode >= 80 or b == alt), "mode"
    )
    edge = 2 if mode >= 80 else mode - 64
    # A closed form independent of both hardware recodings and iterative firmware.
    for lane in range(15):
        q = alt if mode == lane + 80 else b
        if lane == 0:
            y = a if edge else q
        elif lane in (1, 14):
            y = q ^ a if edge % 2 else q
        else:
            x, y0 = [(39, 45), (37, 45), (53, 59)][(lane - 2) // 4]
            y = (y0**edge * q + x * a * sum(y0**j for j in range(edge))) & 255
        require(rx[7 + lane] == y, f"incorrect lane {lane} in packet {i}")
    require(rx[22] == 159 + 2**edge, "pulse count or scan fault")


def source(host, panel):
    folder = HERE / host / panel
    require(
        digest((folder / "summary.json").read_bytes()) == PINS[host][panel],
        "unbound board report",
    )
    with contextlib.redirect_stdout(None), matched.bound():
        meta = matched.board.verify(panel, folder)
    raw = (folder / "frames.jsonl").read_bytes()
    lines = raw.splitlines()
    sequence = matched.corpus(panel)
    require(len(lines) == len(sequence) == 43, "packet count")
    for i, ((mode, values), line) in enumerate(zip(sequence, lines, strict=True)):
        m = json.loads(line)
        require(m["evidence"] == "fpga_simulation", "evidence class")
        validate(
            i,
            mode,
            values,
            bytes.fromhex(m["request_hex"]),
            bytes.fromhex(m["reply_hex"]),
        )
    return meta["files"][matched.image(panel)], raw


def report(raw=False, fetch=False):
    if RECEIPT:
        record = (HERE / "matched-board.json").read_bytes()
        require(digest(record) == RECEIPT, "board receipt")
        receipt = json.loads(record)
        names = archives.check(receipt, "matched-board")["files"]
        actual = {
            "audit/fpga-matched/" + panel + "/" + f.name: digest(f.read_bytes())
            for panel in matched.SIDES
            for f in (HERE / "linux-x64" / panel).iterdir()
            if f.is_file()
        }
        require(len(actual) == 10 and names == actual, "different public image")
        if raw or fetch:
            archives.raw(receipt, "matched-board", fetch)
    results = {}
    for host in PINS:
        for panel in matched.SIDES:
            h, frames = source(host, panel)
            require(h not in results, "same binary for different build")
            results[h] = frames
            print(host, panel, h, len(frames.splitlines()), "packets")
    require(len(set(results.values())) == 1, "assignments disagree")
    return results


def parse(line):
    def unique(items):
        d = dict(items)
        require(len(d) == len(items), "duplicate JSON property")
        return d

    return json.loads(line, object_pairs_hook=unique)


def replay(path, host, panel):
    h, _ = source(host, panel)
    lines = path.read_text().splitlines()
    samples = matched.corpus(panel)
    require(len(lines) == len(samples), "expected one complete run")
    device = None
    for i, ((mode, v), line) in enumerate(zip(samples, lines, strict=True)):
        r = parse(line)
        require(
            set(r)
            == {
                "evidence",
                "panel",
                "image_sha256",
                "device_id",
                "request_hex",
                "reply_hex",
            }
            and r["evidence"] == CLASS
            and r["panel"] == panel
            and h == r["image_sha256"]
            and re.fullmatch("[a-zA-Z0-9_-]{1,40}", r["device_id"])
            and re.fullmatch("[a-f0-9]{16}", r["request_hex"])
            and re.fullmatch("[a-f0-9]{48}", r["reply_hex"]),
            "unexpected evidence or format",
        )
        if device is None:
            device = r["device_id"]
        require(device == r["device_id"], "mixed devices")
        validate(
            i, mode, v, bytes.fromhex(r["request_hex"]), bytes.fromhex(r["reply_hex"])
        )
    return {
        "verified_replies": len(lines),
        "authenticated": False,
        "physical_timing": False,
        "origin": "operator declaration",
    }


def collect(port, path, host, panel, device_id):
    require(re.fullmatch("[a-zA-Z0-9_-]{1,40}", device_id), "device pseudonym")
    h, _ = source(host, panel)
    with path.open("x") as log, DEMO.uart(port) as fd:
        for i, (mode, v) in enumerate(matched.corpus(panel)):
            request = DEMO.framed(bytes([211, i, mode, *v]))
            response = DEMO.transact(fd, request)
            log.write(
                json.dumps(
                    {
                        "evidence": CLASS,
                        "image_sha256": h,
                        "device_id": device_id,
                        "panel": panel,
                        "request_hex": request.hex(),
                        "reply_hex": response.hex(),
                    },
                    sort_keys=True,
                )
                + "\n"
            )
            log.flush()
            validate(i, mode, v, request, response)
    return replay(path, host, panel)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--panel", choices=matched.SIDES)
    p.add_argument("--host", choices=PINS)
    p.add_argument("--raw", action="store_true")
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--device")
    p.add_argument("--output", type=Path)
    g = p.add_mutually_exclusive_group()
    g.add_argument("--replay", type=Path)
    g.add_argument("--port")
    a = p.parse_args()
    if a.port or a.replay:
        require(a.host and a.panel, "archived build and panel required")
        if a.port:
            require(a.device and a.output, "new output and pseudonym required")
            print(collect(a.port, a.output, a.host, a.panel, a.device))
        else:
            print(replay(a.replay, a.host, a.panel))
    else:
        report(a.raw, a.fetch)
