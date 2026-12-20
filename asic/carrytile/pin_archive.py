"""Authenticate compressed assay records against the three public Linux runs."""

import argparse
import gzip
import json

from asic.carryjoint.trials import put
from asic.recurrence import archives
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, formatted, require

from . import assay, audit, packet_check, packets, stage

JOB = "feedback-tile-pins"
ROOT = audit.ROOT / "pins"
SOURCE = "484627a1e55f440491cafa93cf0914cc698da487"
PINS = {
    "carrytile": {
        "run": "50667235499",
        "commit": "a53dc6b36ed24dc2e563e6a2c6d21eedf034d178",
        "manifest_sha256": "96e70a1afdf1d97fa166e21f7c512c77cda027051b75817f0d1c6339a74824c1",
    },
    "carryrace": {
        "run": "50667250733",
        "commit": "32501ac4d5b66952bcc38a1ac5dc843f043976d5",
        "manifest_sha256": "d2c3c7ff2e227ec48b773a064a0ac36547ae9d05adbc724163489eb6ee059189",
    },
    "carrybase": {
        "run": "50667263279",
        "commit": "ffa1c15d5047415b7797a9f80897d58cb380c0e5",
        "manifest_sha256": "527fae641509e816fb306df7bfce4e44a98bf440b87603705b3424b11900cb50",
    },
}


def read(group, *, capture=False, fetch=False, raw=False):
    loc = ROOT / group
    meta = loc / "manifest.json"
    names = [
        mode + tail + ".json"
        for mode in audit.PAIRS[group]
        for tail in ["-banks", *("-" + c + "-support" for c in CORNERS)]
    ]
    pin = PINS[group]
    if capture:
        receipt, data = archives.seal(pin["run"], pin["commit"], JOB)
    else:
        receipt = json.loads(meta.read_bytes())
        data = archives.raw(receipt, JOB, fetch) if raw or fetch else {}
    info = archives.check(receipt, JOB)
    require(
        receipt["pin"] == pin
        and info["head_sha"] == SOURCE
        and digest(formatted(info)) == pin["manifest_sha256"]
        and set(info["files"]) == {audit.PREFIX + x for x in names},
        "unexpected assay run",
    )
    put(meta, formatted(receipt), capture)
    result = {}
    for name in names:
        path = loc / (name + ".gz")
        key = audit.PREFIX + name
        if capture and not path.exists():
            put(path, gzip.compress(data[key], compresslevel=9, mtime=0), True)
        doc = gzip.decompress(path.read_bytes())
        require(
            digest(doc) == info["files"][key] and (not data or doc == data[key]),
            "different pin evidence",
        )
        result[name] = json.loads(doc)
    return result


def verify(group, **opts):
    reports = read(group, **opts)
    tables, _ = audit.summaries(group)
    traced = json.loads((audit.ROOT / "timing" / group / "manifest.json").read_bytes())
    for mode in audit.PAIRS[group]:
        case, doc = packets.load(mode), audit.document(mode)
        packet_check.verify(case, tables[mode])
        cmd, expected = assay.pattern(case)
        gates = reports[mode + "-banks.json"]
        require(
            gates
            == {
                "schema": "sv-tile-banks-1",
                "mode": mode,
                "physical": False,
                "approved": False,
                "scheduled": packets.LOCK,
                "commands": digest(cmd),
                "test": digest((stage.HERE / "paired.sv").read_bytes()),
                "logic": digest(stage.rtl(mode).encode()),
                "routed": doc["net_sha256"],
                "replies": {"alias": expected, "routed": expected},
            },
            "different gate answers",
        )
        for c in CORNERS:
            stem = mode + "-" + c
            report = reports[stem + "-support.json"]
            require(
                report["schema"] == "sv-tile-support-1"
                and report["mode"] == mode
                and report["corner"] == c
                and report["physical"] is report["approved"] is False
                and report["order"] == list(packets.POLICIES)
                and report["net"] == doc["net_sha256"]
                and report["scheduled"] == packets.LOCK
                and report["trace"]
                == traced["manifest"]["files"][audit.PREFIX + stem + ".json"]
                and report["sdf"] == doc["sdf_sha256"][c]
                and set(report["signs"]) == {"rise", "fall"},
                "missing or unrelated measurement model",
            )
        print(
            mode,
            len(expected),
            "transactions,",
            19 * len(expected),
            "bytes per model",
            flush=True,
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    opt = cli.add_mutually_exclusive_group()
    opt.add_argument("--capture", action="store_true", help=argparse.SUPPRESS)
    opt.add_argument("--fetch", action="store_true")
    opt.add_argument("--raw", action="store_true")
    args = vars(cli.parse_args())
    for pair in audit.PAIRS:
        verify(pair, **args)
