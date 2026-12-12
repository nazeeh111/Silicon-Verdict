"""Post-lock explanation of joint certificates, including rejected captures.

Walk each changed output backwards starting at its physical D pin. Do not
consume the route search's paths or eligibility masks. Drive the same exact
two settings through the firmware schedule and the uncut gate netlists.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess
from bench.phase_stream import pattern
from bench.model import expected
from manufacturing.records import digest, formatted, require
from manufacturing.comparison import ARMS
from characterization.library import CMOS, verify
from .frame import OUT, DEST, Net, Toggle, restore


def certificate(net, lane, bit, word):
    cone = net.cone(lane)
    states = net.evaluate(lane, cone, Toggle(0))
    def state(w):
        return tuple((m>>word)&1 for m in states[w])
    w = cone[-1][bit]
    old,new,stable = state(w)
    require(old!=new and not stable,"unchanged endpoint")
    depth = 0
    while w!="ui_in[0]":
        cell = net.source[w]
        inputs = {p:state(u) for p,u in net.pins[cell].items() if p!=net.out[cell]}
        uncertain = [p for p,s in inputs.items() if not s[2]]
        switches = [p for p,s in inputs.items() if s[0]!=s[1]]
        require(switches and set(switches)<=set(uncertain), "invalid Boolean output change")
        if len(uncertain) != 1:
            cause = "multiple_changes" if len(switches)>1 else "uncertain_side"
            return dict(status=cause, cell=cell, kind=net.kind[cell],inputs=inputs, hops=depth)
        w = net.pins[cell][switches[0]]
        depth+=1
    return dict(status="single_switch",hops=depth)


def driver(mode, raw, snapshots):
    """Replay the published controller actions with both edge orderings."""
    folder=DEST/mode/"diagnosis"
    folder.mkdir(exist_ok=True,parents=True)
    (folder/"chip.v").write_bytes(raw)
    lines = ["""`timescale 1ns/1ps
module tb;
reg clk=0,rst=0;
reg [7:0] data=0,pins=0;
wire [7:0] result,oe,out;
tt_um_silicon_verdict chip(.clk(clk),.rst_n(rst),.ena(1'b1),.ui_in(data),
  .uio_in(pins),.uo_out(result),.uio_out(out),.uio_oe(oe));
task edge_once;
  begin #50;clk=1;#50;clk=0;#50;end
endtask
initial begin"""]
    want=[]
    for name in ARMS:
        v=snapshots[name]["stimulus"]
        for sign in (-1,1):
            after=False
            calls=pattern(v,sign)
            require(calls[0]==["verify_low"] and calls[-1]==["isolate"],"adapter sequence")
            for op,*args in calls[1:-1]:
                if op=="edge":
                    r,m,u=args
                    lines.append(f"rst={r};pins={m};data={u};edge_once();")
                elif op=="capture":
                    require(args==[255,0,1,sign] and not after,"unexpected command")
                    lines.append("pins=255;data=0;#50;")
                    lines.append("edge_once();data=1;#50;" if sign<0 else "data=1;#50;edge_once();")
                    after=True
                else:
                    require(op=="read" and len(args)==1,"unexpected bus operation")
                    index=args[0]
                    operands=v[2:] if after and sign>0 else v[:2]
                    oracle=expected(*operands,7 if after else 6)
                    want.append((v+[83,86])[index-224] if index>=224 else oracle[index])
                    lines.append(f'pins={index};#50;$display("BYTE %d %d %d",result,oe,out);')
    lines.append("$finish;end endmodule")
    code="\n".join(lines)+"\n"
    (folder/"program.sv").write_text(code)
    lib=CMOS/"verilog"
    subprocess.run(["iverilog","-g2012","-s","tb","-o","check.vvp",lib/"sg13cmos5l_udp.v",
                    lib/"sg13cmos5l_stdcell.v","chip.v","program.sv"],cwd=folder,timeout=480,check=True)
    text=subprocess.check_output(["vvp","check.vvp"],cwd=folder,timeout=480,text=True)
    got=[tuple(map(int,s.split()[1:])) for s in text.splitlines() if s.startswith("BYTE ")]
    require(len(want)==432 and got==[(x,0,0) for x in want],"readback or drive error")
    return dict(program_sha256=digest(code.encode()),count=len(got),responses=bytes(want).hex())


def analyze(mode, fetch):
    record,raw,*_=restore(mode,fetch)
    net=Net(raw,400)
    original=json.loads((OUT/"lock.json").read_bytes())["trials"]
    result=json.loads((OUT/mode/"selection.json").read_bytes())
    lanes={}
    for key, ids in ARMS.items():
        data=original[key]
        a,b,_,_ = data["stimulus"]
        checks={str(i):certificate(net,i,data["target_bit"],a+256*b) for i in ids}
        available=all(item["status"]=="single_switch" for item in checks.values())
        require(available==(result["comparisons"][key]["selected"] is not None),"different classification")
        lanes[key]=checks
        print(mode,key,[v["status"] for v in checks.values()],flush=True)
    return dict(netlist=record["netlist"],lanes=lanes,bus=driver(mode,raw,original))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch",action="store_true")
    p.add_argument("--write",type=Path)
    a=p.parse_args()
    verify()
    data={mode:analyze(mode,a.fetch) for mode in ("area","delay")}
    require(data["area"]["bus"]==data["delay"]["bus"],"different control behavior")
    report=formatted(dict(evidence="zero_delay_cell_model",physical=False,layouts=data))
    if a.write:
        with a.write.open("xb") as f:
            f.write(report)
    else:
        require((OUT/"diagnosis.json").read_bytes()==report,"new diagnosis")
    print("Verified all 864 readbacks across the original and held-out gate implementations.")
