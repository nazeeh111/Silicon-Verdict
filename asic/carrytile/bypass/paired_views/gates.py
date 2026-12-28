"""Apply the same stopped selector to the two renamed post-route netlists."""

import argparse
import json
import subprocess
import zipfile
import zlib
from pathlib import Path
from tempfile import TemporaryDirectory

from characterization.library import CMOS, FIVE
from manufacturing.records import digest, formatted, require

from .. import directional, simulate
from ..pair import package
from ..pair import replay as pair
from . import stage

IDENTITY = "194e521a59e2a11f76c587be95fb92f7628b95afa3f291f721c364e93ec52fb7"
FIXTURE = "3eee0724f2d7d1c17aae1e8ee528442b0d0fe06e7751ab719549d871a20f3d3f"
PIN = "de7e8d3429cbf87ef9eb20c44332a314dc7421b43660f9d900ef4dbe1132ec3e"
ATTEMPTS = (2400, 8, 8, 8, 8, 8)
RAW = stage.HERE / "scans.bin.z"
BOOK = stage.HERE / "scans.json"


def timed_files(slot):
    """Rebuild only the three timing inputs from the checkout, without Git."""
    stage.inventory()
    raw = stage.REPORT.read_bytes()
    require(
        digest(raw) == IDENTITY and digest(Path(pair.__file__).read_bytes()) == PIN,
        "different identity or reader",
    )
    top = pair.TOPS[slot]
    record = json.loads(raw)["slots"][slot]
    require(record["name"] == top, "different alias")
    doc, net, sdc, spef = directional.package(pair.SLOTS[slot])
    aliases = []
    for path, kind, old in (
        (f"submission/{top}.v", "verilog", net),
        (f"final/sdc/{top}.sdc", "sdc", sdc),
        (f"submission/{top}.nom.spef", "spef", spef),
    ):
        new = stage.change(old, kind, pair.OLD, top)
        require(
            record["views"][path]
            == {
                "source": path.replace(top, pair.OLD),
                "before": digest(old),
                "after": digest(new),
            },
            "disconnected STA input",
        )
        require(stage.change(new, kind, top, pair.OLD) == old, "unrecoverable alias")
        aliases.append(new)
    return doc, *aliases


def workload():
    requests, expected = [], []
    with zipfile.ZipFile(package.ARCHIVE) as z:
        for i, slot in enumerate(pair.SLOTS):
            items = []
            for ext, h in zip((".txt", ".bin"), pair.STREAMS[i], strict=True):
                path = f"{package.NAME}/streams/{slot}{ext}"
                require(
                    z.namelist().count(path) == 1
                    and z.getinfo(path).file_size < 1000000,
                    "invalid stimulus",
                )
                b = z.read(path)
                require(digest(b) == h, "different selector program")
                items.append(b)
            pair.validate_stream(i, *items)
            requests.append(items[0])
            expected.append(items[1])
    return pair.interleave(requests, pair.PER_REQUEST), pair.interleave(
        expected, pair.READS
    )


def fixture():
    tb = (pair.HERE / "pair_tb.sv").read_bytes()
    require(digest(tb) == FIXTURE, "testbench")
    return {
        "pair_tb.sv": tb,
        **{top + ".v": timed_files(slot)[1] for slot, top in enumerate(pair.TOPS)},
    }


def invoke(argv, cwd):
    p = subprocess.run(
        argv,
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
        timeout=2400,
    )
    log = p.stdout.decode(errors="replace")
    require(p.returncode == 0, "routed " + argv[0] + " failed " + log[-1200:])
    return log


def collect(directory):
    data = fixture()
    requests, _ = workload()
    for name in simulate.CELLS:
        raw = (CMOS / "verilog" / name).read_bytes()
        require(digest(raw) == FIVE["files"]["verilog/" + name], "library " + name)
        data[name] = raw
    for name, contents in data.items():
        with (directory / name).open("xb") as f:
            f.write(contents)
    result = invoke(
        [
            "iverilog",
            "-g2012",
            "-s",
            "pair_tb",
            "-DFUNCTIONAL",
            "-DSIM",
            "-o",
            "pair.vvp",
            *simulate.CELLS,
            *(s + ".v" for s in pair.TOPS),
            "pair_tb.sv",
        ],
        directory,
    )
    require(not result.strip(), "compiler diagnostics " + result[:550])
    samples = []
    for fault, count in enumerate(ATTEMPTS):
        slot = directory / str(fault)
        slot.mkdir()
        (slot / "requests.txt").write_bytes(requests[: count * pair.PER_REQUEST])
        log = invoke(["vvp", "../pair.vvp", f"+fault={fault}"], slot)
        require(
            f"PASS shots={count} sampled={count * pair.READS} clocks=" in log,
            "incomplete selector test",
        )
        print(log.splitlines()[0], flush=True)
        for file in ("actual.bin", "clocks.bin"):
            samples.append((slot / file).read_bytes())
    return b"".join(samples)


def assess(samples):
    # Split by the preregistered byte and step counts, not by a claimed run length.
    req, expect = workload()
    pos = 0
    tests = []
    for i, n in enumerate(ATTEMPTS):
        stop = pos + n * pair.READS
        end = stop + n * pair.STEPS
        actual, edges = samples[pos:stop], samples[stop:end]
        baseline = expect[: n * pair.READS]
        pair.compare(i, actual, baseline, edges)
        edge_target = bytes(
            (int(row, 16) >> 16) & 1 for row in req[: n * pair.PER_REQUEST].splitlines()
        )
        tests.append(
            {
                "case": pair.FAULTS[i][0],
                "requests": n,
                "read_count": len(actual),
                "step_count": len(edges),
                "edges": sum(edges),
                "replies_sha256": digest(actual),
                "edges_sha256": digest(edges),
                "first_reply_difference": pair.first_difference(actual, baseline),
                "first_edge_difference": pair.first_difference(edges, edge_target),
                "wrong_bytes": sum(
                    x != y for x, y in zip(actual, baseline, strict=True)
                ),
            }
        )
        pos = end
    require(pos == len(samples), "trailing bytes")
    return {
        "schema": "sv-e-routed-selector-1",
        "decision": "HOLD",
        "device_tested": False,
        "fabrication_approval": False,
        "evidence": "post_route_functional_simulation",
        "delays": False,
        "identity": IDENTITY,
        "reader": PIN,
        "testbench": FIXTURE,
        "source_files": {k: digest(v) for k, v in fixture().items()},
        "cell_models": {x: FIVE["files"]["verilog/" + x] for x in simulate.CELLS},
        "sample_sha256": digest(samples),
        "request_sha256": digest(req),
        "tests": tests,
    }


def read():
    dec = zlib.decompressobj()
    count = (pair.READS + pair.STEPS) * sum(ATTEMPTS)
    data = dec.decompress(RAW.read_bytes(), count + 1)
    require(dec.eof and len(data) == count and not dec.unused_data, "bad raw record")
    require(BOOK.read_bytes() == formatted(assess(data)), "different selector evidence")
    return data


def main():
    p = argparse.ArgumentParser(description=__doc__)
    actions = p.add_mutually_exclusive_group()
    actions.add_argument("--simulate", action="store_true")
    actions.add_argument(
        "--record", action="store_true", help="create initial records once"
    )
    a = p.parse_args()
    if a.simulate or a.record:
        with TemporaryDirectory() as d:
            samples = collect(Path(d))
        checked = assess(samples)
        if a.record:
            require(not BOOK.exists() and not RAW.exists(), "archive already exists")
            with RAW.open("xb") as f:
                f.write(zlib.compress(samples, 9))
            with BOOK.open("xb") as f:
                f.write(formatted(checked))
        require(read() == samples, "changed simulator replies")
    else:
        read()
    print(
        "Two routed netlists. All 259,200 replies, 297,600 clock steps and five fault controls verified. Functional models only. HOLD."
    )


if __name__ == "__main__":
    main()
