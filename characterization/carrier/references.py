"""Historical and project-era IO model inputs, checked independently."""

import json
import re
from decimal import Decimal
from functools import lru_cache

from characterization.library import CMOS, FIVE, check_files
from manufacturing.records import REV, digest, require

from .inspect import BASE

PINS = BASE / "libraries.json"
HIST = "1178c4fac07974139cb991e54ccf38adf86be30c"
RELEASES = {"legacy": HIST, "current": REV}
FILES = CMOS.parent / "carrier"
IO = {"tt": "3.3", "ff": "3.6", "ss": "3.0"}
AXES = {"tt": "typ", "ff": "fast", "ss": "slow"}
COLUMNS = ("cell_rise", "cell_fall", "rise_transition", "fall_transition")


def verify(fetch=False):
    require(
        digest(PINS.read_bytes())
        == "82c69ae851e5e361999d4df9d3b6fdad35172deb61f56c9db634f10b4f983744",
        "different input lists",
    )
    manifests = json.loads(PINS.read_bytes())
    require(set(manifests) == {HIST, REV}, "source set")
    for commit, spec in manifests.items():
        check_files(dict(spec, path="."), fetch, FILES / commit)
    old = manifests[HIST]["files"]
    for k, v in FIVE["files"].items():
        if k.startswith(("lib/", "spice/")):
            require(
                old["libs.ref/sg13cmos5l_stdcell/" + k] == v,
                "logic library no longer matches",
            )


def io(key):
    return (
        FILES
        / RELEASES[key]
        / ("ihp-sg13cmos5l" if key == "current" else "")
        / "libs.ref/sg13cmos5l_io"
    )


def oldtech():
    return FILES / HIST / "libs.ref/sg13cmos5l_stdcell/lef/sg13cmos5l_tech.lef"


@lru_cache(None)
def grid(key, c):
    (f,) = (io(key) / "lib").glob("*_" + AXES[c] + "_*.lib")
    src = f.read_text()
    require(
        'time_unit : "1ns";' in src
        and "capacitive_load_unit (1,pf);" in src
        and all(
            x + direction + f" : {n};" in src
            for direction in ("rise", "fall")
            for x, n in [
                ("input_threshold_pct_", 50),
                ("output_threshold_pct_", 50),
                ("slew_lower_threshold_pct_", 10),
                ("slew_upper_threshold_pct_", 90),
            ]
        ),
        "thresholds or units",
    )
    part = re.split(r"\n\s*cell\s+\(", src.split("cell (sg13cmos5l_IOPadIn) {")[1])[0]
    require('related_pin : "pad"' in part and "pin (p2c)" in part, "path")
    result = {}
    for name in COLUMNS:
        ((template, table),) = re.findall(
            r"\b" + name + r" \((\w+)\)\s*\{([^}]+)\}", part
        )
        (decl,) = re.findall(
            r"lu_table_template \(" + template + r"\)\s*\{([^}]+)\}", src
        )
        require(
            "variable_1 : input_net_transition;" in decl
            and "variable_2 : total_output_net_capacitance;" in decl,
            "axis order",
        )
        text = re.findall(r'"([^"]+)"', table)
        x, y, *rows = [[Decimal(k.strip()) for k in t.split(",")] for t in text]
        require(
            len(rows) == len(x) and all(len(row) == len(y) for row in rows),
            "IO lookup shape",
        )
        for slew, row in zip(x, rows, strict=True):
            for load, val in zip(y, row, strict=True):
                result.setdefault((int(slew * 1000), int(load * 1000)), {})[name] = (
                    round(val * 10**6)
                )
    require(
        len(result) == 42 and all(tuple(v) == COLUMNS for v in result.values()),
        "IO table sizes",
    )
    return result


@lru_cache(None)
def schematic(key):
    """Take exactly the IOPadIn subcircuit tree. No control directives."""
    (f,) = (io(key) / "spice").glob("sg13cmos5l_io.spi*")
    blocks = {
        k: text
        for text, k in re.findall(
            r"(?ims)^(\.subckt +(\w+)\s.+?^\.ends[^\n]*)", f.read_text()
        )
    }
    tree = {}

    def visit(k):
        if k in tree:
            return
        module = blocks[k]
        lines = module.splitlines()
        for line in lines[1:-1]:
            if not line.strip() or line.lstrip().startswith("*"):
                continue
            require(line.startswith("X"), "unexpected input statement")
            (child,) = [
                t
                for t in line.split()
                if t in blocks
                or t
                in (
                    "dantenna",
                    "dpantenna",
                    "sg13_hv_nmos",
                    "sg13_hv_pmos",
                    "sg13_lv_nmos",
                    "sg13_lv_pmos",
                    "rppd",
                    "ptap1",
                )
            ]
            if child in blocks:
                visit(child)
        tree[k] = module

    visit("sg13cmos5l_IOPadIn")
    text = "\n".join(tree.values())
    if key == "legacy":
        require(text.count("sub!") == 1, "old substrate terminal")
        # Connect the historical protection resistor's substrate to the local
        # IO ground. Keep guard cells with empty bodies as in the released tree.
        text = text.replace("sub!", "iovss")
    else:
        require(text.count("rppd R=586.899 l=2u w=1u") == 1, "changed R geometry")
        text = text.replace("rppd R=586.899 l=2u w=1u", "rppd l=2u w=1u")
    ports = tree["sg13cmos5l_IOPadIn"].splitlines()[0].split()[2:]
    require(
        len(ports) == 6
        and set(ports) == {"pad", "p2c", "iovdd", "iovss", "vdd", "vss"},
        "pad terminal order",
    )
    return text, ports


def preamble(c):
    return f""".lib models/cornerMOSlv.lib mos_{c}
.lib models/cornerMOShv.lib mos_{c}
.lib models/cornerRES.lib res_typ
.lib models/cornerDIO.lib dio_tt"""


def driver(key, inp, out):
    pins = {
        "pad": inp,
        "p2c": out,
        "vdd": "rail",
        "vss": "0",
        "iovdd": "io",
        "iovss": "0",
    }
    return (
        "Xpad " + " ".join(pins[p] for p in schematic(key)[1]) + " sg13cmos5l_IOPadIn"
    )
