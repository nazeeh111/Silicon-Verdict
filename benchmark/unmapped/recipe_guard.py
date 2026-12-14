"""Audit the copies of every map command, SAT script and routed arithmetic oracle."""

import argparse
import json
import re
from collections import Counter
from hashlib import sha256
from pathlib import Path


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(v):
    return sha256(v).hexdigest()


def library(depth):
    return "../" * depth + ".work/cmos/lib/sg13cmos5l_stdcell_typ_1p20V_25C.lib"


def mapper(depth):
    db = library(depth)
    return f"""read_verilog dut.v
synth -top dut -flatten -noabc
read_liberty -lib -ignore_miss_func {db}
abc -liberty {db}
clean
check -assert
read_verilog wrapper.v
hierarchy -check -top wrapper
flatten
splitnets
opt_clean -purge
check -assert
stat -liberty {db}
write_verilog -noattr -noexpr net.v
"""


def prover(depth, net):
    return f"""read_liberty -ignore_miss_func {library(depth)}
read_verilog {net} oracle.v
prep -top check -flatten
async2sync
dffunmap
opt_clean
check -assert
sat -verify -set rstn 1 -seq 3 -prove-skip 2 -prove wrong 0 -show a,b
sat -set rstn 1 -seq 3 -prove-skip 2 -prove mutation 0 -show a,b
"""


def verify(project, t, m, phase, receipt, files, depth=3, full=False):
    need(
        (receipt["task"], receipt["method"], receipt["stage"]) == (t, m, phase)
        and phase in ("prepare", "left", "right"),
        "phase binding",
    )
    x, y = project.TASKS[t]
    spec, oracle = project.flow.wrapper(x, y)
    need(
        files["dut.v"] == project.Graph(x, y, m).render()
        and files["wrapper.v"] == spec
        and files["oracle.v"] == oracle
        and files["map.ys"] == mapper(depth)
        and files["proof.ys"] == prover(depth, "net.v"),
        "wrong original or recipe",
    )
    project.reader.proof(files["proof.log"])
    need(receipt["mapped_proof"] == project.reader.PROOF, "mapped assertion status")
    logs = ["map.log", "proof.log"]
    diagnostics = Counter()
    if phase != "prepare":
        sub = phase + "/"
        if receipt["success"] or sub + "oracle.v" in files:
            need(files[sub + "oracle.v"] == oracle, "routed reference differs")
        if receipt["success"] or sub + "proof.ys" in files:
            need(
                files[sub + "proof.ys"] == prover(depth + 1, "routed.v"),
                "routed proof differs",
            )
        if receipt["success"]:
            project.reader.proof(files[sub + "proof.log"])
            need(receipt[phase] == project.reader.PROOF, "routed assertion status")
            logs.append(sub + "proof.log")
        for line in files.get(sub + "route.log", "").splitlines():
            if "DRT-0349" in line or "RCX-0514" in line:
                diagnostics[line.strip()] += 1
    if full:
        for log in logs:
            need(
                "End of script." in files[log]
                and re.search(r"(?m)^Yosys \d", files[log])
                and "ERROR:" not in files[log],
                "incomplete log " + log,
            )
    return diagnostics


def audit(fetch=False):
    import evidence
    import issue

    from asic.recurrence import archives

    frame, ledger = issue.verify()
    summary = {}
    with issue.toolchain(frame, ledger) as p:
        before = {}
        for phase in ("prepare", "left", "right"):
            key = "rewrite-" + phase
            record = json.loads((issue.DATA / (key + ".json")).read_bytes())
            need(
                digest((issue.DATA / (key + ".json")).read_bytes())
                == evidence.PINS[phase],
                "changed archive",
            )
            files = archives.raw(record, key, fetch)
            counts = Counter()
            controls = Counter()
            passed = 0
            for t, m in p.JOBS:
                metadata, data = p.reader.unpack(
                    files[evidence.PREFIX + t + "_" + m + ".json"]
                )
                msg = verify(p, t, m, phase, metadata, data)
                passed += int(metadata["success"])
                mapped = {
                    k: digest(v.encode()) for k, v in data.items() if "/" not in k
                }
                need(
                    len(mapped) == 13 and before.setdefault((t, m), mapped) == mapped,
                    "different preparation files",
                )
                counts.update(msg)
                if phase == "prepare":
                    continue
                for f, bad in (
                    ("oracle.v", "routed reference differs"),
                    ("proof.ys", "routed proof differs"),
                ):
                    k = phase + "/" + f
                    if k not in data:
                        continue
                    try:
                        verify(p, t, m, phase, metadata, {**data, k: data[k] + "\\n"})
                    except ValueError as exc:
                        need(str(exc) == bad, "unrelated rejection")
                        controls[f] += 1
                    else:
                        raise ValueError("edited routed file accepted")
            summary[phase] = {
                "jobs": len(p.JOBS),
                "complete": passed,
                "alterations_rejected": dict(controls),
                "messages": dict(counts),
                "receipt": evidence.PINS[phase],
            }
            print(phase, passed, controls, flush=True)
    return {
        "schema": "sv-rewrite-recipe-audit-1",
        "preparations": len(before),
        "stages": summary,
        "physical": False,
        "approved": False,
        "asic_logs": "filtered except route.log",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    data = (json.dumps(audit(args.fetch), sort_keys=True, indent=2) + "\n").encode()
    file = Path(__file__).resolve().parent / "records/commands.json"
    if args.record:
        with file.open("xb") as out:
            out.write(data)
    need(file.read_bytes() == data, "wrong recipe audit")
    print(digest(data))
