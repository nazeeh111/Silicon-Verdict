"""Per-candidate standard-cell mapping with a second proof after technology mapping."""

import argparse
import concurrent.futures
import hashlib
import json
import os
import subprocess
import sys
from library import ROOT, LIB, verify

sys.path.insert(1, str(ROOT / "scripts"))
from designs import METHODS, TASKS, render, miter

OUT = ROOT / "build" / "sg13"
MODES = ("standard", "fast")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def build(key):
    task, method, mode = key
    if task not in TASKS or method not in METHODS or mode not in MODES:
        raise ValueError("implementation outside the frame")
    path = OUT / task / method / mode
    path.mkdir(exist_ok=True, parents=True)
    lib = os.path.relpath(LIB["tt"], path)
    rtl = render(task, method)
    (path / "dut.v").write_text(rtl)
    (path / "miter.v").write_text(miter(task))
    flag = "-script +strash;dretime;map " if mode == "fast" else ""
    flow = f"""read_verilog dut.v
synth -top dut -flatten -noabc
read_liberty -lib -ignore_miss_func {lib}
abc {flag}-liberty {lib}
clean
check -assert
stat -liberty {lib}
write_json net.json
write_verilog -noattr net.v
design -reset
read_liberty -ignore_miss_func {lib}
read_verilog net.v miter.v
prep -top miter -flatten
sat -verify -prove mismatch 0 -show a,b
"""
    (path / "flow.ys").write_text(flow)
    with (path / "map.log").open("wb") as stream:
        subprocess.run(
            ["yosys", "-s", "flow.ys"],
            cwd=path,
            stdout=stream,
            stderr=subprocess.STDOUT,
            check=True,
            timeout=300,
        )
    log = (path / "map.log").read_text()
    if log.count("SAT proof finished - no model found: SUCCESS!") != 1:
        raise ValueError("Missing positive solver receipt")
    dut = json.loads((path / "net.json").read_text())["modules"]["dut"]
    if not dut["cells"] or any(
        not c["type"].startswith("sg13g2_") for c in dut["cells"].values()
    ):
        raise ValueError("unmapped logic")
    # The canonical payload excludes names specific to a machine or Yosys log.
    network = {
        "ports": dut["ports"],
        "gates": [[c["type"], c["connections"]] for c in dut["cells"].values()],
    }
    record = dict(
        task=task,
        method=method,
        mapper=mode,
        proof="pass",
        rtl=sha(rtl.encode()),
        proof_input=sha(miter(task).encode()),
        flow=sha(flow.encode()),
        cells=len(network["gates"]),
        net_sha256=sha(json.dumps(network, sort_keys=True).encode()),
    )
    (path / "proof.json").write_text(json.dumps(record, sort_keys=True) + "\n")
    print(task, method, mode, record["cells"], "PASS", flush=True)
    return record


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--jobs", type=int, default=3)
    args = p.parse_args()
    verify()
    cases = [(t, m, mode) for t in TASKS for m in METHODS for mode in MODES]
    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        records = list(pool.map(build, cases))
    (OUT / "proofs.json").write_text(
        json.dumps(
            {
                "yosys": subprocess.check_output(["yosys", "-V"], text=True).strip(),
                "cases": records,
            },
            indent=2,
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
