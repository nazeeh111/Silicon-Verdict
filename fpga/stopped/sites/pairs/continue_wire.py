"""Continue a stopped local serial simulation at process boundaries.

A new directory and a fresh compilation are mandatory. Old programs are
hashed, never executed. No score or predicted output participates in deciding
where to continue. Each process starts in reset with its own stimulus file.
"""

import argparse
import json
import subprocess
from pathlib import Path

from ..check import MODES, formatted, need, sha
from . import wire as w
from . import wire_delivery as d

RECEIPT = "continuation.json"


def prefix(folder, batches):
    """Return the maximal consecutive successful process prefix or fail closed."""
    complete = []
    halted = None
    for k, rows in batches.items():
        meta = folder / f"{k:02d}.json"
        log = folder / f"{k:02d}.log"
        need(not (meta.is_symlink() or log.is_symlink()), "linked record")
        if halted is not None:
            need(
                not meta.exists() and not log.exists(),
                "records follow an incomplete process",
            )
            continue
        if not meta.exists():
            partial = log.read_bytes() if log.is_file() else None
            need(
                partial is None
                or (
                    b"%Error" not in partial
                    and b"FAIL" not in partial
                    and b"FATAL" not in partial
                ),
                "process error requires review",
            )
            halted = {
                "batch": k,
                "partial_bytes": len(partial or b""),
                "partial_log": sha(partial) if partial is not None else None,
            }
            continue
        payload = log.read_bytes()
        raw = w.read(payload, rows)
        d.trailer(payload)
        ack = {
            "batch": k,
            "status": 0,
            "log": sha(payload),
            "wire": sha(raw),
            "bytes": len(raw),
        }
        need(formatted(ack) == meta.read_bytes(), "prior process did not pass")
        complete.append(ack)
    need(halted is not None, "session already complete")
    return complete, halted


def write(path, raw):
    with path.open("xb") as out:
        out.write(raw)


def match(a, b):
    for key in ("compiled_test", "verilator"):
        need(a[key] == b[key], "fresh compilation does not match " + key)


def audit(mode, folder, files, batches):
    need(
        not (folder / "pins.bin").exists() and not (folder / "trial.json").exists(),
        "check existing result first",
    )
    prior = w.checked(mode, folder, files, batches)
    done, cut = prefix(folder, batches)
    return prior, done, cut


def verify_chain(mode, chain, current, records):
    """Bind earlier prefixes to this build and these process receipts."""

    def digest(v):
        return (
            isinstance(v, str)
            and len(v) == 64
            and all(x in "0123456789abcdef" for x in v)
        )

    need(type(chain) is list and chain and digest(current), "invalid history")
    latest = 0
    former = None
    for entry in chain:
        need(
            type(entry) is dict
            and set(entry)
            == {
                "mode",
                "physical",
                "decision",
                "approved",
                "reused",
                "prefix",
                "restart",
                "prior_build",
                "fresh_build",
            },
            "unknown fields",
        )
        size = entry["reused"]
        cut = entry["restart"]
        need(
            type(size) is int
            and latest <= size <= len(records)
            and type(cut) is dict
            and set(cut) == {"batch", "partial_bytes", "partial_log"}
            and type(cut["batch"]) is int
            and cut["batch"] == size + 1
            and type(cut["partial_bytes"]) is int
            and cut["partial_bytes"] >= 0
            and (
                digest(cut["partial_log"])
                or (cut["partial_log"] is None and cut["partial_bytes"] == 0)
            ),
            "wrong cut",
        )
        need(
            entry["mode"] == mode
            and entry["physical"] is False
            and entry["decision"] == "HOLD"
            and entry["approved"] is False
            and entry["prefix"] == sha(formatted(records[:size]))
            and digest(entry["fresh_build"])
            and digest(entry["prior_build"])
            and (former is None or former == entry["prior_build"]),
            "unverified continuation",
        )
        former = entry["fresh_build"]
        latest = size
    need(former == current, "wrong continuation build")
    return latest


def history(mode, folder):
    record = w.verify(mode, folder)
    src = (folder / RECEIPT).read_bytes()
    chain = json.loads(src)
    need(src == formatted(chain), "noncanonical history")
    inherited = verify_chain(
        mode, chain, sha((folder / "build.json").read_bytes()), record["results"]
    )
    need(inherited < len(record["results"]), "no new process")
    return inherited


def carry(mode, old, target):
    files, batches = w.prepare(mode)
    need(
        old.resolve() != target.resolve() and not old.is_symlink(),
        "different source required",
    )
    before, done, cut = audit(mode, old, files, batches)
    need(not target.exists(), "use a fresh output directory")
    target.mkdir(parents=True, exist_ok=False)
    for name, raw in files.items():
        write(target / name, raw)
    tools = w.compile_model(files, target)
    match(before["tools"], tools)
    write(target / "build.json", formatted(w.identity(mode, files, batches, tools)))
    w.checked(mode, target, files, batches)
    need(
        (before, done, cut) == audit(mode, old, files, batches),
        "source changed during compilation",
    )
    for ack in done:
        stem = f"{ack['batch']:02d}"
        log = (old / (stem + ".log")).read_bytes()
        need(sha(log) == ack["log"], "prior log changed")
        write(target / (stem + ".log"), log)
        write(target / (stem + ".json"), formatted(ack))
    previous = old / RECEIPT
    chain = []
    if previous.exists():
        previous_raw = previous.read_bytes()
        chain = json.loads(previous_raw)
        need(
            previous_raw == formatted(chain)
            and chain
            and chain[-1]["fresh_build"] == sha((old / "build.json").read_bytes()),
            "previous build",
        )
    receipt = {
        "mode": mode,
        "physical": False,
        "decision": "HOLD",
        "approved": False,
        "reused": len(done),
        "prefix": sha(formatted(done)),
        "restart": cut,
        "prior_build": sha(formatted(before)),
        "fresh_build": sha((target / "build.json").read_bytes()),
    }
    verify_chain(mode, [*chain, receipt], receipt["fresh_build"], done)
    write(target / RECEIPT, formatted([*chain, receipt]))
    print(
        mode,
        "replayed",
        len(done),
        "prior process receipts, restarting",
        cut["batch"],
        flush=True,
    )
    for i, rows in batches.items():
        if i < cut["batch"]:
            continue
        path = target / f"{i:02d}.log"
        record = {"batch": i}
        try:
            with path.open("xb") as out:
                run = subprocess.run(
                    w.command(i, rows),
                    cwd=target,
                    stdout=out,
                    stderr=subprocess.STDOUT,
                    timeout=10800,
                    check=False,
                )
            record["status"] = run.returncode
            need(run.returncode == 0, "new process failed")
            payload = w.read(path.read_bytes(), rows)
            record.update(bytes=len(payload), wire=sha(payload))
        except (ValueError, OSError, subprocess.SubprocessError) as error:
            record["failure"] = type(error).__name__
            raise
        finally:
            record["log"] = sha(path.read_bytes())
            write(target / f"{i:02d}.json", formatted(record))
        print(mode, i, len(rows), record["wire"], flush=True)
    trial, buf = w.collect(mode, target, files, batches)
    write(target / "trial.json", formatted(trial))
    write(target / "pins.bin", buf)
    print(mode, len(buf), sha(buf), "digital simulation only. HOLD")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=MODES)
    parser.add_argument("previous", type=Path)
    parser.add_argument("output", type=Path, nargs="?")
    parser.add_argument("--verify", action="store_true")
    opts = parser.parse_args()
    if opts.verify:
        if opts.output is not None:
            parser.error("--verify requires just the completed folder")
        print(
            opts.mode,
            history(opts.mode, opts.previous),
            "reused process receipts verified. HOLD",
        )
    else:
        if not opts.output:
            parser.error("provide the original folder and a new destination")
        carry(opts.mode, opts.previous, opts.output)
