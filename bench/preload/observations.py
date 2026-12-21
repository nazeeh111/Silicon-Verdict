"""Check the six Icarus runs against their original stopped reads and an arithmetic replay.

The four uniform simulations share one losslessly stored byte stream. Each
has its own receipt and model. Never populate the archive from derived bytes.
"""

import argparse
import gzip
import io
import json
import re
import zlib
from pathlib import Path

from . import evidence, readback
from . import verify as v

ROOT = v.HERE / "simulations"
UNIFORM = readback.UNIFORM
CASES = readback.CASES
LINUX = "7f13922cf10d41eecddd5e13c055d1f7f1f72185"
RUN = 50626708006
JOBS = {"mixed": 156216164336, "swapped": 156216164288}
STARTS = {
    "rtl": "37265484c038fd4146eafdba704b3af2861a9f0b",
    "resumed": "c013fb0e39ee7a699665ac1deb3ccbc93ae60eff",
    "spread": LINUX,
}
# Obtained from the version line in each compiled local simulator.
COMPILER = ':ivl_version "14.0 (devel)" "(s20260301-670-g2b8d42dc0-dirty)";'
FULL_COUNT = 26784960


def group(name):
    v.require(name in CASES, "unknown series")
    if name == "most":
        return "spread"
    if name.endswith("-rtl"):
        return "rtl"
    return "resumed"


def member(name):
    v.require(name in CASES, "unknown simulation")
    return ("uniform" if name in UNIFORM else name) + ".bin.gz"


def compress(data):
    buf = io.BytesIO()
    with gzip.GzipFile(
        fileobj=buf, mode="wb", filename="", mtime=0, compresslevel=9
    ) as f:
        f.write(data)
    return buf.getvalue()


def decode(raw, ref):
    size = ref["read_bytes"]
    v.require(0 < len(raw) <= size, "unexpected gzip size")
    decoder = zlib.decompressobj(31)
    try:
        data = decoder.decompress(raw, size + 1)
    except zlib.error as exc:
        raise ValueError("damaged stopped read file") from exc
    v.require(
        decoder.eof
        and not decoder.unused_data
        and not decoder.unconsumed_tail
        and len(data) == size
        and v.digest(data) == ref["readback"],
        "different or incomplete read file",
    )
    return data


def diagnostics(ref, logs):
    """Admit only the expected result lines and simulator termination records."""
    n, e, b, t = (ref[k] for k in ("n_launches", "edges", "read_bytes", "records"))
    v.require(set(logs) == set("01234"), "missing fault log")
    # '#' delays in scan.sv are 30 ns per active edge and 20 ns per read.
    tick = 1000 * (e * 30 + b * 20)
    v.require(
        logs["0"] == f"PASS launches={n} edges={e} reads={b} actions={t}\n"
        f"scan.sv:75: $finish called at {tick} (1ps)\n",
        "wrong completion",
    )
    for fault, line in enumerate(ref["injected"], 1):
        v.require(
            re.fullmatch(
                re.escape(line) + r"\nFATAL: scan\.sv:60: stopped read mismatch\n"
                rf" +Time: {(1540000, 840000, 600000, 1840000)[fault - 1]} +Scope: scan_cycle\n",
                logs[str(fault)],
            ),
            "wrong planted fault",
        )


def sample(name, ref, expected, folder, *, local=False):
    """Read from a simulator folder, retaining the original payload only."""
    receipt = "run.json" if name in UNIFORM else "result.json"
    v.require(
        (folder / receipt).read_bytes()
        == v.package(ref)
        == v.package(readback.reference(name)),
        "wrong simulator receipt",
    )
    for filename, sha in {
        "commands.bin": ref["command_bytes"],
        "device.v": ref["chip_sha256"],
        "scan.sv": ref["bench_sha256"],
        **ref["models"],
    }.items():
        v.pinned(folder / filename, sha)
    if local:
        with (folder / "check").open("rb") as f:
            f.readline(512)  # The shebang is machine-specific. Do not retain it.
            version = f.readline(256).decode("ascii").rstrip("\n")
        v.require(version == COMPILER, "unexpected compiler")
    logs = {
        str(i): (folder / f"fault-{i}.log").read_bytes().decode("ascii")
        for i in range(5)
    }
    diagnostics(ref, logs)
    data = (folder / "observed.bin").read_bytes()
    readback.compare(expected, data)
    v.require(v.digest(data) == ref["readback"], "different simulator bytes")
    return data, logs


def entry(name, ref, logs):
    diagnostics(ref, logs)
    return {
        "start_revision": STARTS[group(name)],
        "member": member(name),
        "receipt_sha256": v.digest(v.package(ref)),
        "payload_sha256": ref["readback"],
        "bytes": ref["read_bytes"],
        "assignment": ref["assignment"],
        "implementation": ref["implementation"],
        "model_sha256": ref["chip_sha256"],
        "commands_sha256": ref["command_bytes"],
        "linux_job": JOBS[ref["assignment"]],
        "logs": logs,
    }


def manifest(entries, blobs):
    total = sum(r["bytes"] for r in entries.values())
    v.require(
        set(entries) == set(CASES)
        and set(blobs) == {member(k) for k in CASES}
        and total == FULL_COUNT,
        "incomplete archive",
    )
    return v.package(
        {
            **v.FIXED,
            "source": "Icarus functional simulation",
            "devices": 0,
            "compiler": COMPILER,
            "compared_bytes": total,
            "linux_run": RUN,
            "linux_revision": LINUX,
            "cases": entries,
            "compressed": {k: v.digest(z) for k, z in blobs.items()},
        }
    )


def save(paths, out=ROOT):
    folders = dict(zip(STARTS, paths, strict=True))
    for key, path in folders.items():
        v.require(
            (path / "revision").read_text() == STARTS[key] + "\n", "wrong run series"
        )
    blobs, rows = {}, {}
    for name, ref, expected in readback.recovered(CASES):
        folder = folders[group(name)] / name
        data, logs = sample(name, ref, expected, folder, local=True)
        key = member(name)
        if key in blobs:
            readback.compare(decode(blobs[key], ref), data)
        else:
            blobs[key] = compress(data)
            readback.compare(data, decode(blobs[key], ref))
        rows[name] = entry(name, ref, logs)
    metadata = manifest(rows, blobs)
    out.mkdir(exist_ok=False)
    for key, raw in {**blobs, "index.json": metadata}.items():
        with (out / key).open("xb") as stream:
            stream.write(raw)


def offline(root=ROOT):
    names = {member(k) for k in CASES}
    v.require(
        {p.name for p in root.iterdir()} == names | {"index.json"}
        and all(p.is_file() and not p.is_symlink() for p in root.iterdir()),
        "archive inventory",
    )
    metadata = (root / "index.json").read_bytes()
    saved = json.loads(metadata)["cases"]
    blobs = {name: (root / name).read_bytes() for name in names}
    rows, raw = {}, {}
    for name in CASES:
        ref = readback.reference(name)
        rows[name] = entry(name, ref, saved[name]["logs"])
        key = member(name)
        if key not in raw:
            raw[key] = decode(blobs[key], ref)
        v.require(v.digest(raw[key]) == ref["readback"], "different response")
    v.require(manifest(rows, blobs) == metadata, "changed simulation manifest")
    return {name: raw[member(name)] for name in CASES}


def crosscheck(jobs, annotations):
    """Check public outcomes without using expiring artifact links."""
    results = {}
    for mode, job in JOBS.items():
        found = [j for j in jobs["jobs"] if j["id"] == job]
        v.require(len(found) == 1, "missing job")
        j = found[0]
        v.require(
            j["name"] == f"preload ({mode})"
            and j["head_sha"] == LINUX
            and j["run_id"] == RUN
            and j["status"] == "completed"
            and j["conclusion"] == "success",
            "different Linux job",
        )
        for note in annotations(job):
            title = note["title"]
            if title not in ("Stopped mixed cycle", "Dispersed launch order"):
                continue
            data = v.package(json.loads(note["message"]))
            keys = [k for k in CASES if v.package(readback.reference(k)) == data]
            v.require(
                len(keys) == 1 and keys[0] not in results, "duplicate or unknown run"
            )
            key = keys[0]
            v.require(
                note["annotation_level"] == "notice"
                and readback.reference(key)["assignment"] == mode
                and (title == "Stopped mixed cycle") == (key in UNIFORM),
                "wrong scope",
            )
            results[key] = v.digest(data)
    v.require(set(results) == set(CASES), "missing case")
    return results


def main():
    p = argparse.ArgumentParser(description=__doc__)
    action = p.add_mutually_exclusive_group()
    action.add_argument(
        "--record",
        type=Path,
        nargs=3,
        metavar=("SOURCES", "GATES_AND_FEWEST", "MOST"),
        help="archive both RTL runs, the two gate runs and fewest, and the earlier most",
    )
    action.add_argument(
        "--compare",
        nargs=2,
        metavar=("CASE", "DIRECTORY"),
        help="compare a new Icarus work directory for " + ", ".join(CASES),
    )
    action.add_argument(
        "--extract",
        type=Path,
        help="new directory for six uncompressed simulated output files",
    )
    action.add_argument(
        "--fetch", action="store_true", help="also check the Linux job summaries via gh"
    )
    args = p.parse_args()
    if args.record:
        save(args.record)
    stored = offline()
    cases = CASES
    if args.compare:
        name, path = args.compare
        if name not in cases:
            p.error("unknown simulation")
        cases = (name,)
    if args.fetch:
        crosscheck(
            evidence.fetch(f"actions/runs/{RUN}/jobs"),
            lambda job: evidence.fetch(f"check-runs/{job}/annotations"),
        )
        print("Matched six public Linux receipts at", LINUX)
    for case, ref, expected in readback.recovered(cases):
        readback.compare(expected, stored[case])
        if args.compare:
            sample(case, ref, stored[case], Path(path))
        print(case, len(stored[case]), ref["readback"])
    if args.extract:
        args.extract.mkdir(parents=True, exist_ok=False)
        for case, data in stored.items():
            with (args.extract / (case + ".observed.bin")).open("xb") as f:
                f.write(data)
    print(
        sum(len(stored[k]) for k in cases),
        "original simulated bytes checked. No hardware. HOLD",
    )


if __name__ == "__main__":
    main()
