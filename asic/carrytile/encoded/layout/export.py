"""Regenerate isolated macro review kits. There is no remote command or submission step."""

import argparse
import json
from pathlib import Path

from manufacturing.records import digest, require

from . import delivery as d
from . import inventory, stage


def contents(mode, folder=d.BASE):
    stage.split(mode)
    path = folder / mode
    record = (path / "delivery.json").read_bytes()
    packet = (path / "delivery.tar.xz").read_bytes()
    lock = json.loads(inventory.LOCK.read_bytes())
    row = lock["rows"][mode]
    require(
        digest(packet) == row["archive"]
        and digest(record) == row["receipt"]
        and row["run"] == inventory.RUNS[mode],
        "wrong packet or receipt",
    )
    docs = json.loads(record)
    require(
        docs["decision"] == "HOLD"
        and docs["approved"]
        is docs["physical"]
        is docs["qualified_for_hardware"]
        is False,
        "macro scope",
    )
    inputs = d.recover(packet)
    require(
        inventory.match(mode, docs, packet, inputs) == row,
        "source or selected data changed",
    )
    files = stage.files(mode)
    for key in d.SUBMISSION:
        files["tt_submission/" + key] = inputs["submission/" + key]
    for name, value in inputs.items():
        if name not in d.SOURCE and not name.startswith("submission/"):
            files["evidence/" + name] = value
    files["evidence/delivery.json"] = record
    files["evidence/registration.json"] = stage.LOCK.read_bytes()
    files["evidence/frozen-forecast.json"] = stage.HERE.joinpath(
        "forecast.json"
    ).read_bytes()
    files["HOLD.md"] = (
        f"# HOLD for {mode} — isolated research macro\n\n"
        f"Original public build {docs['run']}. GDS SHA-256 is {row['gds']}.\n\n"
        "Use this folder for independent review. This top name is shared by six separate builds. "
        "Do not merge or upload the folders. No integrated carrier, final density, power, package, "
        "clock transfer, measurement or submission approval is established. "
        "Netgen treats standard cells as black boxes. Macro precheck is limited to the archived decks. "
        "The original action ZIP included unrelated repository pages. This selection preserves the entire "
        "tt_submission directory byte for byte and adds the matched testbench and proof records.\n"
    ).encode()
    files["SHA256SUMS"] = "".join(
        f"{digest(value)}  {key}\n" for key, value in sorted(files.items())
    ).encode("ascii")
    return files


def issue(mode, target, folder=d.BASE):
    files = contents(mode, folder)
    require(
        target.resolve() == target.absolute() and not target.is_symlink(),
        "use a new real folder",
    )
    target.mkdir(parents=True, exist_ok=False)
    for name, body in files.items():
        dest = target / name
        require(
            dest.absolute() == dest.resolve() and target in dest.parents,
            "unexpected path",
        )
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("xb") as stream:
            stream.write(body)
    actual = {
        str(p.relative_to(target)): p.read_bytes()
        for p in target.rglob("*")
        if p.is_file()
    }
    require(actual == files, "incomplete export")
    return len(files), digest(actual["tt_submission/" + d.TOP + ".gds"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=stage.MODES)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    print(args.mode, *issue(args.mode, args.out), "isolated macro only, HOLD")
