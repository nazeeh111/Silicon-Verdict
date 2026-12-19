"""Generate and preserve a cut cover from the pinned Trace CPU policy.

The only HDL inputs are our fixed direct expressions. The CPU mapper and its
costs are reproduced from the MIT code under upstream/. Read only its pinned
Liberty table. Execute a compiled copy in a fresh private build directory.
"""

import argparse
import importlib.util
import json
import os
import platform
import re
import subprocess
import tempfile
from pathlib import Path

from . import fixed as f
from .fixed import check, sha

LIB = "8d540a4d4cf6d09d27c87ad067857a9c0c2eeb023ab7a56e058cd3113db4e9b1"
URL = "https://raw.githubusercontent.com/The-OpenROAD-Project/OpenROAD-flow-scripts/fc0dd4c957424d16dc6dfe28e8f4ab47b42ee611/flow/platforms/nangate45/lib/NangateOpenCellLibrary_typical.lib"


def options(mode):
    if mode == "native":
        return []
    if mode == "separate":
        return ["-ffp-contract=off"]
    check(mode == "fused", "unknown arithmetic mode")
    flags = ["-ffp-contract=fast"]
    if platform.machine().lower() in ("x86_64", "amd64"):
        cpu = Path("/proc/cpuinfo")
        check(
            cpu.exists() and "fma" in cpu.read_text().split(),
            "x86 runner with FMA is needed for fused replay",
        )
        flags.append("-mfma")
    return flags


def setup(where, mode="native"):
    path = Path(os.environ["LIB"]).resolve()
    check(sha(path.read_bytes()) == LIB, "provide the pinned library")
    os.environ["LIB"] = str(path)
    weights = f.verify_sources()
    where.mkdir(exist_ok=False, parents=True)
    cpp = f.SOURCE / "core.cpp"
    py = where / "graph.py"
    py.write_bytes((f.SOURCE / "graph.py").read_bytes())
    subprocess.run(
        [
            "c++",
            "-O3",
            "-std=c++17",
            *options(mode),
            "-shared",
            "-fPIC",
            cpp,
            "-o",
            where / "core.so",
        ],
        check=True,
        timeout=300,
    )
    spec = importlib.util.spec_from_file_location("trace_cpu_graph", py)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    check(len(module.cells()) > 10 and module.library(), "missing cuts")
    return weights, module


def invoke(w, name, args):
    q = subprocess.run(args, cwd=w, capture_output=True, timeout=360, check=False)
    (w / (name + ".log")).write_bytes(q.stdout + q.stderr)
    if q.returncode:
        raise ValueError(
            name + " failed " + (q.stdout + q.stderr)[-400:].decode(errors="replace")
        )


def frontend(w, x, y):
    w.mkdir(exist_ok=False, parents=True)
    (w / "direct.v").write_text(f.direct(x, y))
    invoke(
        w,
        "front",
        [
            "yosys",
            "-p",
            "read_verilog -noautowire direct.v; hierarchy -check -top dut; proc; check -assert; opt; synth -top dut -noabc; aigmap; clean; check -assert; write_aiger -symbols gold.aig",
        ],
    )
    invoke(
        w,
        "dc",
        [
            "yosys-abc",
            "-c",
            "read_aiger gold.aig; strash; ifraig; scorr; dc2; write_aiger -s front.aig",
        ],
    )
    invoke(
        w,
        "export",
        ["yosys", "-p", "read_aiger front.aig; write_aiger -symbols -ascii front.aag"],
    )
    return (w / "front.aag").read_text()


def decode(net, g, cover):
    # Render with a fixed ANSI module header. Restrict all names to our
    # own bit-level operands and outputs before they enter an expression.
    check(all(isinstance(s, str) for s in g.symbols.values()), "invalid symbols")
    names = {0: "1'b0", 1: "1'b1"}
    for i, target in enumerate(g.inputs):
        names[target] = g.symbols["i" + str(i)]
    check(
        set(names.values())
        == {"1'b0", "1'b1", *(f"{v}[{j}]" for v in ("a", "b") for j in range(8))},
        "unexpected input labels",
    )
    check(
        len(g.out) == 8
        and {g.symbols["o" + str(i)] for i in range(8)}
        == {f"y[{j}]" for j in range(8)},
        "unexpected output labels",
    )
    depth = {k: 0 for k in names}
    text = f.HEAD
    for t in cover:
        check(t not in names, "redefined pin")
        names[t] = f"tr_{t}"
        text += f"wire tr_{t};\n"
    active = set()
    seen = set()

    def level(t):
        if t in depth:
            return depth[t]
        check(t not in active and t in cover, "cycle or undefined signal")
        active.add(t)
        seen.add(t)
        value = 1 + max(level(v) for v in cover[t][1])
        active.remove(t)
        depth[t] = value
        return value

    cost = 0
    for t, (name, ch) in cover.items():
        pins, fn, amount = net.cells()[name]
        cost += amount
        check(
            len(ch) + 1 == len(pins) and all(v in names for v in ch),
            "cell arity or driver",
        )
        ports = dict(zip(pins, [names[v] for v in ch] + [names[t]], strict=True))
        expr = re.sub(r"[A-Z][A-Z0-9]*", lambda m, lookup=ports: lookup[m[0]], fn)
        check(re.fullmatch(r"[a-z_0-9\[\]~ ()&^|']+", expr), "outside equation grammar")
        text += f"assign {names[t]} = {expr};\n"
    for j, signal in enumerate(g.out):
        text += f"assign {g.symbols['o' + str(j)]} = {names[signal]};\n"
    maximum = max(level(t) for t in g.out)
    check(set(cover) == seen and cost > 0, "unreachable gates")
    return text + "endmodule\n", cost, maximum


def build(net, weights, path):
    g = net.Graph(path)
    # Only valid, compact combinational AIGs and finite weights are forwarded.
    check(
        g.inputs == list(range(2, 34, 2))
        and 34 < g.n < 100000
        and list(g.out.shape) == [8],
        "AIG dimensions",
    )
    check(all(int(x) >= 0 and int(x) < g.n for x in g.out), "out-of-range output")
    starts, gate_data, features = g.arr
    check(
        gate_data.shape[1] == 5
        and features.shape == (g.n, 10)
        and net.np.isfinite(features).all(),
        "cut array",
    )
    check(
        all(starts[k + 1] > starts[k] for k in range(g.first, g.n))
        and all(0 <= v < g.n for _, ch in g.tags for v in ch),
        "inversion options",
    )
    results = {}
    for tag in f.AI:
        area, cover = g.solve(weights[tag], 6)
        rtl, units, depth = decode(net, g, cover)
        check(abs(area - 0.266 * units) < 1e-5, "lost gate during emission")
        results[tag] = {
            "rtl": rtl,
            "units": units,
            "depth": depth,
            "gates": len(cover),
            "source_sha256": sha(rtl.encode()),
            "solution": sha(
                f.clean([[k, name, list(ch)] for k, (name, ch) in cover.items()])
            ),
        }
    return results


def run(out, first=False):
    draw, pool = f.draw()
    tasks = [*f.CONTROLS, *draw, *pool] if not first else [(1, 1), (1, -1), (3, 5)]
    out.mkdir(parents=True, exist_ok=True)
    # Preserve the exact compiled engine beside each run for troubleshooting.
    scratch = tempfile.mkdtemp(dir=out, prefix=".compiler-")
    weights, engine = setup(Path(scratch) / "engine")
    data = {}
    for n, (x, y) in enumerate(tasks, 1):
        key = f.task(x, y) if not first or x == 1 else "development"
        dest = out / (key + ".json")
        if dest.is_file():
            check(not first, "new pilot folder required")
            item = json.loads(dest.read_bytes())
            check(
                item["task"] == key and item["direct"] == f.direct(x, y),
                "unrecognized checkpoint",
            )
            check(
                item["aag"] == (out / key / "front.aag").read_text()
                and item["covers"] == build(engine, weights, out / key / "front.aag"),
                "drift on resume",
            )
        else:
            graph = frontend(out / key, x, y)
            item = {
                "task": key,
                "x": x,
                "y": y,
                "direct": f.direct(x, y),
                "aag": graph,
                "covers": build(engine, weights, out / key / "front.aag"),
            }
            with dest.open("xb") as stream:
                stream.write(f.clean(item))
        data[key] = item
        print(
            n,
            key,
            [(k, r["units"], r["depth"]) for k, r in item["covers"].items()],
            flush=True,
        )
    if not first:
        frames, amount = f.selection(data)
        print("Selected", frames, "disagreements in pool", amount, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--pilot", action="store_true")
    opt = p.parse_args()
    run(opt.out.resolve(), opt.pilot)
