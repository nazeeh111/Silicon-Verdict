"""Recover each estimate from its reports, independently of the tool runner."""

import json
import re
import zlib
from base64 import b64decode
from decimal import Decimal as D
from functools import lru_cache

from manufacturing.records import digest, formatted, require

from . import blocks, eda, model, ticks


def one(pattern, text):
    results = re.findall(pattern, text, re.MULTILINE)
    require(len(results) == 1, f"expected one match for {pattern}, saw {len(results)}")
    return results[0]


def fs(s):
    return round(D(s) * 1000000)


def controls(log):
    require("Resizing cell port" not in log, "port size disagreement")
    require(
        [l.strip() for l in log.splitlines() if "SAT proof finished" in l]
        == [
            "SAT proof finished - no model found: SUCCESS!",
            "SAT proof finished - model found: FAIL!",
        ],
        "proof control",
    )


def input_rtl(t, files):
    n, op = t["width"], t["operation"]
    expect = blocks.rtl(n, op, t["graph"])
    require(
        files["dut.v"] == expect and digest(expect.encode()) == t["sha256"],
        "different circuit",
    )
    return n, op


def read_fpga(t, files):
    n, op = input_rtl(t, files)
    controls(files["source.log"])
    words = list(blocks.vectors(n, op))
    require(
        files["serial.v"] == blocks.serial(n, op)
        and files["tb.v"] == blocks.bench(n, op)
        and files["reference.v"] == blocks.oracle(n, op)
        and files["pins.pcf"] == blocks.PINS
        and files["vectors.txt"] == "".join(words)
        and one(r"^PASS (\d+) words$", files["rtl.log"]) == str(len(words)),
        "interface",
    )
    seeds = {}
    for k in (11, 29, 47):
        raw = json.loads(files[f"route-{k}.json"])
        require(len(raw["fmax"]) == 1, "FPGA clock census")
        (key,) = raw["fmax"]
        speed = raw["fmax"][key]
        require(
            speed["constraint"] == 12 and speed["achieved"] > 0 and "CLK" in key,
            "frequency",
        )
        seeds[str(k)] = [
            round(speed["achieved"] * 1000),
            raw["utilization"]["ICESTORM_LC"]["used"],
        ]
    return {"simulated": len(words), "seeds_khz_lc": seeds}


def view(paths, n, kind, control):
    parts = paths.split("Startpoint: ")
    require(
        not parts[0].strip() and len(parts) == n + 1,
        f"endpoint count {len(parts) - 1}/{n}",
    )
    slacks = {}
    src = {}
    for p in parts[1:]:
        pin, num = one(
            r"^bank([ABT])(\d+) \(rising edge-triggered flip-flop clocked by core\)", p
        )
        require(
            (pin == "T" and control and num == "0") or (pin != "T" and int(num) < n),
            "unregistered source",
        )
        k = int(
            one(
                r"^Endpoint: bankZ(\d+) \(rising edge-triggered flip-flop clocked by core\)",
                p,
            )
        )
        require(
            0 <= k < n and k not in slacks and one(r"^Path Type: (\w+)$", p) == kind,
            "repeated sink",
        )
        slack = one(r"^ *(-?\d+\.\d+) +slack \((?:MET|VIOLATED)\)", p)
        unc = one(r"^ *(-?\d+\.\d+) +-?\d+\.\d+ +clock uncertainty", p)
        need = one(
            r"^ *(-?\d+\.\d+) +data required time\n +-?\d+\.\d+ +data arrival time", p
        )
        actual = one(r"^ *(-?\d+\.\d+) +data arrival time\n-+", p)
        require(fs(unc) == (-100000 if kind == "max" else 30000), "clock allowance")
        sign = 1 if kind == "max" else -1
        require(
            abs(fs(slack) - fs((D(need) + D(actual)) * sign)) <= 3, "slack arithmetic"
        )
        slacks[k] = fs(slack)
        src[k] = pin + num
    worst = min(slacks, key=lambda j: (slacks[j], j))
    return [slacks[k] for k in range(n)], [src[worst], worst]


def clean(text):
    return [s.strip() for s in text.splitlines() if s.strip()]


def timing(files, n, control, c, root):
    path = root + c + "-"
    status = files[root + "timing-" + c + ".log"]
    registers = int(one(r"^PORT_CENSUS registers (\d+)$", status))
    require(
        registers == 3 * n + bool(control)
        and "PORT_COMPLETE " + ("extracted" if root else "ideal") in status,
        "register count",
    )
    setup, slow = view(files[path + "max.rpt"], n, "max", control)
    hold, fast = view(files[path + "min.rpt"], n, "min", control)
    supplies = [
        "Warning: There are 2 input ports missing set_input_delay.",
        "VDD",
        "VSS",
        "Warning: There are 2 unconstrained endpoints.",
        "VDD",
        "VSS",
    ]
    missing = clean(files[path + "setup.rpt"])
    limits = files[path + "limits.rpt"].count("VIOLATED")
    valid = missing in ([], supplies)
    if root:
        ann = clean(files[path + "annotation.rpt"])
        valid = valid and ann in (
            [
                "Found 2 unannotated drivers.",
                "VDD",
                "VSS",
                "Found 0 partially unannotated drivers.",
            ],
            ["Found 0 unannotated drivers.", "Found 0 partially unannotated drivers."],
        )
    return {
        "period_fs": 20000000 - min(setup),
        "hold_fs": min(hold),
        "limits": limits,
        "constrained": valid,
        "critical": slow,
        "short": fast,
        "paths_each": n,
    }


def area_table(lef):
    data = {}
    for block in re.split(r"^MACRO ", lef, flags=re.MULTILINE)[1:]:
        name = block.split()[0]
        w, h = one(r"^ *SIZE +([\d.]+) +BY +([\d.]+) *;", block)
        a = D(w) * D(h) * 1000000
        require(int(a) == a and a > 0 and name not in data, "LEF area")
        data[name] = int(a)
    require(len(data) > 50, "library")
    return data


@lru_cache(maxsize=1)
def areas():
    item = model.ROOT / "sizes.json"
    import characterization.library as lib

    body = json.loads(item.read_bytes())
    require(
        lib.FIVE["files"]["lef/sg13cmos5l_stdcell.lef"] == body["lef"], "technology"
    )
    return body["area_nm2"]


def geometry(text, n, op, side):
    w, h = eda.size(n)
    require(
        f"DIEAREA ( 0 0 ) ( {w} {h} ) ;" in text and "SPECIALNETS 2 ;" in text,
        "floorplan",
    )
    total = int(one(r"^PINS (\d+) ;", text))
    pins = text.split(f"PINS {total} ;")[1].split("END PINS")[0].split("    - ")[1:]
    got = {}
    for block in pins:
        name = block.split()[0]
        if name in ("VDD", "VSS"):
            continue
        got[name] = tuple(map(int, one(r"\+ FIXED \( (\d+) (\d+) \)", block)))
    start = ((h // 420) - 8 * n) // 2
    ctrl = blocks.spec(n, op)
    left = 600 if side == "left" else w - 600
    expected = {"clk": (w // 2, 600), "rstn": (w // 2, h - 600)}
    for i in range(n):
        for name, x, y in (("a", left, 0), ("b", left, 4), ("y", w - left, 2)):
            expected[f"{name}[{i}]"] = (x, 420 * (start + 8 * i + y))
    if ctrl:
        expected[ctrl] = (left, h - 5880)
    require(
        total == len(expected) + 2 and got == expected,
        f"pin count {len(got)}/{len(expected)} diff {sorted(set(got.items()) - set(expected.items()))[:2]}",
    )
    cells = text.split("\nCOMPONENTS ", 1)[1].split("\nEND COMPONENTS")[0]
    names = re.findall(r"^\s*- \S+ (\S+)", cells, re.MULTILINE)
    require(len(names) == int(one(r"^COMPONENTS (\d+) ;", text)), "cell count")
    return {
        "instances": len(names),
        "area_nm2": sum(areas()[k] for k in names),
        "nets": int(one(r"^NETS (\d+) ;", text)),
    }


def read_asic(t, files, side):
    n, op = input_rtl(t, files)
    ctrl = blocks.spec(n, op)
    spec = blocks.oracle(n, op, True).replace("module compare(", "module check(")
    require(
        files["wrapper.v"] == blocks.bank(n, op) and files["oracle.v"] == spec,
        "registered reference",
    )
    controls(files["proof.log"])
    mapped = files["net.v"]
    masters = re.findall(r"^\s*(sg13cmos5l_\w+) \S+ \($", mapped, re.MULTILINE)
    require(
        masters.count("sg13cmos5l_dfrbpq_1") == 3 * n + bool(ctrl), "mapping coverage"
    )
    info = {
        "net": digest(mapped.encode()),
        "cells": len(masters),
        "area_nm2": sum(areas()[k] for k in masters),
        "depth": int(
            one(r"^Longest topological path in top \(length=(\d+)\)", files["map.log"])
        ),
        "ideal": {view: timing(files, n, ctrl, view, "") for view in eda.CORNERS},
    }
    info["simulation"] = ticks.simulate(files["generic.json"], n, op)
    require(info["depth"] == info["simulation"]["depth"], "logic depth mismatch")
    if not side:
        return info
    root = side + "/"
    require(spec == files[root + "oracle.v"], "route reference drift")
    controls(files[root + "proof.log"])
    physical = geometry(files[root + "routed.def"], n, op, side)
    route = files[root + "route.log"]
    require("PORT_COMPLETE " + side in route, "failed layout")
    spef = files[root + "routed.spef"]
    nets = re.findall(r"^\*D_NET (\S+) ([\d.eE+-]+)", spef, re.MULTILINE)
    require(
        len(nets) == len({k for k, v in nets}) == physical["nets"]
        and all(D(v) > 0 for k, v in nets)
        and all(k in spef for k in ("*T_UNIT 1 NS", "*C_UNIT 1 PF", "*R_UNIT 1 OHM")),
        "SPEF",
    )
    views = {v: timing(files, n, ctrl, v, root) for v in eda.CORNERS}
    drc = int(one(r"^PORT_CENSUS drc (\d+)", route))
    antenna = int(one(r"^PORT_CENSUS antenna (\d+)", route))
    physical.update(
        {
            "router_markers": drc,
            "antenna": antenna,
            "timing": views,
            "routed": digest(files[root + "routed.v"].encode()),
            "spef": digest(
                re.sub(r"^\*DATE .*\n", "", spef, flags=re.MULTILINE).encode()
            ),
            "signal_cap_aF": round(sum(D(v) for k, v in nets) * 1000000),
            "clean": not drc
            and not antenna
            and all(
                z["constrained"]
                and z["hold_fs"] >= 0
                and 0 < z["period_fs"] <= 20000000
                and not z["limits"]
                for z in views.values()
            ),
        }
    )
    return {**info, "physical_estimate": physical}


def unpack(raw):
    p = json.loads(raw)
    require(0 < p["size"] < 180000000, "record size")
    decoder = zlib.decompressobj()
    b = decoder.decompress(b64decode(p["body"], validate=True), p["size"] + 1)
    require(
        len(b) == p["size"]
        and decoder.eof
        and not decoder.unused_data
        and not decoder.unconsumed_tail
        and digest(b) == p["sha256"],
        "report integrity",
    )
    return p["info"], json.loads(b)


def replay(raw, task, stage, side):
    info, files = unpack(raw)
    require(
        info["stage"] == stage
        and info["task"] == task
        and info["side"] == side
        and info["physical"] is info["approved"] is False
        and info["success"] is True,
        "evidence identity",
    )
    result = read_fpga(task, files) if stage == "fpga" else read_asic(task, files, side)
    require(formatted(result) == formatted(info["result"]), "record mismatch")
    return result
