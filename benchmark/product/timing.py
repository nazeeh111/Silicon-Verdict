"""Independently read every capture, signal terminal and proof from the original reports."""

import re
import sys
from decimal import Decimal

from . import asic, fixture, logic
from .sources import HERE, need, sha

sys.path.insert(0, str(HERE.parent / "mirror"))
import net_check
import programs

sv = programs.reader


def one(pattern, text):
    result = re.findall(pattern, text, re.MULTILINE)
    need(len(result) == 1, "report field " + pattern)
    return result[0]


def endpoints(text, kind):
    blocks = text.split("Startpoint: ")
    need(len(blocks) == 17 and not blocks[0].strip(), "expected 16 capture paths")
    margins = {}
    for block in blocks[1:]:
        src = one(
            r"^(bank[AB][0-7]) \(rising edge-triggered flip-flop clocked by core\)",
            block,
        )
        k = int(
            one(
                r"^Endpoint: bankZ(\d+) \(rising edge-triggered flip-flop clocked by core\)",
                block,
            )
        )
        need(
            0 <= k < 16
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
    return [margins[i] for i in range(16)]


def timing(files, prefix, view):
    status = files[prefix + f"timing-{view}.log"]
    stage = "extracted" if prefix else "ideal"
    need(
        "PORT_CENSUS registers 32" in status.splitlines()
        and "PORT_COMPLETE " + stage in status.splitlines(),
        "STA census",
    )
    root = prefix + view + "-"
    a = endpoints(files[root + "max.rpt"], "max")
    b = endpoints(files[root + "min.rpt"], "min")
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


def geometry(data, side):
    need(
        "DIEAREA ( 0 0 ) ( 153600 151200 ) ;" in data
        and "SPECIALNETS 2 ;" in data
        and "PINS 36 ;" in data,
        "die or interfaces",
    )
    pins = data.split("PINS 36 ;")[1].split("END PINS")[0].split("    - ")[1:]
    actual = {}
    for block in pins:
        pin = block.split()[0]
        if pin not in ("VDD", "VSS"):
            actual[pin] = tuple(map(int, one(r"\+ FIXED \( (\d+) (\d+) \)", block)))
    xi = 600 if side == "left" else 153000
    expected = {"clk": (76800, 600), "rstn": (76800, 150600)}
    for k in range(16):
        y = 12600 + k * 8400
        expected[f"{'ab'[k % 2]}[{k // 2}]"] = (xi, y)
        expected[f"y[{k}]"] = (153600 - xi, y)
    need(actual == expected, "pin coordinates differ")
    return int(one(r"^NETS (\d+) ;", data)), int(one(r"^COMPONENTS (\d+) ;", data))


def proof(files, prefix):
    up = "../" * (4 + int(bool(prefix)))
    lib = up + asic.LIBS["tt"].relative_to(HERE.parents[1]).as_posix()
    net = "routed.v" if prefix else "net.v"
    need(
        files[prefix + "oracle.v"] == fixture.ORACLE
        and files[prefix + "proof.ys"] == fixture.proof(net, lib),
        "miter inputs",
    )
    log = files[prefix + "proof.log"]
    need(
        [s.strip() for s in log.splitlines() if "SAT proof finished" in s] == sv.PROOF,
        "missing proof or failed mutation",
    )
    return lib


def mapped(label, source, files):
    lib = proof(files, "")
    log = files["map.log"]
    need(
        files["wrapper.v"] == fixture.wrapper()
        and files["map.ys"] == fixture.mapping(label, lib)
        and "SV_MAPPING_DONE" in log.splitlines()
        and files["net.v"].count("sg13cmos5l_dfrbpq_1 ") == 32,
        "mapper recipe",
    )
    logic.transformed(log, label, 1)
    area = one(r"^ *Chip area for module '\\wrapper': +(\d+\.\d+) *$", log)
    times = timing(files, "", "tt")
    need(not times["missing_checks"], "missing ideal check")
    return {
        "source": sha(source.encode()),
        "map": sha(files["net.v"].encode()),
        "area_um2": area,
        "ideal": times,
        "proof": True,
    }


def placed(files, side):
    prefix = side + "/"
    proof(files, prefix)
    log = files[prefix + "route.log"]
    need("PORT_COMPLETE " + side in log.splitlines(), "route completion")
    design = files[prefix + "routed.def"]
    n, cells = geometry(design, side)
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
        "views": {c: timing(files, prefix, c) for c in asic.LIBS},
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
        and set(result["views"]) == set(asic.LIBS),
        "connectivity or corner count",
    )
    flags = [k for k in ("drc", "antenna") if result[k]]
    flags.extend(
        k for k in ("different_pins", "disconnected", "sta_exceptions") if g[k]
    )
    for c, v in result["views"].items():
        need(
            len(v["setup"]) == len(v["hold"]) == 16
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
