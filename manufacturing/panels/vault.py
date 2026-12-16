"""Recover the two original CI archives and deduplicate reports by hash."""

import json
import zipfile
from contextlib import redirect_stdout
from io import BytesIO

from asic.accumulator import devices
from asic.deployment import delivery as dsp
from asic.fourway import delivery as single
from asic.mixed import delivery as mixed
from asic.product import delivery as product
from bench.panels import wires
from characterization import library
from manufacturing.kit import archive
from manufacturing.records import compare, digest, formatted, from_zip, require, tree

from . import bounds

PINS = {
    "exchange4": "ac46d07ba965a39ce5a44fa5a0e454f29a72d7ba9d9b7592a0c36aa8e51fe4dd",
    "four": "c0d1977ed8d7dbdc3701b2b9818a5ff6f9e2c04feb262f5b95c90e8d225df5ec",
    "swapped": "b29628d942a458e2444c9e63fb3738e0184a08e363c9b1b52b36a81fad241fcf",
    "mixed": "789620f53479fa0c8a18be1155b60561b2894ed18db65223454b5e09b801a980",
    "exchange": "27d8c31228581dff11c5b0a42d8692101eacaa2aae7043cfa813ce946b26c3d4",
    "mask": "7eb2db7314695165793661ccb8c28b71885df089bbe0b1a1e62b8574937dfaf1",
    "base": "17f9019a7a5eca6312d880647007a6295734ae8df4dea992affa56897bddbadc",
}


def originals(mode, fetch=False):
    require(mode in bounds.GEOMETRIES, "design")
    locks = bounds.locations(mode)[1]
    chips = {}
    stream = []
    records = {}
    library.verify(fetch)
    for name in wires.LIBRARY:
        chips["models/" + name] = (library.CMOS / "verilog" / name).read_bytes()
    driver = (
        single
        if mode in bounds.SINGLE
        else mixed
        if mode in bounds.MATCHED
        else product
        if mode == "mask"
        else dsp
    )
    with redirect_stdout(None):
        for i, key in enumerate((mode, mode + "-repeat")):
            p, m, files, blob = driver.inputs(key, fetch)
            if fetch:
                # The full Git history is needed for the separate pre-layout check.
                import subprocess

                subprocess.run(
                    ["git", "cat-file", "-e", p["revision"] + "^{commit}"], check=True
                )
            if driver is single:
                single.sources(p)
            else:
                driver.original(key if driver is dsp else p)
            buf = tree(p["evidence"])["manifest.json"]
            require(
                digest(buf) == p["manifest_sha256"]
                and json.loads(buf) == m
                and len(files) == 96,
                "report set",
            )
            chips["original/" + ("repeat.zip" if i else "tt_submission.zip")] = blob
            chips[f"signoff/{key}-manifest.json"] = buf
            stream.append((m, files))
            for name, data in files.items():
                if not name.startswith("submission/"):
                    records[digest(data)] = data
        if driver is single:
            definition = {k: v.encode() for k, v in single.s.files(mode).items()}
        elif driver is mixed:
            definition = mixed.d.project(mode)
        else:
            definition = (
                product.forecast.projects()
                if mode == "mask"
                else dsp.stage.designs()[1]
            )[mode]
        chips.update({"source/" + k: v for k, v in definition.items()})
    result = compare(
        stream,
        **(
            driver.COUNTS
            if driver is not dsp
            else {"gate_count": 12480, "gate_trials": 260}
        ),
    )
    require(
        (locks / (mode + "-comparison.json")).read_bytes() == formatted(result),
        "rebuild comparison",
    )
    devices.audit(mode)
    out = BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, buf in sorted(records.items()):
            z.writestr(
                zipfile.ZipInfo(name),
                buf,
                compress_type=zipfile.ZIP_DEFLATED,
                compresslevel=9,
            )
    chips["signoff/records.zip"] = out.getvalue()
    return chips


def issue(mode, fetch=False):
    raw = originals(mode, fetch)
    blob = archive(raw)
    require(from_zip(blob) == raw and mode not in PINS, "immutable record")
    target = bounds.BASE / mode / "inputs.zip"
    with target.open("xb") as output:
        output.write(blob)
    print(
        "PACKAGE",
        mode,
        digest(blob),
        len(blob),
        sorted(k for k in raw if k.startswith("source/")),
    )


def read(mode, raw=False, fetch=False):
    require(mode in bounds.GEOMETRIES, "layout")
    data = (bounds.BASE / mode / "inputs.zip").read_bytes()
    require(digest(data) == PINS.get(mode), "different locked report archive")
    items = from_zip(data)
    require(
        all(
            digest(items["models/" + file]) == library.FIVE["files"]["verilog/" + file]
            for file in wires.LIBRARY
        ),
        "model hash",
    )
    if raw or fetch:
        current = originals(mode, fetch)
        # zlib versions can differ. Compare every decompressed object.
        key = "signoff/records.zip"
        require(
            from_zip(items[key]) == from_zip(current.pop(key))
            and current == {k: v for k, v in items.items() if k != key},
            "rebuilt contents differ",
        )
    return items


if __name__ == "__main__":
    import argparse

    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("mode", choices=bounds.GEOMETRIES)
    a.add_argument("--issue", action="store_true")
    a.add_argument("--raw", action="store_true")
    a.add_argument("--fetch", action="store_true")
    args = a.parse_args()
    if args.issue:
        issue(args.mode, args.fetch)
    else:
        print(sorted(read(args.mode, args.raw, args.fetch)))
