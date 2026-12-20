"""Recover the original single-tile build inputs, reports and gated review kit."""

import argparse
import json
from pathlib import Path

from asic.carryjoint.placement import locate
from asic.carryline.stage import UPSTREAM
from asic.carryspan.delivery import isolated
from characterization.library import verify
from manufacturing.records import formatted, tree

from . import stage
from .logic import LOCK
from .stage import HERE, TOP, digest, require

SOURCE = "52b5689c1a8fda0a30b42404eca31cf15885f1e5"
PINS = {
    "carrytile": {
        "mode": "carrytile",
        "run": "50653741708",
        "revision": "52b5689c1a8fda0a30b42404eca31cf15885f1e5",
        "kit_tree": "977c23b0d7946c03813f733abd779e574ca3fe82",
        "evidence": "39b2e95917b3b2516a6cfe566eaf8b42a5aef7c1",
        "manifest_sha256": "141d6185293e2b7a61641fd2f98585a5f46e3038eef3431c34238f554362ba28",
    },
    "carryfliptile": {
        "mode": "carryfliptile",
        "run": "50653750178",
        "revision": "52b5689c1a8fda0a30b42404eca31cf15885f1e5",
        "kit_tree": "a9921a8431deaed96e8084c133a598b720ca892f",
        "evidence": "6c6181150408c7bd4c210a44fd7c59efb50500ec",
        "manifest_sha256": "3e4b4e817707daac6d373e532ee345c22b78f5433c2673c568450ff8b2c674bb",
    },
    "carryrace": {
        "mode": "carryrace",
        "run": "50653758263",
        "revision": "52b5689c1a8fda0a30b42404eca31cf15885f1e5",
        "kit_tree": "d7e72ece68d6c0acff0267a6e1f59a734e05aecd",
        "evidence": "ed80e204f7351b3dcacf7adac58ca9b2ab1ac596",
        "manifest_sha256": "25c369052aa6892f4015ed2fdc07f80d5827516d2f675f7a218f2b87333269f9",
    },
    "carryfliprace": {
        "mode": "carryfliprace",
        "run": "50653766008",
        "revision": "52b5689c1a8fda0a30b42404eca31cf15885f1e5",
        "kit_tree": "8a46067218e4d8e4f54de70b89f3694f4a2ca50e",
        "evidence": "4932c188ae723bf52ce4b268fec55febd9703248",
        "manifest_sha256": "765105335ea722c2428ab111193ceb1909751bcffbc236ed14b3ceba0b11c782",
    },
    "carrybase": {
        "mode": "carrybase",
        "run": "50653773418",
        "revision": "52b5689c1a8fda0a30b42404eca31cf15885f1e5",
        "kit_tree": "33bf0d01ad17cc3e6a5d238a822d22b27af79f33",
        "evidence": "2cb5fd4602f3f089d091650abb4308ae08cd1aaf",
        "manifest_sha256": "a41bd3c2ff7036d487d5a11679b73d2c6c11822c3daab7a08544b5b5b7df86c3",
    },
    "carryflipbase": {
        "mode": "carryflipbase",
        "run": "50653782478",
        "revision": "52b5689c1a8fda0a30b42404eca31cf15885f1e5",
        "kit_tree": "e534d358fb8f9d8e2b2ef2a688b64deb01eb4224",
        "evidence": "3a00e8cf4537f03dd17fc845360a4ae331da95a0",
        "manifest_sha256": "bd2bf0bfd8ace2b3286ddbe381486378e6f83ae27afec60ce1360fa3bbac82d4",
    },
}
RUNS = {mode: v["run"] for mode, v in PINS.items()}
RECORDS = HERE / "records"


def verify_pin(mode, pin):
    require(
        pin == PINS[mode] and pin["mode"] == mode and pin["revision"] == SOURCE,
        "archive identity",
    )


def inspect(mode, fetch=False):
    from .proof import prove

    pin = PINS[mode]
    verify_pin(mode, pin)
    batch, files = isolated(mode, pin, fetch, stage, LOCK, prove)
    report, net, *_ = batch
    report["mode"] = mode
    report["applied_max_fanout"] = 10
    report["placement"] = locate(
        files["final/def/" + TOP + ".def"], net, report["registers"], report["methods"]
    )
    return batch


def read(mode, fetch=False):
    batch = inspect(mode, fetch)
    require(
        formatted(batch[0]) == (RECORDS / (mode + ".json")).read_bytes(),
        "changed delivery",
    )
    return batch


def gates(mode, fetch=False):
    """Take just the netlist for clients that immediately prove its semantics."""
    doc = json.loads((RECORDS / (mode + ".json")).read_bytes())
    pin = doc["pin"]
    verify_pin(mode, pin)
    data = tree(pin["evidence"], fetch)
    raw = data["manifest.json"]
    name = "submission/" + TOP + ".v"
    blob = data[name]
    require(
        digest(raw) == pin["manifest_sha256"]
        and digest(blob) == json.loads(raw)["files"][name] == doc["net_sha256"],
        "gate identity",
    )
    return blob


def bind():
    outputs = {}
    for mode in RUNS:
        doc, *_ = inspect(mode)
        print(
            mode,
            doc["gds_sha256"],
            doc["registers"]["repair_delays"],
            doc["cell_utilization"],
            doc["hold_slack_ns"],
            flush=True,
        )
        outputs[mode] = formatted(doc)
    RECORDS.mkdir(exist_ok=True)
    for mode, body in outputs.items():
        path = RECORDS / (mode + ".json")
        if not path.exists():
            with path.open("xb") as f:
                f.write(body)
        require(path.read_bytes() == body, "routed evidence changed")


def extract(mode, folder, fetch=False):
    info = json.loads((RECORDS / (mode + ".json")).read_bytes())
    verify_pin(mode, info["pin"])
    project = stage.files(mode)
    require(digest(stage.manifest()) == LOCK, "changed sources")
    blob = tree(info["pin"]["kit_tree"], fetch)["tt_submission.zip"]
    require(digest(blob) == info["kit_sha256"], "archive identity")
    folder.mkdir(exist_ok=False, parents=True)
    with (folder / "tt_submission.zip").open("xb") as out:
        out.write(blob)
    for name, value in project.items():
        path = folder / "project" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as out:
            out.write(value.encode())
    (folder / "TRACE-LICENSE").write_bytes((UPSTREAM / "upstream/LICENSE").read_bytes())
    (folder / "review.json").write_bytes(formatted(info))
    print("HOLD", mode, "review material only", digest(blob))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group()
    action.add_argument("--bind", action="store_true", help=argparse.SUPPRESS)
    action.add_argument(
        "--extract", type=Path, help="restore source and review kits to a new folder"
    )
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--mode", choices=tuple(RUNS))
    args = cli.parse_args()
    verify(args.fetch)
    if args.bind:
        bind()
        raise SystemExit(0)
    if args.extract:
        require(not args.extract.exists(), "directory already exists")
    selected = [args.mode] if args.mode else list(RUNS)
    require(selected, "no verified layouts")
    for name in selected:
        doc, *_ = read(name, args.fetch)
        if args.extract:
            extract(name, args.extract / name, args.fetch)
        print("Checked", name, doc["gate_result"], doc["decision"])
