"""Acquire a complete serial panel without consulting any forecast rows.

The clean path length observed by this harness determines how many separate
one-loss runs to request. A changed length is a reportable discrepancy.
"""

import argparse
import json
from itertools import combinations
from pathlib import Path

from ....check import formatted, need, sha
from ... import simulate, wire
from ..controller import MODES, Library
from . import engine

HERE = Path(__file__).resolve().parent
PIN = "06e278714592e3d0f6ddf26c62c082fefbd372e3"
PLAN = "fbf7a4f32bbe7bbb79bc9c42e0a49f114b3496157dab027a2452dbb779fefff6"


def labels(part):
    need(type(part) is int and 0 <= part < 3, "unknown part")
    jobs = [(i, 0) for i in range(43)] + list(combinations(range(1, 42), 2))
    return [(i, a, b) for i, (a, b) in enumerate(jobs) if i != 42 and i % 3 == part]


def proof(mode, part, tools, pins, log, ends, files):
    need(mode in MODES and part in range(3) and len(pins) % 296 == 0, "panel framing")
    need(sha((HERE / "plan.md").read_bytes()) == PLAN, "wrong protocol")
    return {
        "mode": mode,
        "part": part,
        "version": simulate.VERSION,
        "freeze": PIN,
        "plan": PLAN,
        "sources": simulate.hashes(files),
        "build": wire.BUILD,
        "tools": tools,
        "cases": len(labels(part)),
        "paths": len(ends.splitlines()),
        "frames": len(pins) // 37,
        "transactions": len(pins) // 296,
        "raw_bytes": len(pins),
        "pins": sha(pins),
        "log": sha(log),
        "boundaries": sha(ends),
        "physical": False,
        "approved": False,
        "decision": "HOLD",
    }


def panel(root, mode, part):
    need(sha((HERE / "plan.md").read_bytes()) == PLAN, "protocol")
    files = engine.sources(mode)
    cases = labels(part)
    lib = Library()
    root.mkdir(exist_ok=False, parents=True)
    for name, blob in files.items():
        (root / name).write_bytes(blob)
    print(mode, part, "compile", len(cases), "labels", flush=True)
    tools = wire.compile_model(files, root)
    (root / "tools.json").write_bytes(formatted(tools))
    print(mode, part, "tools", tools, flush=True)
    count = 0
    with (
        (root / "pins.bin").open("xb") as fp,
        (root / "sim.log").open("xb") as log,
        (root / "traces.csv").open("xb") as runs,
    ):
        for j, (case, a, b) in enumerate(cases):
            for policy in ("joint", "healthy"):
                k = 0
                maximum = 0
                while k <= maximum:
                    try:
                        inputs = engine.acquire(
                            root, mode, a, b, lib, policy, k, fp, log
                        )
                    except BaseException:
                        print(
                            "incomplete",
                            mode,
                            part,
                            case,
                            a,
                            b,
                            policy,
                            k,
                            fp.tell(),
                            flush=True,
                        )
                        raise
                    if not k:
                        maximum = len(inputs)
                    # Status is written only after a clean simulator exit. Each
                    # record ties the selected interventions to a byte interval.
                    end = [case, a, b, policy, k, fp.tell(), log.tell(), 0]
                    runs.write((",".join(map(str, end)) + "\n").encode("ascii"))
                    runs.flush()
                    k += 1
                    count += 1
            if j % 8 == 0 or j + 1 == len(cases):
                print(
                    mode,
                    part,
                    "cases",
                    j + 1,
                    "paths",
                    count,
                    "transactions",
                    fp.tell() // 296,
                    flush=True,
                )
    data = proof(
        mode,
        part,
        tools,
        (root / "pins.bin").read_bytes(),
        (root / "sim.log").read_bytes(),
        (root / "traces.csv").read_bytes(),
        files,
    )
    (root / "receipt.json").write_bytes(formatted(data))
    print("Serial data", data["pins"], data["paths"], "paths. Digital only.")


def read(root):
    data = (root / "receipt.json").read_bytes()
    record = json.loads(data)
    mode = record["mode"]
    for key, expected in engine.sources(mode).items():
        need((root / key).read_bytes() == expected, "fixture identity")
    tools = json.loads((root / "tools.json").read_bytes())
    need(
        simulate.digest(root / "test") == tools["compiled_test"]
        and simulate.digest(root / "build.log") == tools["compiler_log"],
        "changed compiler products",
    )
    return (
        record,
        (root / "pins.bin").read_bytes(),
        (root / "sim.log").read_bytes(),
        (root / "traces.csv").read_bytes(),
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode", choices=MODES)
    ap.add_argument("part", type=int, choices=range(3))
    ap.add_argument("root", type=Path)
    args = ap.parse_args()
    panel(args.root, args.mode, args.part)
