"""Check the two studies against the observed pin streams and the six builds."""

import argparse
import json
import re
from functools import lru_cache
from pathlib import Path

from manufacturing.records import digest, formatted, require

from .. import checker as old
from .. import panel
from ..writes import archive as receipt
from ..writes import run
from . import carrier, reader
from . import simulation as sim

HERE = reader.ROOT
ROOT = HERE / "records"
RUN = 50689026242
REV = "c38ce56b7e884f781a96cbed73b0d931bd7869af"
JOBS = {"cells": 156411715696, "ideal": 156411715907, "routed": 156411715959}
HASHES = {
    "cells": {
        "strips": "357562e472c9ab498b9c4ef7e809248c494df3f181eda28bd43e0309e04329dc",
        "panel": "430cbafde628db9ec5cbab812f82c17f4290c95db23d5d6459b411fbddef8547",
    },
    "ideal": {
        "strips": "8593f97829ea34f41754a648c41b3eb294f28bf64b6fcf09f09a9c6c33692860",
        "panel": "3afca5a8a64f403a37e7a7a0cc0d133cbe36dd5d94213cf90fe558308b187d80",
    },
    "routed": {
        "strips": "7fe113887df29cd066666be6fe2575b1fe1a79c4684d36e65c6f2ae48f32365f",
        "panel": "b6bdd369b810e26310c44ee07bbec1f094cf9bd2122ed6560608e56c077ea159",
    },
}
NATIVE_STRIP = "cbbe0aec4f9ef866066fb71bd90e05c0dd42d26c166b7a47f94d269db360dc51"
STUDIES = ("panel", "strips")
PARTS = tuple((s, key) for s in STUDIES for key in run.OBSERVATIONS)


def public(cache=None):
    def get(label, route):
        return (
            json.loads((cache / (label + ".json")).read_bytes())
            if cache
            else old.read_api(route)
        )

    tasks = get("jobs", f"actions/runs/{RUN}/jobs")["jobs"]
    results = {}
    for kind, number in JOBS.items():
        (entry,) = [j for j in tasks if j["id"] == number]
        require(
            entry["status"] == "completed"
            and entry["conclusion"] == "success"
            and entry["run_id"] == RUN
            and entry["head_sha"] == REV
            and entry["name"] == f"expanded ({kind})"
            and entry["html_url"]
            == f"https://github.com/{old.REPO}/actions/runs/{RUN}/job/{number}",
            "incomplete or incorrect replay",
        )
        for label in (
            "Restore the expanded public shuttle configuration and verify the placer",
            "Replay the frozen address order on both carriers",
            "Contrast both experiments with the original carrier commands",
        ):
            (step,) = [s for s in entry["steps"] if s["name"] == label]
            require(step["conclusion"] == "success", "missing step")
        notes = get(str(number), f"check-runs/{number}/annotations")
        require(
            old.unpack(notes) == old.snapshot(old.ROOT / kind),
            "different source experiment",
        )
        blocks = receipt.unpack(notes, prefix="AddressReplay", members=PARTS)
        results[kind] = {
            s: {k: blocks[s, k] for k in run.OBSERVATIONS} for s in STUDIES
        }
    return results


@lru_cache(maxsize=2)
def sources(study):
    meta = (
        old.ROOT / "assembly.json" if study == "panel" else HERE / "strips.json"
    ).read_bytes()
    require(digest(meta) == sim.ASSEMBLIES[study], "assembly identity")
    if study == "panel":
        old.assembly(meta)
    else:
        doc = json.loads(meta)
        require(
            {tuple(p) for p in doc["cells"]} == carrier.project.strip_sites(),
            "wrong sites",
        )
        for name, row in zip(carrier.project.NAMES, doc["cases"], strict=True):
            record, source = carrier.strip_spec(name)
            require(
                row["netlist"] == record["net_sha256"]
                and row["source"] == source
                and row["methods"] == record["methods"],
                "different strips",
            )
    public = {
        "external/" + k: row["sha256"] for k, row in panel.s.snapshot()["files"].items()
    }
    program, _ = sim.forecast(study)
    return {
        **json.loads(meta)["files"],
        **public,
        "assembly.json": digest(meta),
        "shots.txt": digest(program),
        "adapter.v": sim.ADAPTERS[study],
        "observe.sv": digest(carrier.harness(study)),
    }


def validate(study, kind, files, historical=True):
    require(
        study in STUDIES and kind in JOBS and set(files) == set(run.OBSERVATIONS),
        "collection",
    )
    obj = json.loads(files["receipt.json"])
    image = obj["image"]
    require(
        set(image)
        == {"compiled_bytes", "compiled_sha256", "compiler_version", "drivers"}
        and image["compiler_version"] == old.VERSION
        and type(image["compiled_bytes"]) is int
        and image["compiled_bytes"] > 0
        and set(image["drivers"]) == {"vvp", "iverilog"}
        and all(
            re.fullmatch("[0-9a-f]{64}", v)
            for v in [image["compiled_sha256"], *image["drivers"].values()]
        ),
        "executable",
    )
    native = {**old.NATIVE}
    if study == "strips":
        native["native-tt_user_module.v"] = NATIVE_STRIP
    if not historical and obj["templates"] == {}:
        native = {}
    modes = carrier.names(study)
    raw = {k: sources(study)[k] for k in run.inventory(kind, modes)}
    outputs = {k: digest(files[k]) for k in ("captures.bin", "run.log")}
    require(
        files["receipt.json"]
        == formatted(
            {
                "study": study,
                "model": kind,
                "freeze": sim.FORECAST,
                "prediction": sim.LOCK,
                "image": image,
                "templates": native,
                "inputs": raw,
                "compile": run.script(kind, modes),
                "execute": run.CALL,
                "compiler_log": digest(b""),
                "outputs": outputs,
                "decision": "HOLD",
                "submitted": False,
                "physical": False,
                "approved": False,
                "assigned": False,
            }
        ),
        "different run identity or data",
    )
    lines = files["run.log"].decode("ascii").splitlines()
    require(
        lines[:-1] == sim.lines(study)
        and lines[-1]
        == {
            "panel": "observe.sv:252: $finish called at 109380900000 (1ps)",
            "strips": "observe.sv:246: $finish called at 77674400000 (1ps)",
        }[study],
        "execution did not complete",
    )
    reader.inspect(study, files["captures.bin"])
    if historical:
        require(
            digest(files["receipt.json"]) == HASHES[kind][study],
            "not the registered build",
        )
    return image["compiled_sha256"]


def manifest(items):
    require(set(items) == set(JOBS), "missing model")
    images = set()
    table = {}
    for kind, parts in items.items():
        require(set(parts) == set(STUDIES), "missing carrier")
        table[kind] = {"job": JOBS[kind], "studies": {}}
        for study, files in parts.items():
            image = validate(study, kind, files)
            require(image not in images, "reused image")
            images.add(image)
            table[kind]["studies"][study] = {
                "image": image,
                "files": {f: digest(b) for f, b in files.items()},
            }
    for s in STUDIES:
        for filename in ("captures.bin", "run.log"):
            require(
                len({p[s][filename] for p in items.values()}) == 1, "models disagree"
            )
    return formatted(
        {
            "run": RUN,
            "revision": REV,
            "version": 1,
            "selection": reader.PIN,
            "records": table,
            "total_bytes": sum(
                len(items[k][s]["captures.bin"]) for k in JOBS for s in STUDIES
            ),
            "decision": "HOLD",
            "approved": False,
            "physical": False,
            "assigned": False,
        }
    )


def publish(raw, root=ROOT):
    index = manifest(raw)
    root.mkdir(exist_ok=False)
    for k, group in raw.items():
        for s, files in group.items():
            (root / k / s).mkdir(parents=True)
            for f, b in files.items():
                (root / k / s / f).write_bytes(b)
    (root / "index.json").write_bytes(index)


def offline(root=ROOT):
    old.inventory(root, [*JOBS, "index.json"])
    table = {}
    for model in JOBS:
        old.inventory(root / model, STUDIES)
        table[model] = {}
        for shape in STUDIES:
            folder = root / model / shape
            old.inventory(folder, run.OBSERVATIONS)
            table[model][shape] = receipt.snapshot(folder)
    require((root / "index.json").read_bytes() == manifest(table), "archive index")
    return table


def compare(kind, base, observations):
    for study in STUDIES:
        folder = base / study
        files = receipt.snapshot(folder)
        validate(study, kind, files, False)
        r = json.loads(files["receipt.json"])
        require(
            r["image"] == run.build_id(folder)
            and r["inputs"] == run.source_hashes(kind, folder, carrier.names(study))
            and not (folder / "compile.log").read_bytes(),
            "image or sources changed",
        )
        for key in ("run.log", "captures.bin"):
            require(files[key] == observations[kind][study][key], "changed outputs")
        print(kind, study, "all bytes and logs match", r["image"]["compiled_sha256"])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--cache", type=Path)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--record", action="store_true")
    cli.add_argument(
        "--compare",
        nargs=2,
        metavar=("MODEL", "DIRECTORY"),
        action="append",
        default=[],
    )
    args = cli.parse_args()
    require(not (args.fetch and args.cache), "choose one data source")
    raw = public(args.cache) if args.fetch or args.cache else None
    if args.record:
        require(raw is not None, "public notices required")
        publish(raw)
    saved = offline()
    if raw is not None:
        require(saved == raw, "different public notices")
        print("All original jobs and notices verified")
    for model, folder in args.compare:
        require(model in JOBS, "unknown model")
        compare(model, Path(folder), saved)
    print("6 images and 168,768 recorded simulation bytes verified. HOLD")


if __name__ == "__main__":
    main()
