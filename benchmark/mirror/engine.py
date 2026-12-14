"""Acquire exactly one stage. All per-graph archives are data only."""

import argparse
import json
import subprocess
import traceback
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path

import programs as p

IMAGE = "ghcr.io/librelane/librelane@sha256:95c84e53d1859d0c2a1a766038679845b0cfd215d317785880c909d949818e07"
SOLVED = "SAT proof finished - no model found: SUCCESS!"


def guard(stage):
    p.core_check()
    if stage in ("left", "right"):
        from predict import verify_before

        verify_before(stage)


def execute(item):
    t, m = item
    job = p.circuits.OUT / t / m
    try:
        row = p.circuits.route(p.circuits.build(item))
        raw = {}
        for seed in (11, 29, 47):
            report = job / f"route-{seed}.json"
            item = json.loads(report.read_bytes())
            raw[seed] = {"sha256": p.hashfile(report), "fmax": item["fmax"]}
        src = (job / "dut.v").read_bytes()
        proof = (job / "yosys.log").read_text()
        lines = [s.strip() for s in proof.splitlines() if "SAT proof finished" in s]
        p.require(lines == [SOLVED], "unexpected SAT control")
        return {
            "success": True,
            "row": row,
            "routes": raw,
            "source": sha256(src).hexdigest(),
            "pcf": p.hashfile(job / "pins.pcf"),
            "sat": lines,
        }
    except (
        RuntimeError,
        ValueError,
        KeyError,
        OSError,
        AssertionError,
        subprocess.SubprocessError,
    ):
        reason = traceback.format_exc()[-2400:]
        print("FAILED", t, m, reason, flush=True)
        return {"success": False, "task": t, "method": m, "error": reason}


def fpga():
    p.OUT.mkdir(exist_ok=False, parents=True)
    with p.tool_context(), ThreadPoolExecutor(max_workers=3) as workers:
        results = list(workers.map(execute, p.JOBS))
    (p.OUT / "fpga.json").write_bytes(p.encoded(results))
    p.require(all(r["success"] for r in results), "incomplete FPGA population")
    p.circuits.screen.write(p.OUT / "fpga.csv", [r["row"] for r in results])
    print("306 source proofs and 918 FPGA periods, no ASIC placement")


def operate(item, stage):
    t, m = item
    root = p.BUILD / (t + "_" + m)
    state = {"task": t, "method": m, "stage": stage, "success": False}
    try:
        state["mapped_proof"] = p.flow.mapped(root, *p.TASKS[t], m)
        p.flow.analyze(root, "net.v", "tt")
        if stage in ("left", "right"):
            required = prior[item]
            p.require(
                p.hashfile(root / "net.v") == required["mapped"]
                and p.hashfile(root / "dut.v") == required["rtl"],
                "preparation mismatch",
            )
            # Compare the timing evidence before consulting the new placement.
            p.flow.archive(root, state)
            _, files = p.reader.unpack((p.OUT / (root.name + ".json")).read_bytes())
            before = p.reader.prepare(files, "mirror", t, m)
            p.require(before == required, "changed mapped timing or controls")
            state[stage] = p.flow.layout(root, stage)
        state["success"] = True
    except (
        RuntimeError,
        ValueError,
        KeyError,
        OSError,
        AssertionError,
        subprocess.SubprocessError,
    ):
        state["failure"] = traceback.format_exc()[-3000:]
        print("FAILED", stage, t, m, state["failure"], flush=True)
    p.flow.archive(root, state)
    return state["success"]


def read(blob, t, m, stage):
    r = p.reader
    mark, data = r.unpack(blob)
    p.require(
        (mark["task"], mark["method"], mark["stage"], mark["success"])
        == (t, m, stage, True),
        "tool status",
    )
    result = r.prepare(data, "mirror", t, m)
    sides = {Path(k).parts[0] for k in data if "/" in k}
    p.require(
        sides == ({stage} if stage in p.flow.ORIENT else set()), "unrequested placement"
    )
    if sides:
        result[stage] = r.physical(data, stage)
    return result


def versions():
    def version(*args):
        return subprocess.check_output(list(args), text=True).strip()

    return {
        "image": IMAGE,
        "yosys": version("yosys", "-V"),
        "openroad": version("openroad", "-version"),
        "sta": version("sta", "-version"),
    }


def physical(stage):
    global prior
    p.flow.pdk(False)
    p.OUT.mkdir(exist_ok=True, parents=True)
    if stage != "prepare":
        data = json.loads((p.DATA / "prepare.json").read_bytes())
        p.require(versions() == data["tools"], "implementation toolchain mismatch")
        prior = {(r["task"], r["method"]): r for r in data["panel"]}
    with p.tool_context():
        print("GUARD", stage, len(p.JOBS), "only", flush=True)
        with ThreadPoolExecutor(max_workers=3) as executor:
            good = list(executor.map(lambda item: operate(item, stage), p.JOBS))
        p.require(all(good), f"only {sum(good)}/{len(good)} succeeded")
        panel = []
        for t, m in p.JOBS:
            row = read((p.OUT / (t + "_" + m + ".json")).read_bytes(), t, m, stage)
            if stage != "prepare":
                p.require(
                    {k: v for k, v in row.items() if k != stage} == prior[t, m],
                    "mapping drift",
                )
            print(
                stage,
                t,
                m,
                row["ideal"]["period_fs"],
                row.get(stage, {}).get("eligible"),
                flush=True,
            )
            panel.append(row)
    result = {
        "schema": "mirror-placement-1",
        "tools": versions(),
        "evidence": "asic_model",
        "device_tested": False,
        "approval": False,
        "stage": stage,
        "panel": panel,
    }
    raw = p.encoded(result)
    name = stage + ".json"
    (p.OUT / name).write_bytes(raw)
    for file in [name] + (["fpga.csv", "fpga.json"] if stage == "prepare" else []):
        path = p.DATA / file
        if path.exists():
            p.require(
                path.read_bytes() == (p.OUT / file).read_bytes(),
                "receipt drift " + file,
            )
    print("COMPLETE", name, len(panel), sha256(raw).hexdigest())


if __name__ == "__main__":
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("stage", choices=("fpga", "prepare", "left", "right"))
    choice = arg.parse_args().stage
    guard(choice)
    if choice == "fpga":
        fpga()
    else:
        physical(choice)
