"""Map the signed kernels without opening a layout or a routed target."""

import argparse
import json
import subprocess
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmark.product import asic, io
from benchmark.product.sources import put
from benchmark.product.timing import one

from .. import engine, lock, reports, rtl, vectors
from ..fir import evidence
from ..program import BUILD, canonical, need, sha
from . import frame as F
from . import proof

POPULATION = "1f2315d7ee2895bfc3c9be96523fcb091f5d97c854f396f0f800f3e0912a76d2"
METHODS = (
    "frame.py",
    "proof.py",
    "synthesis.py",
    "map.sh",
    "../fir/frame.py",
    "../fir/domain.py",
    "../fir/proof.py",
    "../fir/place.py",
    "../engine.py",
    "../rtl.py",
    "../program.py",
    "../vectors.py",
    "../reports.py",
)


def identity(phase, tools):
    need(sha(F.FRAME) == POPULATION and phase in F.MAP + F.PLACE, "unknown population")
    return {
        "tools": tools,
        "registration": F.REG,
        "plan": F.PLAN,
        "frame": POPULATION,
        "source": {k: sha(F.HOME / k) for k in METHODS},
        "phase": phase,
    }


def implement(folder, text):
    put(folder / "dut.v", text.encode())
    put(folder / "wrapper.v", rtl.wrapper(0).encode())
    put(folder / "map.ys", engine.mapping(engine.library(folder)).encode())
    asic.tool(folder, ["yosys", "-s", "map.ys"], "map.log")


def subject(files, i, v, text):
    need(
        files["dut.v"] == text
        and files["wrapper.v"] == rtl.wrapper(0)
        and files["map.ys"] == engine.mapping(proof.library(3))
        and "SV_SPARSE_MAPPED" in files["map.log"].splitlines()
        and files["net.v"].count("sg13cmos5l_dfrbpq_1 ") == 34,
        "source, boundary, recipe or retained registers",
    )
    return {
        "family": i,
        "variant": v,
        "source": lock.digest(text),
        "map": lock.digest(files["net.v"]),
    }


def inspect(files, i, v, text):
    base = subject(files, i, v, text)
    rtl_result = proof.inspect_logic(files, i, v, text)
    check = proof.verify(files, "", F.coefficients(i, v))
    need(rtl_result["truth"] == check["truth"], "different mapped function")
    area = one(r"^ *Chip area for module '\\wrapper': +(\d+\.\d+) *$", files["map.log"])
    times = reports.timing(files, "", "tt", 24)
    need(not times["missing_checks"] and Decimal(area) > 0, "coverage")
    graph = json.loads(files["simple.json"])["modules"]["dut"]
    actual = vectors.transport(graph, 0, (i, v), reference=F.golden)
    need(actual["frame"] == F.frozen()[0]["transition_sha256"], "different stimuli")
    row = {
        **base,
        "domain": {"rtl": rtl_result, "mapped": check},
        "proof": True,
        "logic": actual,
        "area_um2": area,
        "ideal": times,
    }
    evidence.map_entry(row)
    return row


def capture(phase, label, folder, code, error, extras):
    meta = {"input": lock.digest(code), "error": error}
    files = engine.contents(folder)
    need(not set(extras).intersection(files), "file collision")
    files.update(extras)
    record = io.encode(phase, label, meta, files)
    path = engine.RECORDS / (label + ".json")
    put(path, record)
    need(io.decode(phase, label, path.read_bytes()) == (meta, files), "lost report")
    return files, len(record)


def simulate(phase):
    for n, (job, (i, v, text)) in enumerate(F.group(phase).items(), 1):
        folder = BUILD / "logic" / job
        folder.mkdir(parents=True)
        proof.simulate(folder, i, v, text)
        if n % 10 == 0:
            print(phase, n, "sources simulated", flush=True)


def run(phase):
    asic.flow.pdk(False)
    out = engine.RECORDS
    out.mkdir(exist_ok=False, parents=True)
    put(out / "tools.json", canonical(identity(phase, engine.toolchain(phase))))
    rows = {}
    total = 0
    for n, (job, (i, v, text)) in enumerate(F.group(phase).items(), 1):
        with TemporaryDirectory(dir=BUILD, prefix="polarity-") as tmp:
            folder = Path(tmp)
            error = None
            try:
                implement(folder, text)
                proof.pair(folder, "net.v", F.coefficients(i, v))
                engine.sta(folder, "net.v", "tt")
            except (RuntimeError, subprocess.TimeoutExpired) as exc:
                error = str(exc)
            logic = engine.contents(BUILD / "logic" / job)
            extras = {"logic/" + name: data for name, data in logic.items()}
            files, size = capture(phase, job, folder, text, error, extras)
            total += size
            if error:
                print("Failed", job, error, flush=True)
                continue
            rows[job] = inspect(files, i, v, text)
            print(phase, n, job, total, "bytes", flush=True)
    need(rows.keys() == F.group(phase).keys(), "incomplete batch")
    put(out / "summary.json", canonical(rows))
    need(len(list(out.glob("*.json"))) == len(rows) + 2, "report count")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=F.MAP)
    parser.add_argument("--simulate", action="store_true")
    args = parser.parse_args()
    need(sha(F.FRAME) == POPULATION, "different draw")
    (simulate if args.simulate else run)(args.phase)
