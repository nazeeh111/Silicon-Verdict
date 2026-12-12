"""Replay both board implementations or a declared, operator-provided serial trace."""

import argparse
import contextlib
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

import accumulator as unit

MAC = Path("data/accumulator-macos")
IMAGES = {
    "linux-x64": "126f12b036d942db67bf81e74838c7c2787ccab1bba02413a5ddb0df9a672ee2",
    "darwin-arm64": "1efcda5af60d11f9ced72558919268c0ddd1ee2c7e451e4efbef68fd2ccef6ac",
}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def crc_zero(frame):
    # Divide the entire request or response, CRC included, by x^8+x^2+x+1.
    r = int.from_bytes(frame, "big")
    while r.bit_length() > 8:
        r ^= 0x107 << (r.bit_length() - 9)
    return r == 0


def independently_check(item, tag, mode, vector):
    tx = bytes.fromhex(item["request_hex"])
    rx = bytes.fromhex(item["reply_hex"])
    require(
        len(rx) == 24
        and len(tx) == 8
        and tx[:-1] == bytes([211, tag, mode, *vector])
        and rx[:7] == bytes([92, *tx[1:7]])
        and crc_zero(rx)
        and crc_zero(tx),
        "serial framing",
    )
    a, b, c, d = vector
    pages = [b if i + 32 != mode else d for i in range(15)]
    offsets = {19: [], 20: [a], 21: [c], 22: [a, c], 23: [a]}.get(mode, [c])
    for value in offsets:
        for lane, old in enumerate(pages):
            if lane == 0:
                result = value
            elif lane in (1, 14):
                result = value ^ old
            elif lane < 8:
                result = old + value
            else:
                result = old + (old << 2) + value + (value << 1)
            pages[lane] = result % 256
    status = 160 + (8 if mode == 23 else 0) + (1 << len(offsets)) - 1
    require(list(rx[7:23]) == pages + [status], "invalid state or readback")


def unique(pairs):
    require(len(dict(pairs)) == len(pairs), "duplicate field")
    return dict(pairs)


def audit_frames(raw, device=None):
    require(raw.endswith(b"\n") and len(raw) <= 16384, "incomplete or oversized trace")
    if device is not None:
        require(re.fullmatch(r"[A-Za-z0-9_-]{1,40}", device), "board pseudonym")
    rows = raw[:-1].split(b"\n")
    require(len(rows) == len(unit.corpus()) == 26, "incorrect coverage")
    for tag, ((mode, v), line) in enumerate(zip(unit.corpus(), rows, strict=True)):
        doc = json.loads(line.decode(), object_pairs_hook=unique)
        expected = (
            {"evidence": "fpga_simulation"}
            if device is None
            else dict(
                device_id=device,
                image_sha256=IMAGES["linux-x64"],
                evidence="declared_fpga_serial",
            )
        )
        require(
            type(doc) is dict
            and set(doc) == set(expected) | {"request_hex", "reply_hex"}
            and all(doc[k] == v for k, v in expected.items())
            and all(
                type(doc[k]) is str and re.fullmatch("[a-f0-9]+", doc[k])
                for k in ("request_hex", "reply_hex")
            ),
            "identity or format",
        )
        independently_check(doc, tag, mode, v)
    return dict(
        raw_sha256=sha256(raw).hexdigest(),
        checked_frames=len(rows),
        evidence=expected["evidence"],
        board_authenticated=False,
        timing_measurement=False,
    )


def verify():
    captured = []
    for folder, host in ((unit.SNAP, "linux-x64"), (MAC, "darwin-arm64")):
        doc = unit.check(folder)
        require(
            doc["tools"]["suite"] == f"oss-cad-suite-{host}-20261025"
            and doc["artifacts"][unit.IMAGE] == IMAGES[host],
            "host or digest",
        )
        captured.append(doc)
    first, second = captured
    require(
        all(
            first[k] == second[k]
            for k in ("source_sha256", "seed", "rtl_sha256", "synchronizers")
        ),
        "different board design",
    )
    require(
        all(
            first["pins"][k] == second["pins"][k]
            for k in ("clock", "logic_cells", "pins", "target_mhz")
        ),
        "board implementation changed",
    )
    linux = (unit.SNAP / "frames.jsonl").read_bytes()
    require(linux == (MAC / "frames.jsonl").read_bytes(), "different host captures")
    receipt = json.loads((unit.SNAP / "manifest.json").read_bytes())
    require(
        receipt["conclusion"] == "success"
        and receipt["html_url"].endswith("/49024051069")
        and receipt["files"]
        == {
            "audit/fpga-accumulator/" + key: unit.digest(unit.SNAP / key)
            for key in (*unit.FILES, "summary.json")
        },
        "Linux project receipt",
    )
    return audit_frames(linux)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--log", type=Path)
    p.add_argument("--device")
    a = p.parse_args()
    if bool(a.log) != bool(a.device):
        p.error("use --log and --device together")
    with contextlib.redirect_stdout(sys.stderr):
        report = verify()
    if a.log:
        require(a.log.is_file() and not a.log.is_symlink(), "original, regular trace")
        with a.log.open("rb") as stream:
            report = audit_frames(stream.read(16385), a.device)
        report.update(image_sha256=IMAGES["linux-x64"], device_id=a.device)
    print(json.dumps(report, sort_keys=True))
