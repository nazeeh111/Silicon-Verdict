"""Run three extractions and fifteen fresh OpenSTA sessions in the pinned image."""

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
TOOLS = ("openroad", "sta")


def publish(tag, payload):
    with (p.REPORT / (tag + ".json")).open("xb") as f:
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


def main():
    p.REPORT.mkdir(parents=True, exist_ok=False)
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
        "extract_sha256": digest(EXTRACT.read_bytes()),
        "sta_sha256": digest(FLOW.read_bytes()),
        "programs": {},
        "inputs": json.loads(pin),
    }
    print(diagnostics["tools"], flush=True)
    defs = {}
    nets = {"archive": (p.INPUT / "archive.spef").read_bytes()}
    for name in ("bare", "filler", "repeat"):
        folder = p.BUILD / ("extract-" + name)
        folder.mkdir(exist_ok=False)
        kind = "bare" if name == "repeat" else name
        src = (p.INPUT / (kind + ".def")).read_bytes()
        (folder / "layout.def").write_bytes(src)
        which = execute(
            ["openroad", "-no_init", "-threads", "1", "-exit", str(EXTRACT)],
            folder,
            "SV_RCX_COMPLETE",
            RCX_ROOT=str(CMOS),
            RCX_FILE=str(p.MODEL),
        )
        diagnostics["programs"][name] = which
        defs[name] = (folder / "exported.def").read_bytes()
        nets[name] = (folder / "output.spef").read_bytes()
        publish(name, pack({"db.def": defs[name], "network.spef": nets[name]}))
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
    publish("scaled", pack({"network.spef": nets["scaled"]}))
    timing = {}
    for key in p.NAMES:
        for c in p.VIEWS:
            folder = p.BUILD / (key + "-" + c)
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
            publish(key + "-" + c, pack(data))
            timing[tag] = data
            print(tag, len(info["warnings"]), "diagnostics", flush=True)
    publish("process", diagnostics)
    out = compare.process(
        (p.INPUT / "chip.v").read_bytes(), defs, nets, timing, digest(pin)
    )
    publish("summary", out)
    print(out["comparisons"], flush=True)
    print(out["decision"], "postfill_signoff", out["postfill_signoff"], flush=True)


if __name__ == "__main__":
    main()
