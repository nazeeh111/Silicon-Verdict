"""Exercise the shipped reader, exported label counter and rejection paths."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from .cli import rtl, samples, verdict
from .inputs import ROOT
from .kit import kit

PROGRAM = ROOT / "output/replication/silicon-verdict-activity.pyz"


def run(*args, ok=True):
    result = subprocess.run(
        [sys.executable, "-IB", str(PROGRAM), *map(str, args)],
        capture_output=True,
        text=True,
        check=False,
        timeout=45,
    )
    if (result.returncode == 0) != ok:
        raise AssertionError((result.returncode, result.stderr))
    return result.stdout


def tool(name):
    if shutil.which(name):
        return [name]
    return ["stackplus-native", name]


def stimulus(labels, N, events):
    bits = N.bit_length()
    width = len(labels[0])
    lines = [
        f"""module tb;
reg clk=0,reset=0,valid=0;
reg [{width - 1}:0] tag=0;
wire [{bits - 1}:0] count;
wire overflow;
sv_event_count dut(clk,reset,valid,tag,count,overflow);
task tick;
input rst;
input v;
input [{width - 1}:0] t;
input [{bits - 1}:0] expect_n;
input err;
begin
    reset=rst; valid=v; tag=t;
    #1 clk=1; #1;
    if (count!==expect_n || overflow!==err) $fatal(1,"tag %d observed %d expected %d", tag,count,expect_n);
    clk=0; #1;
end
endtask
initial begin
    tick(1,1,0,0,0);"""
    ]
    total = 0
    for tag in labels:
        lines.append(f"    tick(0,0,{width}'b{tag},{total},0);")
        total += int(tag in events)
        lines.append(f"    tick(0,1,{width}'b{tag},{total},0);")
    top = 2**bits - 1
    for i in range(total + 1, top + 3):
        lines.append(
            f"    tick(0,1,{width}'b{events[0]},{min(i, top)},{int(i > top)});"
        )
    lines.extend(
        [
            f"    tick(0,0,0,{top},1);",
            "    tick(1,0,0,0,0);",
            '    $display("COUNTER_PASS"); $finish; end',
            "endmodule",
        ]
    )
    return "\n".join(lines) + "\n"


def check_rtl():
    with tempfile.TemporaryDirectory(prefix="sv-count-") as root:
        p = Path(root)
        data = samples()["carry/720"]
        choice = verdict(data)
        rtl_text = run("--rtl")
        if rtl_text != rtl(choice):
            raise ValueError("Different released RTL")
        (p / "counter.v").write_text(rtl_text)
        (p / "tb.v").write_text(
            stimulus([f"{n:03b}" for n in range(8)], 4, choice["counter"]["events"])
        )
        subprocess.run(
            tool("iverilog") + ["-g2012", "-s", "tb", "-o", "sim", "counter.v", "tb.v"],
            cwd=root,
            check=True,
            timeout=100,
        )
        result = subprocess.run(
            tool("vvp") + ["sim"],
            text=True,
            capture_output=True,
            cwd=root,
            check=True,
            timeout=100,
        )
        if "COUNTER_PASS" not in result.stdout:
            raise ValueError("Missing response")
        subprocess.run(
            tool("yosys")
            + [
                "-Q",
                "-q",
                "-p",
                "read_verilog counter.v; synth -top sv_event_count; check -assert",
            ],
            cwd=root,
            check=True,
            timeout=130,
        )
    print(
        "All eight labels, qualifier, reset, saturation, sticky overflow and synthesis passed"
    )


class ReaderTests(unittest.TestCase):
    def test_archive(self):
        self.assertEqual(PROGRAM.read_bytes(), kit())
        self.assertEqual(set(run("--list").splitlines()), set(samples()))
        natural = json.loads(run("--json"))["decision"]
        self.assertEqual(natural["counter"]["events"], ["000", "011", "101"])
        self.assertEqual(natural["counter"]["guarantee"], "0")
        self.assertEqual(natural["counter"]["max_count_error"], 1)
        self.assertIn("Reduce count error", run("--error", 2))

    def test_use(self):
        for n, name in ((0, "SOP"), (1, "SOP"), (2, "POS"), (3, "POS"), (4, "POS")):
            self.assertEqual(
                json.loads(run("--json", "--reading", n))["decision"]["eligible"],
                [name],
            )
        run("--reading", 5, ok=False)
        run("--example", "pooled/180", "--rtl", ok=False)
        run("--example", "carry/15", "--reading", 0, ok=False)
        self.assertIn("exact workload", run("--example", "pooled/180"))
        self.assertIn("SOP", run("--example", "carry/90"))

    def test_roundtrip(self):
        with tempfile.TemporaryDirectory(prefix="sv-read-") as folder:
            record = Path(folder) / "proof.json"
            inp = Path(folder) / "my data.json"
            inp.write_text(run("--request"))
            record.write_text(run("--input", inp, "--json"))
            self.assertIn("reproduced", run("--input", inp, "--verify", record))
            data = json.loads(record.read_bytes())
            data["decision"]["counter"]["events"][0] = "111"
            record.write_text(json.dumps(data))
            run("--input", inp, "--verify", record, ok=False)
            inp.write_text('{"counter_error":1,' + inp.read_text()[1:])
            run("--input", inp, ok=False)


if __name__ == "__main__":
    check_rtl()
