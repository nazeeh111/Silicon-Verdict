"""Verify timing, arithmetic, pin placement and parasitics from saved text only.

The endpoint and connectivity checks follow benchmark.product.timing.
"""

import json
import re
from decimal import Decimal

from benchmark.product.sources import sha
from benchmark.product.timing import net_check, one, sv

from . import engine, lock, population, rtl, vectors
from .program import HERE, need


def endpoints(text, kind, n):
    blocks = text.split("Startpoint: ")
    need(len(blocks) == 11 and not blocks[0].strip(), "expected 10 capture paths")
    margins = {}
    for block in blocks[1:]:
        src = one(
            r"^(bankX\d+) \(rising edge-triggered flip-flop clocked by core\)",
            block,
        )
        k = int(
            one(
                r"^Endpoint: bankZ(\d+) \(rising edge-triggered flip-flop clocked by core\)",
                block,
            )
        )
        need(
            0 <= int(src[5:]) < n
            and 0 <= k < 10
            and k not in margins
            and one(r"^Path Type: (\w+)$", block) == kind,
            "endpoint",
        )
        slack = sv.fs(one(r"^ *(-?\d+\.\d+) +slack \((?:MET|VIOLATED)\)", block))
        u = one(r"^ *(-?\d+\.\d+) +-?\d+\.\d+ +clock uncertainty", block)
        need(sv.fs(u) == (-100000 if kind == "max" else 30000), "uncertainty")
        req = one(
            r"^ *(-?\d+\.\d+) +data required time\n +-?\d+\.\d+ +data arrival time",
            block,
        )
        arr = one(r"^ *(-?\d+\.\d+) +data arrival time\n-+", block)
        diff = sv.fs(Decimal(req) + Decimal(arr))
        need(abs(slack - (diff if kind == "max" else -diff)) <= 3, "slack arithmetic")
        margins[k] = [slack, src]
    return [margins[i] for i in range(10)]


def timing(files, prefix, view, n):
    status = files[prefix + f"timing-{view}.log"]
    stage = "extracted" if prefix else "ideal"
    need(
        f"PORT_CENSUS registers {n + 10}" in status.splitlines()
        and "PORT_COMPLETE " + stage in status.splitlines(),
        "STA census",
    )
    root = prefix + view + "-"
    a = endpoints(files[root + "max.rpt"], "max", n)
    b = endpoints(files[root + "min.rpt"], "min", n)
    setup = sv.cleaned(files[root + "setup.rpt"])
    ann = sv.cleaned(files[root + "annotation.rpt"]) if prefix else None
    period = 20000000 - min(v[0] for v in a)
    need(0 < period < 40000000, "period")
    hold = min(v[0] for v in b)
    return {
        "period_fs": period,
        "hold_fs": hold,
        "setup": a,
        "hold": b,
        "signal_annotation": ann
        in (
            sv.POWER,
            ["Found 0 unannotated drivers.", "Found 0 partially unannotated drivers."],
        )
        if prefix
        else None,
        "missing_checks": setup not in ([], sv.SUPPLY),
        "limit_violations": files[root + "limits.rpt"].count("VIOLATED"),
    }


def geometry(data, side, p):
    count = rtl.width(p) + 14
    need(
        "DIEAREA ( 0 0 ) ( 153600 151200 ) ;" in data
        and "SPECIALNETS 2 ;" in data
        and f"PINS {count} ;" in data,
        "die or pin count",
    )
    pins = data.split(f"PINS {count} ;")[1].split("END PINS")[0].split("    - ")[1:]
    actual = {}
    for block in pins:
        name = block.split()[0]
        if name not in ("VDD", "VSS"):
            actual[name] = tuple(map(int, one(r"\+ FIXED \( (\d+) (\d+) \)", block)))
    xi = 600 if side == "left" else 153000
    expected = {"clk": (76800, 600), "rstn": (76800, 150600)}
    for k in range(rtl.width(p)):
        order = (k % 8) * (3 + p) + k // 8
        expected[f"x[{k}]"] = (xi, 13440 + order * 2520)
    for k in range(10):
        expected[f"y[{k}]"] = (153600 - xi, 10080 + 14280 * k)
    need(len(pins) == count and actual == expected, "displaced pins")
    return int(one(r"^NETS (\d+) ;", data)), int(one(r"^COMPONENTS (\d+) ;", data))


def proof(files, prefix, p, m, *, oracle=rtl.oracle):
    compiled = prefix != "logic/"
    up = "../" * (3 + int(bool(prefix)))
    lib = (
        up + engine.asic.LIBS["tt"].relative_to(HERE.parents[1]).as_posix()
        if compiled
        else None
    )
    net = "dut.v" if not compiled else "routed.v" if prefix else "net.v"
    need(
        files[prefix + "oracle.v"] == oracle(p, m, compiled)
        and files[prefix + "proof.ys"] == rtl.proof(net, lib),
        "proof inputs",
    )
    proof_lines = [
        s.strip()
        for s in files[prefix + "proof.log"].splitlines()
        if "SAT proof finished" in s
    ]
    need(proof_lines == sv.PROOF, "equivalence or mutant")
    return lib


def mapped(
    files, p, m, *, oracle=rtl.oracle, mixed=vectors.hex_file, reference=vectors.golden
):
    proof(files, "logic/", p, m, oracle=oracle)
    lib = proof(files, "", p, m, oracle=oracle)
    need(
        files["logic/dut.v"] == files["dut.v"]
        and files["logic/trial.sv"] == rtl.testbench(p, m)
        and files["logic/simulate.log"].splitlines().count("PASS 4096 mixed words") == 1
        and files["logic/inputs.txt"] == lock.digest(mixed(p, m)) + "\n",
        "mixed stimuli",
    )
    log = files["map.log"]
    need(
        files["wrapper.v"] == rtl.wrapper(p)
        and files["map.ys"] == engine.mapping(lib)
        and "SV_SPARSE_MAPPED" in log.splitlines()
        and files["net.v"].count("sg13cmos5l_dfrbpq_1 ") == rtl.width(p) + 10,
        "mapper recipe",
    )
    area = one(r"^ *Chip area for module '\\wrapper': +(\d+\.\d+) *$", log)
    times = timing(files, "", "tt", rtl.width(p))
    need(not times["missing_checks"] and Decimal(area) > 0, "ideal coverage")
    generic = json.loads(files["simple.json"])["modules"]["dut"]
    return {
        "map": lock.digest(files["net.v"]),
        "area_um2": area,
        "ideal": times,
        "logic": vectors.transport(generic, p, m, reference=reference),
        "proof": True,
    }


def placed(files, side, p, m, *, oracle=rtl.oracle):
    prefix = side + "/"
    proof(files, prefix, p, m, oracle=oracle)
    log = files[prefix + "route.log"]
    need("PORT_COMPLETE " + side in log.splitlines(), "route completion")
    design = files[prefix + "routed.def"]
    n, cells = geometry(design, side, p)
    spef = files[prefix + "routed.spef"]
    caps = re.findall(r"^\*D_NET (\S+) ([\d.eE+\-]+)", spef, re.MULTILINE)
    need(
        n == len(caps) == len({k for k, _ in caps})
        and all(Decimal(v) > 0 for _, v in caps)
        and "*T_UNIT 1 NS" in spef
        and "*C_UNIT 1 PF" in spef
        and "*R_UNIT 1 OHM" in spef,
        "SPEF",
    )
    report = {
        "drc": int(one(r"^PORT_CENSUS drc (\d+)", log)),
        "antenna": int(one(r"^PORT_CENSUS antenna (\d+)", log)),
        "nets": n,
        "cells": cells,
        "views": {c: timing(files, prefix, c, rtl.width(p)) for c in engine.asic.LIBS},
        "proof": True,
        "net_sha256": sha(files[prefix + "routed.v"].encode()),
        "def_sha256": sha(design.encode()),
        "spef_without_date_sha256": sha(
            re.sub(r"^\*DATE .*\n", "", spef, flags=re.MULTILINE).encode()
        ),
        "cap_af": round(sum(Decimal(v) for _, v in caps) * 1000000),
    }
    report["connectivity"] = net_check.inspect(files, side, report)
    report["issues"] = issues(report)
    return report


def issues(result):
    g = result["connectivity"]
    need(
        result["proof"] is True
        and result["nets"] == g["nets"] > 0
        and g["resistors"] > 0
        and g["nodes"] >= g["terminals"] >= 2 * g["nets"]
        and set(result["views"]) == set(engine.asic.LIBS),
        "connectivity or corner count",
    )
    flags = [k for k in ("drc", "antenna") if result[k]]
    flags.extend(
        k for k in ("different_pins", "disconnected", "sta_exceptions") if g[k]
    )
    # Keep the acquisition order even when JSON sorts keys alphabetically.
    for c in engine.asic.LIBS:
        v = result["views"][c]
        need(
            len(v["setup"]) == len(v["hold"]) == 10
            and v["period_fs"] == 20000000 - min(p[0] for p in v["setup"])
            and v["hold_fs"] == min(p[0] for p in v["hold"]),
            "margins",
        )
        for k, bad in [
            ("setup", v["period_fs"] > 20000000),
            ("hold", v["hold_fs"] < 0),
            ("signal", v["signal_annotation"] is not True),
            ("checks", v["missing_checks"] is not False),
            ("limits", v["limit_violations"] != 0),
        ]:
            if bad:
                flags.append(c + "-" + k)
    return flags


def check(phase, label, files):
    p, m, source = population.jobs()[label]
    need(files["dut.v"] == source, "input changed")
    base = {"p": p, "mask": m, "source": lock.digest(source)}
    if phase == "map":
        return {**base, **mapped(files, p, m)}
    need(phase == f"route{p}", "task phase")
    sides = {s: placed(files, s, p, m) for s in engine.SIDES}
    return {
        **base,
        "map": lock.digest(files["net.v"]),
        "sides": sides,
        "issues": [
            s + "-" + reason for s in engine.SIDES for reason in sides[s]["issues"]
        ],
    }
