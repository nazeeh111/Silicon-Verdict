"""Write an isolated, review-only manufacturing folder from one registered packet."""

import argparse
from pathlib import Path

from manufacturing.records import digest, require

from . import delivery as d
from . import forecast, stage


def files(mode):
    d.verify()
    doc, net, _, spef = d.package(mode)
    members, _, _ = d.capture(mode)
    payload = stage.files(mode)
    for name, raw in members.items():
        if name.startswith("submission/"):
            key = "tt_submission/" + name.removeprefix("submission/")
        elif name in d.base.SOURCE:
            require(payload[name] == raw, "layout source drift")
            continue
        else:
            key = "evidence/" + name
        require(digest(raw) == doc["files"][name] and key not in payload, "membership")
        payload[key] = raw
    require(
        digest(members[d.GDS]) == doc["gds_sha256"]
        and spef == members[d.SPEF]
        and net == members[d.NET]
        and set(d.base.SUBMISSION)
        == {
            k.removeprefix("tt_submission/")
            for k in payload
            if k.startswith("tt_submission/")
        },
        "isolated release",
    )
    payload["evidence/delivery.json"] = (d.STORE / mode / "delivery.json").read_bytes()
    payload["evidence/capture.json"] = (d.STORE / mode / "capture.json").read_bytes()
    for p in (forecast.PLAN, forecast.LOCK, stage.LOCK, d.INDEX):
        payload["evidence/" + p.name] = p.read_bytes()
    payload["HOLD.md"] = (
        f"# {mode} remains on hold for manufacturing\n\n"
        f"Isolated one-tile macro from {doc['run']}. The top name and F interface are shared by multiple layouts. "
        f"The bypass taps stage {stage.split(mode)[1]} directly. The arithmetic input uses stage 112 via its buffer. "
        "A logical readback cannot identify this physical difference. Do not combine the alternatives under a common top name.\n\n"
        "The checks cover the original unfilled stand-alone macro. Netgen used black-box cells. "
        "Review the recorded routing and power warnings, process-specific density, fill, carrier integration, "
        "electrical and timing requirements before seeking separate human approval. "
        "No measured data, booking or submission is included.\n"
    ).encode("ascii")
    payload["SHA256SUMS"] = "".join(
        digest(v) + "  " + k + "\n" for k, v in sorted(payload.items())
    ).encode("ascii")
    return payload


def export(mode, destination):
    require(
        not destination.exists() and destination.resolve() == destination.absolute(),
        "fresh folder required",
    )
    payload = files(mode)
    destination.mkdir(exist_ok=False, parents=True)
    for name, value in payload.items():
        target = destination / name
        require(
            destination in target.parents and ".." not in target.parts, "member path"
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as out:
            out.write(value)
    require(
        {
            str(p.relative_to(destination)): digest(p.read_bytes())
            for p in destination.rglob("*")
            if p.is_file()
        }
        == {k: digest(b) for k, b in payload.items()},
        "export readback",
    )
    print(mode, len(payload), "verified files, HOLD", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=d.RUNS)
    cli.add_argument("--out", required=True, type=Path)
    args = cli.parse_args()
    export(args.mode, args.out)
