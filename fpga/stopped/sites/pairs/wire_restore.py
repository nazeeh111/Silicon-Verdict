"""Read the two original serial ZIPs as data and validate every archived file.

The only publishable content is the certified digital response package. Never
extract or run files from an archive. Build transcripts stay in the original ZIP.
"""

import argparse
import stat
import zipfile
from io import BytesIO
from pathlib import Path

from ..check import MODES, formatted, need, sha
from . import wire, wire_check
from . import wire_delivery as d

REPO = "nazeeh111/Silicon-Verdict"
RUN = 50705253901
SOURCE = "44cf353046ce6fa7e760f034068370b3eec79694"
JOBS = {"four": 156478587579, "exchange4": 156478587884}
# ID, ZIP bytes, ZIP sha256, wire.z sha256, raw sha256 from the acquisition job
ARCHIVES = {
    "four": (
        17401216987,
        376687,
        "4c347fec6c5595990faf18c654f94276995baf59faba30d300e48e43566f9334",
        "ae9fa4fd340f4952b06f10eb4cfc413a17dea3b1409e2d5b35585421ba9a0d70",
        "99ea2a260f2af6c8c6b2c03e91ec7055c4b376af327761cf990c653e26464a9c",
    ),
    "exchange4": (
        17401471922,
        499973,
        "e158262dd3083e43caacf44b73057138f95da64d2e60dfe80b3c3a3c3d334f72",
        "ec1e2c012541dedf0dcc997114704b0142efc91232e17e15e647a5c03c8cc5b0",
        "5a79b26b589253d300cc3065661924bff580d52b9c45086348b9682a888754d9",
    ),
}


def names(mode):
    return {
        "build.log",
        "build.json",
        "score.json",
        "trial.json",
        "sites.json",
        "pins.bin",
        "wire.z",
    } | {
        f"{i:02d}.{ext}"
        for i in range(1, wire_check.SIZES[mode][0] + 1)
        for ext in ("json", "log")
    }


def members(mode, data):
    wanted = names(mode)
    with zipfile.ZipFile(BytesIO(data)) as f:
        all_files = f.infolist()
        need(not f.comment and len(all_files) == len(wanted), "unexpected ZIP members")
        paths = {z.filename for z in all_files}
        prefix = "" if paths == wanted else mode + "/"
        need({prefix + k for k in wanted} == paths, "archive paths")
        need(
            sum(it.file_size for it in all_files) <= 6_000_000,
            "unexpected expanded length",
        )
        for it in all_files:
            need(
                not it.comment
                and not it.is_dir()
                and not stat.S_ISLNK(it.external_attr >> 16)
                and 0 < it.file_size < 2_000_000
                and it.orig_filename == it.filename,
                "archive entry",
            )
        return {name: f.read(prefix + name) for name in wanted}


def audit(mode, data):
    _, length, zip_hash, packaged, serial = ARCHIVES[mode]
    need(len(data) == length and sha(data) == zip_hash, "wrong original artifact")
    items = members(mode, data)
    blob = items["wire.z"]
    need(sha(blob) == packaged and sha(items["pins.bin"]) == serial, "wrong pin data")
    raw, trial, score = d.check(mode, blob)
    build = {k: v for k, v in trial.items() if k not in ("results", "wire", "bytes")}
    need(
        raw == items["pins.bin"]
        and formatted(score) == items["score.json"]
        and formatted(trial) == items["trial.json"]
        and formatted(build) == items["build.json"]
        and sha(items["build.log"]) == build["tools"]["compiler_log"]
        and items["sites.json"] == wire.sources(mode)["sites.json"],
        "archive conflict",
    )
    for case in trial["results"]:
        stem = f"{case['batch']:02d}"
        need(
            formatted(case) == items[stem + ".json"]
            and sha(items[stem + ".log"]) == case["log"],
            "original process logs",
        )
    parts = d.chunks(mode, blob)
    need(
        d.join(mode, parts) == blob and all(len(item) <= 4000 for item in parts),
        "incomplete package",
    )
    return parts


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=MODES)
    cli.add_argument("archive", type=Path)
    cli.add_argument("--notice", action="store_true")
    args = cli.parse_args()
    need(args.archive.stat().st_size == ARCHIVES[args.mode][1], "file size")
    parts = audit(args.mode, args.archive.read_bytes())
    print(
        args.mode,
        ARCHIVES[args.mode][0],
        len(names(args.mode)),
        "files",
        len(parts),
        "records checked",
    )
    if args.notice:
        need(len(parts) <= 10, "use separate steps for more than ten notices")
        for item in parts:
            print(f"::notice title={d.TITLE}::{item}")
