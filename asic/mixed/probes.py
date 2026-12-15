"""Check every stable directed chain in the original, uncut simulation model."""

import subprocess
from argparse import ArgumentParser
from pathlib import Path

from asic.product.pincheck import assignments, pin
from characterization.library import CMOS, FIVE

from . import design, exercise, graph
from .design import digest, formatted, require, write


def testbench(mode, trial_data):
    text = design.bench(mode).decode()
    trials = []
    blocks = []
    count = 0
    cases = trial_data["tests"]
    for i, entry in enumerate(design.population()):
        u, v, _ = entry["product"]
        a, b = entry["A"], entry["filter"][0]
        label = "draw" + str(i - 1) if i else "target"
        signals = [r for r in cases[label] if r["status"] == "stable"]
        trials.append(f"        trial(16'd{u},16'd{v},8'd{a},8'd{b},2,4'hf,0);")
        for step in (0, 1):
            wanted = assignments(signals, step)
            block = [f"                if (tests=={i + 1} && observed=={step}) begin"]
            for p, x in wanted.items():
                literal = f"1'b{x}"
                if count == 0:
                    literal = (
                        f"({literal} ^ ($test$plusargs(\"wrong_pin\") ? 1'b1 : 1'b0))"
                    )
                block.append(
                    f'                    if ({pin(p)} !== {literal}) $fatal(1,"broken pin {count}");'
                )
                count += 1
            block.append(
                f"                    probes=probes+{len(wanted)};\n                end"
            )
            blocks.append("\n".join(block))
    require(count > 0, "no chains")
    gate = "            repeat(received) begin clk=1;#40;clk=0;#40;end"
    require(
        text.count(gate) == 1 and text.count("    initial begin") == 1,
        "unexpected bench",
    )
    text = text.split("    initial begin")[0].replace(
        "    reg testing=0;", "    reg testing=0;\n    integer observed,probes=0;"
    )
    parts = "\n".join(blocks)
    text = text.replace(
        gate,
        f"""            for(observed=0; observed<received; observed=observed+1) begin
{parts}
                clk=1;#40;clk=0;#40;
            end""",
    )
    body = (
        text
        + "    initial begin\n"
        + "\n".join(trials)
        + f"""
        if(tests!=9 || checks!=576 || probes!={count}) $fatal(1,"missing probes");
        $display("PASS trials=%0d reads=%0d pins=%0d", tests, checks, probes);
        $finish;
    end
endmodule
`default_nettype wire
"""
    )
    return body.encode(), count


def validate(mode, net, data, raw):
    require(digest(net) == data["source"], "changed test circuit")
    stimulus, n = testbench(mode, data)
    models = {f: FIVE["files"]["verilog/" + f] for f in exercise.CELLS}
    require(set(raw) == {"positive", "negative"}, "gate logs")
    good, bad = raw["positive"], raw["negative"]
    mark = f"PASS trials=9 reads=576 pins={n}"
    require(
        good["rc"] == 0
        and good["text"].splitlines().count(mark) == 1
        and "FATAL" not in good["text"],
        "positive control",
    )
    require(
        bad["rc"] != 0
        and "FATAL: tb.sv:" in bad["text"]
        and "broken pin 0" in bad["text"]
        and "PASS" not in bad["text"],
        "fault escaped",
    )
    return {
        "physical": False,
        "approved": False,
        "data": digest(formatted(data)),
        "mode": mode,
        "network": digest(net),
        "testbench": digest(stimulus),
        "pins": n,
        "bus_reads": 576,
        "command_pairs": 9,
        "models": models,
        "evidence": "functional_cell_simulation",
        "logs": raw,
    }


def simulate(mode, net, data, dest):
    dest.mkdir(parents=True, exist_ok=False)
    body, _ = testbench(mode, data)
    write(dest / "chip.v", net)
    write(dest / "tb.sv", body)
    models = [CMOS / "verilog" / p for p in exercise.CELLS]
    require(
        all(
            digest(p.read_bytes()) == FIVE["files"]["verilog/" + p.name] for p in models
        ),
        "models",
    )
    subprocess.run(
        [
            "iverilog",
            "-g2012",
            "-DFUNCTIONAL",
            "-DSIM",
            "-DGL_TEST",
            "-s",
            "tb",
            "-o",
            "probe.vvp",
            *models,
            "chip.v",
            "tb.sv",
        ],
        cwd=dest,
        check=True,
        timeout=600,
    )
    logs = {}
    for label, args in (("positive", []), ("negative", ["+wrong_pin"])):
        proc = subprocess.run(
            ["vvp", "probe.vvp", *args],
            cwd=dest,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
            timeout=600,
        )
        logs[label] = {"rc": proc.returncode, "text": proc.stdout}
        print(mode, label, proc.returncode, proc.stdout[:145], flush=True)
    record = validate(mode, net, data, logs)
    write(dest / "evidence.json", formatted(record))
    return record


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=design.MODES)
    cli.add_argument("netlist", type=Path)
    cli.add_argument("out", type=Path)
    args = cli.parse_args()
    design.check()
    net = args.netlist.read_bytes()
    data = graph.verify(net)
    simulate(args.mode, net, data, args.out)
    write(args.out / "chains.json", formatted(data))
