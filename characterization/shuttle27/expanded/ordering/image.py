"""Test one narrow explanation for differences between two Icarus text images."""

import argparse
import json
import re
import shutil
from pathlib import Path

from manufacturing.records import digest, formatted, require

from ..simulation import run_process
from . import archive as a

# Only the observed VVP forms. Quoted payloads must compare literally.
# The fallback rejects unfamiliar long hex tokens instead of silently mapping them.
TOKENS = re.compile(
    rb'"(?:[^"\\\n]|\\.)*"'
    rb"|((?<!\S)(?:LS_|RS_|TD_|S_|L_|E_|P_|I|p|o|v)|(?<=&A<)v)(0x[0-9a-f]{8,16})(?=[ _,;/])"
    rb'|0x[0-9a-fA-F]{8,}|"'
)


def number(raw):
    require(re.search(rb"ADDR[0-9]", raw) is None, "reserved identifier")
    names = {}
    count = 0

    def replace(match):
        nonlocal count
        if match[0].startswith(b'"') and len(match[0]) > 1:
            return match[0]
        require(match[1] is not None, "unrecognized text image")
        count += 1
        if match[2] not in names:
            names[match[2]] = b"ADDR%d" % len(names)
        return match[1] + names[match[2]]

    result = TOKENS.sub(replace, raw)
    require(names, "no label tokens")
    return result, len(names), count


def compare(one, two):
    first = number(one)
    second = number(two)
    require(first == second, "difference beyond label renaming")
    return {
        "ids": first[1],
        "occurrences": first[2],
        "numbered_sha256": digest(first[0]),
        "numbered_bytes": len(first[0]),
        "images": [{"sha256": digest(buf), "bytes": len(buf)} for buf in (one, two)],
    }


def replay(base, fresh, repeat):
    require(base.resolve() != fresh.resolve(), "need another build")
    files = a.receipt.snapshot(base)
    record = json.loads(files["receipt.json"])
    study, model = record["study"], record["model"]
    a.validate(study, model, files, historical=False)
    modes = a.carrier.names(study)
    require(
        a.run.source_hashes(model, base, modes) == record["inputs"]
        and a.run.build_id(base) == record["image"]
        and not (base / "compile.log").read_bytes(),
        "changed first build",
    )
    if repeat:
        fresh.mkdir()
        for name in a.run.inventory(model, modes):
            dest = fresh / name
            dest.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(base / name, dest)
        require(
            a.run.source_hashes(model, fresh, modes) == record["inputs"],
            "wrong new sources",
        )
        rc, log = run_process(fresh, "compile", a.run.script(model, modes), 4200)
        require(rc == 0 and not log, "new compiler failure or warning")
        before = a.run.build_id(fresh)
        rc, _ = run_process(fresh, "run", a.run.CALL, 28800)
        require(
            rc == 0 and a.run.build_id(fresh) == before, "execution or image failure"
        )
    require(
        a.run.source_hashes(model, fresh, modes) == record["inputs"],
        "different sources",
    )
    info = a.run.build_id(fresh)
    require(
        info["drivers"] == record["image"]["drivers"], "different compiler or runner"
    )
    original = a.ROOT / model / study
    for k in ("run.log", "captures.bin"):
        require(
            (fresh / k).read_bytes() == files[k] == (original / k).read_bytes(),
            "different observations",
        )
    result = compare(*[(f / "instrument.vvp").read_bytes() for f in (base, fresh)])
    require(
        [im["sha256"] for im in result["images"]]
        == [record["image"]["compiled_sha256"], info["compiled_sha256"]],
        "modified simulator",
    )
    return {
        **result,
        "model": model,
        "study": study,
        "outputs": record["outputs"],
        "simulation_bytes_per_run": len(files["captures.bin"]),
        "decision": "HOLD",
        "physical": False,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "first", type=Path, help="completed ordering model and study directory"
    )
    choice = cli.add_mutually_exclusive_group(required=True)
    choice.add_argument(
        "--repeat", type=Path, help="build and run again in a new directory"
    )
    choice.add_argument(
        "--inspect",
        type=Path,
        help="read a second completed directory without executing it",
    )
    cli.add_argument("--notice", action="store_true", help="emit a compact job record")
    args = cli.parse_args()
    result = replay(args.first, args.repeat or args.inspect, args.repeat is not None)
    if args.notice:
        print(
            "::notice title=LabelComparison::"
            + json.dumps(result, sort_keys=True, separators=(",", ":"))
        )
    else:
        print(formatted(result).decode(), end="")
