"""Phase harness checks using only synthetic traces and simulated pin reads."""
import shutil
import subprocess
import tempfile
from pathlib import Path
import unittest

from .model import dumps, expected
from .phase import REQUIRED, schedule, readback
from .phase_stream import Recorder, pattern, seal
from .test_phase import profile, record
from firmware.phase_controller import run


def waveform_test(srcs,folder):
    """Take the same pin operations an adapter would see into a gate simulator."""
    pins=[]
    expected_values=[]
    for v in REQUIRED:
        for delay in (-200,200):
            after=False
            for op,*args in pattern(v,delay):
                if op=="edge":
                    rst,control,data=args
                    pins.append(f"rst={rst}; mask={control}; ui={data}; normal();")
                if op=="capture":
                    pins.append("rst=1; mask=255; ui=0; #60;")
                    pins.append("normal(); ui=1; #60;" if delay<0 else "ui=1; #60; normal();")
                    after=True
                if op=="read":
                    port=args[0]
                    pins.append(f"mask={port}; #60; $display(\"CHECK %d %d %d\",y,en,drive);")
                    operands=v[2:] if after and delay>0 else v[:2]
                    b=expected(*operands,7 if after else 6)
                    expected_values.append((v+[83,86])[port-224] if port>=224 else b[port])
    tb="""`timescale 1ns/1ps
module verify_phase;
reg rst,clk; reg [7:0] ui,mask; wire [7:0] y,en,drive;
tt_um_silicon_verdict chip(.clk(clk),.ena(1'b1),.rst_n(rst),.ui_in(ui),
    .uio_in(mask),.uo_out(y),.uio_oe(en),.uio_out(drive));
task normal;
begin #60; clk=1; #60; clk=0; #60; end
endtask
initial begin
clk=0; rst=0; mask=0; ui=0;
"""+"\n".join(pins)+"\n$finish; end endmodule\n"
    folder.mkdir(exist_ok=True,parents=True)
    (folder/"program.sv").write_text(tb)
    subprocess.run(["iverilog","-g2012","-s","verify_phase","-o","program.vvp",
                    *[str(p.resolve()) for p in srcs],"program.sv"],cwd=folder,timeout=180,check=True)
    raw=subprocess.check_output(["vvp","program.vvp"],cwd=folder,text=True,timeout=180)
    got=[tuple(map(int,l.split()[1:])) for l in raw.splitlines() if l.startswith("CHECK ")]
    if len(got)!=648 or got!=[(x,0,0) for x in expected_values]:
        raise ValueError("phase transaction disagrees with independent oracle")
    return len(got)


class Transfer(unittest.TestCase):
    def setUp(self):
        Path("work/bench").mkdir(exist_ok=True,parents=True)
        tmp=tempfile.TemporaryDirectory(dir="work/bench",ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.dst=Path(tmp.name)

    def test_interlocks(self):
        ops=pattern(REQUIRED[0],-7)
        self.assertEqual(len([r for r in ops if r[0]=="edge"]),7)
        self.assertEqual([r for r in ops if r[0]=="capture"],[["capture",255,0,1,-7]])
        self.assertEqual(len([r for r in ops if r[0]=="read"]),54)
        class Failed(Recorder):
            def burst(self,d):
                raise RuntimeError("trigger fault")
        broken=Failed()
        with self.assertRaises(RuntimeError):
            run(broken,REQUIRED[0],300)
        self.assertEqual(broken.ops[-1],["isolate"])
        with self.assertRaises(ValueError):
            pattern([0,1,2,300],0)

    def test_seal(self):
        f=profile()
        lock=self.dst/"freeze.json"
        raw=self.dst/"input.jsonl"
        lock.write_text(dumps(f)+"\n")
        rows=[dumps(record(f,event))+"\n" for event in schedule(f)]
        raw.write_text("".join(rows))
        result=seal(lock,raw,self.dst/"verified.jsonl","lab","lot","chip")
        self.assertEqual(result["evidence"],"phase_fixture")
        self.assertEqual(len(result["results"]),90)
        with self.assertRaises(ValueError):
            seal(lock,raw,self.dst/"verified.jsonl","lab","lot","chip")
        for i,bad in enumerate((rows[:-1],rows[::-1],rows+rows[:1])):
            raw.write_text("".join(bad))
            with self.assertRaises(ValueError):
                seal(lock,raw,self.dst/f"bad{i}","lab","lot","chip")

    @unittest.skipUnless(shutil.which("iverilog") and shutil.which("vvp"),"Icarus is needed for replay")
    def test_dual_rtl(self):
        subprocess.run(["python3","asic/stage_factorial.py","dual"],check=True)
        self.assertEqual(waveform_test([Path("build/matrix/dual/src/project.v")],self.dst),648)
