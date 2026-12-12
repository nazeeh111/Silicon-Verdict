#!/usr/bin/env python3
"""Static input-toggle checks for the new RTL on iCEBreaker, no phase measurement."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import sys

import build as flow
import demo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"asic"))
import stage_toggle
from build import digest, run, require, PCF, TOP

DEST = Path("build/fpga-probe")
SNAP = Path("fpga/probe-evidence")
IMAGE = "silicon-verdict-probe.bin"
FILES = (IMAGE,"frames.jsonl","route.json","icetime.rpt")
DECISION = Path("characterization/toggle/lock.json")
INPUTS = ("fpga/bridge.v","fpga/uart.v","fpga/icebreaker.pcf","fpga/tb_uart.sv",
          "fpga/build.py","fpga/demo.py","fpga/probe.py","src/project.v",
          "asic/stage_toggle.py","asic/stage_counter.py","asic/johnson.v",str(DECISION))
OFF,ON = 17,18


def corpus():
    arms = json.loads(DECISION.read_bytes())["trials"]
    rows = [r["stimulus"] for r in arms.values()]
    require(len(rows)==4 and all(a^1==c and b==d for a,b,c,d in rows),"wrong study")
    # An intentionally unrelated A1,B1 would expose an accidental full-word mux.
    return [(m,v) for v in rows+[[8,252,17,31],[249,1,24,99]] for m in (OFF,ON)]


def wrapper():
    text = Path("fpga/bridge.v").read_text()
    def replace(before,after):
        nonlocal text
        require(text.count(before)==1, "bridge drift "+before)
        text = text.replace(before,after)
    replace("fresh eight-edge","fresh seven-edge")
    replace("6, 7: cmd = 6;","6: begin cmd = 7; ui = {7'd0,(mode == 18)}; end")
    replace("wire [7:0] uio = (step == 8) ? {4'b0, lane} : {cmd, mode[4:0]};",
            "wire [7:0] uio = (step == 7) ? {4'b0,lane} : (step == 6) ? 8'hff : {cmd,5'h10};")
    replace("mode < 15 || mode == 16","mode == 17 || mode == 18")
    replace("if (step == 8) begin","if (step == 7) begin")
    replace("eighth capture","seventh capture")
    return text


def packet(tag,mode,v):
    require(0<=tag<=255 and mode in (OFF,ON) and len(v)==4, "bad probe command")
    return demo.framed(bytes([0xd3,tag,mode,*v]))


def oracle(tag,mode,v):
    a,b = v[:2]
    if mode==ON:
        a ^= 1
    values = [a,a^b] + [(a+b)%256]*6 + [(3*a+5*b)%256]*6 + [a^b,7]
    return demo.framed(bytes([0x5c,tag,mode,*v,*values]))


def testbench():
    template = Path("fpga/tb_uart.sv").read_text()
    begin = template.split("`ifdef TRACE_CORE")[0].replace("reply[22] !== 8","reply[22] !== 7")
    require("reply[22] !== 7" in begin, "testbench drift")
    exchange = template[template.index("    task automatic exchange"):template.index("    initial begin")]
    monitor = """
`ifdef TRACE_CORE
    integer edge_num=0, reads=0;
    always @(posedge clk) begin
        if (dut.running) begin
            case (edge_num)
                0,1,2,3: if (dut.ui !== request[edge_num+3] ||
                    dut.uio !== (((edge_num+1)<<5)|16)) $fatal(1,"wrong write");
                4,5: if (dut.uio !== 176 || dut.ui !== 0) $fatal(1,"wrong prime");
                6: if (dut.uio !== 255 || dut.ui !== (request[2]==18)) $fatal(1,"wrong toggle");
                7: begin
                    if (dut.uio !== reads) $fatal(1,"wrong lane");
                    reads=reads+1;
                end
                default: $fatal(1,"extra state");
            endcase
            edge_num=edge_num+1;
        end else edge_num=0;
    end
`endif
"""
    seq = ["    initial begin repeat (900000) @(posedge clk); $fatal(1,\"timeout\"); end",
           "    initial begin button_reset(); silent=1;",
           "      prepare(0,16,32'h12345678); send_request(); repeat(1800) @(negedge clk);",
           "      if(red_n!==0) $fatal(1,\"accepted original mode\"); button_reset();",
           "      prepare(0,18,32'h12345678); request[7]=request[7]^1; send_request();",
           "      repeat(1800) @(negedge clk); if(red_n!==0) $fatal(1,\"accepted CRC fault\");",
           "      silent=0; button_reset();"]
    for i,(mode,v) in enumerate(corpus()):
        seq.append(f"      clocks={102+2*(i%3)}; exchange({i},{mode},32'h{bytes(v).hex()});")
    seq.extend(['      $display("PASS %0d requests", frame_count); $finish;', "    end","endmodule",
                "`default_nettype wire\n"])
    return begin + monitor + exchange + "\n".join(seq)


def sim(tag, sources, trace):
    obj=DEST/(tag+".vvp")
    extra=["-DTRACE_CORE"] if trace else []
    run(tag+"-compile","iverilog","-g2012","-s","tb_uart",*extra,"-o",obj,*sources,DEST/"tb.sv")
    result=run(tag+"-run","vvp","-i",obj)
    seen=[line.split()[1:] for line in result.splitlines() if line.startswith("FRAME ")]
    expected=[[packet(i,m,v).hex(),oracle(i,m,v).hex()] for i,(m,v) in enumerate(corpus())]
    require(seen==expected and f"PASS {len(expected)} requests" in result,"UART transcript mismatch")
    return [{"evidence":"fpga_simulation","request_hex":a,"reply_hex":b} for a,b in seen]


def hashes():
    data = {k:digest(Path(k)) for k in INPUTS}
    require(digest(DECISION)=="7f60008ef48d69fa402cbe42611a1a2eec99f9120c0ba8950e0f70c585a8aa0b",
            "changed study decision")
    return data


def check(base):
    s=json.loads((base/"summary.json").read_text())
    require(s["source_sha256"]==hashes() and s["evidence"]=="fpga_implementation"
            and s["device_tested"] is False and s["phase_measurement"] is False and
            s["pins"]==flow.estimates(base) and s["uart_frames"]==len(corpus()),"probe identity changed")
    require(s["artifacts"]=={k:digest(base/k) for k in FILES},"probe evidence damaged")
    rows=[json.loads(line) for line in (base/"frames.jsonl").read_text().splitlines()]
    require(rows==[{"evidence":"fpga_simulation","request_hex":packet(i,m,v).hex(),
                    "reply_hex":oracle(i,m,v).hex()} for i,(m,v) in enumerate(corpus())],
            "probe replies changed")
    print("Verified probe",s["artifacts"][IMAGE],s["pins"],flush=True)
    return s


def build():
    DEST.mkdir(exist_ok=True,parents=True)
    (DEST/"home").mkdir(exist_ok=True)
    flow.BUILD=DEST
    inputs=hashes()
    staged=stage_toggle.stage("area")/"src/project.v"
    (DEST/"bridge.v").write_text(wrapper())
    (DEST/"tb.sv").write_text(testbench())
    rtl = [staged,Path("fpga/uart.v"),DEST/"bridge.v"]
    versions=flow.tools()
    run("lint","verilator","--lint-only","--top-module",TOP,*rtl)
    run("synth","yosys","-p",f"read_verilog {' '.join(map(str,rtl))}; "
        f"synth_ice40 -top {TOP} -json {DEST}/synth.json; check -assert")
    chains=flow.synchronizers()
    run("route","nextpnr-ice40","--up5k","--package","sg48","--pcf",PCF,
        "--freq","12","--seed","17","--threads","1","--Werror","--json",DEST/"synth.json",
        "--asc",DEST/"routed.asc","--report",DEST/"route.raw.json")
    flow.normalize_route()
    run("pack","icepack",DEST/"routed.asc",DEST/IMAGE)
    asc = DEST/"unpacked.asc"
    run("unpack","iceunpack",DEST/IMAGE,asc)
    run("repack","icepack",asc,DEST/"repacked.bin")
    require((DEST/IMAGE).read_bytes()==(DEST/"repacked.bin").read_bytes(),"failed bitstream round trip")
    run("timing","icetime","-d","up5k","-P","sg48","-p",PCF,"-i","-c","12",
        "-r",DEST/"icetime.rpt",asc)
    timing=flow.estimates(DEST)
    path=DEST/"decoded.v"
    run("extract","icebox_vlog","-s","-d","sg48","-p",PCF,"-n",TOP,asc,output=path)
    frames = sim("rtl",rtl,True)
    require(sim("decoded",[flow.compatible_netlist(path)],False)==frames,"decoded behavior differs")
    (DEST/"frames.jsonl").write_text("".join(json.dumps(r,sort_keys=True)+"\n" for r in frames))
    require(inputs==hashes(),"probe firmware changed during run")
    out = dict(schema="sv-probe-ice40-v1",source_sha256=inputs,rtl_sha256=digest(staged),
               evidence="fpga_implementation",device_tested=False,phase_measurement=False,
               uart_frames=len(frames),synchronizers=chains,seed=17,pins=timing,tools=versions,
               artifacts={k:digest(DEST/k) for k in FILES})
    (DEST/"summary.json").write_text(json.dumps(out,sort_keys=True,indent=2)+"\n")
    check(DEST)


def record(port,device,output):
    # Inferring a genuine board from a serial file alone would not be valid.
    s=check(SNAP)
    require(re.fullmatch("[a-zA-Z0-9_-]{1,40}",device),"use a board pseudonym")
    with output.open("x") as stream, demo.uart(port) as fd:
        for i,(mode,v) in enumerate(corpus()):
            p=packet(i,mode,v)
            r=demo.transact(fd,p)
            stream.write(json.dumps(dict(evidence="declared_fpga_serial",device_id=device,
                         image_sha256=s["artifacts"][IMAGE],request_hex=p.hex(),reply_hex=r.hex()))+"\n")
            stream.flush()
            require(r==oracle(i,mode,v),"board returned a different response")


if __name__=="__main__":
    os.chdir(ROOT)
    p=argparse.ArgumentParser(description=__doc__)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--build",action="store_true")
    g.add_argument("--snapshot",action="store_true")
    g.add_argument("--verify",action="store_true")
    g.add_argument("--port")
    p.add_argument("--device")
    p.add_argument("--out",type=Path)
    a=p.parse_args()
    if a.verify:
        check(SNAP)
    elif a.snapshot:
        check(DEST)
        SNAP.mkdir(parents=True,exist_ok=True)
        for name in (*FILES,"summary.json"):
            require(not (SNAP/name).exists() or (SNAP/name).read_bytes()==(DEST/name).read_bytes(),
                    "existing image differs")
        for name in (*FILES,"summary.json"):
            shutil.copyfile(DEST/name,SNAP/name)
        check(SNAP)
    elif a.port:
        require(a.device and a.out,"include --device NAME and --out NEW_FILE")
        record(a.port,a.device,a.out)
    else:
        build()
