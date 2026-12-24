"""Reopen the original and repeated pin simulations. No device or toolchain."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from ..check import MODES, formatted, need, sha
from . import wire, wire_check
from . import wire_delivery as d
from . import wire_restore as original

HERE = Path(__file__).resolve().parent
STORE = HERE / "serial"
REPLAY = 51586525789
REV = "25f28ec33ad2cf1b7bf2662148fe921a5be01c48"
JOBS = {"four": 159441198326, "exchange4": 159441198825}
REPEATED = HERE / "repetitions"
AGAIN = 51592013744
SECOND = "8a52b5a9a666d0bc77ae22bab8c428a117583a94"
FRESH = {"four": 159459448510, "exchange4": 159459449059}
COPIES = {
    "four": "0a0be69160342a08d7a8f0ab1c3703b099f696051bc0f36f62b8b2e20e7640db",
    "exchange4": "02bec5239128dd14ade22b8d2c33d7d12d3c69777a4c8fa0f74dc32e3af00441",
}
RUNS = {
    original.RUN: (original.SOURCE, original.JOBS),
    REPLAY: (REV, JOBS),
    AGAIN: (SECOND, FRESH),
}
SCORES = {
    "four": "30cc29ff5c9bc84df2dcd216f6c81983c70fca6935659c0f0ec02a2092fe3c07",
    "exchange4": "c1a3763b5a266b67205a6392acccdc1ea1fa09190df0e92bd34ef7170b37ed92",
}
STEPS = {
    original.RUN: (
        "Recompute the locked cases before any serial replay",
        "Exercise the serial pins and both negative controls in each process",
        "Independently check the frames and replay the actual driver",
        "Encode and recheck original serial data",
    ),
    REPLAY: (
        "Retrieve the original digital serial artifact",
        "Verify every original file and republish digital records",
    ),
}
STEPS[AGAIN] = STEPS[original.RUN]


def verify_job(mode, run, job):
    need(run in STEPS and mode in MODES, "unknown job")
    revision, jobs = RUNS[run]
    wanted = jobs[mode]
    name = (
        f"pairedwire ({mode})"
        if run != REPLAY
        else f"serialrecord ({mode}, {original.ARCHIVES[mode][0]})"
    )
    expected = {
        "id": wanted,
        "run_id": run,
        "head_sha": revision,
        "name": name,
        "html_url": f"https://github.com/{original.REPO}/actions/runs/{run}/job/{wanted}",
        "conclusion": "success",
    }
    need(
        formatted({k: job.get(k) for k in expected}) == formatted(expected),
        "job identity",
    )
    relevant = [
        (s["name"], s["conclusion"]) for s in job["steps"] if s["name"] in STEPS[run]
    ]
    need(relevant == [(s, "success") for s in STEPS[run]], "job step")
    return expected


def notice(mode, rows, *, repeat=False):
    parts = [a for a in rows if a["title"] == d.TITLE]
    need(
        all(
            a["annotation_level"] == "notice" and len(a["message"]) <= 4000
            for a in parts
        ),
        "message type or size",
    )
    blob = d.join(mode, [a["message"] for a in parts])
    expected = COPIES[mode] if repeat else original.ARCHIVES[mode][3]
    need(sha(blob) == expected, "unexpected notice")
    return blob


def gh(path):
    data = subprocess.check_output(
        ["gh", "api", "repos/" + original.REPO + "/" + path], timeout=120
    )
    return json.loads(data)


def public():
    for run, (rev, ids) in RUNS.items():
        r = gh(f"actions/runs/{run}")
        need(
            (
                r["id"],
                r["path"],
                r["head_sha"],
                r["event"],
                r["head_branch"],
                r["run_attempt"],
                r["conclusion"],
            )
            == (
                run,
                ".github/workflows/carrier27.yml",
                rev,
                "workflow_dispatch",
                "main",
                1,
                "success",
            ),
            "wrong workflow",
        )
        jobs = gh(f"actions/runs/{run}/jobs?per_page=100")["jobs"]
        for mode in MODES:
            wanted = ids[mode]
            (job,) = [j for j in jobs if j["id"] == wanted]
            verify_job(mode, run, job)
    return {
        (m, repeat): notice(
            m, gh(f"check-runs/{n}/annotations?per_page=100"), repeat=repeat
        )
        for repeat, ids in ((False, JOBS), (True, FRESH))
        for m, n in ids.items()
    }


def reopen(mode, blob, *, full=True):
    need(sha(blob) == original.ARCHIVES[mode][3], "different recording")
    raw, trial, score = d.check(mode, blob, full=full)
    need(
        sha(raw) == original.ARCHIVES[mode][4]
        and sha(formatted(score)) == SCORES[mode],
        "score",
    )
    return raw, trial, score


def bundle(mode, blob, record):
    raw, trial, score = record
    need((raw, trial, score) == d.check(mode, blob, full=False), "wrong export")
    _, meta = d.unpack(mode, blob)
    files = {
        "pins.bin": raw,
        "score.json": formatted(score),
        "trial.json": formatted(trial),
    }
    offset = 0
    for (k, rows), tail, receipt in zip(
        wire.groups(mode).items(), meta["tails"], trial["results"], strict=True
    ):
        size = len(rows) * d.WIDTH
        log = d.rebuild(raw[offset : offset + size], rows, tail)
        need(k == receipt["batch"] and sha(log) == receipt["log"], "wrong process")
        files[f"{k:02d}.log"] = log
        files[f"{k:02d}.json"] = formatted(receipt)
        offset += size
    need(offset == len(raw), "incomplete bytes")
    return files


def compare(mode, regenerated, record):
    raw, trial, score = record
    other, second, scored = d.check(mode, regenerated, full=False)
    need(
        raw == other and formatted(score) == formatted(scored),
        "different returned bytes or score",
    )
    # Wall-clock statistics, tool builds and log receipts vary by platform.
    for rec in (second, trial):
        need(
            rec["physical"] is False
            and rec["approved"] is False
            and rec["decision"] == "HOLD",
            "scope",
        )
    need(
        {k: v for k, v in second.items() if k not in ("tools", "results")}
        == {k: v for k, v in trial.items() if k not in ("tools", "results")},
        "different program",
    )
    for a, b in zip(trial["results"], second["results"], strict=True):
        need(
            all(a[k] == b[k] for k in ("batch", "bytes", "status", "wire")),
            "batch mismatch",
        )

    return other, second, scored


def repetition(mode, payload, record):
    need(sha(payload) == COPIES[mode], "wrong repeat recording")
    other = compare(mode, payload, record)
    before = record[1]
    after = other[1]
    need(
        all(
            before["tools"][k] == after["tools"][k]
            for k in ("verilator", "compiled_test")
        )
        and before["tools"]["compiler_log"] != after["tools"]["compiler_log"],
        "expected two builds of the same test",
    )
    need(
        all(
            a["log"] != b["log"]
            for a, b in zip(before["results"], after["results"], strict=True)
        ),
        "expected distinct process logs",
    )
    return other


def save(folder, mode, payload, record):
    files = bundle(mode, payload, record)
    dest = folder / mode
    dest.mkdir(parents=True, exist_ok=False)
    for name, data in files.items():
        with (dest / name).open("xb") as dst:
            dst.write(data)
    subprocess.run(
        [
            sys.executable,
            "-IB",
            str(HERE / "wire_check.py"),
            mode,
            str(dest / "pins.bin"),
            "--report",
            str(dest / "score.json"),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
    )


def run(*, fetch=False, export=None, repeat_export=None, local=None):
    live = public() if fetch else None
    result = {}
    for m in MODES:
        blob = (STORE / (m + ".z")).read_bytes()
        second = (REPEATED / (m + ".z")).read_bytes()
        if live is not None:
            need(
                live[m, False] == blob and live[m, True] == second,
                "public records do not match",
            )
        record = reopen(m, blob)
        repeated = repetition(m, second, record)
        raw, trial, score = record
        need(formatted(score) == (STORE / (m + ".json")).read_bytes(), "altered table")
        if local:
            compare(m, (local / m / "wire.z").read_bytes(), record)
        if export:
            save(export, m, blob, record)
        if repeat_export:
            save(repeat_export, m, second, repeated)
        result[m] = score["arms"]
        print(
            m,
            len(trial["results"]),
            "batches",
            len(raw),
            "bytes per run, repeat identical",
            sha(raw),
            flush=True,
        )
    print(
        "Paired cases",
        sum(r["both"]["n"] for r in result.values()),
        "controls",
        sum(r[k]["n"] for r in result.values() for k in wire_check.ARMS if k != "both"),
        "missed by agreement",
        sum(r["both"]["agreement_rule_miss"] for r in result.values()),
        "rejected by strict check",
        sum(r["both"]["reject_preflight"] for r in result.values()),
        "Digital simulation only. HOLD",
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--fetch", action="store_true", help="Check GitHub job records while retained"
    )
    cli.add_argument(
        "--export",
        type=Path,
        help="Reconstruct and check the raw process logs in a new folder",
    )
    cli.add_argument(
        "--repeat-export",
        type=Path,
        help="Reconstruct the second Linux process logs in another new folder",
    )
    cli.add_argument(
        "--local", type=Path, help="Compare with a fresh pair of simulated runs"
    )
    args = cli.parse_args()
    run(**vars(args))
