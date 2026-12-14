"""Preserve raw Yosys, gate simulation and nextpnr inputs and outputs per graph."""

import json
import zlib
from base64 import b64encode

import primitives
import rewrite as r
from rewrite import encoded, require

SEEDS = (11, 29, 47)
SOURCES = {
    "dut.v",
    "pins.pcf",
    "yosys.log",
    "simple.json",
    "mapped.json",
    "ice.json",
} | {f"route-{s}.{suffix}" for s in SEEDS for suffix in ("log", "json")}


def name(t, m):
    return f"logic_{t}_{m}.json"


def encode(t, m, files):
    raw = encoded(files)
    require(0 < len(raw) < 8_000_000, "logic panel size")
    return encoded(
        {
            "uncompressed_bytes": len(raw),
            "sha256": r.sha(raw),
            "receipt": {"task": t, "method": m, "stage": "logic", "physical": False},
            "body": b64encode(zlib.compress(raw, 9)).decode("ascii"),
        }
    )


def pack(p, t, m):
    folder = p.circuits.OUT / t / m
    files = {
        f: (folder / f).read_bytes().decode()
        for f in sorted(SOURCES)
        if (folder / f).is_file()
    }
    out = p.OUT / name(t, m)
    with out.open("xb") as dest:
        dest.write(encode(t, m, files))
    return out


class Source:
    """The frozen gate reader needs only read_text(). No file is executed."""

    def __init__(self, text):
        self.text = text

    def read_text(self):
        return self.text


def inspect(p, t, m, item, blob):
    meta, files = p.reader.unpack(blob)
    require(
        meta == {"task": t, "method": m, "stage": "logic", "physical": False}
        and set(files) == SOURCES,
        "incomplete logic trace",
    )
    c = p.circuits
    target = item["row"]
    require(
        item["success"] is True and (target["task"], target["method"]) == (t, m),
        "different logic graph",
    )
    sat = [
        s.strip() for s in files["yosys.log"].splitlines() if "SAT proof finished" in s
    ]
    require(
        sat == item["sat"] == ["SAT proof finished - no model found: SUCCESS!"]
        and c.screen.CIRCUIT in files["yosys.log"]
        and r.sha(files["dut.v"].encode()) == item["source"]
        and r.sha(files["pins.pcf"].encode()) == item["pcf"]
        and r.sha(files["ice.json"].encode()) == target["netlist_sha256"],
        "different tools or output",
    )
    mapped = c.screen.Logic(Source(files["mapped.json"]))
    simple = c.screen.Logic(Source(files["simple.json"]))
    ticks = simple.simulate(t)
    mapped.simulate(t)
    require(
        len(ticks) == 346
        and max(ticks) == target["ticks"]
        and mapped.depth == target["depth"]
        and mapped.fingerprint == target["cone_sha256"]
        and len(mapped.nodes) == target["gates"],
        "different logic delay",
    )
    net = json.loads(files["ice.json"])["modules"]["wrapper"]
    trial = primitives.prove(net, *p.TASKS[t])
    require(
        trial["counts"]["SB_LUT4"] == target["lut"]
        and trial["counts"]["SB_CARRY"] == target["carry"],
        "different FPGA structure",
    )
    paths = {}
    sources = {str(k): v for k, v in item["routes"].items()}
    require(len(sources) == len(item["routes"]) == 3, "three seeds")
    for s in SEEDS:
        raw = files[f"route-{s}.json"]
        info = sources[str(s)]
        report = json.loads(raw)
        metric = primitives.routed(report)
        require(
            r.sha(raw.encode()) == info["sha256"]
            and report["fmax"] == info["fmax"]
            and metric["ps"] == target[f"seed_{s}_ps"],
            "report disagrees with path sum or summary",
        )
        paths[str(s)] = metric
    return {"network": trial, "paths": paths, "ticks": ticks}
