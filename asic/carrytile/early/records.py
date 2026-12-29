"""Open the signed timing archive and validate the 12 per-corner tables."""

import argparse
import io
import json
import tempfile
import zipfile
import zlib
from pathlib import Path

from manufacturing.records import digest, formatted, require

from ..bypass.design import write
from ..encoded.layout import collect
from . import delivery, stage, timing

HERE = stage.HERE / "analysis"
SOURCE = "3e4857a7a5f5bcd5fc57de0be302c454c52f73bb"
RUN = 52505261692
ARTIFACT = 18138656524
SIZE = 5439285
ZIP = "b961bfb30c5374b2ab71af2bdca971f6fd52562030aff8fef4c6eeaecdb547b6"
RAW = "direct-timing.zip"
TABLE = "periods.json.z"
INDEX = "periods.json"


def validate_zip(raw):
    require(len(raw) == SIZE and digest(raw) == ZIP, "different timing ZIP")
    files = {
        f"ui/direct-timing/{mode}-{t}.{ext}"
        for mode, t in timing.KEYS
        for ext in ("json", "xz")
    }
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        require(
            len(z.namelist()) == len(files) and set(z.namelist()) == files,
            "archive inventory",
        )
        require(
            all(
                0 < item.file_size < 8_000_000
                and item.compress_type in (0, 8)
                and not item.flag_bits & 1
                for item in z.infolist()
            ),
            "oversize report",
        )
        require(z.testzip() is None, "incomplete ZIP")


def fetch(folder):
    if (folder / RAW).exists():
        validate_zip((folder / RAW).read_bytes())
        print("Existing reports match", ZIP, flush=True)
        return
    url = f"runs/{RUN}"
    note = json.loads(collect.api(url))
    require(
        note["head_sha"] == SOURCE
        and note["head_branch"] == "main"
        and note["path"] == ".github/workflows/reproduce.yml"
        and note["conclusion"] == "success"
        and note["event"] == "workflow_dispatch"
        and note["run_attempt"] == 1
        and note["repository"]["full_name"] == delivery.base.REPO,
        "timing job",
    )
    (record,) = json.loads(collect.api(url + "/artifacts"))["artifacts"]
    require(
        record["id"] == ARTIFACT
        and record["digest"] == "sha256:" + ZIP
        and record["size_in_bytes"] == SIZE
        and record["name"] == "audit-process-early-timing-" + SOURCE,
        "artifact",
    )
    raw = collect.api(f"artifacts/{ARTIFACT}/zip")
    validate_zip(raw)
    write(folder, {RAW: raw})
    validate_zip((folder / RAW).read_bytes())
    print("Bound original timing reports", RUN, len(raw), ZIP, flush=True)


def project(mode, corner, z):
    doc = json.loads((delivery.STORE / mode / "delivery.json").read_bytes())
    # Only two validated report members ever occupy the scratch folder.
    with tempfile.TemporaryDirectory(prefix="sv-pickoff-") as tmp:
        files = {}
        for ext in ("json", "xz"):
            name = f"{mode}-{corner}.{ext}"
            files[name] = z.read("ui/direct-timing/" + name)
        root = Path(tmp).resolve()
        write(root, files)
        replies = timing.check(mode, corner, doc, root)
    lanes, bypass, checks = timing.inspect(mode, doc, replies)
    paths = checks["mask_changes"]
    background = checks["unrestricted"]
    row = {
        "sums": [
            [
                [
                    [[lane[u][c, i, e] for i in range(32)] for e in range(2)]
                    for c in range(2)
                ]
                for u in range(2)
            ]
            for lane in lanes
        ],
        "bypass": [[list(bypass[m, c]) for c in range(2)] for m in range(4)],
        "taps": [checks["taps_fs"][k] for k in ("rise", "fall")],
        "control_fs": background["control_fs"],
        "setup_slack_fs": background["setup_slack_fs"],
        "hold_slack_fs": background["hold_slack_fs"],
        "selector_path_changes": sum(len(x["different_paths"]) for x in paths.values()),
        "control_views": len(replies),
        "selector_checks": 224,
    }
    print(
        mode,
        corner,
        row["control_views"],
        "views",
        row["selector_path_changes"],
        "path changes",
        digest(formatted(row)),
        flush=True,
    )
    return row


def pack(folder):
    delivery.verify()
    raw = (folder / RAW).read_bytes()
    validate_zip(raw)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        return formatted(
            {mode + "/" + t: project(mode, t, z) for mode, t in timing.KEYS}
        )


def index(raw):
    return {
        "schema": "sv-direct-reports-1",
        "evidence": "extracted_static_timing",
        "revision": SOURCE,
        "run": RUN,
        "zip": ZIP,
        "bytes": SIZE,
        "artifact": ARTIFACT,
        "decision": "HOLD",
        "physical": False,
        "approved": False,
        "measurements": 0,
        "forecast": delivery.FREEZE,
        "macro_index": digest(delivery.INDEX.read_bytes()),
        "tables": digest(raw),
        "table_bytes": len(raw),
    }


def shape(row):
    def values(arr, dims):
        if not dims:
            require(type(arr) is int and 0 < arr < 125_000_000, "duration")
            return
        require(type(arr) is list and len(arr) == dims[0], "table dimensions")
        for x in arr:
            values(x, dims[1:])

    values(row["sums"], [2, 2, 2, 2, 32])
    values(row["bypass"], [4, 2, 64])
    values(row["taps"], [2, 16])
    for key in ("control_fs", "setup_slack_fs", "hold_slack_fs"):
        values(row[key], [])
    require(
        row["control_views"] == 21 and row["selector_checks"] == 224, "missing views"
    )


def read(folder=HERE):
    delivery.verify()
    validate_zip((folder / RAW).read_bytes())
    d = zlib.decompressobj()
    raw = d.decompress((folder / TABLE).read_bytes(), 1_000_000)
    require(
        d.eof
        and not d.unused_data
        and formatted(index(raw)) == (folder / INDEX).read_bytes(),
        "table binding",
    )
    obj = json.loads(raw)
    require(
        set(obj) == {k + "/" + t for k, t in timing.KEYS} and formatted(obj) == raw,
        "layout labels",
    )
    result = {}
    for key, row in obj.items():
        shape(row)
        result[tuple(key.split("/"))] = row
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--full", action="store_true")
    args = cli.parse_args()
    folder = args.out or HERE
    if args.fetch:
        require(args.out is not None, "choose a report directory")
        fetch(folder)
    if args.full or args.out:
        raw = pack(folder)
        if args.out:
            write(folder, {TABLE: zlib.compress(raw, 9), INDEX: formatted(index(raw))})
        require(
            formatted(index(raw)) == (folder / INDEX).read_bytes(),
            "fresh table mismatch",
        )
    print(len(read(folder)), "directional tables verified")
