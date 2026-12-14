"""Decode a public solver failure into fixed categories. Never echo log contents."""

import json
import os
import re
import subprocess

REPO = "nazeeh111/Silicon-Verdict"
PATHS = {"reproduce.yml", "accumulator-devices.yml", "recurrence.yaml", "fill-demo.yml"}
SIGNALS = {
    "matrix-unconfirmed": "unverified solver",
    "klu": "Using KLU as Direct Linear Solver",
    "sparse": "Using SPARSE 1.3 as Direct Linear Solver",
    "matrix-order": "reordering matrix",
    "unknown-option": "unknown option",
    "dynamic-gmin": "Dynamic gmin stepping failed",
    "true-gmin": "True gmin stepping failed",
    "source-stepping": "source stepping",
    "singular": "singular matrix",
    "iteration": "iteration limit",
    "small-step": "timestep too small",
    "interrupted": "analysis aborted",
    "diagnostic": "unresolved solver diagnostic",
    "usage": "Warning:",
    "tolerance": "tolerance",
    "crash": "Segmentation fault",
    "memory": "memory required (",
    "timeout": "TimeoutExpired:",
    "initial": "Initial Transient Solution",
    "waveform": "No. of Data Rows",
    "completion": "SV_TRANSIENT_COMPLETE",
    "raw-data": "trace data",
    "mechanical": "unexpected feedback macro footprint",
    "layout-failed": "Failed to complete flow",
    "check-failed": "AssertionError:",
    "pin-order": "unexpected PNL statement",
    "library": "missing subcircuit",
    "termination": "process completed with exit code",
}
MODULES = {
    "simulator",
    "journal",
    "matrix",
    "joint",
    "trials",
    "caseview",
    "integrated",
    "device",
    "devices",
    "drc",
    "forecast",
    "study",
    "delivery",
    "evidence",
    "budget",
    "exercise",
    "projection",
    "coverage",
    "sampler",
    "conditioned",
    "records",
    "fit",
    "rank",
    "proof",
    "net",
    "chains",
    "solver",
    "library",
    "setup",
    "audit",
    "layout",
    "verify",
    "stage",
    "run",
    "history",
    "testbench",
    "derates",
    "timing",
    "matrix_audit",
    "evaluation",
}


def categories(log):
    flags = [name for name, phrase in SIGNALS.items() if phrase.lower() in log.lower()]
    positions = [
        f"{name}.{int(i)}"
        for name, i in re.findall(
            r'File "[^"\n]*/([a-z_]+)\.py", line ([0-9]{1,6})\b', log
        )
        if name in MODULES
    ]
    return list(dict.fromkeys(positions))[-12:] + flags


def api(path):
    result = subprocess.run(
        ["gh", "api", "repos/" + REPO + "/actions/" + path],
        capture_output=True,
        timeout=45,
        check=False,
    )
    if result.returncode:
        raise ValueError("solver record unavailable")
    return result.stdout


def classify(rid):
    base = "runs/" + rid
    r = json.loads(api(base))
    if not (
        str(r["id"]) == rid
        and r["conclusion"] == "failure"
        and r["run_attempt"] == 1
        and r["path"] in {".github/workflows/" + n for n in PATHS}
        and r["head_repository"]["full_name"] == r["repository"]["full_name"] == REPO
        and not r["repository"]["private"]
        and r["actor"]["login"] == "nazeeh111"
        and r["head_branch"] == "main"
        and r["event"] == "workflow_dispatch"
    ):
        raise ValueError("expected a failed original workflow on main")
    jobs = json.loads(api(base + "/jobs"))["jobs"]
    selected = [
        j for j in jobs if j["conclusion"] == "failure" and j["run_id"] == int(rid)
    ]
    if not selected:
        raise ValueError("no failed job")
    for j in selected:
        job = int(j["id"])
        log = api(f"jobs/{job}/logs").decode(errors="replace")
        print(f"::notice title=Failure {rid}::{job} {' '.join(categories(log))}")


def main():
    ids = os.environ["RUNS"].split()
    if not 1 <= len(ids) <= 8 or not all(re.fullmatch("[0-9]{8,14}", i) for i in ids):
        raise ValueError("invalid IDs")
    for k in ids:
        classify(k)


if __name__ == "__main__":
    main()
