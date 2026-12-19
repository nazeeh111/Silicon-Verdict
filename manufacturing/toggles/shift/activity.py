"""Verify the 96 data functions and every signed internal change on both designs."""

import argparse
import json
import subprocess
from pathlib import Path

from asic.mixed import design, graph
from asic.product.pincheck import pin
from bench.panels.wires import LIBRARY
from benchmark.product.truth import INPUTS, MASK, columns
from characterization.library import CMOS, FIVE, check_files
from manufacturing.devices.sources import GATES
from manufacturing.records import digest, formatted, require

from .. import gates
from . import geometry as g

FULL = 65536
M = 53257


def libraries(fetch):
    wanted = {k: v for k, v in FIVE["files"].items() if k.endswith((".lib", ".spice"))}
    require(len([k for k in wanted if k.endswith(".lib")]) == 3, "all Liberty corners")
    check_files({**FIVE, "files": wanted}, fetch, CMOS)
    return wanted


def step(pairs, filters):
    products = []
    output = []
    for w, (u, v) in enumerate(zip(pairs, filters, strict=True)):
        products.append(((u & 255) * (u >> 8)) ^ M)
        output.append((37 * (w & 255) + 45 * v) & 255)
    return products, output


def vectors():
    first = (range(FULL), [w >> 8 for w in range(FULL)])
    second = step(*first)
    third = step(*second)
    return tuple((columns(p), columns(q, 8)) for p, q in [first, second, third])


def terminal(mode, fetch=False):
    receipt = libraries(fetch)
    selected, _, files = g.bare(mode)
    chip = selected[GATES]
    graph_net = graph.Network(chip.decode())
    states = vectors()
    held = [MASK * ((M >> i) & 1) for i in range(16)]
    trace = []
    endpoints = []
    for i in range(2):
        vals = graph_net.run_inputs(*states[i], held, INPUTS[:8])
        expected = states[i + 1][0] * 4 + states[i + 1][1] * 4
        require(
            len(expected) == 96
            and all(
                vals[graph_net.d[j]].value == v and vals[graph_net.d[j]].stable == MASK
                for j, v in enumerate(expected)
            ),
            "changed data function",
        )
        trace.append(vals)
        endpoints.append(digest(b"".join(z.to_bytes(8192, "little") for z in expected)))
    u, v = trace
    require(u.keys() == v.keys(), "inconsistent gate cones")
    changes = {}
    probes = {}
    for name in sorted(u):
        before, after = u[name].value, v[name].value
        if before != after:
            cell = graph_net.drivers[name]
            port = graph_net.output(cell)
            driver = cell + "/" + port
            # pin() rejects an invalid hierarchical name before building the bench.
            pin(driver)
            require(
                graph_net.pins[cell][1][port] == name
                and 0 <= before <= MASK
                and 0 <= after <= MASK,
                "invalid driver",
            )
            changes[name] = (before, after)
            probes[name] = driver
    require(
        len(changes) == len(set(probes.values())) and len(changes) > 96,
        "aliased activity",
    )
    metadata = {
        "mode": mode,
        "plan": g.PIN,
        "layout_registration": g.REV,
        "libraries": receipt,
        "active": len(changes),
        "endpoints": endpoints,
        "planes": gates.key(changes),
        "pins": digest(formatted(probes)),
        "net": digest(chip),
        "terminal_bit_comparisons": 2 * FULL * 96,
        "physical": False,
        "approved": False,
    }
    return (
        changes,
        probes,
        metadata,
        chip,
        {name: files["models/" + name] for name in LIBRARY},
    )


def bench(mode, probes):
    original = design.bench(mode).decode()
    require(original.count("    initial begin") == 1, "bench shape")
    pre = original.split("    initial begin")[0]
    taps = ",\n        ".join(pin(probes[n]) for n in sorted(probes))
    capture = "            repeat(received) begin clk=1;#40;clk=0;#40;end"
    require(pre.count(capture) == 1, "capture edge")
    pre = pre.replace(
        "    reg testing=0;",
        f"""    reg testing=0;
    wire [{len(probes) - 1}:0] observed={{
        {taps}
    }};
    reg [{len(probes) - 1}:0] saved;
    integer fp;""",
    )
    pre = pre.replace(
        capture,
        """            $fdisplay(fp,"%b",observed);
            clk=1;#40;clk=0;#40;
            saved=observed;
            if($test$plusargs("flip") && tests==1) saved[0]=~saved[0];
            $fdisplay(fp,"%b",saved);""",
    )
    return (
        pre
        + """
    initial begin
        if(!$value$plusargs("n=%d",n)||n<1||n>65536) $fatal(1,"bad count");
        fp=$fopen("rows.bin","wb");
        if(!fp) $fatal(1,"no trace");
        for(i=0;i<n;i=i+1)
            trial(i,mul(i)^16'd53257,i[7:0],i[15:8],1,4'hf,0);
        if(checks!==64*n || tests!==n) $fatal(1,"incomplete reads");
        $fclose(fp);
        $display("COMPLETE trials=%0d reads=%0d",tests,checks);
        $finish;
    end
endmodule
"""
    ).encode()


def run(mode, out, count, fetch):
    planes, probes, data, net, models = terminal(mode, fetch)
    test = bench(mode, probes)
    print("Settled", mode, data["active"], data["planes"], flush=True)
    out.mkdir(parents=True, exist_ok=False)
    for name, raw in {**models, "tb.sv": test, "chip.v": net}.items():
        (out / name).write_bytes(raw)
    subprocess.run(
        ["iverilog", "-g2012", "-s", "tb", "-o", "sim", *models, "chip.v", "tb.sv"],
        check=True,
        cwd=out,
        timeout=600,
    )

    def launch(n, flag):
        raw = subprocess.check_output(
            ["vvp", "sim", f"+n={n}", "+" + flag],
            cwd=out,
            timeout=1200 if n < 100 else 26000,
        )
        require(
            f"COMPLETE trials={n} reads={n * 64}".encode() in raw, "missing controls"
        )
        return (out / "rows.bin").read_bytes()

    bad = launch(2, "flip")
    try:
        gates.verify_words(bad, planes, 2)
    except ValueError as error:
        require(
            str(error).startswith("terminal mismatch "), "different negative control"
        )
    else:
        raise ValueError("accepted flipped bit")
    raw = launch(count, "nominal")
    gates.verify_words(raw, planes, count)
    report = {
        **data,
        "captures": count,
        "output": digest(raw),
        "bench": digest(test),
        "pin_bits": count * 2 * len(planes),
        "guard_reads": 64 * count,
        "rejected_wrong_pin": True,
        "models": {n: digest(v) for n, v in models.items()},
    }
    (out / "activity.json").write_bytes(formatted(report))
    print(
        "VERIFIED",
        mode,
        digest(formatted(report)),
        report["pin_bits"],
        "pin bits",
        count,
        "gate launches",
        flush=True,
    )
    if count == FULL and (g.HERE / (mode + "-activity.json")).is_file():
        require(
            (g.HERE / (mode + "-activity.json")).read_bytes() == formatted(report),
            "gate evidence drift",
        )
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=g.LAYOUTS)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--pilot", action="store_true")
    args = p.parse_args()
    checked = run(args.mode, args.out, 33 if args.pilot else FULL, args.fetch)
    if not args.pilot:
        print("ACTIVITY", json.dumps(checked, sort_keys=True))
