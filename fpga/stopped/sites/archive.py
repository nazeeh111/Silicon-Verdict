"""Recover and verify the original Linux pin, storage and control transcripts.

The Linux runner recorded the response words, the held register samples,
the hashes of its tool inputs and the decoded logic digest. Supply a local
decode of the same immutable image when recreating the archive. No downloaded
program is executed.
"""

import argparse
import base64
import gzip
import io
import json
import subprocess
import zlib
from pathlib import Path

from . import check, control, simulate
from .check import HERE, MODES, formatted, need, sha

STORE = HERE / "records"
JOBS = {
    "storage": (50654539196, 156303351330, "ab5bbe0c117fcc8a90f44d5315c5d1802d170485"),
    "control": (50655832229, 156307442358, "22ac6365a9602c5dd8fc4010d1e36260a4b60bfa"),
}
LOGS = {
    (
        "storage",
        "four",
    ): "39b9840501f1b574ad44d219f06f4d91b814dc7abb5614d819c8b8c1c6f4c2fa",
    (
        "storage",
        "exchange4",
    ): "733ead5cf8b4d4cc8ec7602e02857a40c50046ea0f0c62fdf5f5c200ad4c3cbf",
    (
        "control",
        "four",
    ): "6db7fa16422a536811e81f2e0ae0040298d6db815b85cafa6868433cc57c2338",
    (
        "control",
        "exchange4",
    ): "3be910e0185d69133c69baa63924c3ca457c6b778b2b354e4077e9954158c7d9",
}


def unroll(tag, mode, text):
    need(isinstance(text, str) and 0 < len(text) <= 3500, "bad notice length")
    buf = base64.b64decode(text, validate=True)
    decoder = zlib.decompressobj()
    try:
        raw = decoder.decompress(buf, 5201)
    except zlib.error as exc:
        raise ValueError("bad compressed log") from exc
    need(
        decoder.eof
        and not decoder.unused_data
        and not decoder.unconsumed_tail
        and sha(raw) == LOGS[tag, mode],
        "incomplete, extra or changed probe",
    )
    return raw


def recover(tag, jobs, notes):
    run, job, revision = JOBS[tag]
    candidates = [r for r in jobs["jobs"] if r["id"] == job]
    need(len(candidates) == 1, "job identity")
    entry = candidates[0]
    need(
        entry["name"] == "sites"
        and entry["run_id"] == run
        and entry["head_sha"] == revision
        and entry["status"] == "completed"
        and entry["conclusion"] == "success",
        "unverified job",
    )
    results = {mode: {} for mode in MODES}
    titles = {"Pin and storage readings " + m: m for m in MODES}
    for r in notes:
        title = r["title"]
        if title != "Stopped register probe" and title not in titles:
            continue
        need(
            r["annotation_level"] == "notice" and len(r["message"]) <= 3500,
            "unexpected status",
        )
        if title in titles:
            mode = titles[title]
            name = "observe.log"
            data = unroll(tag, mode, r["message"])
        else:
            doc = json.loads(r["message"])
            mode = doc["mode"]
            name = "run.json"
            data = formatted(doc)
        need(
            mode in results and name not in results[mode], "unknown or duplicate probe"
        )
        results[mode][name] = data
    for d in results.values():
        need(set(d) == {"run.json", "observe.log"}, "missing readings")
        log = d["observe.log"].decode("ascii")
        if tag == "control":
            log, d["arm.bin"] = control.split(log)
        d["held.bin"], d["serial.bin"] = simulate.read(log)
    return results


def obtain(path=None):
    def fetch(file, suffix):
        if path:
            return json.loads((path / file).read_bytes())
        return json.loads(
            subprocess.check_output(
                ["gh", "api", "repos/nazeeh111/Silicon-Verdict/" + suffix], timeout=120
            )
        )

    result = {}
    for tag, (run, job, _) in JOBS.items():
        jobs = fetch(f"jobs-{run}.json", f"actions/runs/{run}/jobs")
        notes = fetch(f"notes-{job}.json", f"check-runs/{job}/annotations")
        result[tag] = recover(tag, jobs, notes)
    return result


def verify(mode, baseline, extended):
    need(
        sha(baseline["observe.log"]) == LOGS["storage", mode]
        and sha(extended["observe.log"]) == LOGS["control", mode],
        "transcript pin",
    )
    mapping = check.inspect(mode, baseline)[0]
    columns, observed, reduced, _, _ = control.inspect(mode, extended)
    need(
        mapping == observed and baseline == reduced,
        "extra probes changed the simulation",
    )
    control.validate_labels(columns)
    return mapping, columns


def record(data, source, root=STORE):
    outputs = {}
    for mode in MODES:
        post = (source / mode / "post.v").read_bytes()
        baseline = {**data["storage"][mode], "post.v": post}
        extended = {**data["control"][mode], "post.v": post}
        mapping, columns = verify(mode, baseline, extended)
        buf = io.BytesIO()
        with gzip.GzipFile(
            filename="", mode="wb", fileobj=buf, mtime=0, compresslevel=9
        ) as g:
            g.write(post)
        files = {
            **data["storage"][mode],
            "post.v.gz": buf.getvalue(),
            "sites.json": formatted(mapping),
        }
        outputs[mode] = files
        outputs[mode + "/control"] = {
            k: extended[k] for k in ("arm.bin", "observe.log", "run.json")
        }
        outputs[mode + "/control"]["inputs.json"] = formatted(columns)
    root.mkdir(exist_ok=False)
    for key, files in outputs.items():
        folder = root / key
        folder.mkdir()
        for name, blob in files.items():
            with (folder / name).open("xb") as f:
                f.write(blob)


def read(mode, root=STORE, online=None):
    need(mode in MODES, "unknown image")
    folder = root / mode
    index, baseline = check.record(mode, folder)
    extended = {
        **baseline,
        **{
            k: (folder / "control" / k).read_bytes()
            for k in ("arm.bin", "observe.log", "run.json")
        },
    }
    mapping, columns = verify(mode, baseline, extended)
    need(
        index == mapping
        and formatted(columns) == (folder / "control/inputs.json").read_bytes(),
        "wrong labels",
    )
    if online:
        for tag, files in (("storage", baseline), ("control", extended)):
            need(
                {k: v for k, v in files.items() if k != "post.v"} == online[tag][mode],
                "public job changed",
            )
    return extended


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    group = cli.add_mutually_exclusive_group()
    group.add_argument(
        "--fetch",
        action="store_true",
        help="also compare job metadata, raw bytes and receipts from GitHub",
    )
    group.add_argument("--from-files", type=Path, help="saved GitHub responses")
    cli.add_argument(
        "--record",
        type=Path,
        help="create once from job responses plus two local <mode>/post.v files",
    )
    cli.add_argument("--compare", type=Path, help="fresh control replay root")
    args = cli.parse_args()
    captures = obtain(args.from_files) if args.fetch or args.from_files else None
    if args.record:
        if not captures:
            cli.error("record needs --fetch or --from-files")
        record(captures, args.record)
    for mode in MODES:
        actual = read(mode, online=captures)
        if args.compare:
            _, fresh = control.check_fresh(mode, args.compare / mode)
            need(fresh == actual, "new control capture differs")
        print(
            mode,
            sha(actual["held.bin"]),
            sha(actual["arm.bin"]),
            "identical pin and storage samples, HOLD",
        )


if __name__ == "__main__":
    main()
