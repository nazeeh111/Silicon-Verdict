"""Verify newly simulated storage and serial data before publishing receipts."""

import argparse
import base64
import json
import zlib
from pathlib import Path

from . import comparison, sequential, storage, transport
from .check import MODES, need, sha


def logic(mode, simulations, controls):
    cols, plans, _ = storage.open_store()
    records = list(sequential.responses(mode, simulations))
    for row, blob in zip(plans[mode], records, strict=True):
        need(storage.expand(cols, row) == blob, "new Verilator response")
    for k, b in comparison.inputs(mode).items():
        need((controls / k).read_bytes() == b, "changed alternate input")
    for label in comparison.cases():
        log = (controls / (label + ".log")).read_bytes()
        text = b"".join(log.splitlines(keepends=True)[:63])
        need(
            text == (comparison.STORE / mode / (label + ".txt")).read_bytes(),
            "changed storage response",
        )
        comparison.observed(mode, label, text)
    return b"".join(records)


def wire(mode, folder):
    for k, b in transport.inputs(mode).items():
        need((folder / k).read_bytes() == b, "changed transport fixture")
    payload = []
    for j in range(43):
        data = transport.read((folder / f"trial-{j}.log").read_text())
        need(
            all(row["matches"] for row in transport.inspect(mode, j, data)),
            "prediction mismatch",
        )
        payload.append(data)
    return b"".join(payload)


def encode(data):
    need(len(data) == 50912, "wire archive length")
    text = base64.b64encode(zlib.compress(data, 9)).decode("ascii")
    return [text[k : k + 2700] for k in range(0, len(text), 2700)]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("step", choices=("logic", "wire"))
    cli.add_argument("mode", choices=MODES)
    cli.add_argument("folder", type=Path)
    args = cli.parse_args()
    mode = args.mode
    folder = args.folder / mode
    fragments = []
    if args.step == "logic":
        payload = logic(mode, folder / "logic", args.folder / "control" / mode)
    else:
        payload = wire(mode, folder / "wire")
        with (folder / "wire/serial.bin").open("xb") as f:
            f.write(payload)
        fragments = encode(payload)
    doc = {
        "mode": mode,
        "kind": args.step,
        "before": transport.BEFORE,
        "bytes": len(payload),
        "sha256": sha(payload),
        "parts": len(fragments),
        "physical": False,
        "approved": False,
        "decision": "HOLD",
    }
    print("::notice title=Shared circuit result::" + json.dumps(doc, sort_keys=True))
    for j, part in enumerate(fragments):
        row = {"part": j, "text": part, "mode": mode}
        print("::notice title=Serial logic bytes::" + json.dumps(row, sort_keys=True))


if __name__ == "__main__":
    main()
