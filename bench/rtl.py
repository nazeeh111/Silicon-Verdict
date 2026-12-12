"""Replay actual firmware bus operations through Icarus. No serial or instrument access."""

import argparse
import random
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from firmware import sv_board

from .model import check_bytes, require

TB = """
`timescale 1ns/1ps
module sv_bench_replay;
  reg [7:0] ui, uio;
  reg clk, rst;
  wire [7:0] observed, oe, drive;
  integer actions, tick, lines;
  tt_um_silicon_verdict dut(.ui_in(ui), .uo_out(observed), .uio_in(uio),
    .uio_out(drive), .uio_oe(oe), .ena(1'b1), .clk(clk), .rst_n(rst));

  initial begin
    clk = 0;
    actions = $fopen("steps.txt", "r");
    if (!actions) $fatal(1, "missing firmware steps");
    while (!$feof(actions)) begin
      lines = $fscanf(actions, "%d %d %d %d", tick, rst, ui, uio);
      if (lines == 4) begin
        #10;
        if (oe !== 0 || drive !== 0) $fatal(1, "IO direction");
        if (tick == 1) begin
          clk = 1;
          #10;
          clk = 0;
        end else $display("SVBYTE %d", observed);
      end else if (!$feof(actions)) $fatal(1, "malformed firmware step");
    end
    $finish;
  end
endmodule
"""


class Tap:
    """Record the firmware's edge and pin sequence with output placeholders."""
    def __init__(self, stream):
        self.stream = stream
        self.ui_in = SimpleNamespace(value=0)
        self.uio_in = SimpleNamespace(value=0)
        self.uo_out = self
        self.is_auto_clocking = False
        self.reset = True
        self.position = 0

    def clk(self):
        return 0

    def reset_project(self, asserted):
        self.reset = asserted

    def pulse(self, step):
        for _ in range(2 if step == 7 else 1):
            self.record(1)

    def record(self, edge):
        print(edge, int(not self.reset), self.ui_in.value, self.uio_in.value, file=self.stream)

    @property
    def value(self):
        self.record(0)
        self.position += 1
        return self.position - 1


def replay(source, output):
    output.mkdir(parents=True, exist_ok=True)
    rng = random.Random(2608)
    vectors = [[0, 0, 255, 2], [255, 255, 0, 0], [127, 1, 128, 0], [1, 8, 1, 8]]
    vectors += [[rng.randrange(256) for _ in range(4)] for _ in range(12)]
    tests = []
    work = output
    (work / "driver.sv").write_text(TB)
    with (work / "steps.txt").open("w") as stream, patch.object(sv_board, "sleep_ms", lambda _: None):
        tt = Tap(stream)
        for vector in vectors:
            for lane in range(-1, 16):
                tests.append(sv_board.trial(tt, vector, lane, tt.pulse))
    subprocess.run(["iverilog", "-g2012", "-s", "sv_bench_replay", "-o", "sim",
                    str(source.resolve()), "driver.sv"], cwd=work, check=True, timeout=60)
    result = subprocess.run(["vvp", "sim"], cwd=work, timeout=60,
                            stdout=subprocess.PIPE, text=True)
    require(result.returncode == 0, result.stdout[-500:])
    actual = [int(line.split()[1]) for line in result.stdout.splitlines() if line.startswith("SVBYTE ")]
    require(len(actual) == tt.position, "readback length")
    for data in tests:
        for field in ("before", "after", "diag", "again"):
            data[field] = [actual[i] for i in data[field]]
        errors, flags = check_bytes(data, data["vector"], data["lane"])
        require(not (errors or flags), f"host/RTL discrepancy {data} {errors} {flags}")
    return len(tests), len(actual)


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--source", type=Path, default=Path("src/project.v"))
    trials, count = replay(args.parse_args().source, Path("build/bench/rtl"))
    print(f"RTL simulation passed {trials} firmware trials and {count} byte reads")
