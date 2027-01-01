"""Freeze equivalent designs before any timing queries. Run only on trusted local RTL."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import design
import logic
import proof
import verify

need = logic.require
sha = design.sha
encode = design.encode
FORMAT = "sv-rtl-study-1"
LABEL = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,38}")
SEEDS = (17, 53, 97)
SUCCESS = b"SAT solving finished - no model found."


def no_links(path):
    need(not path.is_symlink(), "symbolic links are not accepted in a study")
    return path


def read(path):
    return no_links(path).read_bytes()


def seal(path, body):
    no_links(path)
    if not path.exists():
        with path.open("xb") as file:
            file.write(body)
    need(
        path.read_bytes() == body, "changed record " + path.name + ". Use a new folder."
    )


def manifest(path):
    return json.loads(read(path), object_pairs_hook=verify.pairs)


def run(directory, argv, log, timeout=900):
    env = {
        **os.environ,
        "TMPDIR": ".",
        "HOME": ".",
        "LC_ALL": "C",
        "XDG_CACHE_HOME": "./cache",
        "XDG_DATA_HOME": "./data",
    }
    try:
        result = subprocess.run(
            argv,
            cwd=directory,
            env=env,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as ex:
        seal(directory / log, (ex.stdout or b"") + (ex.stderr or b"") + b"\nTIMEOUT\n")
        raise ValueError(f"{argv[0]} timed out. Inspect {log}.") from ex
    content = result.stdout + result.stderr
    seal(directory / log, content)
    need(
        result.returncode == 0,
        f"{argv[0]} failed in {directory.name}. Inspect {log}.\n"
        + content[-510:].decode(errors="replace"),
    )
    return content


def yosys(directory, stage, script):
    seal(directory / (stage + ".ys"), (script.strip() + "\n").encode())
    return run(
        directory, ["yosys", "-Q", "-T", "-s", stage + ".ys"], stage + ".log", 1200
    )


def tools():
    names = {}
    for tool, flag in [
        ("yosys", "-V"),
        ("nextpnr-ice40", "--version"),
        ("iverilog", "-V"),
        ("vvp", "-V"),
    ]:
        res = subprocess.run([tool, flag], capture_output=True, check=True, timeout=60)
        raw = (res.stdout + res.stderr).decode(errors="replace")
        names[tool] = next(
            line
            for line in raw.splitlines()
            if "version" in line.lower() or "yosys " in line.lower()
        )
    path = Path(
        subprocess.check_output(
            ["yosys-config", "--datdir"], text=True, timeout=60
        ).strip()
    )
    cells = (path / "ice40" / "cells_sim.v").read_bytes()
    names["cells_sha256"] = sha(cells)
    return names, cells


def declarations(paths, top, seeds):
    top = logic.ident(top)
    need(
        top not in ("sv_function", "sv_reference", "sv_mapping", "test", "obligation"),
        "reserved wrapper name",
    )
    need(2 <= len(paths) <= 32, "use 2 to 32 implementations")
    names = [p.stem for p in paths]
    need(
        len({n.lower() for n in names}) == len(names)
        and all(
            LABEL.fullmatch(x) and x.lower() not in {"select", "audit", "trail"}
            for x in names
        ),
        "use unique plain file stems of up to 39 characters starting with a letter. Reserved names are select, audit and trail",
    )
    need(
        1 <= len(seeds) <= 64
        and len(set(seeds)) == len(seeds)
        and all(type(v) is int and 0 < v < 2**31 for v in seeds),
        "use unique positive integer seeds",
    )
    records = {}
    for stem, path in zip(names, paths, strict=True):
        need(
            path.suffix.lower() in (".sv", ".v")
            and no_links(path).is_file()
            and path.stat().st_size <= 1000000,
            "use trusted self-contained .v or .sv sources of up to 1 MB",
        )
        code = path.read_bytes().decode("utf8")
        need(
            not re.search(
                r"(?i)\x00|\x60\s*include\b|\$(?:readmem|fopen|system|dumpfile|writemem)",
                code,
            ),
            "use a self-contained source with no file or process operations",
        )
        records[stem] = code
    return records, top, list(seeds)


def miter(ports):
    n, m = (logic.width(ports[key]) for key in ("input", "output"))
    return f"""module obligation(input [{n - 1}:0] word, output mismatch);
  wire [{m - 1}:0] gold, candidate;
  sv_reference refgen({logic.bindings(ports, "word", "gold")});
  sv_function implementation({logic.bindings(ports, "word", "candidate")});
  assign mismatch = (gold != candidate);
endmodule
"""


def unpack(word, side):
    result = {}
    for name, width, signed, *_ in side:
        value = word & ((1 << width) - 1)
        if signed and value & (1 << (width - 1)):
            value -= 1 << width
        result[name] = value
        word >>= width
    return result


def witness(directory, top, script, bits):
    ports = logic.interface(manifest(directory / "logic.json"), top)
    n = logic.width(ports["input"])
    word = 0
    for name, value in bits.items():
        match = re.fullmatch(r"word(?:\[(\d+)\])?", name)
        need(match and (n == 1 or match[1] is not None), "unrecognized input label")
        bit = int(match[1] or "0")
        need(bit < n, "input pin outside original port")
        word |= value << bit
    # Evaluate the unoptimized miter to retain the common output bits.
    script = (
        script.split("\nproc\n")[0]
        + f"\nproc -noopt\nflatten\neval -set word {n}'h{word:x} -show gold -show candidate\n"
    )
    output = yosys(directory, "diagnose", script).decode("utf8")
    results = {}
    for key in ("gold", "candidate"):
        match = re.search(r"Eval result: \\" + key + r" = (\d+)'([01]+)\.", output)
        need(
            match and int(match[1]) == len(match[2]) == logic.width(ports["output"]),
            "failed to read a concrete result",
        )
        results[key] = unpack(int(match[2], 2), ports["output"])
    different = [k for k, v in results["gold"].items() if v != results["candidate"][k]]
    need(different, "counterexample did not replay on RTL")
    fields = unpack(word, ports["input"])
    doc = {
        "input": fields,
        "reference": results["gold"],
        "implementation": results["candidate"],
        "different": different,
        "word_hex": hex(word),
    }
    seal(directory / "counterexample.json", encode(doc))
    before = ", ".join(f"{k}={v}" for k, v in fields.items())
    after = ", ".join(
        f"{k} expected {results['gold'][k]}, got {results['candidate'][k]}"
        for k in different
    )
    raise ValueError(
        f"{directory.name} differs at {before}. {after}. See counterexample.json."
    )


def obligation(directory, top, stage, source, *, mapped):
    seal(directory / (stage + ".v"), source.encode("ascii"))
    script = f"read_json gold.json\nrename {top} sv_reference\n"
    if not mapped:
        script += f"read_json logic.json\nrename {top} sv_function\n"
    script += f"""read_verilog -noautowire {stage}.v
hierarchy -check -top obligation
proc
flatten
opt
check -assert
techmap
opt
aigmap
opt_clean
check -assert
scc -expect 0
write_aiger -ascii -symbols {stage}.aag
"""
    yosys(directory, stage, script)

    def sat(index):
        bit = "mismatch" if not mapped else f"mismatch[{index}]"
        cmd = (
            f"sat -verify -prove {bit} 0 -show-inputs -timeout 900 "
            f"-dump_json witness-{stage}-{index}.json\n"
        )
        text = yosys(
            directory,
            stage + "-wide" + str(index),
            script.split("write_aiger")[0] + cmd,
        )
        need(
            b"SAT proof finished - no model found: SUCCESS!" in text,
            "inconclusive SAT check",
        )

    def explain(bits):
        witness(directory, top, script, bits)

    return proof.prove(
        read(directory / (stage + ".aag")),
        4 if mapped else 1,
        sat,
        None if mapped else explain,
    )


def module(directory, top):
    script = f"""read_verilog -sv -noautowire source.sv
hierarchy -check -top {top}
proc -noopt
flatten
opt -keepdc
memory_map
opt_clean
check -assert
scc -expect 0
write_json logic.json
"""
    yosys(directory, "elaborate", script)
    ports = logic.interface(manifest(directory / "logic.json"), top)
    checks = "".join(
        f"sat -set-def-inputs -set-any-undef {k} -show-inputs -show-outputs -timeout 120\n"
        for k, *_ in ports["output"]
    )
    result = yosys(directory, "defined", "read_json logic.json\n" + checks)
    need(
        result.count(SUCCESS) == len(ports["output"]),
        "could not prove every RTL output defined. Inspect defined.log",
    )
    return ports


def synth(directory, ports, top, cells):
    launch = logic.wrapper(ports)
    seal(directory / "launch.v", launch.encode("ascii"))
    script = f"""read_json logic.json
rename {top} sv_function
read_verilog -noautowire launch.v
hierarchy -check -top top
synth_ice40 -top top -json map.json
check -assert
rename top sv_mapping
write_verilog -noattr mapped.v
"""
    yosys(directory, "synth", script)
    graph = manifest(directory / "map.json")
    source, metrics = logic.graph(graph, ports)
    checked = obligation(directory, top, "mapped_check", source, mapped=True)
    tb = logic.simulation(ports, top)
    seal(directory / "test.sv", tb.encode("ascii"))
    seal(directory / "cells_sim.v", cells)
    run(
        directory,
        [
            "iverilog",
            "-g2012",
            "-s",
            "test",
            "-o",
            "check.vvp",
            "source.sv",
            "mapped.v",
            "test.sv",
            "cells_sim.v",
        ],
        "compile.log",
    )
    log = run(directory, ["vvp", "check.vvp"], "serial.log")
    need(log.splitlines().count(b"PASS 1024") == 1, "registered simulation failed")
    return {
        "metrics": metrics,
        "mapped_proof": checked,
        "serial_cycles": 1024,
        "map_sha256": sha(read(directory / "map.json")),
        "portable_map_sha256": sha(encode(trim(graph))),
        "wrapper_sha256": sha(launch.encode("ascii")),
        "serial_test_sha256": sha(tb.encode("ascii")),
    }


def trim(graph):
    top = graph["modules"]["top"]
    return {
        "ports": top["ports"],
        "nets": {
            k: top["netnames"][k]["bits"]
            for k in ("samples", "y", "captured", "RX", "CLK", "TX")
        },
        "cells": [
            [c["type"], c["parameters"], c["connections"]]
            for c in top["cells"].values()
            if c["type"] != "$scopeinfo"
        ],
    }


def digest_files(directory, names):
    return {name: sha(read(directory / name)) for name in names}


def confirm(folder, plan=None):
    doc = manifest(folder / "freeze.json")
    if plan is not None:
        verify.same(doc["plan"], plan)
    need(doc["plan"]["format"] == FORMAT, "unknown experiment format")
    cfg = doc["plan"]
    order = cfg["order"]
    seeds = cfg["seeds"]
    need(
        isinstance(order, list)
        and 2 <= len(order) <= 32
        and all(
            type(n) is str
            and LABEL.fullmatch(n)
            and n.lower() not in {"select", "audit", "trail"}
            for n in order
        )
        and len({n.lower() for n in order}) == len(order)
        and set(order) == set(cfg["sources"]) == set(doc["designs"])
        and cfg["reference"] == order[0]
        and isinstance(seeds, list)
        and 1 <= len(seeds) <= 64
        and len(set(seeds)) == len(seeds)
        and all(type(s) is int and 0 < s < 2**31 for s in seeds)
        and cfg["limit_ppm"] == 0
        and cfg["threads"] == 1
        and cfg["clock_mhz"] == 12
        and cfg["device"] == "iCE40 UP5K SG48",
        "invalid frozen plan",
    )
    verify.same(manifest(folder / "request.json"), cfg)
    for label in order:
        d = no_links(folder / label)
        row = doc["designs"][label]
        same = {
            "source.sv": doc["plan"]["sources"][label],
            "pins.pcf": doc["plan"]["pins_sha256"],
            "map.json": row["map_sha256"],
            "logic.json": row["logic_sha256"],
            "launch.v": row["wrapper_sha256"],
            "test.sv": row["serial_test_sha256"],
            "compare.aag": row["source_proof"]["aig_sha256"],
            "mapped_check.aag": row["mapped_proof"]["aig_sha256"],
        }
        verify.same(digest_files(d, same), same)
        need(
            sha(read(d / "gold.json"))
            == doc["designs"][doc["plan"]["order"][0]]["logic_sha256"],
            "reference mismatch",
        )
        needed = [
            "compare.v",
            "mapped_check.v",
            "mapped.v",
            "serial.log",
            "defined.log",
            "elaborate.ys",
            "defined.ys",
            "compare.ys",
            "mapped_check.ys",
            "synth.ys",
        ]
        verify.same(digest_files(d, needed), row["receipts"])
        need(
            sha(read(d / "cells_sim.v")) == cfg["tools"]["cells_sha256"]
            and row["serial_cycles"] == 1024
            and read(d / "serial.log").splitlines().count(b"PASS 1024") == 1,
            "missing serial verification",
        )
        need(
            read(d / "defined.log").count(SUCCESS) == len(doc["ports"]["output"]),
            "undefined outputs",
        )
        verify.same(
            logic.interface(manifest(d / "logic.json"), cfg["top"]), doc["ports"]
        )
        net = manifest(d / "map.json")
        body, metrics = logic.graph(net, doc["ports"])
        need(
            body.encode() == read(d / "mapped_check.v")
            and sha(encode(trim(net))) == row["portable_map_sha256"],
            "mapping changed",
        )
        verify.same(metrics, row["metrics"])
    return doc


def prepare(folder, paths, top="top", seeds=SEEDS):
    records, top, seeds = declarations(paths, top, seeds)
    names = list(records)
    versions, cells = tools()
    pins = design.pcf().encode("ascii")
    doc = {
        "format": FORMAT,
        "top": top,
        "order": names,
        "seeds": seeds,
        "tools": versions,
        "pins_sha256": sha(pins),
        "sources": {n: sha(code.encode("utf8")) for n, code in records.items()},
        "device": "iCE40 UP5K SG48",
        "clock_mhz": 12,
        "threads": 1,
        "limit_ppm": 0,
        "reference": names[0],
    }
    folder = no_links(folder)
    if folder.exists():
        need(
            (folder / "freeze.json").is_file(),
            "unfinished preparation. Preserve diagnostics and use a fresh output path",
        )
        result = confirm(folder, doc)
        print("Verified existing freeze", sha(encode(result)), flush=True)
        return result
    folder.mkdir(parents=True)
    seal(folder / "request.json", encode(doc))
    ports = None
    rows = {}
    for label, source in records.items():
        d = folder / label
        d.mkdir()
        seal(d / "source.sv", source.encode("utf8"))
        seal(d / "pins.pcf", pins)
        print("Checking", label, "against", names[0], flush=True)
        signature = module(d, top)
        if ports is None:
            ports = signature
        need(
            ports == signature,
            label
            + " has different port names, directions, widths, signedness or indexing",
        )
        seal(d / "gold.json", read(folder / names[0] / "logic.json"))
        rtl = obligation(d, top, "compare", miter(ports), mapped=False)
        rows[label] = {"logic_sha256": sha(read(d / "logic.json")), "source_proof": rtl}
    for label in names:
        d = folder / label
        print("Proving mapped transition and simulating", label, flush=True)
        rows[label].update(synth(d, ports, top, cells))
        files = [
            "compare.v",
            "mapped_check.v",
            "mapped.v",
            "serial.log",
            "defined.log",
            "elaborate.ys",
            "defined.ys",
            "compare.ys",
            "mapped_check.ys",
            "synth.ys",
        ]
        rows[label]["receipts"] = digest_files(d, files)
    frozen = {"plan": doc, "ports": ports, "designs": rows}
    seal(folder / "freeze.json", encode(frozen))
    print(
        "FROZEN",
        len(names),
        "verified implementations,",
        len(names) * len(seeds),
        "unrequested routes.",
        sha(encode(frozen)),
        flush=True,
    )
    return confirm(folder, doc)
