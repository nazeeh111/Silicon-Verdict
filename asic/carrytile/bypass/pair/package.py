"""Reconstruct the paired rehearsal kit from the registered E projects and guards."""

import argparse
import io
import json
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from bench.carrytile import selector, selector_scan
from manufacturing.records import formatted

from .. import project
from ..release_check import audit
from . import replay as r

ROOT = r.HERE.parents[3]
NAME = "silicon-verdict-e-pair"
ARCHIVE = ROOT / "output/replication" / (NAME + ".zip")
INCLUDE = ("LICENSE", "NOTICE", "benchmark/trace/upstream/LICENSE")


def stage(slot):
    mode = r.SLOTS[slot]
    locked = json.loads(project.LOCK.read_bytes())["inputs"][mode]
    files = project.files(mode)
    proposed = {}
    for name, text in files.items():
        raw = text.encode()
        r.check(r.sha(raw) == locked["files"][name], "changed parent")
        new = r.rename(raw, slot, name)
        r.check(r.rename(new, slot, name, reverse=True) == raw, "lossy rename")
        proposed[mode + "/" + name] = new
    r.check(set(files) == set(locked["files"]), "project inventory")
    archived = audit.inspect(mode)
    issued = archived["issued"]
    return proposed, {
        "slot": slot,
        "top": r.TOPS[slot],
        "methods": locked["methods"],
        "parent_rtl_sha256": locked["files"]["src/project.v"],
        "staged_rtl_sha256": r.sha(proposed[mode + "/src/project.v"]),
        "historical_only": {
            "top": project.TOP,
            "build_run": archived["build_run"],
            "power_netlist_sha256": archived["power"]["powered_netlist_sha256"],
            **{
                k: issued[k]
                for k in (
                    "net_sha256",
                    "gds_sha256",
                    "spef_sha256",
                    "sdc_sha256",
                    "isolated_markers",
                )
            },
        },
    }


def streams(slot):
    mode = r.SLOTS[slot]
    plans, selected = selector_scan.panel(mode)
    requests = "".join(program for _, program, _ in selected).encode("ascii")
    replies = [
        selector_scan.replay(selector_scan.RECORDS, mode, phase, plans, selected, False)
        for phase in ("rtl", "mapped")
    ]
    r.check(replies[0] == replies[1], "RTL and mapped references disagree")
    r.validate_stream(slot, requests, replies[0])
    return {
        "streams/" + mode + ".txt": requests,
        "streams/" + mode + ".bin": replies[0],
    }


def payload():
    audit.common_inputs()
    lock = project.LOCK.read_bytes()
    r.check(lock == project.manifest() and r.sha(lock) == r.LOCK, "project lock")
    r.check(
        tuple(selector.MODES) == r.SLOTS and project.TOP == r.OLD, "controller order"
    )
    files = {name: (ROOT / name).read_bytes() for name in INCLUDE}
    for name in ("pair_tb.sv", "replay.py", "README.md"):
        files[name] = (r.HERE / name).read_bytes()
    files["projects.json"] = lock
    sources = {}
    for i, mode in enumerate(r.SLOTS):
        proposed, sources[mode] = stage(i)
        files.update(proposed)
        files.update(streams(i))
    files["pair.json"] = formatted(
        {
            "schema": "sv-e-pair-1",
            "decision": "HOLD",
            "physical": False,
            "approved": False,
            "evidence": "rtl_fixture",
            "integrated_views": None,
            "order": list(r.SLOTS),
            "sources": sources,
            "files": {n: r.sha(data) for n, data in files.items()},
        }
    )
    return files


def pack(files):
    target = io.BytesIO()
    with zipfile.ZipFile(target, "w") as z:
        for name in sorted(files):
            item = zipfile.ZipInfo(NAME + "/" + name, (1980, 1, 1, 0, 0, 0))
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            z.writestr(
                item, files[name], compress_type=zipfile.ZIP_DEFLATED, compresslevel=9
            )
    return target.getvalue()


def check_zip(data, files, root):
    # Never pass untrusted member names to an extractor.
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        r.check(
            z.namelist() == [NAME + "/" + n for n in sorted(files)], "archive inventory"
        )
        for name, raw in files.items():
            info = z.getinfo(NAME + "/" + name)
            r.check(
                info.file_size == len(raw)
                and info.external_attr == 0o100644 << 16
                and z.read(info) == raw,
                "archive content " + name,
            )
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as f:
                f.write(raw)
    return r.verify(root)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    dest = p.add_mutually_exclusive_group()
    dest.add_argument(
        "--write", type=Path, help="write only to a new file after checks"
    )
    dest.add_argument(
        "--check", type=Path, help="compare a kit with every expected member"
    )
    p.add_argument(
        "--run", action="store_true", help="run the unpacked Yosys and Icarus checks"
    )
    args = p.parse_args()
    if args.write:
        r.check(
            args.write.absolute() == args.write.resolve() and not args.write.exists(),
            "choose a fresh regular path",
        )
    files = payload()
    data = pack(files) if args.write else (args.check or ARCHIVE).read_bytes()
    with tempfile.TemporaryDirectory(prefix="sv-kit-") as t:
        root = Path(t).resolve()
        check_zip(data, files, root)
        if args.run:
            subprocess.run(
                [sys.executable, "-Bu", "replay.py", "--prove", "--simulate"],
                cwd=root,
                timeout=1200,
                check=True,
            )
    if args.write:
        with args.write.open("xb") as f:
            f.write(data)
    print(len(files), "members verified.", len(data), "bytes. SHA-256", r.sha(data))
    print("HOLD. No integration, device test or fabrication authorization.")


if __name__ == "__main__":
    main()
