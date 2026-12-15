"""Decode a public solver failure into fixed categories. Never echo log contents."""

import io
import json
import os
import re
import subprocess
import zipfile

REPO = "nazeeh111/Silicon-Verdict"
PATHS = {
    "reproduce.yml",
    "accumulator-devices.yml",
    "recurrence.yaml",
    "fill-demo.yml",
    "checkout.yml",
    "paper.yml",
}
SIGNALS = {
    "missing-file": "FileNotFoundError:",
    "module-missing": "ModuleNotFoundError:",
    "archive-key": "KeyError:",
    "values": "ValueError:",
    "unexpected-type": "TypeError:",
    "no-objects": "fatal: bad object",
    "git-path": "fatal: path",
    "git-object": "fatal: invalid object",
    "compile-error": "LaTeX Error:",
    "tex-overflow": "Overfull",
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
    "gmin-stepping": "Starting dynamic gmin stepping",
    "gmin-completion": "True gmin stepping completed",
    "cktsingular": "Warning: singular",
    "model-warning": "Warning: Model",
    "startup-warning": "Warning: No",
    "timestep-warning": "Warning: Timestep",
    "solver-warning": "Warning: KLU",
    "sparse-warning": "Warning: sparse",
    "convergence-warning": "Warning: convergence",
    "aborted-simulation": "simulation(s) aborted",
    "waveform-missing": "simulator execution",
    "raw-data": "trace data",
    "mechanical": "unexpected feedback macro footprint",
    "layout-failed": "Failed to complete flow",
    "check-failed": "AssertionError:",
    "pin-order": "unexpected PNL statement",
    "library": "missing subcircuit",
    "missing-capture-stream": "type object 'Process' has no attribute 'STDOUT'",
    "prior-replay": "original report",
    "route-count": "route mismatch",
    "log-directory": "FileExistsError:",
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
    "repeat",
    "engine",
    "flow",
    "replay",
    "check_texlive",
    "build",
    "acquire",
    "archive",
    "judgment",
    "issue",
    "assess",
    "check",
    "recount",
    "decisions",
    "score",
    "panels",
    "network",
    "windows",
    "conditional",
    "order",
    "inputs",
    "archives",
    "matrix_audit",
    "evaluation",
}


def categories(log):
    lower = log.lower()
    flags = [name for name, phrase in SIGNALS.items() if phrase.lower() in lower]
    positions = [
        f"{name}.{int(i)}"
        for name, i in re.findall(
            r'File "[^"\n]*/([a-z_]+)\.py", line ([0-9]{1,6})\b', log
        )
        if name in MODULES
    ]
    # Replay names are a closed vocabulary. Never echo log text from a job.
    if "failed, see build/replays/" in log:
        from replay import AUDITS, SUITES

        flags.extend(
            "replay-" + key
            for key, _ in AUDITS + SUITES
            if f"RuntimeError: {key} failed, see build/replays/" in log
        )
    return list(dict.fromkeys(positions))[-12:] + flags


def api(path):
    result = subprocess.run(
        ["gh", "api", "repos/" + REPO + "/actions/" + path],
        capture_output=True,
        timeout=45,
        check=False,
    )
    if result.returncode:
        code = re.search(rb"HTTP ([0-9]{3})", result.stderr)
        raise ValueError("http-" + (code[1].decode() if code else "unavailable"))
    return result.stdout


def readlog(job, base):
    try:
        return api(f"jobs/{job}/logs").decode(errors="replace")
    except ValueError:
        # Runs with multiple jobs require a job-specific attribution.
        if len(json.loads(api(base + "/jobs"))["jobs"]) != 1:
            raise
        with zipfile.ZipFile(io.BytesIO(api(base + "/logs"))) as z:
            items = [
                s
                for s in z.infolist()
                if "/" not in s.filename and s.filename.endswith(".txt")
            ]
            if len(items) != 1 or items[0].file_size > 64 * 1024**2:
                raise ValueError("unrecognized-run-log") from None
            return z.read(items[0]).decode(errors="replace")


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
        log = readlog(job, base)
        print(
            f"::warning title=Failure {rid}::{job} {' '.join(categories(log))}",
            flush=True,
        )


def main():
    ids = os.environ["RUNS"].split()
    if not 1 <= len(ids) <= 8 or not all(re.fullmatch("[0-9]{8,14}", i) for i in ids):
        raise ValueError("invalid IDs")
    failed = False
    for k in ids:
        try:
            classify(k)
        except (
            KeyError,
            AttributeError,
            ValueError,
            TypeError,
            OSError,
            zipfile.BadZipFile,
            subprocess.TimeoutExpired,
        ) as exc:
            failed = True
            msg = str(exc)
            label = (
                msg
                if re.fullmatch(
                    r"http-(?:\d{3}|unavailable)|no failed job|expected a failed original workflow on main|unrecognized-run-log",
                    msg,
                )
                else type(exc).__name__
            )
            print(f"::warning title=Unavailable {k}::{label}", flush=True)
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
