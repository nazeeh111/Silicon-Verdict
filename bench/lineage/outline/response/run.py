"""Run three extractions and fifteen fresh OpenSTA sessions in the pinned image."""

import argparse
import base64
import json
import os
import re
import subprocess
import zlib

from characterization.library import CMOS, FIVE, check_files
from manufacturing.records import digest, formatted, require

from . import compare, network
from . import inputs as p

CORNERS = {"tt": "typ_1p20V_25C", "ff": "fast_1p32V_m40C", "ss": "slow_1p08V_125C"}
FLOW = p.ROOT / "manufacturing" / "extra.tcl"
EXTRACT = p.HERE / "reextract.tcl"
FOLLOWUP = "61bbcfe0b2f294f18135a1c5361ce20480bf56bc3952e3e2cb5203727637ec5f"
EXPERIMENTS = {"setter": "", "lef": " -lef_res", "via": " -lef_res -no_merge_via_res"}
TOOLS = ("openroad", "sta")


def script(mode):
    buf = EXTRACT.read_bytes()
    require(
        digest(buf)
        == "0d55c71ee28435483f11774bf278ed98d66c0fd440c495538e5e9d14e828e79b",
        "Tcl changed",
    )
    if mode is None:
        return buf
    require(
        mode in EXPERIMENTS
        and digest((p.HERE / "followup.md").read_bytes()) == FOLLOWUP,
        "unknown treatment",
    )
    marker = b"extract_parasitics -ext_model_file $::env(RCX_FILE)"
    require(buf.count(marker) == 1, "extraction operation")
    return buf.replace(
        marker,
        b"set_extraction_rules_file $::env(RCX_FILE)\nextract_parasitics"
        + EXPERIMENTS[mode].encode("ascii"),
    )


def publish(directory, tag, payload):
    with (directory / (tag + ".json")).open("xb") as f:
        f.write(formatted(payload))


def pack(items):
    return {
        k: {
            "bytes": len(v),
            "sha256": digest(v),
            "zlib": base64.b64encode(zlib.compress(v, 6)).decode("ascii"),
        }
        for k, v in items.items()
    }


def unpack(items):
    data = {}
    for name, v in items.items():
        require(0 <= v["bytes"] <= 32 * 1024**2, "raw member size")
        enc = base64.b64decode(v["zlib"], validate=True)
        z = zlib.decompressobj()
        content = z.decompress(enc, v["bytes"] + 1)
        require(
            z.eof
            and not z.unconsumed_tail
            and not z.unused_data
            and len(content) == v["bytes"]
            and digest(content) == v["sha256"],
            "diagnostic bytes",
        )
        data[name] = content
    return data


def execute(cmd, path, stamp, **env):
    out = subprocess.run(
        cmd,
        cwd=path,
        env={**os.environ, **env},
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        timeout=600,
        check=False,
    )
    messages = out.stdout.splitlines()
    ok = (
        out.returncode == 0
        and stamp in messages
        and not any("Error:" in s for s in messages)
    )
    if not ok:
        print("::error::" + " ".join(messages[-9:])[-1200:], flush=True)
        raise ValueError("incomplete " + cmd[0])
    warnings = [s for s in messages if re.search(r"Warning|WARNING|ERROR|Error:", s)]
    return {
        "warnings": warnings,
        "version": cmd[0],
        "finished": True,
        "clock_count": next(
            (q for q in messages if q.startswith("REGISTER_CENSUS ")), None
        ),
    }


def main(mode=None):
    directory = p.REPORT if mode is None else p.REPORT / mode
    where = p.BUILD if mode is None else p.BUILD / mode
    directory.mkdir(parents=True, exist_ok=False)
    where.mkdir(exist_ok=True)
    driver = where / "extract.tcl"
    with driver.open("xb") as f:
        f.write(script(mode))
    pin = (p.INPUT / "pin.json").read_bytes()
    p.check_inputs(json.loads(pin))
    check_files(FIVE, False, CMOS)
    diagnostics = {
        "tools": {
            k: subprocess.check_output(
                [k, "-version"], text=True, stderr=subprocess.STDOUT
            ).strip()
            for k in TOOLS
        },
        "extract_sha256": digest(driver.read_bytes()),
        "sta_sha256": digest(FLOW.read_bytes()),
        "programs": {},
        "inputs": json.loads(pin),
    }
    print(diagnostics["tools"], flush=True)
    defs = {}
    nets = {"archive": (p.INPUT / "archive.spef").read_bytes()}
    for name in ("bare", "filler", "repeat"):
        folder = where / ("extract-" + name)
        folder.mkdir(exist_ok=False)
        kind = "bare" if name == "repeat" else name
        src = (p.INPUT / (kind + ".def")).read_bytes()
        (folder / "layout.def").write_bytes(src)
        which = execute(
            ["openroad", "-no_init", "-threads", "1", "-exit", str(driver)],
            folder,
            "SV_RCX_COMPLETE",
            RCX_ROOT=str(CMOS),
            RCX_FILE=str(p.MODEL),
        )
        diagnostics["programs"][name] = which
        defs[name] = (folder / "exported.def").read_bytes()
        nets[name] = (folder / "output.spef").read_bytes()
        publish(
            directory, name, pack({"db.def": defs[name], "network.spef": nets[name]})
        )
        print(
            name,
            len(p.parse(defs[name])[1]),
            "fills",
            len(nets[name]),
            "bytes",
            len(which["warnings"]),
            "diagnostics",
            flush=True,
        )
    print("DEF", p.compare(defs, p.boxes()), flush=True)
    nets["scaled"] = network.inspect_spef(nets["bare"], control=True)
    print("Net equality", network.compare(nets)["same_as_bare_except_date"], flush=True)
    publish(directory, "scaled", pack({"network.spef": nets["scaled"]}))
    timing = {}
    for key in p.NAMES:
        for c in p.VIEWS:
            folder = where / (key + "-" + c)
            folder.mkdir(exist_ok=False)
            for k in ("chip.v", "chip.sdc"):
                (folder / k).write_bytes((p.INPUT / k).read_bytes())
            (folder / "chip.spef").write_bytes(nets[key])
            lib = CMOS / "lib" / ("sg13cmos5l_stdcell_" + CORNERS[c] + ".lib")
            (folder / "cells.lib").write_bytes(lib.read_bytes())
            info = execute(
                ["sta", "-no_init", "-no_splash", "-exit", str(FLOW)],
                folder,
                "REPORTS_COMPLETE",
                SV_PHASE="no",
            )
            require(info["clock_count"] == "REGISTER_CENSUS 400", "register count")
            tag = key + "/" + c
            diagnostics["programs"][tag] = info
            data = {
                file: (folder / file).read_bytes()
                for file in compare.PATHS + compare.TEXT
            }
            publish(directory, key + "-" + c, pack(data))
            timing[tag] = data
            print(tag, len(info["warnings"]), "diagnostics", flush=True)
    publish(directory, "process", diagnostics)
    out = compare.process(
        (p.INPUT / "chip.v").read_bytes(), defs, nets, timing, digest(pin)
    )
    if mode is not None:
        out["plan"] = FOLLOWUP
    publish(directory, "summary", out)
    print(out["comparisons"], flush=True)
    print(out["decision"], "postfill_signoff", out["postfill_signoff"], flush=True)


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--resistance", action="store_true")
    if args.parse_args().resistance:
        for option in EXPERIMENTS:
            main(option)
    else:
        main()
