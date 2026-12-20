"""Instantiate the frozen eight-block example on the 560-tile carrier."""

import argparse
import json
import os
import re
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

from asic.carryjoint import delivery as large
from asic.carrytile import delivery as small
from bench.fourway import wires
from manufacturing.records import digest, formatted, require

from .. import assemble as old
from . import layout as m
from . import native
from . import sources as s

PLAN = "6167b68bb669b064b709186b31198cb342fa29efae1f2927739b3b755324977a"
PLACEMENT = "2b7f32965d67300d591849773df1bfb36ea48f9ed24949e1ef1d6297eac80b3b"
MODES = (
    "carrytile",
    "carryfliptile",
    "carryrace",
    "carryfliprace",
    "carrybase",
    "carryflipbase",
    "carryjoint60",
    "carryflipjoint60",
)
ADDRESSES = (417, 481, 544, 608, 672, 736, 291, 355)
MODELS = ("ideal", "cells", "routed")
SELECTION = tuple(zip(ADDRESSES, (1, 1, 1, 1, 1, 1, 2, 2), strict=True))
TOP = "tt_um_silicon_verdict"


def placement():
    require(digest((s.HERE / "panel-plan.md").read_bytes()) == PLAN, "challenge")
    raw = m.SCREEN.read_bytes()
    require(
        digest(raw) == PLACEMENT and formatted(m.estimate()[1]) == raw,
        "placement identity",
    )
    require(
        tuple(native.example(json.loads(raw), True)) == SELECTION, "chosen addresses"
    )
    return SELECTION


def local_defs():
    cfg = {
        "tt.grid.x": 20,
        "tt.grid.y": 28,
        "tt.uio.ae": 16,
        "tt.uio.au": 8,
        "tt.uio.io": 8,
        "tt.uio.o": 8,
        "tt.uio.i": 10,
        "pdk.tech.upper()": "IHP-SG13CMOS5L",
    }
    first, rest = (s.CACHE / "mux/rtl/tt_defs.vh.mak").read_text().split("<%")
    for var, value in cfg.items():
        first = first.replace("${cfg." + var + "}", str(value))
    require("${" not in first and "TT_MUX_MASK" in rest, "definitions")
    disabled = sum(1 << x for x in m.INACTIVE)
    return (first + f"\x60define TT_MUX_MASK 28'h{disabled:X}\n").encode()


def local_slots(selection=SELECTION):
    template = (s.CACHE / "mux/rtl/tt_user_module.v.mak").read_text()
    pre, body = template.split("% for (mux_id, blk_id), mod in grid.items():\n")
    text, post = body.split("% endfor\n")
    # The pinned placer sorts first on decreasing height and width,
    # stably retaining input order within a size.
    order = [(0, 0, "chip_rom"), (1, 0, "factory_test")] + [
        (a, h, "trial" + str(a)) for a, h in selection
    ]
    output = [pre]
    for addr, size, name in sorted(order, key=lambda z: -max(z[1], 1)):
        layers = [True]
        lines = []
        for ln in text.splitlines(keepends=True):
            if ln.startswith("%"):
                action = ln[1:].strip()
                if action == "if mod.pg_vdd_module is not None:":
                    layers.append(size != 0)
                elif action.startswith(("if ", "for ")):
                    layers.append(False)
                elif action == "else:":
                    layers[-1] = not layers[-1]
                else:
                    require(
                        action in ("endif", "endfor"), "unsupported generator action"
                    )
                    layers.pop()
            elif all(layers):
                lines.append(ln)
        require(layers == [True], "unbalanced condition")
        fragment = "".join(lines)
        for key, value in (
            ("mux_id", addr // 32),
            ("blk_id", addr % 32),
            ("mod.name", name),
            ("mod.pg_vdd_module", f"tt_pg_1v5_ll_{size}"),
        ):
            fragment = fragment.replace("${" + key + "}", str(value))
        require(
            "${" not in fragment and fragment.count("tt_pg_vdd_I") == int(bool(size)),
            "power gate",
        )
        output.append(fragment)
    return ("".join(output) + post).encode()


def upstream(folder, files):
    root = s.CACHE / "mux"
    for row in (root / "py/requirements.txt").read_text().strip().splitlines():
        name, v = row.split("==")
        require(version(name) == v, "unexpected generator version " + name)
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in ("TT_CONFIG", "TT_MODULES", "PDK", "PYTHONPATH", "PYTHONHOME")
    }
    env.update(TT_CONFIG=s.CFG, PDK="ihp-sg13cmos5l", PYTHONNOUSERSITE="1")
    for name, ext in (("tt_defs", "vh"), ("tt_user_module", "v")):
        target = name + "." + ext
        cmd = [
            sys.executable,
            "-B",
            str(root / "py" / ("gen_" + name + ".py")),
            str(root / "rtl" / (target + ".mak")),
        ]
        if ext == "v":
            cmd.append(str((folder / "modules.yaml").resolve()))
        body = subprocess.check_output(cmd, cwd=folder, env=env, timeout=240)
        require(
            old.tokens(files[target]) == old.tokens(body),
            "upstream generator mismatch " + name,
        )
        (folder / ("native-" + target)).write_bytes(body)
        print("Exact upstream token match", name, digest(body), flush=True)


def rename(blob, address, kind):
    names = re.findall(rb"(?m)^module\s+(\w+)", blob)
    need = (
        {TOP.encode()}
        if kind == "routed"
        else {TOP.encode(), b"sv_default", b"sv_neural", b"sv_skip8", b"sv_stagger"}
    )
    require(set(names) == need and len(names) == len(need), "module identifiers")
    short = ("trial" + str(address)).encode()
    names = {
        k: (b"tt_um_" + short if k == TOP.encode() else short + b"_" + k) for k in names
    }

    def edit(old, translation):
        regex = rb"\b(?:" + b"|".join(translation) + rb")\b"
        return re.sub(regex, lambda t: translation[t[0]], old)

    result = edit(blob, names)
    require(
        edit(result, {v: k for k, v in names.items()}) == blob
        and not any(k in blob for k in names.values()),
        "non-reversible renaming",
    )
    return result


def routed(mode, pin, fetch):
    rev = pin["evidence"]
    if subprocess.call(["git", "cat-file", "-e", rev], stderr=subprocess.DEVNULL):
        require(fetch, "restore pinned gate evidence using --fetch")
        subprocess.run(
            [
                "git",
                "fetch",
                "--no-tags",
                "https://github.com/nazeeh111/Silicon-Verdict.git",
                rev,
            ],
            check=True,
            timeout=1800,
        )

    def cat(path):
        return subprocess.check_output(
            ["git", "cat-file", "blob", rev + ":" + path], timeout=240
        )

    manifest = cat("manifest.json")
    require(digest(manifest) == pin["manifest_sha256"], "wrong build manifest " + mode)
    key = "submission/" + TOP + ".v"
    logic = cat(key)
    require(
        digest(logic) == json.loads(manifest)["files"][key], "wrong gate bytes " + mode
    )
    return logic


def probes(addresses=ADDRESSES):
    width = len(addresses) - 1
    lines = [
        "wire [1023:0] selects,power_up;",
        f"wire [{width}:0] clocks,requested,permitted;",
        f"wire [17:0] local_in [0:{width}];",
        f"wire [15:0] local_drive [0:{width}];",
        f"wire [9:0] location[0:{width}];",
    ]
    for j in range(32):
        for signal, field in (("selects", "ena"), ("power_up", "pg_ena")):
            path = f"carrier.tt.top_I.branch[{j}].check_mask.l_um_{field}"
            value = (
                "{12'd0," + path + "}" if j < 28 and j not in m.INACTIVE else "32'd0"
            )
            lines.append(f"assign {signal}[{32 * j}+:32]={value};")
    for n, where in enumerate(addresses):
        mux, block = divmod(where, 32)
        base = f"carrier.tt.top_I.branch[{mux}].check_mask.block[{block}].um_I"
        lines.extend(
            [
                f"assign location[{n}]={where};",
                f"assign clocks[{n}]={base}.clk;",
                f"assign requested[{n}]={base}.ena;",
                f"assign permitted[{n}]={base}.pg_ena;",
                f"assign local_in[{n}]={base}.iw;",
                f"assign local_drive[{n}]={{{base}.uio_out,{base}.uio_oe}};",
            ]
        )
    return ("\n".join(lines) + "\n").encode()


def sources(kind, modes=MODES):
    require(kind in MODELS, "model")
    public = [
        old.IO,
        old.PG,
        s.PG2,
        "shuttle/verilog/dv/mux/test_mux_tb.v",
        "shuttle/verilog/rtl/tt_um_factory_test.v",
        "tools/rom/tt_um_chip_rom.v",
        "mux/ol2/tt_top/tt_ihp_wrapper.v",
        "mux/asw/ihp-sg13cmos5l/tt_ckt_ana/src/tt_ckt_ana.v",
    ]
    public.extend(
        old.PREFIX + k + ".v" for k in ("tt_ctrl", "tt_mux", "tt_top", "tt_ihp_gpio")
    )
    public.extend(
        k for k in s.snapshot()["files"] if k.startswith(old.PREFIX + "prim_generic/")
    )
    if kind != "ideal":
        public.extend(old.STD + k for k in wires.LIBRARY)
    prefix = "gate" if kind == "routed" else "rtl"
    return (
        [str(s.CACHE / k) for k in public]
        + ["tt_user_module.v"]
        + [prefix + "-" + name + ".v" for name in modes]
    )


def build(folder, fetch=False, run_native=False):
    s.restore(fetch)
    sites = placement()
    files = {
        "modules.yaml": native.modules(sites),
        "tt_defs.vh": local_defs(),
        "tt_user_module.v": local_slots(),
        "probe.svh": probes(),
        "rom.vmem": "".join(f"{j ^ 165:02x}\n" for j in range(256)).encode(),
    }
    cases = []
    for name, (where, size) in zip(MODES, sites, strict=True):
        d = small if size == 1 else large
        spec = d.stage
        detail = json.loads((spec.HERE / "records" / (name + ".json")).read_bytes())
        pin = detail["pin"]
        d.verify_pin(name, pin)
        original = spec.rtl(name).encode()
        gates = routed(name, pin, fetch)
        require(
            digest(gates) == detail["net_sha256"]
            and detail["physical"] is False
            and detail["decision"] == "HOLD"
            and not detail["approved_for_submission"],
            "not a simulation input",
        )
        require(
            digest(original)
            == json.loads((spec.HERE / "registered.json").read_bytes())[
                "inputs" if size == 1 else "designs"
            ][name]["files"]["src/project.v"],
            "wrong RTL",
        )
        files["rtl-" + name + ".v"] = rename(original, where, "rtl")
        files["gate-" + name + ".v"] = rename(gates, where, "routed")
        cases.append(
            {
                "name": name,
                "address": where,
                "side": size,
                "source": digest(original),
                "netlist": digest(gates),
                "evidence": pin["evidence"],
                "methods": detail["methods"],
            }
        )
    manifest = {
        "study": PLAN,
        "grid": s.PIN,
        "placement": PLACEMENT,
        "cases": cases,
        "files": {k: digest(v) for k, v in files.items()},
        "physical": False,
        "approved": False,
        "assigned": False,
        "decision": "HOLD",
    }
    folder.mkdir(exist_ok=False, parents=True)
    for key, data in files.items():
        (folder / key).write_bytes(data)
    if run_native:
        upstream(folder, files)
    (folder / "assembly.json").write_bytes(formatted(manifest))
    print("Assembled", digest(formatted(manifest)), "digital only, HOLD", flush=True)
    return manifest


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--native", action="store_true")
    args = cli.parse_args()
    build(args.folder, args.fetch, args.native)
