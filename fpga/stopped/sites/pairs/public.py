"""Bind two original Linux job notices to the public revision and the local samples."""

import argparse
import json
import re
import subprocess
from pathlib import Path

from ..check import MODES, formatted, need, sha
from . import archive, expected
from . import simulate as s

REPO = "nazeeh111/Silicon-Verdict"
RUN = 50696898377
REV = "a5c54b54e16d6cd1033aa2ad6478e55b4edcb528"
JOBS = {"exchange4": 156436686094, "four": 156436686313}
STEPS = (
    "Recheck every single intervention and restore the toolchain",
    "Simulate healthy, single and paired interventions",
    "Compare every observed byte with the decoded expressions",
)
PIN = "3ef34e8aaf7fea9b0f28af002a054e3cbbe4b4fdbaa54a314ead8baf992868bc"
TRANSCRIPT = s.HERE / "linux.json"


def job(mode):
    i = JOBS[mode]
    return {
        "id": i,
        "name": f"pairs ({mode})",
        "run_id": RUN,
        "head_sha": REV,
        "status": "completed",
        "conclusion": "success",
        "html_url": f"https://github.com/{REPO}/actions/runs/{RUN}/job/{i}",
    }


def fetch(cache=None):
    def take(k, path):
        if cache:
            return json.loads((cache / (str(k) + ".json")).read_bytes())
        return json.loads(
            subprocess.check_output(["gh", "api", f"repos/{REPO}/" + path], timeout=120)
        )

    tasks = take("jobs", f"actions/runs/{RUN}/jobs")["jobs"]
    docs = {}
    for mode, number in JOBS.items():
        (case,) = [row for row in tasks if row["id"] == number]
        steps = []
        for head in STEPS:
            (entry,) = [row for row in case["steps"] if row["name"] == head]
            steps.append({k: entry[k] for k in ("name", "conclusion")})
        notes = take(number, f"check-runs/{number}/annotations")
        (obs,) = [n for n in notes if n["title"] == "PairExecution"]
        docs[mode] = {
            "job": {key: case[key] for key in job(mode)},
            "steps": steps,
            "notice": {
                key: obs[key] for key in ("annotation_level", "title", "message")
            },
        }
    return formatted(docs)


def verify(data):
    docs = json.loads(data)
    need(set(docs) == set(MODES) and data == formatted(docs), "missing capture")
    results = {}
    for m, d in docs.items():
        msg = d["notice"]["message"]
        need(
            formatted(d)
            == formatted(
                {
                    "job": job(m),
                    "steps": [
                        {"name": name, "conclusion": "success"} for name in STEPS
                    ],
                    "notice": {
                        "annotation_level": "notice",
                        "title": "PairExecution",
                        "message": msg,
                    },
                }
            ),
            "wrong job, step or notice",
        )
        obj = json.loads(msg)
        need(
            msg == json.dumps(obj, sort_keys=True, separators=(",", ":"))
            and set(obj["outputs"])
            == {"run.log", "samples.bin", "compile.log", "second-disabled.bin"}
            and set(obj["tools"]) == {"compiled_test", "verilator"}
            and all(
                re.fullmatch("[a-f0-9]{64}", v)
                for v in (*obj["tools"].values(), *obj["outputs"].values())
            ),
            "receipt format",
        )
        forecast = expected.read(m)
        need(
            obj["outputs"]["samples.bin"] == forecast["concatenated"]
            and obj["outputs"]["run.log"] == sha(s.expected_log())
            and obj["outputs"]["second-disabled.bin"] == forecast["checks"][1],
            "wrong observation",
        )
        need(
            formatted(obj)
            == formatted(s.identity(m, s.inputs(m), obj["outputs"], obj["tools"])),
            "wrong image or conditions",
        )
        results[m] = obj
    return results


def comparison(local, remote):
    # Tool executables and compiler logs are local observations with their own hashes.
    for key in (
        "plan",
        "mode",
        "contract",
        "inputs",
        "netlist_gzip",
        "compile",
        "cases",
        "pairs",
        "execution",
        "bytes",
        "version",
    ):
        need(local[key] == remote[key], "different input " + key)
    for key in ("samples.bin", "second-disabled.bin", "run.log"):
        need(local["outputs"][key] == remote["outputs"][key], "different output " + key)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--fetch", action="store_true")
    group.add_argument("--cache", type=Path)
    cli.add_argument(
        "--export", type=Path, help="save the selected public notice fields once"
    )
    cli.add_argument(
        "--local", action="store_true", help="replay and compare local sample streams"
    )
    args = cli.parse_args()
    if args.fetch or args.cache:
        data = fetch(args.cache)
        verify(data)
        if args.export:
            with args.export.open("xb") as f:
                f.write(data)
            print("Extract", sha(data))
        else:
            need(TRANSCRIPT.read_bytes() == data, "different job records")
    else:
        need(not args.export, "export needs a source")
        data = TRANSCRIPT.read_bytes()
    if not args.export:
        need(sha(data) == PIN, "different notice digest")
    linux = verify(data)
    for m, doc in linux.items():
        if args.local:
            comparison(archive.check(m, archive.FOLDER), doc)
            print(m, "local captures and Linux output digests agree")
        print(
            m,
            "Linux simulation",
            doc["outputs"]["samples.bin"],
            doc["bytes"],
            "bytes. HOLD",
        )
