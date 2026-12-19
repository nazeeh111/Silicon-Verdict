"""Bind the established register fixture to the issued CPU covers."""

import argparse
import copy
import itertools
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from unittest.mock import patch

from . import contract, functional, issue
from . import fixed as f
from .experts import p
from .fixed import check, sha

sys.path[:0] = [str(f.HERE.parent / d) for d in ("mirror", "unmapped")]
import engine
import net_check
import signals

RECORDS = f.HERE / "records"
OUT = f.WORK / "records"
PREDICTIONS = f.HERE / "predictions.json"
STAGES = ("prepare", "left", "right")


@contextmanager
def context(data, simulations=None, root=f.WORK, out=OUT):
    """Restrict all patches to this experiment inside one interpreter."""
    check(
        __debug__
        and engine.p is p
        and signals.r.project is p
        and net_check.binding.sha(b"fixture") == sha(b"fixture"),
        "wrong fixture or disabled checks",
    )
    tasks = {
        t: (data["issued"][t]["x"], data["issued"][t]["y"])
        for k in ("sample", "stress", "controls")
        for t in data["draw"][k]
    }
    jobs = tuple(itertools.product(tasks, f.LABELS))
    check(len(jobs) == len(set(jobs)) == 182, "matched job coverage")
    original = p.flow.wrapper

    def wrapper(x, y):
        # 8'd-1 is invalid. 8'd255 implements the same low-byte subtraction.
        return original(x % 256, y % 256)

    class Graph:
        def __init__(self, x, y, method):
            self.name = f.task(x, y)
            self.method = method
            self.item = data["issued"][self.name]["sources"][method]
            self.adders = self.item["word_addsub"]

        def render(self):
            rtl = self.item["rtl"]
            check(sha(rtl.encode()) == self.item["source_sha256"], "source drift")
            return rtl

        def exhaustive(self):
            check(
                simulations is not None, "simulation required before FPGA compilation"
            )
            observed = simulations["cases"][self.name]
            check(
                observed["vectors"] == 65536
                and observed["cases"] == 7
                and observed["sources"][self.method] == sha(self.render().encode()),
                "mismatched simulation",
            )

    with ExitStack() as stack:
        stack.enter_context(
            patch.multiple(
                p,
                BUILD=root,
                OUT=out,
                DATA=RECORDS,
                Graph=Graph,
                TASKS=tasks,
                JOBS=jobs,
                METHODS=f.LABELS,
            )
        )
        for module in (p.flow, p.reader):
            stack.enter_context(patch.object(module, "wrapper", wrapper))
        stack.enter_context(p.tool_context())
        yield p


def fpga(data):
    OUT.mkdir(exist_ok=False, parents=True)
    simulations = functional.run(data, f.WORK / "sim")
    (OUT / "functional.json").write_bytes(f.clean(simulations))
    with context(data, simulations), ThreadPoolExecutor(max_workers=3) as workers:
        items = list(workers.map(engine.execute, p.JOBS))
        meta = {
            "evidence": "fpga_routing_estimate",
            "device_tested": False,
            "approval": False,
            "issue": f.ISSUED,
            "trials": items,
            "tools": {
                cmd: subprocess.check_output(
                    [cmd, flag], text=True, stderr=subprocess.STDOUT
                ).strip()
                for cmd, flag in (("yosys", "-V"), ("nextpnr-ice40", "--version"))
            },
        }
        (OUT / "fpga.json").write_bytes(f.clean(meta))
        check(all(r["success"] for r in items), "incomplete FPGA run")
        p.circuits.screen.write(OUT / "fpga.csv", [r["row"] for r in items])
        reports = {}
        for (t, m), entry in zip(p.JOBS, items, strict=True):
            blob = signals.pack(p, t, m).read_bytes()
            v = signals.inspect(p, t, m, entry, blob)
            check(v["network"]["table"] == data["truth"][t], "FPGA versus frozen table")
            reports[t + "_" + m] = v
        (OUT / "logic.json").write_bytes(f.clean(reports))
        print("Validated FPGA networks", len(reports), flush=True)


def row(blob, t, m, stage):
    r = engine.read(blob, t, m, stage)
    if stage != "prepare":
        _, files = p.reader.unpack(blob)
        r[stage]["connectivity"] = net_check.inspect(files, stage, r[stage])
    return r


def verify_plan(data):
    from . import forecast

    return forecast.verify(data)


def physical(stage, data):
    check(stage in STAGES, "unknown study stage")
    p.flow.pdk(False)
    tools = engine.versions()
    OUT.mkdir(exist_ok=True, parents=True)
    expected = None
    if stage != "prepare":
        spec = verify_plan(data)
        expected = sha(f.clean(spec))
        prior = json.loads((RECORDS / "prepare.json").read_bytes())
        check(tools == prior["tools"], "different ASIC tools")
        engine.prior = {(r["task"], r["method"]): r for r in prior["panel"]}
    with context(data):
        print("ACQUIRE", stage, len(p.JOBS), f.ISSUED, expected, flush=True)
        with ThreadPoolExecutor(max_workers=3) as executor:
            ok = list(executor.map(lambda item: engine.operate(item, stage), p.JOBS))
        check(
            all(ok),
            f"{sum(ok)} of {len(ok)} completed, retain failures and block primary comparison",
        )
        panel = []
        for t, m in p.JOBS:
            item = row((OUT / (t + "_" + m + ".json")).read_bytes(), t, m, stage)
            if stage != "prepare":
                check(
                    {k: v for k, v in item.items() if k != stage} == engine.prior[t, m],
                    "mapping drift",
                )
            check(
                item["rtl"] == data["issued"][t]["sources"][m]["source_sha256"],
                "unissued source",
            )
            panel.append(item)
            print(
                stage,
                t,
                m,
                item["ideal"]["period_fs"],
                item.get(stage, {}).get("eligible"),
                flush=True,
            )
    raw = f.clean(
        {
            "schema": "sv-cut-1",
            "evidence": "asic_model",
            "device_tested": False,
            "approval": False,
            "stage": stage,
            "tools": tools,
            "issue": f.ISSUED,
            "prediction": expected,
            "panel": panel,
        }
    )
    (OUT / (stage + ".json")).write_bytes(raw)
    print("COMPLETE", stage, len(panel), sha(raw), flush=True)


def diagnostic(data):
    """One additional compiler intervention, never a primary selector option."""
    t = contract.DIFF
    alt = contract.failure(data)[t]["zero"]
    source = copy.deepcopy(data["issued"][t])
    z = source["sources"]["zero"]
    check(z["source_sha256"] != alt["source_sha256"], "no distinct compiler diagnostic")
    z.update(rtl=alt["rtl"], source_sha256=alt["source_sha256"])
    return {**data, "issued": {**data["issued"], t: source}}


def supplementary(data, stage):
    t = contract.DIFF
    job = t, "zero"
    root = f.WORK / "separate"
    out = OUT / "separate"
    out.mkdir(exist_ok=True)
    other = diagnostic(data)
    sim = None
    if stage == "fpga":
        sim = {"cases": {t: functional.simulate(root / "sim", t, other["issued"][t])}}
    with context(other, sim, root=root, out=out):
        if stage == "fpga":
            r = engine.execute(job)
            check(r["success"] is True, "alternate FPGA route")
            v = signals.inspect(p, *job, r, signals.pack(p, *job).read_bytes())
            check(v["network"]["table"] == data["truth"][t], "alternate FPGA mismatch")
            item = {"simulation": sim["cases"][t], "trial": r, "logic": v}
        else:
            if stage != "prepare":
                prior = json.loads((RECORDS / "separate/prepare.json").read_bytes())
                engine.prior = {job: prior["item"]}
            check(engine.operate(job, stage), "alternate ASIC evaluation")
            item = row((out / (t + "_zero.json")).read_bytes(), t, "zero", stage)
            if stage != "prepare":
                check(
                    {k: v for k, v in item.items() if k != stage} == engine.prior[job],
                    "changed alternate",
                )
        record = {
            "stage": stage,
            "primary": False,
            "device_tested": False,
            "approval": False,
            "native_control": contract.DIGEST,
            "task": t,
            "method": "zero",
            "item": item,
        }
        (out / (stage + ".json")).write_bytes(f.clean(record))
        print("Compiler diagnostic", t, stage, flush=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=("fpga", "verify", *STAGES))
    stage = cli.parse_args().stage
    data = issue.read()
    if stage == "fpga":
        fpga(data)
        supplementary(data, "fpga")
    elif stage == "verify":
        verify_plan(data)
    else:
        physical(stage, data)
        supplementary(data, stage)


if __name__ == "__main__":
    main()
