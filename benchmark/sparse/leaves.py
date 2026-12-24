"""A second, explicitly conditional reading of OpenSTA's unannotated drivers."""

import re
from collections import defaultdict

from . import reports
from .program import HERE, need, sha

PLAN = "439fc6d21eeac6a4f7ff9c4205d433434062006bfd1429c88a7b54080db434e6"
ID = "877f709148a78edfde024ebe1ef0577ebca3728a"


def exceptions(text):
    lines = reports.sv.cleaned(text)
    need(
        len(lines) >= 2 and lines[-1] == "Found 0 partially unannotated drivers.",
        "partial annotation",
    )
    items = set(lines[1:-1])
    need(
        len(items) == len(lines) - 2
        and lines[0] == f"Found {len(items)} unannotated drivers.",
        "exception count",
    )
    need(items.isdisjoint({"VDD", "VSS"}) or {"VDD", "VSS"} <= items, "supply pair")
    return items


def placements(verilog, design, log):
    """Reconcile explicit inverter syntax, exact instance census and OpenROAD CTS count."""
    names = set(re.findall(r"\bclkload\d+\b", verilog))
    cells = re.findall(
        r"\bsg13cmos5l_inv_1\s+(clkload\d+)\s*\(\s*\.A\(\s*(\w+)\s*\)\s*\)\s*;", verilog
    )
    ports = dict(cells)
    need(
        len(names) == len(cells) == len(ports) and set(ports) == names,
        "extra or connected inverter pin",
    )
    listed = re.findall(
        r"(?m)^\s*- (clkload\d+) sg13cmos5l_inv_1 \+ SOURCE TIMING \+ PLACED \( \d+ \d+ \) \w+ ;",
        design,
    )
    need(
        len(listed) == len(names)
        and set(listed) == names
        and set(re.findall(r"\bclkload\d+\b", design)) == names,
        "timing instances",
    )
    counts = re.findall(r"\[INFO CTS-0207\]\s+Dummy loads inserted (\d+)", log)
    need(counts == [str(len(names))] or (not counts and not names), "clock load count")
    return ports


def check(files, side):
    need(sha(HERE / "clock-loads.md") == PLAN, "annotation audit changed")
    prefix = side + "/"
    annotations = [
        exceptions(files[f"{prefix}{v}-annotation.rpt"]) for v in ("tt", "ss", "ff")
    ]
    need(annotations[0] == annotations[1] == annotations[2], "inconsistent libraries")
    v, design, spef, log = [
        files[prefix + k]
        for k in ("routed.v", "routed.def", "routed.spef", "route.log")
    ]
    loads = placements(v, design, log)
    need(
        annotations[0] - {"VDD", "VSS"} == {name + "/Y" for name in loads},
        "unexplained unannotated pin",
    )
    table = reports.net_check.def_nets(design)
    need(table == reports.net_check.spef_nets(spef), "terminal mismatch")
    pin_net = {}
    by_cell = defaultdict(set)
    for net, terminals in table.items():
        for token in terminals:
            need(token not in pin_net, "multiply bound terminal")
            pin_net[token] = net
            if ":" in token:
                inst, pin = token.split(":", 1)
                by_cell[inst].add(pin)
    need(pin_net["clk"] == "clk", "missing clock source")
    names = {name: index for index, name in re.findall(r"(?m)^(\*\d+) (\S+)$", spef)}
    buffers = re.findall(
        r"\bsg13cmos5l_buf_\d+\s+(clkbuf_\w+)\s*\(\s*\.X\((\w+)\),\s*\.A\((\w+)\)\s*\);",
        v,
    )
    parent = {}
    for inst, out, src in buffers:
        need(
            pin_net.get(inst + ":A") == src
            and pin_net.get(inst + ":X") == out
            and out not in parent
            and out != "clk",
            "clock driver",
        )
        parent[out] = src
    paths = {}
    for load, leaf in sorted(loads.items()):
        need(
            by_cell[load] == {"A"} and pin_net[load + ":A"] == leaf,
            "load terminal connection",
        )
        need(any(name.endswith(":CLK") for name in table[leaf]), "not a clock leaf")
        need(
            load in names
            and re.findall(
                r"(?m)^\*I " + re.escape(names[load]) + r":(\w+) ([IO]) \*D (\w+)", spef
            )
            == [("A", "I", "sg13cmos5l_inv_1")],
            "SPEF load input",
        )
        path = [leaf]
        while path[-1] != "clk":
            node = parent.get(path[-1])
            need(node and node not in path, "clock source unreachable")
            path.append(node)
        paths[load] = path
    return {"exceptions": sorted(annotations[0]), "paths": paths}


def assess(files, side, report):
    try:
        record = check(files, side)
    except (ValueError, KeyError, IndexError, AssertionError) as exc:
        return {
            "reason": str(exc),
            "issues": sorted(set(report["issues"] + ["clock-load-audit"])),
        }
    flags = [
        name
        for name in report["issues"]
        if name not in ("sta_exceptions", "tt-signal", "ss-signal", "ff-signal")
    ]
    return {**record, "issues": flags}
