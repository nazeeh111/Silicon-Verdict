"""Replay the two one-bit implementations, or audit a declared serial capture."""
import argparse
import contextlib
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

import probe

MAC = Path("data/probe-macos")
HOSTS = {
    probe.SNAP: ("linux-x64", "895a0c53b3f26a1150ef12ee88eb337eb188af310ce3aee271d572e795274c26"),
    MAC: ("darwin-arm64", "ff917a615f87f9b1e422d8d4d531a731ab512b44512d61cf2bfe446a339af1fc"),
}


def require(condition, why):
    if not condition:
        raise ValueError(why)


def verify():
    """The bitstreams are allowed to differ. The ordered pin-level oracle is common."""
    records = []
    for path, (host, digest) in HOSTS.items():
        item = probe.check(path)
        require(item["tools"]["suite"] == f"oss-cad-suite-{host}-20261025"
                and item["artifacts"][probe.IMAGE] == digest, "incorrect image or host")
        records.append(item)
    a, b = records
    for name in ("schema", "seed", "source_sha256", "rtl_sha256", "synchronizers", "uart_frames"):
        require(a[name] == b[name], "implementation mismatch " + name)
    for name in ("clock", "logic_cells", "pins", "target_mhz"):
        require(a["pins"][name] == b["pins"][name], "board mismatch " + name)
    require((MAC / "frames.jsonl").read_bytes() == (probe.SNAP / "frames.jsonl").read_bytes(),
            "different decoded replies")
    return a["artifacts"][probe.IMAGE]


def unique(pairs):
    require(len(pairs) == len(dict(pairs)), "duplicate key")
    return dict(pairs)


def declared(raw, device):
    """probe.record binds the declared serial log to the published Linux binary."""
    require(re.fullmatch(r"[A-Za-z0-9_-]{1,40}", device), "supply a board pseudonym")
    require(raw.endswith(b"\n") and len(raw) <= 16384, "truncated or oversized log")
    lines = raw[:-1].split(b"\n")
    require(len(lines) == len(probe.corpus()), "missing or extra transactions")
    for tag, ((mode, values), line) in enumerate(zip(probe.corpus(), lines)):
        row = json.loads(line.decode("utf-8"), object_pairs_hook=unique)
        wanted = {
            "evidence": "declared_fpga_serial",
            "image_sha256": HOSTS[probe.SNAP][1],
            "device_id": device,
            "request_hex": probe.packet(tag, mode, values).hex(),
            "reply_hex": probe.oracle(tag, mode, values).hex(),
        }
        require(row == wanted, f"incorrect identity, request or reply at transaction {tag}")
    return dict(schema="sv-probe-log-audit-v1", evidence="declared_fpga_serial",
                device_id=device, image_sha256=HOSTS[probe.SNAP][1],
                raw_sha256=sha256(raw).hexdigest(), checked_frames=len(lines),
                board_authenticated=False, timing_measurement=False)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--log", type=Path)
    p.add_argument("--device")
    args = p.parse_args()
    if bool(args.log) != bool(args.device):
        p.error("use --log and --device together")
    with contextlib.redirect_stdout(sys.stderr):
        verify()
    if args.log:
        require(not args.log.is_symlink() and args.log.is_file(), "use an original regular file")
        with args.log.open("rb") as f:
            result = declared(f.read(16385), args.device)
    else:
        result = dict(evidence="fpga_simulation", checked_frames=len(probe.corpus()),
                      hosts=2, board_authenticated=False, timing_measurement=False)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
