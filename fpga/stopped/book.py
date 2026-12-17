"""Regenerate the offline pulse demonstration from the authenticated pin responses."""

import argparse
import json
from pathlib import Path

from manufacturing.records import digest, require

from . import audit, driver
from . import protocol as p

PATH = Path(__file__).resolve().parents[2] / "docs/burst/records.js"


def view():
    layouts = {}
    for name in p.MODES:
        source = audit.ROOT / name
        image = driver.image(name)
        book = json.loads((source / "stopped-board.json").read_bytes())["manifest"]
        require(book["head_sha"] == audit.PROGRAM, "wrong version")
        raw = (source / "uart.json").read_bytes()
        require(
            digest(raw) == book["files"][f"audit/stopped/{name}/uart.json"],
            "different pin evidence",
        )
        audit.verify_pins(raw, name)
        roles = p.fw.POSITIONS[name]
        frames = iter(json.loads(raw)["decoded"])
        trials = {}
        for uid, tx in p.trials(name, "pins"):
            seq = [{"name": "Reset"}, {"name": "Preload"}]
            a, q, n, mask, slot, value = p.fw.decode(name, tx)
            if slot != 255:
                seq.append({"name": "Override"})
            seq.extend([{"name": "Clear counter"}, {"name": "Sample"}])
            for row, (command, state) in zip(seq, p.expected(name, tx), strict=True):
                arm, seal = next(frames), next(frames)
                require(seal[1][24:56] == state.hex(), "different expected state")
                row.update(arm=arm, seal=seal, command=command.op, count=command.count)
            trials[uid] = {
                "a": a,
                "start": q,
                "slot": slot,
                "value": value,
                "mask": mask,
                "edges": n,
                "steps": seq,
            }
        require(next(frames, None) is None, "extra frames")
        layouts[name] = {
            "image": image,
            "roles": roles,
            "run": book["html_url"],
            "trials": trials,
            "uart_sha256": digest(raw),
        }
    return {
        "version": audit.PROGRAM,
        "evidence": "decoded_image_simulation",
        "physical": False,
        "layouts": layouts,
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    args = cli.parse_args()
    content = (
        "globalThis.BurstBook = "
        + json.dumps(view(), sort_keys=True, separators=(",", ":"))
        + ";\n"
    )
    if args.write:
        PATH.parent.mkdir(exist_ok=True, parents=True)
        PATH.write_bytes(content.encode())
    require(PATH.read_bytes() == content.encode(), "stale demonstration")
    print(
        "Checked both layouts, 36 command replies and 288 stopped bytes",
        digest(content.encode()),
    )


if __name__ == "__main__":
    main()
