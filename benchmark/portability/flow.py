"""SV4 physical comparison fixtures. There is no shuttle or device interface."""
import argparse
from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import traceback
from urllib.request import urlopen
import zlib

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[1]
BUILD = ROOT/"build/sv4"
OUT = BUILD/"records"
PDK = ROOT/".work/cmos"
RULES = ROOT/".work/rcx-sg13.rules"
sys.path[:0] = [str(BASE.parent/"recoding"), str(ROOT)]
from circuits import Graph, TASKS
from infer import METHODS
from characterization.library import FIVE, check_files

LIBS = {k:PDK/"lib"/("sg13cmos5l_stdcell_"+v+".lib") for k,v in (
    ("tt","typ_1p20V_25C"),("ff","fast_1p32V_m40C"),("ss","slow_1p08V_125C"))}
RCX = "ffda02d57a6ecb39b02268be9511d89ef072911f17bd2dcd095f3f3cbeb5a905"
ORIENT = ("left","right")


def require(condition, why):
    if not condition:
        raise ValueError(why)


def encoded(obj):
    return (json.dumps(obj,sort_keys=True,allow_nan=False,indent=2)+"\n").encode()


def hashfile(path):
    return sha256(path.read_bytes()).hexdigest()


def pdk(fetch):
    check_files(FIVE,fetch,PDK)
    if fetch and not RULES.exists():
        # The SG13CMOS5L config points to a relative symlink in the Git tree.
        prefix = "https://raw.githubusercontent.com/IHP-GmbH/IHP-Open-PDK/"+FIVE["commit"]+"/"
        alias = "ihp-sg13cmos5l/libs.tech/librelane/IHP_rcx_patterns.rules"
        real = "ihp-sg13g2/libs.tech/librelane/openrcx/IHP_rcx_patterns.rules"
        with urlopen(prefix+alias,timeout=60) as stream:
            link = stream.read(60000)
        with urlopen(prefix+real,timeout=60) as stream:
            raw = stream.read(60000)
        require(link in (raw,("../../../"+real).encode()) and sha256(raw).hexdigest()==RCX, "wrong rules")
        with RULES.open("xb") as f:
            f.write(raw)
    require(hashfile(RULES)==RCX, "RCX model differs")


def run(job, args, log, **params):
    env = dict(os.environ, SV4_SCRIPT=str(BASE),SV4_PDK=str(PDK),SV4_RCX=str(RULES))
    env.update({"SV4_"+k.upper():str(v) for k,v in params.items()})
    output = job/log
    with output.open("wb") as stream:
        result = subprocess.run(args, cwd=job, env=env, stdout=stream,
                                stderr=subprocess.STDOUT, timeout=600)
    text = output.read_text(errors="replace")
    if result.returncode:
        raise RuntimeError(f"{job.name}/{log}: {result.returncode}\n"+text[-2500:])
    return text


def wrapper(x,y):
    head = """module wrapper(input clk, rstn, input [7:0] a,b, output [7:0] y);
wire [7:0] u,v,s;
dut arithmetic(.a(u),.b(v),.y(s));
"""
    for label,source,sink in (("A","a","u"),("B","b","v"),("Z","s","y")):
        for bit in range(8):
            head += (f"sg13cmos5l_dfrbpq_1 bank{label}{bit} (.CLK(clk), .RESET_B(rstn), "
                     f".D({source}[{bit}]), .Q({sink}[{bit}]));\n")
    oracle = f"""module check(input clk, rstn, input [7:0] a,b, output wrong, mutation);
reg [7:0] prev,expect_y;
always @(posedge clk) begin
    prev <= 8'd{x}*a + 8'd{y}*b;
    expect_y <= prev;
end
wire [7:0] observed;
wrapper chip(clk,rstn,a,b,observed);
assign wrong=|(expect_y ^ observed);
assign mutation=|(expect_y ^ observed ^ 8'h01);
endmodule
"""
    return head+"endmodule\n",oracle


def prove(job,net):
    """Two active edges, arbitrary initial contents, reset inactive."""
    script = f"""read_liberty -ignore_miss_func {os.path.relpath(LIBS['tt'],job)}
read_verilog {net} oracle.v
prep -top check -flatten
async2sync
dffunmap
opt_clean
check -assert
sat -verify -set rstn 1 -seq 3 -prove-skip 2 -prove wrong 0 -show a,b
sat -set rstn 1 -seq 3 -prove-skip 2 -prove mutation 0 -show a,b
"""
    (job/"proof.ys").write_text(script)
    log = run(job,["yosys","-s","proof.ys"],"proof.log")
    ok = "SAT proof finished - no model found: SUCCESS!"
    bad = "SAT proof finished - model found: FAIL!"
    require(log.count(ok)==log.count(bad)==1 and log.index(ok)<log.index(bad), "proof control")
    return [s for s in log.splitlines() if "SAT proof finished" in s]


def mapped(job,x,y,m):
    job.mkdir(parents=True,exist_ok=False)
    source,oracle = wrapper(x,y)
    graph = Graph(x,y,m)
    (job/"dut.v").write_text(graph.render())
    (job/"wrapper.v").write_text(source)
    (job/"oracle.v").write_text(oracle)
    script = f"""read_verilog dut.v
synth -top dut -flatten -noabc
read_liberty -lib -ignore_miss_func {os.path.relpath(LIBS['tt'],job)}
abc -liberty {os.path.relpath(LIBS['tt'],job)}
clean
check -assert
read_verilog wrapper.v
hierarchy -check -top wrapper
flatten
splitnets
opt_clean -purge
check -assert
stat -liberty {os.path.relpath(LIBS['tt'],job)}
write_verilog -noattr -noexpr net.v
"""
    (job/"map.ys").write_text(script)
    run(job,["yosys","-s","map.ys"],"map.log")
    require((job/"net.v").read_text().count("sg13cmos5l_dfrbpq_1 ")==24,"register count")
    return prove(job,"net.v")


def analyze(job,net,corner):
    result = run(job,["sta","-no_init","-exit",str(BASE/"read.tcl")],
                 "timing-"+corner+".log",lib=LIBS[corner],net=net,
                 stage="extracted" if net=="routed.v" else "ideal")
    require("PORT_CENSUS registers 24" in result and "PORT_COMPLETE" in result, "missing STA report")
    for p in ("min","max","setup","limits","annotation"):
        report = job/(p+".rpt")
        if report.is_file():
            report.rename(job/(corner+"-"+p+".rpt"))


def layout(job,side):
    dest = job/side
    dest.mkdir()
    shutil.copy(job/"oracle.v",dest)
    report = run(dest,["openroad","-no_init","-threads","1","-exit",str(BASE/"route.tcl")],
                 "route.log",mirror=side)
    require("PORT_COMPLETE "+side in report and (dest/"routed.spef").stat().st_size > 1000, "missing route")
    output = prove(dest,"routed.v")
    for c in LIBS:
        analyze(dest,"routed.v",c)
    return output


def dump(job):
    for f in sorted(job.rglob("*")):
        if f.is_file() and f.suffix in (".rpt",".log",".spef",".v"):
            lines = f.read_text(errors="replace").splitlines()
            special = [x for x in lines if re.search("PORT_|[Ee]rror:|[Uu]nannotated|VIOLATED|slack \\(|^Startpoint|^Endpoint",x)]
            if f.name in ("tt-max.rpt","tt-min.rpt","tt-limits.rpt","tt-annotation.rpt","tt-setup.rpt"):
                print(f.relative_to(BUILD),len(lines), (lines[:5]+lines[-4:] if not special else special[:4]+special[-2:]),flush=True)
            elif special:
                print(f.relative_to(BUILD),special[-4:],flush=True)
            elif f.suffix==".spef":
                print(f.relative_to(BUILD),len(lines),lines[:5],flush=True)


def archive(job,receipt):
    data = {}
    for f in sorted(job.rglob("*")):
        if f.is_file() and f.suffix in {".rpt",".v",".def",".spef",".ys",".log"}:
            content = f.read_bytes()
            if f.suffix==".log" and f.name!="route.log":
                content = b"\n".join(row for row in content.splitlines() if
                    re.search(rb"PORT_|SAT proof finished|Warning:|[Ee]rror:|^ERROR",row))+b"\n"
            data[str(f.relative_to(job))] = content.decode()
    raw = encoded(data)
    pack = dict(receipt=receipt,uncompressed_bytes=len(raw),sha256=sha256(raw).hexdigest(),
                body=b64encode(zlib.compress(raw,9)).decode())
    (OUT/(job.name+".json")).write_bytes(encoded(pack))


def pilot():
    """Engineering smoke case on the first disclosed training task."""
    pdk(False)
    OUT.mkdir(exist_ok=False,parents=True)
    first = next(iter(TASKS))
    require(first=="k17x23","training pilot changed")
    method = "direct"
    job = BUILD/(first+"_"+method)
    status = dict(task=first,method=method,success=False)
    try:
        status["mapped_proof"] = mapped(job,*TASKS[first],method)
        analyze(job,"net.v","tt")
        for side in ORIENT:
            status[side] = layout(job,side)
        status["success"] = True
    finally:
        dump(job)
        archive(job,status)


if __name__=="__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("mode",choices=["libraries","pilot"])
    args = a.parse_args()
    if args.mode=="libraries":
        pdk(True)
    else:
        pilot()
