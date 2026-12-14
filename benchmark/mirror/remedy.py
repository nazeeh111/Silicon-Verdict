"""Redo the six registered policies on exactly the same source graphs and pins."""

import json
import shutil
import subprocess
import traceback
from concurrent.futures import ThreadPoolExecutor

import analysis_lock
import binding
import engine
import interconnect
import predict
import programs as p
from programs import BUILD, METHODS, OUT, encoded, require

PROTOCOL = "f4118bab8a20b093d0b65da2059cbe8719d469429410952df9da02abbbe93e54"
TARGET = "k27x31"
FIXED = {
    "base": "",
    "thin": "-max_res 1 ",
    "via": "-no_merge_via_res ",
    "both": "-max_res 1 -no_merge_via_res ",
}
DENSITY = {"spread": "0.55", "dense": "0.65"}
POLICIES = (*FIXED, *DENSITY)
SIDES = ("left", "right")
OUTPUT = "remedy.json"


def script(policy):
    source = (p.SV4 / "route.tcl").read_text()
    if policy in DENSITY:
        key = "global_placement -density "
        old, new = key + "0.60", key + DENSITY[policy]
    else:
        old = "extract_parasitics -ext_model_file"
        new = "extract_parasitics " + FIXED[policy] + "-ext_model_file"
    require(source.count(old) == 1, "unexpected Tcl")
    return source.replace(old, new)


def case(policy, method):
    require(policy in POLICIES and method in METHODS, "unplanned intervention")
    return policy + "_" + method


def acquire(policy, method, origin):
    job = BUILD / case(policy, method)
    state = {"task": TARGET, "method": method, "policy": policy, "success": False}
    try:
        state["mapped_proof"] = p.flow.mapped(job, *p.TASKS[TARGET], method)
        p.flow.analyze(job, "net.v", "tt")
        require(
            p.hashfile(job / "net.v") == origin["mapped"]
            and p.hashfile(job / "dut.v") == origin["rtl"],
            "mapping drift",
        )
        for side in SIDES:
            state[side] = p.flow.layout(job, side)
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
        print("FAILED", policy, method, state["failure"], flush=True)
    finally:
        p.flow.archive(job, state)
    return state["success"]


def reduced(blob, policy, method, origin):
    mark, data = p.reader.unpack(blob)
    require(
        (mark["task"], mark["method"], mark["policy"], mark["success"])
        == (TARGET, method, policy, True),
        "incomplete route",
    )
    require(
        p.reader.prepare(data, "mirror", TARGET, method) == origin,
        "mapping or timing drift",
    )
    require({k.split("/")[0] for k in data if "/" in k} == set(SIDES), "pinouts")
    result = {}
    for key in SIDES:
        side = p.reader.physical(data, key)
        graph = interconnect.graph(data[key + "/routed.spef"])
        require(graph["nets"] == side["nets"], "different network size")
        result[key] = {
            "assessment": side,
            "connectivity": graph,
            "strict": predict.qualifying(side),
        }
    return result


def summary(read, originals, versions):
    rows = {}
    for policy in POLICIES:
        for m in METHODS:
            ident = case(policy, m)
            row = reduced(read(ident + ".json"), policy, m, originals[m])
            rows[ident] = row
            if policy in FIXED:
                for pin in SIDES:
                    for k in ("def_sha256", "net_sha256"):
                        require(
                            row[pin]["assessment"][k]
                            == rows[case("base", m)][pin]["assessment"][k],
                            "different fixed layout",
                        )
    return {
        "schema": "mirror-recovery-1",
        "task": TARGET,
        "plan": PROTOCOL,
        "tools": versions,
        "script_sha256": {k: binding.sha(script(k).encode()) for k in POLICIES},
        "results": rows,
        "device_tested": False,
        "manufacture": False,
        "evidence": "asic_model",
        "post_outcome": True,
    }


def prior():
    require(
        p.hashfile(p.BASE / "incomplete/plan.md") == PROTOCOL and analysis_lock.check(),
        "missing plan",
    )
    source = {v["method"]: v for v in binding.reduced("prepare") if v["task"] == TARGET}
    require(set(source) == set(METHODS), "originals")
    return source


def run():
    engine.guard("right")
    p.flow.pdk(False)
    v = engine.versions()
    require(
        v == json.loads((p.DATA / "prepare.json").read_bytes())["tools"],
        "EDA version mismatch",
    )
    originals = prior()
    OUT.mkdir(parents=True, exist_ok=False)
    completed = []
    with p.tool_context():
        try:
            for policy in POLICIES:
                folder = BUILD / (policy + "-scripts")
                folder.mkdir()
                for name in ("read.tcl", "design.sdc"):
                    shutil.copyfile(p.SV4 / name, folder / name)
                (folder / "route.tcl").write_text(script(policy))
                p.flow.BASE = folder
                with ThreadPoolExecutor(max_workers=3) as pool:
                    work = [
                        pool.submit(acquire, policy, m, originals[m]) for m in METHODS
                    ]
                    completed.extend(j.result() for j in work)
                print(policy, sum(completed), len(completed), flush=True)
        finally:
            p.flow.BASE = p.SV4
        require(all(completed) and len(completed) == 36, "retaining incomplete run")
        data = summary(lambda name: (OUT / name).read_bytes(), originals, v)
    payload = encoded(data)
    (OUT / OUTPUT).write_bytes(payload)
    for name, row in data["results"].items():
        print(
            name,
            [
                (
                    s,
                    r["assessment"]["eligible"],
                    r["strict"],
                    len(r["connectivity"]["disconnected"]),
                )
                for s, r in row.items()
            ],
        )
    print("FINISHED", binding.sha(payload))


if __name__ == "__main__":
    run()
