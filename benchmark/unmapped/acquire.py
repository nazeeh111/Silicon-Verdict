"""Reconstruct the committed architecture before a matched experiment."""

import argparse
import csv
import io
import json
import math
import statistics
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import issue
import rewrite as r
import signals
from rewrite import encoded, hashfile, require

sys.path.insert(0, str(r.MIRROR))
import engine
import net_check

OPT = r.METHODS
PREPARE = issue.DATA / "prepare.json"
NEXT = issue.DATA / "before-layout.json"
STAGES = ("prepare", "left", "right")


def fpga(inputs, p):
    """Prove each combinational graph. Use the public pin and seed order."""
    issue.OUT.mkdir(exist_ok=False, parents=True)
    with ThreadPoolExecutor(max_workers=3) as workers:
        data = list(workers.map(engine.execute, p.JOBS))
    for t, m in p.JOBS:
        signals.pack(p, t, m)
    meta = {
        "schema": "sv-before-fpga-1",
        "physical": False,
        "approved": False,
        "evidence": "fpga_routing_estimate",
        "source": hashfile(issue.LOCK),
        "tools": {
            k: subprocess.check_output(
                [k, flag], stderr=subprocess.STDOUT, text=True
            ).strip()
            for k, flag in (("yosys", "-V"), ("nextpnr-ice40", "--version"))
        },
        "trials": data,
    }
    (issue.OUT / "fpga.json").write_bytes(encoded(meta))
    require(all(v["success"] for v in data), "missing FPGA trial")
    p.circuits.screen.write(issue.OUT / "fpga.csv", [v["row"] for v in data])
    verify_ice(inputs, p, meta, (issue.OUT / "fpga.csv").read_bytes())
    report = {}
    for (t, m), item in zip(p.JOBS, data, strict=True):
        report[t + "_" + m] = signals.inspect(
            p, t, m, item, (p.OUT / signals.name(t, m)).read_bytes()
        )
    with (issue.OUT / "network.json").open("xb") as f:
        f.write(encoded(report))


def verify_ice(ledger, p, meta, sheet):
    require(
        meta["schema"] == "sv-before-fpga-1"
        and meta["evidence"] == "fpga_routing_estimate"
        and meta["physical"] is meta["approved"] is False
        and meta["source"] == hashfile(issue.LOCK)
        and set(meta["tools"]) == {"yosys", "nextpnr-ice40"},
        "FPGA evidence",
    )
    frame = {}
    rows = list(csv.DictReader(io.StringIO(sheet.decode())))
    require(len(rows) == len(meta["trials"]) == len(p.JOBS) == 288, "FPGA count")
    for (t, m), item, flat in zip(p.JOBS, meta["trials"], rows, strict=True):
        row = item["row"]
        g = p.Graph(*p.TASKS[t], m)
        verilog = g.render() + p.circuits.designs.miter(t) + p.circuits.designs.WRAP
        require(
            item["source"] == r.sha(verilog.encode())
            and item["pcf"] == r.sha(p.circuits.designs.PCF.encode())
            and item["sat"] == [engine.SOLVED]
            and row["rtl_sha256"] == ledger["programs"][t][m]["source"]
            and (row["task"], row["method"]) == (t, m)
            and row["sat"] == "pass"
            and row["exhaustive"] == 65536
            and row["adders"] == g.adders
            and min(row[k] for k in ("lut", "depth", "ticks", "gates")) > 0
            and {key: str(v) for key, v in row.items()} == flat
            and item["success"] is True,
            "different source, task or wrapper",
        )
        results = []
        require(set(map(int, item["routes"])) == {11, 29, 47}, "seed set")
        for key, entry in item["routes"].items():
            (clock,) = entry["fmax"].values()
            mhz = clock["achieved"]
            require(
                math.isfinite(mhz)
                and mhz > 0
                and clock["constraint"] == 12
                and len(entry["sha256"]) == 64,
                "clock observation",
            )
            value = round(1e6 / mhz)
            require(row[f"seed_{key}_ps"] == value, "period")
            results.append(value)
        require(row["route_ps"] == statistics.median(results), "changed seed reduction")
        frame[t, m] = row
    print(
        "Checked",
        len(frame),
        "logic proofs and",
        3 * len(frame),
        "FPGA timing estimates.",
    )
    return frame


def report(blob, t, m, phase):
    """Read the matched proof and the physical inventory from the same source."""
    if phase == "prepare":
        return engine.read(blob, t, m, phase)
    require(phase in ("left", "right"), "unknown physical phase")
    mark, files = r.project.reader.unpack(blob)
    if mark["success"] is False:
        require(
            (mark["stage"], mark["task"], mark["method"]) == (phase, t, m)
            and isinstance(mark.get("failure"), str)
            and mark["failure"].strip(),
            "missing failure record",
        )
        # A failed layout still has to reproduce its proved mapped source.
        # A failed mapping or bad archive cannot be silently treated as a loss.
        row = r.project.reader.prepare(files, "mirror", t, m)
        row[phase] = {
            "missing": True,
            "reason": mark["failure"],
            "archive_sha256": r.sha(blob),
        }
        return row
    require(mark["success"] is True, "undeclared status")
    row = engine.read(blob, t, m, phase)
    row[phase]["connectivity"] = net_check.inspect(files, phase, row[phase])
    return row


def collect(phase, jobs, returned, read, prior):
    rows = []
    for (t, m), ok in zip(jobs, returned, strict=True):
        row = report(read(t, m), t, m, phase)
        failed = phase != "prepare" and row[phase].get("missing") is True
        require(type(ok) is bool and ok != failed, "mismatched job status")
        if phase != "prepare":
            require(
                {k: v for k, v in row.items() if k != phase} == prior[t, m],
                "remapping changed",
            )
        rows.append(row)
    return rows


def validate_sheet(sheet, stage, ledger, p):
    require(
        sheet["phase"] == stage
        and sheet["schema"] == "sv-before-asic-1"
        and sheet["physical"] is sheet["approved"] is False
        and sheet["evidence"] == "asic_model"
        and sheet["source"] == hashfile(issue.LOCK)
        and sheet["tools"]["image"] == engine.IMAGE
        and len(sheet["panel"]) == len(p.JOBS) == 288
        and sheet["planning"] == (hashfile(NEXT) if stage != "prepare" else None),
        "ASIC trial coverage",
    )
    for (t, m), row in zip(p.JOBS, sheet["panel"], strict=True):
        require(
            (t, m) == (row["task"], row["method"])
            and row["proof"] is True
            and row["rtl"] == ledger["programs"][t][m]["source"]
            and row["ideal"]["period_fs"]
            == 20_000_000 - min(row["ideal"]["setup_slack_fs"]),
            "unmatched ASIC data",
        )
    return {(k["task"], k["method"]): k for k in sheet["panel"]}


def smallest(panel):
    return min(OPT, key=lambda m: panel[m])


def baseline(ledger, p):
    table = json.loads(PREPARE.read_bytes())
    before = validate_sheet(table, "prepare", ledger, p)
    ice = verify_ice(
        ledger,
        p,
        json.loads((issue.DATA / "fpga.json").read_bytes()),
        (issue.DATA / "fpga.csv").read_bytes(),
    )
    choices = {}
    for t in p.TASKS:
        cols = {
            k: {m: ice[t, m][k] for m in OPT}
            for k in ("ticks", "depth", "route_ps", "lut")
        }
        cols["mapped_fs"] = {m: before[t, m]["ideal"]["period_fs"] for m in OPT}
        choices[t] = {"pick": {k: smallest(q) for k, q in cols.items()}, "cost": cols}
    return {
        "schema": "sv-before-map-1",
        "approved": False,
        "physical": False,
        "source": hashfile(issue.LOCK),
        "prepared": hashfile(PREPARE),
        "sat": hashfile(issue.DATA / "fpga.json"),
        "choices": choices,
    }


def physical(phase, ledger, p):
    require(phase in STAGES, "stage")
    p.flow.pdk(False)
    issue.OUT.mkdir(exist_ok=True, parents=True)
    if phase != "prepare":
        prior = json.loads(PREPARE.read_bytes())
        require(
            engine.versions() == prior["tools"]
            and encoded(baseline(ledger, p)) == NEXT.read_bytes(),
            "missing or inconsistent forecast",
        )
        engine.prior = validate_sheet(prior, "prepare", ledger, p)
    with ThreadPoolExecutor(max_workers=3) as executor:
        ok = list(executor.map(lambda item: engine.operate(item, phase), p.JOBS))
    rows = collect(
        phase,
        p.JOBS,
        ok,
        lambda t, m: (p.OUT / (t + "_" + m + ".json")).read_bytes(),
        engine.prior if phase != "prepare" else {},
    )
    print(
        "Completed tool calls",
        sum(ok),
        "documented failures",
        len(ok) - sum(ok),
        flush=True,
    )
    doc = {
        "schema": "sv-before-asic-1",
        "phase": phase,
        "tools": engine.versions(),
        "evidence": "asic_model",
        "physical": False,
        "approved": False,
        "source": hashfile(issue.LOCK),
        "planning": hashfile(NEXT) if phase != "prepare" else None,
        "panel": rows,
    }
    validate_sheet(doc, phase, ledger, p)
    path = p.OUT / (phase + ".json")
    with path.open("xb") as f:
        f.write(encoded(doc))
    print("Completed", phase, len(rows), hashfile(path), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("fpga", "freeze", "verify", *STAGES))
    opt = parser.parse_args()
    frame, ledger = issue.verify()
    with issue.toolchain(frame, ledger) as p:
        require(engine.p is p, "inconsistent fixture")
        if opt.phase == "fpga":
            fpga(ledger, p)
        elif opt.phase in ("freeze", "verify"):
            blob = encoded(baseline(ledger, p))
            if opt.phase == "freeze":
                with NEXT.open("xb") as f:
                    f.write(blob)
            require(NEXT.read_bytes() == blob, "pre-layout choice differs")
            print(hashfile(NEXT), "mapped choices verified")
        else:
            physical(opt.phase, ledger, p)
