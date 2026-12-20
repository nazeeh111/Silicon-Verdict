"""Place two diagnostic instances on different branches of the pinned public RTL.

This is a wiring experiment with synthetic occupancy. It never edits a shuttle
checkout. The small expander only supports this one locked pair of templates.
"""

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

from bench.fourway import wires
from manufacturing.records import TOP, digest, formatted, require

from . import inputs as i

NAMES = ("four", "exchange4")
GRID = ((0, 0, "chip_rom"), (0, 1, "factory_test"), (0, 2, "sv27a"), (23, 14, "sv27b"))
REGISTRY = i.HERE / "registration.json"
PREFIX = "mux/rtl/"
IO = "pdk/ihp-sg13cmos5l/libs.ref/sg13cmos5l_io/verilog/sg13cmos5l_io.v"
STD = "pdk/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog/"
PG = "mux/pg/ihp-sg13cmos5l/tt_pg_1v5_ll_1/src/tt_pg_1v5_ll_1.v"


def slot(mux, block):
    x = 7 - (block // 2) if not (mux & 2) else 8 + (block // 2)
    distance = 2 * (mux // 4) + (block % 2)
    y = 11 - distance if mux % 2 == 0 else 12 + distance
    require(
        0 <= x < 16 and 0 <= y < 24 and 0 <= block < 16 and mux not in (2, 5, 8, 10),
        "inactive branch",
    )
    return {"mux": mux, "block": block, "x": x, "y": y, "address": 32 * mux + block}


def occupancy(grid=GRID):
    lines = (i.DATA / "shuttle/modules.test.yaml").read_text().rstrip()
    for m, k, name in grid[2:]:
        lines += (
            f"\n  - name: '{name}'\n    mux_id: {m}\n    blk_id: {k}\n    pg_vdd: true"
        )
    return (lines + "\n").encode()


def expand_defs():
    template = (i.DATA / (PREFIX + "tt_defs.vh.mak")).read_text()
    a, rest = template.split("<%")
    _, tail = rest.split("%>")
    cfg = {
        "tt.grid.x": 16,
        "tt.grid.y": 24,
        "tt.uio.ae": 16,
        "tt.uio.au": 8,
        "tt.uio.io": 8,
        "tt.uio.o": 8,
        "tt.uio.i": 10,
        "pdk.tech.upper()": "IHP-SG13CMOS5L",
    }
    for path, value in cfg.items():
        a = a.replace("${cfg." + path + "}", str(value))
    require("${" not in a and "TT_MUX_MASK" in tail, "unfamiliar definitions")
    return (a + "`define TT_MUX_MASK 24'h524\n").encode()


def expand_slots(grid=GRID):
    # No analog cases. Reproduce the selected Mako branches as plain text.
    text = (i.DATA / (PREFIX + "tt_user_module.v.mak")).read_text()
    pre, body = text.split("% for (mux_id, blk_id), mod in grid.items():\n")
    body, post = body.split("% endfor\n")
    tiles = []
    for m, k, name in grid:
        powered = (m, k) not in ((0, 0), (0, 1))
        active = [True]
        chosen = []
        for line in body.splitlines(keepends=True):
            if line.startswith("%"):
                directive = line[1:].strip()
                if directive == "if mod.pg_vdd_module is not None:":
                    active.append(powered)
                elif directive in (
                    "if mod.analog:",
                    "if mod.pg_vaa_module is not None:",
                ) or directive.startswith("for "):
                    active.append(False)
                elif directive == "else:":
                    active[-1] = not active[-1]
                else:
                    require(directive in ("endif", "endfor"), "unhandled template")
                    active.pop()
            elif all(active):
                chosen.append(line)
        require(active == [True], "open conditional")
        region = "".join(chosen)
        for param, value in (
            ("mux_id", m),
            ("blk_id", k),
            ("mod.name", name),
            ("mod.pg_vdd_module", "tt_pg_1v5_ll_1"),
        ):
            region = region.replace("${" + param + "}", str(value))
        require(
            "${" not in region and region.count("tt_pg_vdd_I") == int(powered),
            "unexpanded block",
        )
        tiles.append(region)
    return (pre + "".join(tiles) + post).encode()


def project(data, mode, kind):
    # Rename module declaration and type tokens only. Restore all original bytes.
    text = data.decode("ascii")
    names = re.findall(r"(?m)^module\s+(\w+)", text)
    expected = {TOP}
    if kind == "source":
        expected.update(("sv_direct", "sv_signed", "sv_binary", "sv_skew"))
    require(set(names) == expected and len(names) == len(expected), "module set")
    short = GRID[2 + NAMES.index(mode)][2]
    mapping = {n: ("tt_um_" + short if n == TOP else short + "_" + n) for n in names}

    def change(z, table):
        regex = r"\b(" + "|".join(table) + r")\b"
        return re.sub(regex, lambda match: table[match[0]], z)

    renamed = change(text, mapping)
    require(
        not any(v in text for v in mapping.values())
        and change(renamed, {v: k for k, v in mapping.items()}).encode() == data,
        "irreversible renaming",
    )
    return renamed.encode()


def fragments():
    sources = {
        "tt_defs.vh": expand_defs(),
        "tt_user_module.v": expand_slots(),
        "modules.yaml": occupancy(),
        "rom.vmem": "".join(f"{n ^ 0xA5:02x}\n" for n in range(256)).encode(),
    }
    originals = {}
    for mode in NAMES:
        lib, versions, rtl = wires.roots(mode, False)
        require(
            digest(versions["source"]) == rtl
            and all((i.DATA / (STD + k)).read_bytes() == v for k, v in lib.items()),
            "technology",
        )
        for k, v in versions.items():
            name = k + "-" + mode + ".v"
            sources[name] = project(v, mode, k)
            originals[name] = digest(v)
    return sources, originals


def tokens(data):
    # Equality retains order, token boundaries and directive line breaks.
    return [
        x.split()
        for x in data.splitlines()
        if x.strip() and not x.lstrip().startswith(b"//")
    ]


def generators(out, parts):
    """Run only the SHA-pinned upstream generator with its exact dependencies."""
    from importlib.metadata import version

    root = i.DATA / "mux"
    for line in (root / "py/requirements.txt").read_text().strip().splitlines():
        name, v = line.split("==")
        require(version(name) == v, "unexpected generator dependency " + name)
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in ("TT_CONFIG", "TT_MODULES", "PDK", "PYTHONPATH", "PYTHONHOME")
    }
    env.update(TT_CONFIG=i.CFG, PDK="ihp-sg13cmos5l", PYTHONNOUSERSITE="1")
    for name, ext in (("tt_defs", "vh"), ("tt_user_module", "v")):
        target = name + "." + ext
        args = [
            sys.executable,
            "-B",
            str(root / "py" / ("gen_" + name + ".py")),
            str(root / "rtl" / (target + ".mak")),
        ]
        if ext == "v":
            args.append(str((out / "modules.yaml").resolve()))
        data = subprocess.check_output(args, cwd=out, env=env, timeout=180)
        (out / ("upstream-" + target)).write_bytes(data)
        require(
            tokens(data) == tokens(parts[target]),
            "upstream generator mismatch " + target,
        )
        print("GENERATOR", name, digest(data), flush=True)


def sources(kind):
    require(kind in ("source", "routed"), "design")
    pinned = [
        IO,
        PG,
        "shuttle/verilog/dv/mux/test_mux_tb.v",
        "shuttle/verilog/rtl/tt_um_factory_test.v",
        "tools/rom/tt_um_chip_rom.v",
        "mux/ol2/tt_top/tt_ihp_wrapper.v",
        "mux/asw/ihp-sg13cmos5l/tt_ckt_ana/src/tt_ckt_ana.v",
    ]
    pinned.extend(
        PREFIX + n + ".v" for n in ("tt_ctrl", "tt_mux", "tt_top", "tt_ihp_gpio")
    )
    pinned.extend(
        x for x in i.snapshot()["files"] if x.startswith(PREFIX + "prim_generic/")
    )
    if kind == "routed":
        pinned.extend(STD + k for k in wires.LIBRARY)
    return (
        [str(i.DATA / k) for k in pinned]
        + ["tt_user_module.v"]
        + [kind + "-" + m + ".v" for m in NAMES]
    )


def assemble(out, fetch=False, native=False):
    i.compare(fetch)
    files, old = fragments()
    out.mkdir(exist_ok=False, parents=True)
    for name, value in files.items():
        (out / name).write_bytes(value)
    if native:
        generators(out, files)
    report = {
        "schema": "sv-carrier27-assembly-1",
        "evidence": "digital_fixture",
        "physical": False,
        "approved": False,
        "assigned": False,
        "sources": i.PIN,
        "occupancy": {n: slot(m, b) for m, b, n in GRID},
        "originals": old,
        "fixture": {k: digest(v) for k, v in files.items()},
    }
    (out / "assembly.json").write_bytes(formatted(report))
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    for flag in ("fetch", "native", "record"):
        p.add_argument("--" + flag, action="store_true")
    args = p.parse_args()
    answer = assemble(args.out, args.fetch, args.native)
    i.save(REGISTRY, args.record, answer)
    print(answer["occupancy"])
