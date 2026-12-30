"""Second family, held until the selective queue was declared. No routing here."""

import argparse
import itertools
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor

import design as d
import formal
import freeze

PROTOCOL = "cf705fe26b774f8340cc139ce3795178888da776"
WORK = d.WORK / "smoothing"
GRAPHS = d.HERE / "symmetric.json.z"
need = d.need


def cases():
    def order(pair):
        a, b = pair
        return d.sha(f"sv-filter-v1|{a}|{b}".encode("ascii"))

    ordered = sorted(itertools.combinations(range(3, 32, 2), 2), key=order)
    need(ordered[:22] == d.draw(), "different draw")
    return ordered[22:28]


def rtl(a, b, method):
    return (
        d.rtl(a, b, method)
        .replace("by design.py", "by smooth.py")
        .replace("x0-x3", "x0+x3")
        .replace("x1-x2", "x1+x2")
        .replace(" - 12'd", " + 12'd")
    )


def bench(a, b):
    return d.bench(a, b).replace("x0-x3", "x0+x3").replace("x1-x2", "x1+x2")


def synth(dest, a, b, method):
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "top.v").write_text(rtl(a, b, method))
    (dest / "test.sv").write_text(bench(a, b))
    (dest / "pins.pcf").write_text(d.pcf())
    d.execute(
        dest,
        ["iverilog", "-g2012", "-s", "test", "-o", "test.vvp", "top.v", "test.sv"],
        "compile.log",
    )
    d.execute(dest, ["vvp", "test.vvp"], "simulation.log")
    need(b"PASS 2079" in (dest / "simulation.log").read_bytes(), "serial test receipt")
    d.execute(
        dest,
        [
            "yosys",
            "-Q",
            "-T",
            "-p",
            "read_verilog top.v; synth_ice40 -top top -json map.json; check -assert",
        ],
        "synthesis.log",
    )


def prepare(job):
    pair, method = job
    ident = d.code(*pair, method)
    dest = WORK / ident
    raw = dest / "map.json"
    if not raw.exists():
        synth(dest, *pair, method)
    need(not list(dest.glob("seed-*")), "premature route")
    need(
        (dest / "top.v").read_text() == rtl(*pair, method)
        and (dest / "pins.pcf").read_text() == d.pcf(),
        "map mismatch",
    )
    need(
        (dest / "test.sv").read_text() == bench(*pair)
        and b"PASS 2079" in (dest / "simulation.log").read_bytes(),
        "simulation",
    )
    return ident, {
        "logic": rtl(*pair, method),
        "graph": d.compact(raw.read_bytes()),
        "serial_checked": 2079,
        "map_sha256": d.sha(raw.read_bytes()),
    }


def verify(material, reference=False):
    pairs = cases()
    need(len(material) == len(pairs) * 4, "job list")
    if reference:
        WORK.mkdir(parents=True, exist_ok=True)
        binary = WORK / "signed-check"
        subprocess.run(
            [
                os.environ.get("CC", "cc"),
                "-std=c99",
                "-O2",
                "-Wall",
                "-Wextra",
                "-Werror",
                str(d.HERE / "symmetric.c"),
                "-o",
                str(binary),
            ],
            timeout=150,
            check=True,
        )
    tables = {}
    for pair in pairs:
        a, b = pair
        label = freeze.key(pair)
        want = formal.expected(a, b, symmetric=True)
        truth = formal.digest(want)
        if reference:
            data = subprocess.run(
                [str(binary), str(a), str(b)],
                capture_output=True,
                check=True,
                timeout=90,
            ).stdout
            need(d.sha(data) == truth, "alternative specification")
        metrics = tables[label] = {}
        for m in d.METHODS:
            rec = material[d.code(*pair, m)]
            need(
                rec["logic"] == rtl(*pair, m) and rec["serial_checked"] == 2079,
                "RTL identity",
            )
            r = formal.verify(rec["graph"], a, b, symmetric=True)
            need(r["truth_sha256"] == truth, "graph truth table")
            r["map_sha256"] = rec["map_sha256"]
            metrics[m] = r
        print(label, "exhaustive", truth[:12], flush=True)
    return tables


if __name__ == "__main__":
    cmd = argparse.ArgumentParser(description=__doc__)
    cmd.add_argument("--map", action="store_true")
    cmd.add_argument("--reference", action="store_true")
    cmd.add_argument("--jobs", choices=(1, 2, 3, 4), type=int, default=1)
    args = cmd.parse_args()
    if args.map:
        mapped = {}
        todo = itertools.product(cases(), d.METHODS)
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            for ident, row in pool.map(prepare, todo):
                mapped[ident] = row
                print("Mapped", ident, flush=True)
        freeze.package(GRAPHS, mapped, True)
    verify(freeze.read(GRAPHS), args.reference or args.map)
    print("24 symmetric mappings verified", d.sha(GRAPHS.read_bytes()))
