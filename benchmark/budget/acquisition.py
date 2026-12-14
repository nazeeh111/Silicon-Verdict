"""Use the original tool flow with checked 44-task batches and a separate ledger."""

import argparse
import ast
import csv
import inspect
import io
import math
import statistics
import sys
import zlib
from base64 import b64encode
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "unmapped"))
import acquire as original
import control
import recipe_guard
from acquire import engine
from control import ITEMS, g, issue, r
from generate import encoded, hashfile, require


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
    require(len(rows) == len(meta["trials"]) == len(p.JOBS) == ITEMS, "FPGA count")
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


def validate_sheet(sheet, stage, ledger, p):
    require(
        sheet["phase"] == stage
        and sheet["schema"] == "sv-before-asic-1"
        and sheet["physical"] is sheet["approved"] is False
        and sheet["evidence"] == "asic_model"
        and sheet["source"] == hashfile(issue.LOCK)
        and sheet["tools"]["image"] == engine.IMAGE
        and len(sheet["panel"]) == len(p.JOBS) == ITEMS
        and sheet["planning"]
        == (hashfile(original.NEXT) if stage != "prepare" else None),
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


def validate_compatibility():
    """Exactly two count predicates change from the earlier validators."""
    for name, target in (
        ("verify_ice", verify_ice),
        ("validate_sheet", validate_sheet),
    ):
        old = inspect.getsource(getattr(original, name))
        new = inspect.getsource(target).replace(
            "hashfile(original.NEXT)", "hashfile(NEXT)"
        )
        require(
            old.count("== 288") == 1
            and ast.dump(ast.parse(old.replace("== 288", "== ITEMS")))
            == ast.dump(ast.parse(new)),
            "unexpected change to " + name,
        )


def full_archive(job, receipt):
    """Retain native input, stdout and stderr files. No filtering of solver output."""
    keep = {".rpt", ".v", ".def", ".spef", ".ys", ".log"}
    files = {
        str(k.relative_to(job)): k.read_bytes().decode("utf-8")
        for k in sorted(job.rglob("*"))
        if k.is_file() and k.suffix in keep
    }
    buf = encoded(files)
    require(
        0 < len(buf) < 8000000 and b"/Users/" not in buf, "size or nonportable job path"
    )
    data = {
        "receipt": receipt,
        "uncompressed_bytes": len(buf),
        "sha256": r.sha(buf),
        "body": b64encode(zlib.compress(buf, 9)).decode("ascii"),
    }
    # The mirror flow stores a pre-route checkpoint then the final job here.
    (issue.OUT / (job.name + ".json")).write_bytes(encoded(data))


def recipe(blob, t, m, phase):
    p = r.project
    receipt, files = p.reader.unpack(blob)
    recipe_guard.verify(p, t, m, phase, receipt, files, depth=4, full=True)
    return files


def directory(side):
    require(side in g.SLABS, "batch")
    return g.TARGET / side


@contextmanager
def linked(side, frames, ledger):
    validate_compatibility()
    folder = directory(side)
    build = g.ROOT / "build/budget" / side
    before = []

    def change(module, **changes):
        for key, value in changes.items():
            before.append((module, key, getattr(module, key)))
            setattr(module, key, value)

    try:
        change(
            issue, DATA=folder, LOCK=control.ISSUED, BUILD=build, OUT=build / "records"
        )
        change(
            original,
            verify_ice=verify_ice,
            validate_sheet=validate_sheet,
            PREPARE=folder / "prepare.json",
            NEXT=folder / "before-layout.json",
        )
        with issue.toolchain(frames[side], ledger) as p:
            require(
                engine.p is p
                and len(p.JOBS) == len(set(p.JOBS)) == ITEMS
                and list(p.TASKS) == ledger["cohorts"][side]
                and all((t, m) in p.JOBS for t in p.TASKS for m in r.METHODS),
                "batch coverage",
            )
            change(p.flow, archive=full_archive)
            yield p
    finally:
        for module, key, val in reversed(before):
            setattr(module, key, val)


def planned(ledger, p):
    ordinary = original.baseline(ledger, p)
    decisions = {}
    for t, item in ordinary["choices"].items():
        costs = item["cost"]["mapped_fs"]
        stage = {}
        for method, choice in ledger["strategies"][t].items():
            b = choice["second"]
            pair = ["signed", b]
            stage[method] = {
                "candidates": pair,
                "pick": min(pair, key=costs.get),
                "periods_fs": [costs[z] for z in pair],
                "fallback": choice["fallback"],
            }
        pool = control.CONTROLS
        stage["five"] = {
            "candidates": list(pool),
            "pick": min(pool, key=costs.get),
            "periods_fs": [costs[k] for k in pool],
        }
        decisions[t] = stage
    return ordinary, {
        "cases": decisions,
        "physical": False,
        "approved": False,
        "ledger": hashfile(issue.LOCK),
        "before": r.sha(encoded(ordinary)),
    }


def verify_prior(ledger, p):
    a, b = planned(ledger, p)
    require(
        encoded(a) == original.NEXT.read_bytes()
        and encoded(b) == (issue.DATA / "partners.json").read_bytes(),
        "different budget choices",
    )


def stage(side, phase):
    frames, ledger = control.verify()
    with linked(side, frames, ledger) as p:
        if phase == "fpga":
            original.fpga(ledger, p)
        elif phase == "verify":
            verify_prior(ledger, p)
        else:
            if phase != "prepare":
                verify_prior(ledger, p)
            original.physical(phase, ledger, p)
            for t, m in p.JOBS:
                recipe((issue.OUT / (t + "_" + m + ".json")).read_bytes(), t, m, phase)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("side", choices=g.SLABS)
    cli.add_argument("phase", choices=(*original.STAGES, "fpga", "verify"))
    a = cli.parse_args()
    stage(a.side, a.phase)
