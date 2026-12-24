"""Exercise one exact Linux reroute in simulation on any supported host.

The recorded image is decoded again before any sweep. All results are
digital and no device interface is available.
"""

import argparse
from pathlib import Path

from ....check import MODES, formatted, need, sha
from . import acquire, columns, formal, hosts, model, record, score, synthesis

ROOT = synthesis.HERE / "linux"
CAPTURES = {
    "four": "668a6c42e355a6db5d6ae8d6eaec68cb9af9b236664e1ef2e996b2b612cd0cb8",
    "exchange4": "78dfac7743116eab42f237ff74cf4930325f88d3fb2edde814f71b8aa56c2c3d",
}
FIRST = "b1f292178da6c1c8b114aecf83968ba598b5ba02"


def prepare(mode, work):
    design = work / "mapping"
    blob = (work / "observed.tar.gz").read_bytes()
    raw = record.read(blob, observations=True)
    hosts.validate(mode, raw)
    need(
        all(
            (design / k).read_bytes() == v for k, v in raw.items() if k != "route.json"
        ),
        "unpacked observation",
    )
    need(
        record.safe_route((design / "route.json").read_bytes()) == raw["route.json"],
        "routing report",
    )
    observed = model.Trial(mode, design, origin="linux")
    need(observed.verify()["byte_updates"] == 17825792, "byte count")
    replay = work / "decode"
    replay.mkdir()
    (replay / "home").mkdir()
    for key in ("image.bin", "burst.pcf", "mapped-record.json"):
        synthesis.put(replay, key, raw[key])
    image, logic = synthesis.decode(replay)
    need(image == raw["image.bin"] and logic == observed.source, "second decoding")
    return observed


def run(mode, work, *, captured=False):
    if captured:
        need(
            sha((work / "observed.tar.gz").read_bytes()) == CAPTURES[mode],
            "wrong historical capture",
        )
    trial = prepare(mode, work)
    design = work / "mapping"
    formal.exercise(mode, design, work / "formal", origin="linux")
    capture = work / "capture"
    made = acquire.run(trial, capture)
    need(made == acquire.verify(trial, capture), "acquisition")
    table = work / "tables"
    doc = columns.gather(mode, design, capture, table, origin="linux")
    synthesis.put(table, "readback.json", formatted(doc))
    report = score.compute(mode, design, table, origin="linux")
    synthesis.put(table, "score.json", formatted(report))
    print(
        mode,
        len(trial.panel),
        "sites",
        doc["bytes"],
        "bytes",
        report["classes"],
        "classes",
        doc["responses_sha256"],
        flush=True,
    )
    return doc


def publish(mode, work, dest):
    need(sha((work / "observed.tar.gz").read_bytes()) == CAPTURES[mode], "registration")
    doc = record.stage(
        mode, work / "mapping", work / "formal", work / "tables", dest, origin="linux"
    )
    need(record.verify(mode, dest, origin="linux") == doc, "staged readback")
    return doc


def confirm(mode, work, evidence=None):
    dest = evidence or ROOT / mode
    reference = record.verify(mode, dest, origin="linux")
    data = record.read((dest / "experiment.tar.gz").read_bytes())
    captured = record.read((work / "observed.tar.gz").read_bytes(), observations=True)
    hosts.validate(mode, captured)
    need(
        all(captured[k] == data[k] for k in captured),
        "different Linux map or passive record",
    )
    trial = model.Trial(mode, work / "mapping", origin="linux")
    result = columns.verify(trial, dest, cap=work / "capture")
    need(
        formatted(result) == (dest / "readback.json").read_bytes()
        and (work / "tables/score.json").read_bytes()
        == (dest / "score.json").read_bytes(),
        "Linux replay",
    )
    return {
        "origin": "linux",
        "mode": mode,
        "image": reference["image"],
        "logic": reference["logic"],
        "raw": result["responses_sha256"],
        "bytes": result["bytes"],
        "physical": False,
        "approved": False,
        "decision": "HOLD",
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode", choices=MODES)
    ap.add_argument("work", type=Path)
    ap.add_argument(
        "--action", choices=("historical", "repeat", "stage", "compare"), required=True
    )
    ap.add_argument("--evidence", type=Path)
    args = ap.parse_args()
    if args.action in ("historical", "repeat"):
        run(args.mode, args.work, captured=args.action == "historical")
    if args.action == "stage":
        need(args.evidence is not None, "choose a fresh output")
        publish(args.mode, args.work, args.evidence)
    if args.action != "historical":
        outcome = confirm(args.mode, args.work, args.evidence)
        synthesis.put(
            args.work, "verified-" + args.action + ".json", formatted(outcome)
        )
        print(formatted(outcome).decode("ascii"), flush=True)
