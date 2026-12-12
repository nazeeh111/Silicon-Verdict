"""Drive actual SV1 firmware steps through the extracted functional model."""
from hashlib import sha256
from io import StringIO
from pathlib import Path
import re
import subprocess
from unittest.mock import patch

from bench.rtl import Tap
from bench.model import expected
from firmware import sv_board
from .model import CMOS, WORK, TOP, require
from .state import binary, transpose


def script(cases,path):
    """All 54 unclocked reads and the two-pulse window are checked separately."""
    with path.open("w") as sink, patch.object(sv_board,"sleep_ms",lambda _:None):
        for n,(_,_,_,a,b,c,d) in enumerate(cases):
            lane=cases[n][0]
            seq=StringIO()
            tap=Tap(seq)
            r=sv_board.trial(tap,[a,b,c,d],lane,tap.pulse)
            reads=expected(a,b,6,lane)+expected(c,d,8,lane)+[a,b,c,d,83,86]+expected(c,d,8,lane)
            steps=seq.getvalue().splitlines()
            require(len(steps)==63 and len(reads)==54 and tap.position==54,"firmware protocol changed")
            require(steps[23:25]==[f"1 1 0 {192+lane}"]*2,"wrong timing window")
            k=0
            for j,row in enumerate(steps):
                goal=-1
                if row.startswith("0 "):
                    goal=reads[k]
                    k+=1
                print(row,goal,j if j in (23,24) else 0,file=sink)
            require(k==54 and r["vector"]==[a,b,c,d],"firmware read count")


def harness(names,text):
    escaped=set(re.findall(r"^ wire \\(\S+) ;",text,re.M))
    def ref(w):
        if w in escaped:
            require(re.fullmatch(r"[a-zA-Z_0-9.\[\]$]+",w),"unexpected escaped net")
            return "chip.\\"+w+" "
        require(re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9$]*(?:\[[0-9]+\])?",w),"unexpected wire")
        return "chip."+w
    taps=",\n".join(ref(w) for w in reversed(names))
    return f"""`timescale 1ns/1ps
module tb;
reg [7:0] ui=0,cmd=0;
reg clk=0,rst=0;
integer fd,edge_flag,n,goal,armed,lines,windows;
wire [7:0] y,drive,oe;
{TOP} chip(.ui_in(ui),.uio_in(cmd),.ena(1'b1),.clk(clk),.rst_n(rst),
           .uo_out(y),.uio_out(drive),.uio_oe(oe));
wire [{len(names)-1}:0] taps={{{taps}}};
task sample;
 begin
  if ((^taps) === 1'bx) $fatal(1,"unknown extracted wire");
  $display("SNAP %h",taps);
 end
endtask
initial begin
 fd=$fopen("actions.txt","r");
 if(!fd) $fatal(1,"unreadable script");
 lines=0;windows=0;
 while(!$feof(fd)) begin
  n=$fscanf(fd,"%d %d %d %d %d %d",edge_flag,rst,ui,cmd,goal,armed);
  if(n==6) begin
   #50;lines=lines+1;
   if(oe!==0 || drive!==0) $fatal(1,"pin directions");
   if(armed==23) begin sample(); windows=windows+1; end
   if(edge_flag==1) begin
    clk=1;#50;if(armed) sample();
    clk=0;#50;if(armed) sample();
   end else if(y!==goal[7:0]) $fatal(1,"readback at step %0d expected %0d got %0d",lines,goal,y);
  end else if(!$feof(fd)) $fatal(1,"incomplete step");
 end
 $display("PASS %0d %0d",lines,windows);
 $finish;
end
endmodule
"""


def simulate(case):
    base=WORK/case["label"]
    base.mkdir(exist_ok=True,parents=True)
    cases=case["cases"]
    script(cases,base/"actions.txt")
    code=harness(case["names"],case["verilog"])
    (base/"probe.sv").write_text(code)
    (base/"chip.v").write_text(case["verilog"])
    cells=CMOS/"verilog"
    with (base/"compile.log").open("wb") as log:
        subprocess.run(["iverilog","-g2012","-s","tb","-o","meter.vvp",
                        cells/"sg13cmos5l_udp.v",cells/"sg13cmos5l_stdcell.v",
                        "chip.v","probe.sv"],cwd=base,stdout=log,stderr=subprocess.STDOUT,
                       check=True,timeout=400)
    with (base/"taps.log").open("wb") as log:
        subprocess.run(["vvp","meter.vvp"],cwd=base,stdout=log,stderr=subprocess.STDOUT,
                       check=True,timeout=2400)
    measured=[[] for _ in range(5)]
    total=passed=0
    with (base/"taps.log").open() as log:
        for line in log:
            if line.startswith("SNAP "):
                measured[total%5].append(int(line[5:].strip(),16))
                total+=1
            if line.strip()==f"PASS {63*len(cases)} {len(cases)}":
                passed+=1
    require((passed,total)==(1,5*len(cases)),"wrong sample count")
    actual=[transpose(p,len(case["names"])) for p in measured]
    require(actual==case["snapshots"],"different internal state in the uncut implementation")
    def compare(candidate):
        require(candidate==case["snapshots"],"mismatched transitions")
    processed=binary(actual,len(cases))
    actual[1][0]^=1
    try:
        compare(actual)
    except ValueError:
        pass
    else:
        raise ValueError("corrupted internal snapshot accepted")
    return dict(windows=len(cases),comparisons=total*len(case["names"]),
                bus_reads=54*len(cases),logic_model_sha256=sha256(processed).hexdigest(),
                waveform_fault_rejected=True,harness_sha256=sha256(code.encode()).hexdigest(),
                action_sha256=sha256((base/"actions.txt").read_bytes()).hexdigest())
