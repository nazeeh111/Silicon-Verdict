"""Independently repeat each job with --write. Keep connected pins and LUT bits.

Use a new output directory, compare the SDF and entire timing report byte for
byte, and never substitute this extraction for a prior measurement.
"""

import argparse
import concurrent.futures
import os
import subprocess
import sys
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import catalog as cat
import extract
import packed

need = cat.need


def run_one(first, target, tag, rec, check):
    answer, original = extract.retrieve(
        first, cat.decode((first / "request.json").read_bytes()), rec
    )
    need(
        cat.encode(answer) == (first / "result.json").read_bytes(),
        "first extraction changed",
    )
    req = answer["request"]
    need(
        req["name"] == tag
        and req["map"] == rec["map"]
        and req["expected"] == rec["portable"],
        "wrong original",
    )
    request = {
        "argv": [*req["argv"], "--write", "placed.json"],
        "first_sha256": cat.digest(cat.encode(answer)),
    }
    expected = cat.encode(request)
    if not extract.unlinked(target).exists():
        need(not check, "missing placement")
        target.mkdir()
        extract.seal(target / "request.json", expected)
        for file in ("map.json", "pins.pcf"):
            extract.seal(target / file, (first / file).read_bytes())
        print("Repeat", tag, flush=True)
        result = subprocess.run(
            request["argv"],
            cwd=target,
            capture_output=True,
            timeout=1800,
            check=False,
            env={**os.environ, "LC_ALL": "C", "HOME": ".", "TMPDIR": "."},
        )
        extract.seal(target / "tool.log", result.stdout + result.stderr)
        extract.seal(target / "exit", str(result.returncode).encode() + b"\n")
    need((target / "request.json").read_bytes() == expected, "request")
    need(
        all(
            (target / file).read_bytes() == (first / file).read_bytes()
            for file in ("map.json", "pins.pcf", "timing.json")
        )
        and (target / "route.sdf").read_bytes() == original,
        "different placement or timing graph",
    )
    need(
        (target / "exit").read_bytes() == b"0\n"
        and b"Program finished normally" in (target / "tool.log").read_bytes(),
        "unconfirmed execution",
    )
    raw = (target / "placed.json").read_bytes()
    compact = packed.compact(raw)
    packed.expect(compact)
    result = {
        "placed_sha256": cat.digest(raw),
        "compact_sha256": cat.digest(cat.encode(compact)),
        **request,
    }
    if check:
        need(
            (target / "receipt.json").read_bytes() == cat.encode(result),
            "receipt changed",
        )
    else:
        extract.seal(target / "receipt.json", cat.encode(result))
    return {
        **result,
        "first_sha256": cat.digest(cat.encode(extract.public_answer(answer))),
        "cells": compact,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("first", type=Path)
    p.add_argument("target", type=Path)
    p.add_argument("--workers", type=int, choices=range(1, 9), default=1)
    p.add_argument("--check", action="store_true")
    p.add_argument("--export", action="store_true")
    args = p.parse_args()
    need(not args.export or args.check, "export only during verification")
    originals = cat.original()
    if not args.check:
        args.target.mkdir(parents=True, exist_ok=True)
        tool = extract.version()
        need(
            all(
                cat.decode((args.first / (cat.job(k) + ".request")).read_bytes())[
                    "tool"
                ]
                == tool
                for k in originals
            ),
            "changed tool version",
        )

    def run(k):
        tag = cat.job(k)
        try:
            return tag, run_one(
                args.first / tag, args.target / tag, tag, originals[k], args.check
            )
        except (
            OSError,
            ValueError,
            KeyError,
            IndexError,
            subprocess.SubprocessError,
        ) as e:
            print("HELD", tag, repr(e), flush=True)
            return tag, None

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        entries = dict(pool.map(run, sorted(originals)))
    failures = [k for k, v in entries.items() if not v]
    print(
        len(entries) - len(failures),
        "matched reports and SDFs,",
        len(failures),
        "held",
        flush=True,
    )
    need(not failures, "failed " + str(failures[:4]))
    if args.export:
        for group in cat.TOTAL:
            doc = {cat.job(k): entries[cat.job(k)] for k in originals if k[0] == group}
            data = cat.encode(doc)
            need(
                not any(
                    x in data
                    for x in (
                        b"/Users/",
                        b"/private/",
                        b".work/",
                        b"/home/",
                        b"ghp_",
                        b"github_pat_",
                    )
                ),
                "private material",
            )
            dest = HERE / (group + "-pins.json.z")
            if not dest.exists():
                extract.seal(dest, zlib.compress(data, 9))
            need(cat.archive(dest) == doc, "archive comparison")
            print(group, len(data), cat.digest(data))


if __name__ == "__main__":
    main()
