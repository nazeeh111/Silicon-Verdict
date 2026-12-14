#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Build a single-burst iCEBreaker prototype. Never programs or opens a device."""
import argparse
import json
from pathlib import Path
import re
import sys

import build as flow
import demo

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from asic.accumulator import stage as legacy
from asic.recurrence import stage as dsp
from manufacturing.records import digest, formatted, require


OUT=Path("build/fpga-snapshot")
PANELS={"legacy":"area","dsp":"two"}
INPUTS=("fpga/snapshot.py","fpga/snapshot.v","fpga/uart.v","fpga/icebreaker.pcf",
        "fpga/tb_uart.sv","fpga/demo.py","fpga/build.py","asic/accumulator/stage.py",
        "scripts/designs.py","scripts/chip.py","data/selection.json")
MODES=(*range(64,68),*range(80,95))
LOCK="bf34c636e691702976728961b1704a4627ef68b09d489ca059f28085f8f65d20"


def paths(panel):
    task=PANELS[panel]
    name="asic/recurrence/records/"+task+"-selection.json"
    lock=Path("asic/recurrence/records/feedback-screen.json").read_bytes()
    require(digest(lock)==LOCK and flow.digest(Path(name))==json.loads(lock)["manifest"]["files"][
            "audit/recurrence/analysis/"+Path(name).name],"wrong SV5 selections")
    inputs=(*INPUTS,name,"asic/recurrence/records/feedback-screen.json")
    if panel=="dsp":
        inputs+=("asic/recurrence/stage.py","benchmark/recoding/circuits.py","asic/recurrence/forecast.json")
    return {k:flow.digest(Path(k)) for k in inputs},json.loads(Path(name).read_bytes())["arms"]


def rtl(panel):
    return (dsp.rtl() if panel=="dsp" else legacy.verilog()).encode()


def corpus(panel):
    # Keep all choices, including those without model agreement.
    arms=paths(panel)[1]
    pairs=[r["selected"]["ab"] for r in arms.values()]
    pairs.extend([[0,0],[255,255],[17,89]])
    samples=[(64+i,[a,b,a,b]) for a,b in pairs for i in range(4)]
    samples.extend((80+i,[197,80,197,(19+13*i)%256]) for i in range(15))
    return samples


def expected(panel,mode,v):
    require(panel in PANELS and type(mode) is int and mode in MODES and len(v)==4 and
            all(type(n) is int and 0<=n<256 for n in v) and v[0]==v[2]
            and (mode>=80 or v[1]==v[3]),"invalid transaction")
    a,b,_,other=v
    values=[b]*15
    if mode>=80:
        values[mode-80]=other
    count=2 if mode>=80 else mode-64
    for _ in range(count):
        def advance(k,q):
            if k==0:
                return a
            if k in (1,14):
                return a^q
            if panel=="legacy":
                return (a+q if k<8 else 3*a+5*q)%256
            x,y=(3,27) if k<6 else (19,25) if k<10 else (21,25)
            return (a*x+q*y)%256
        values=[advance(i,q) for i,q in enumerate(values)]
    return values+[(160,161,163,167)[count]]


def frames(panel):
    result=[]
    for tag,(mode,v) in enumerate(corpus(panel)):
        body=bytes([tag,mode,*v])
        tx=demo.framed(b"\xd3"+body)
        rx=demo.framed(b"\x5c"+body+bytes(expected(panel,mode,v)))
        result.append(dict(evidence="fpga_simulation",request_hex=tx.hex(),reply_hex=rx.hex()))
    return result


def bench(panel):
    base=Path("fpga/tb_uart.sv").read_text()
    first=base.split("`ifdef TRACE_CORE")[0]
    require(first.count("reply[22] !== 8")==1,"unknown packet checker")
    first=first.replace("reply[22] !== 8","reply[22][7:3] !== 5'b10100")
    tasks=base[base.index("    task automatic exchange"):base.index("    initial begin")]
    tasks=tasks.replace("reads != 16","reads != 38").replace("incorrect number of replays","burst length")
    trace="""
`ifdef TRACE_CORE
    integer reads=0;
    always @(posedge clk) if (dut.running) begin
        if (dut.step!==reads[5:0]) $fatal(1,"nonconsecutive step");
        case (reads)
          0: if (dut.uio!==31 || dut.ui!==request[4]) $fatal(1,"preload");
          1: if (request[2]>=80) begin
            if (dut.uio!==request[2]-64 || dut.ui!==request[6]) $fatal(1,"override");
          end else if (dut.uio!==31 || dut.ui!==request[4]) $fatal(1,"reload");
          2: if (dut.uio!==48 || dut.ui!==request[3]) $fatal(1,"clear");
          3,4,5: begin
            if (dut.ui!==request[3]) $fatal(1,"changed operand");
            if (dut.uio!==((reads+(request[2]>=80?2:request[2]-64)>=6)?47:48))
                $fatal(1,"edge count");
          end
          default: if (dut.uio!==((reads-7)&15)) $fatal(1,"read scan");
        endcase
        reads=reads+1;
    end
`endif
"""
    seq=['initial begin repeat(2200000) @(posedge clk); $fatal(1,"timeout"); end',
         'initial begin button_reset(); silent=1;']
    for m,v,bad in [(63,0,False),(68,0,False),(95,0,False),(66,0x01020202,False),
                    (65,0x11221123,False),(66,0x87658765,True)]:
        seq.append(f"prepare(0,{m},32'h{v:08x});")
        if bad:
            seq.append("request[7]=request[7]^1;")
        seq.append('send_request(); repeat(1800) @(negedge clk); if(red_n!==0) $fatal(1,"accepted fault"); button_reset();')
    seq.append("silent=0;")
    for i,(m,v) in enumerate(corpus(panel)):
        seq.append(f"clocks={102+2*(i%3)}; exchange({i},{m},32'h{bytes(v).hex()});")
    seq.append("""`ifdef TRACE_CORE
      // Independent fault experiment. Only the duplicate read is corrupted.
      reads=0; prepare(255,66,32'h11331133);
      fork
        send_request();
        begin
          wait(dut.running && dut.step==23); @(negedge clk);
          force dut.result=8'h00;
          @(negedge clk); release dut.result;
          if (red_n!==0) $fatal(1,"missed duplicate mismatch");
          wait(!dut.running); #1;
          if (!dut.fault) $fatal(1,"lost monitor error");
          $display("CAUGHT read corruption");
        end
      join
      button_reset();
`endif
      $display("PASS %0d requests",frame_count); $finish;
    end
endmodule
`default_nettype wire
""")
    return first+trace+tasks+"\n".join(seq)


def image(panel):
    return "silicon-verdict-sv5-"+panel+".bin"


def verify(panel,dest):
    m=json.loads((dest/"summary.json").read_bytes())
    transcript=[json.loads(l) for l in (dest/"frames.jsonl").read_text().splitlines()]
    require(m["schema"]=="sv5-snapshot-1" and m["device_tested"] is m["timing_measurement"] is False
            and m["evidence"]=="fpga_implementation" and m["panel"]==panel
            and m["inputs"]==paths(panel)[0] and m["rtl"]==digest(rtl(panel))
            and m["bench"]==digest(bench(panel).encode()) and m["uart_frames"]==len(transcript)
            and m["clock_cycles"]==38 and m["rejected_requests"]==6
            and m["duplicate_fault"] is True and m["seed"]==17 and
            m["files"]=={k:flow.digest(dest/k) for k in (image(panel),"frames.jsonl","route.json","icetime.rpt")}
            and m["estimates"]==flow.estimates(dest) and transcript==frames(panel),"board record")
    print(panel,m["uart_frames"],"frames",m["files"][image(panel)],m["estimates"])
    return m


def build(panel):
    dest=OUT/panel
    flow.BUILD=dest
    (dest/"home").mkdir(exist_ok=True,parents=True)
    versions=flow.tools()
    src=paths(panel)[0]
    (dest/"tb.sv").write_text(bench(panel))
    (dest/"design.v").write_bytes(rtl(panel))
    files=[dest/"design.v","fpga/uart.v","fpga/snapshot.v"]
    ref=frames(panel)
    golden=[[v[k] for k in ("request_hex","reply_hex")] for v in ref]

    def test(tag,modules,trace):
        target=dest/(tag+".vvp")
        flow.run(tag+"-compile","iverilog","-g2012","-s","tb_uart",
                *(["-DTRACE_CORE"] if trace else []),"-o",target,*modules,dest/"tb.sv")
        text=flow.run(tag+"-simulate","vvp","-i",target)
        raw=[line.split()[1:] for line in text.splitlines() if line.startswith("FRAME ")]
        require(raw==golden and f"PASS {len(golden)} requests" in text and
                (not trace or "CAUGHT read corruption" in text),"wrong UART response "+tag)
    flow.run("lint","verilator","--lint-only","--top-module",flow.TOP,*files)
    test("rtl",files,True)
    flow.run("synth","yosys","-p",f"read_verilog {' '.join(map(str,files))}; "
             f"synth_ice40 -top {flow.TOP} -json {dest}/synth.json; check -assert")
    chains=flow.synchronizers()
    flow.run("route","nextpnr-ice40","--up5k","--package","sg48","--pcf",flow.PCF,
             "--freq","12","--seed","17","--threads","1","--Werror",
             "--json",dest/"synth.json","--asc",dest/"routed.asc","--report",dest/"route.raw.json")
    flow.normalize_route()
    chip=dest/image(panel)
    asc=dest/"unpacked.asc"
    flow.run("pack","icepack",dest/"routed.asc",chip)
    flow.run("unpack","iceunpack",chip,asc)
    flow.run("repack","icepack",asc,dest/"repacked.bin")
    require(chip.read_bytes()==(dest/"repacked.bin").read_bytes(),"bitstream round trip")
    flow.run("timing","icetime","-d","up5k","-P","sg48","-p",flow.PCF,"-i",
             "-c","12","-r",dest/"icetime.rpt",asc)
    decoded=dest/"decoded.v"
    flow.run("extract","icebox_vlog","-s","-d","sg48","-p",flow.PCF,"-n",flow.TOP,asc,output=decoded)
    test("decoded",[flow.compatible_netlist(decoded)],False)
    (dest/"frames.jsonl").write_text("".join(json.dumps(r,sort_keys=True)+"\n" for r in ref))
    m=dict(schema="sv5-snapshot-1",evidence="fpga_implementation",device_tested=False,
           timing_measurement=False,panel=panel,inputs=src,rtl=flow.digest(dest/"design.v"),
           bench=flow.digest(dest/"tb.sv"),seed=17,uart_frames=len(ref),clock_cycles=38,
           rejected_requests=6,duplicate_fault=True,tools=versions,synchronizers=chains,
           estimates=flow.estimates(dest),
           files={k:flow.digest(dest/k) for k in (chip.name,"frames.jsonl","route.json","icetime.rpt")})
    (dest/"summary.json").write_bytes(formatted(m))
    verify(panel,dest)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("panel",choices=(*PANELS,"all"))
    p.add_argument("--verify",type=Path,help="host archive containing legacy/ and dsp/")
    a=p.parse_args()
    for k in PANELS if a.panel=="all" else [a.panel]:
        if a.verify:
            verify(k,a.verify/k)
        else:
            build(k)
