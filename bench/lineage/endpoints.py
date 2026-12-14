"""Recompute the paired screen inputs from individual checked OpenSTA paths."""

import json
import re
from collections import Counter
from decimal import Decimal
from .screen import CLASSES, CORNERS, fs, outline
from ..model import require
from manufacturing.records import TOP, digest, tree

SCALE = Decimal(10) ** 15


def state(raw, n):
    """Read gate connections independently of the miter and timing report parser."""
    regs = {}
    outputs = set()
    dummy = set()
    for statement in raw.decode().split(";"):
        line = statement.strip()
        if line.startswith("sg13cmos5l_buf_") and " clkload" in line:
            match = re.fullmatch(
                r"sg13cmos5l_buf_\d+\s+(clkload\d+)\s+\(\.A\(\w+\)\)", line
            )
            require(match, "dummy clock driver has a load")
            dummy.add(match[1] + "/X")
        if not line.startswith("sg13cmos5l_dfrbpq_1 "):
            continue
        name = line.split()[1]
        (q,) = re.findall(r"\.Q\(\s*([^\s()]+)\s*\)", line)
        q = q.removeprefix(chr(92))
        require(q not in outputs and name not in regs, "duplicate register")
        outputs.add(q)
        label, bit = q.split("[")
        require(bit in {str(i) + "]" for i in range(8)}, "non-byte flop")
        if label in ("a0", "b0", "a1", "b1"):
            kind = "inputs"
        elif label == "edges" or (n == 400 and label in ("monitor.lo", "monitor.hi")):
            kind = "counter"
        else:
            match = re.fullmatch(r"lane_(\d+)\.(a_q|b_q|sampled)", label)
            require(match, "unknown flop role")
            kind = ("capture_" if match[2] == "sampled" else "launch_") + match[
                1
            ].zfill(2)
        regs[name] = kind
    expected = {"inputs": 32, "counter": n - 384}
    for i in range(15):
        expected[f"capture_{i:02d}"] = 8
        expected[f"launch_{i:02d}"] = 16 if i else 8
    require(
        len(regs) == n
        and Counter(regs.values()) == expected
        and set(expected) == CLASSES,
        "incomplete census",
    )
    return regs, dummy


def path_report(blob, kind, table, regs):
    seen = set()
    grouped = {k: [] for k in CLASSES}
    rows = json.loads(blob, parse_float=Decimal)["checks"]
    for row in rows:
        start = row["startpoint"].removesuffix("/Q")
        end = row["endpoint"].removesuffix("/D")
        require(
            start in regs
            and end in regs
            and end not in seen
            and row["startpoint"] == start + "/Q"
            and row["endpoint"] == end + "/D"
            and row["path_type"] == kind
            and row["type"] == "check"
            and row["source_clock"] == row["target_clock"] == row["path_group"] == "clk"
            and row["source_clock_edge"] == row["target_clock_edge"] == "rise",
            "bad clock, class or endpoint",
        )
        seen.add(end)
        result = regs[end]
        if result.startswith("capture_"):
            require(regs[start] == "launch_" + result[-2:], "foreign arithmetic input")
        data = row["source_path"]
        require(
            data[0]["pin"] == row["startpoint"]
            and data[-1]["pin"] == row["endpoint"]
            and row["source_clock_path"][-1]["pin"] == start + "/CLK"
            and row["target_clock_path"][-1]["pin"] == end + "/CLK",
            "inconsistent pins",
        )
        require(
            len(data) % 2 == 0
            and all(
                p["net"] == q["net"] for p, q in zip(data[::2], data[1::2], strict=True)
            ),
            "incomplete data path",
        )
        slack = row["slack"] * SCALE
        require(slack > 0, "timing violation")
        grouped[result].append((slack, [row["startpoint"], row["endpoint"]]))
    require(seen == regs.keys(), "missing timing checks")
    for key, group in grouped.items():
        worst = min(x for x, _ in group)
        expected = 20_000_000 - worst if kind == "max" else worst
        reported = fs(table["paths_ps"][key][kind])
        require(
            abs(reported - expected) <= Decimal("0.5"), "wrong endpoint slack " + key
        )
        require((worst, table["worst_pins"][key][kind]) in group, "wrong limiting pins")
    return len(rows)


def recount(data, files, reports, prefix, *, shape="1x2"):
    """Require each corner and timing mode to account for every routed register."""
    net = files["submission/" + TOP + ".v"]
    require(
        digest(net) == data["netlist_sha256"]
        and digest(files["submission/" + TOP + ".nom.spef"]) == data["spef_sha256"]
        and digest(files["final/sdc/" + TOP + ".sdc"]) == data["sdc_sha256"],
        "wrong netlist, constraints or extraction",
    )
    n = data["transition"]["registers"]
    regs, dummy = state(net, n)
    inspected = 0
    for corner in CORNERS:
        base = prefix + corner + "/"
        t = data["timing"][corner]
        annotation = reports[base + "annotation.rpt"].decode().splitlines()
        require(
            annotation[0] == f"Found {len(dummy)} unannotated drivers."
            and annotation[-1] == "Found 0 partially unannotated drivers."
            and sorted(v.strip() for v in annotation[1:-1])
            == sorted(dummy)
            == sorted(t["dummy_outputs"]),
            "unaccounted drivers",
        )
        require(
            all(
                not reports[base + k + ".rpt"].strip()
                for k in ("fanout", "limits", "setup")
            )
            and b"slack (MET)" in reports[base + "pulse.rpt"],
            "electrical, setup or pulse check failed",
        )
        for view in ("reg", "held"):
            for kind in ("max", "min"):
                inspected += path_report(
                    reports[base + view + "_" + kind + ".json"], kind, t[view], regs
                )
    require(inspected == 12 * n, "incomplete replay")
    print(data["tasks"], inspected, "timing endpoints, independently reconstructed")
    return outline(data, shape=shape)


def load(sha, expected, fetch=False):
    files = tree(sha, fetch)
    raw = files["manifest.json"]
    require(digest(raw) == expected, "incorrect report receipt")
    doc = json.loads(raw)
    require(
        doc["conclusion"] == "success"
        and all(digest(files[k]) == v for k, v in doc["files"].items()),
        "altered report content",
    )
    return files
