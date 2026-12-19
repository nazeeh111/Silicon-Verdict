"""Run a predeclared task on Linux. The prospective side has no route step."""

import argparse
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed

from manufacturing.records import require

from . import blocks, eda, inspect_run, issue, model

STAGES = ("prior", "new")


def jobs(group, phase, target):
    require(
        phase in STAGES and (phase == "prior") == (group["population"] == "prior"),
        "phase mismatch",
    )
    require(target in ("fpga", "asic"), "tool")
    sides = ("left", "right") if phase == "prior" and target == "asic" else (None,)
    return [
        (group["decisions"][m]["task"], target, side)
        for m in blocks.METHODS
        if group["decisions"][m]["alias"] == m
        for side in sides
    ]


def run(case, phase, target, workers):
    tasks = issue.read()["tasks"]
    require(case in tasks, "unregistered task")
    model.locked()
    work = jobs(tasks[case], phase, target)
    if target == "asic":
        eda.sv4.pdk(False)
        lef = eda.sv4.PDK / "lef/sg13cmos5l_stdcell.lef"
        require(inspect_run.area_table(lef.read_text()) == inspect_run.areas(), "LEF")
    print(case, phase, target, len(work), "jobs", flush=True)
    failed = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        ahead = {pool.submit(eda.execute, *task): task for task in work}
        for f in as_completed(ahead):
            task, _, side = ahead[f]
            try:
                f.result()
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as e:
                failed.append((task["method"], side))
                print("Failure", failed[-1], str(e)[-450:], flush=True)
    require(not failed, f"{case} failures {failed}")
    print(case, phase, target, len(work), "complete", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=["fpga", "asic"])
    parser.add_argument("phase", choices=STAGES)
    parser.add_argument("case")
    parser.add_argument("--workers", type=int, choices=[1, 2, 3], default=3)
    a = parser.parse_args()
    run(a.case, a.phase, a.target, a.workers)
