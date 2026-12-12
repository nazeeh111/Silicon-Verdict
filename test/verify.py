"""Self-checking integration and negative control. Run at repository root."""
import argparse
import json
import subprocess
import hashlib
from pathlib import Path

OUT = Path("build/verify")
TOP = "tt_um_silicon_verdict"


def call(name, cmd, fail=False, marker=None):
    logfile=OUT/(name+".log")
    with logfile.open("w") as f:
        proc=subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,timeout=1800)
    text=logfile.read_text()
    if (proc.returncode==0)==fail or (marker and marker not in text):
        raise RuntimeError(f"{name} failed. Inspect {logfile}\n"+text[-800:])
    return text


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--rtl",default="src/project.v")
    p.add_argument("--full",action="store_true")
    args=p.parse_args()
    rtl=Path(args.rtl)
    OUT.mkdir(exist_ok=True,parents=True)
    call("lint",["verilator","--lint-only","--top-module",TOP,str(rtl)])
    def simulate(name,path,n,fail=False):
        binary=str(OUT/(name+".vvp"))
        call(name+"-compile",["iverilog","-g2012","-s","tb","-o",binary,str(path),"test/tb.sv"])
        text=call(name,["vvp",binary,f"+n={n}"],fail,"expected=" if fail else f"PASS trials={20+n} ")
        print(name,text.splitlines()[-2:],flush=True)
        return next(line for line in text.splitlines() if "PASS trials=" in line or "expected=" in line)
    summary=simulate("rtl",rtl,65536 if args.full else 256)
    bad=OUT/"bad.v"
    original=rtl.read_text()
    swapped=original.replace("assign result[15] = edges;","assign result[15] = edges ^ 8'd1;")
    assert swapped!=original
    bad.write_text(swapped)
    simulate("negative",bad,0,True)
    # The 10th symbolic sample observes a reset followed by 8 enabled transactions.
    formal=f"read_verilog {rtl} test/protocol.v; prep -top protocol -flatten; memory_map; opt; "
    formal+="sat -verify -seq 10 -prove-skip 9 -prove mismatch 0 -show phase,stimulus,target,address"
    call("protocol",["yosys","-p",formal],marker="SAT proof finished - no model found: SUCCESS")
    print("PASS protocol SAT",flush=True)
    # Independent remapping, post-synthesis recapture. No PDK or delay model here.
    synth=f"read_verilog {rtl}; synth -top {TOP} -flatten; check -assert; "
    synth+=f"write_json {OUT}/cells.json; write_verilog -noattr {OUT}/gates.v"
    call("synthesis",["yosys","-p",synth])
    generic=simulate("gates",OUT/"gates.v",256)
    cells=json.loads((OUT/"cells.json").read_text())["modules"][TOP]["cells"]
    counts={}
    for cell in cells.values():
        t=cell["type"]
        counts[t]=counts.get(t,0)+1
    report={"rtl_sha256":hashlib.sha256(rtl.read_bytes()).hexdigest(),
            "rtl":summary,"negative":"edge-count mutation rejected",
            "formal":"PASS 10 symbolic steps, 8 enabled clocks after reset, final read",
            "generic_gates":generic,"generic_cells":counts}
    (OUT/"verification.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    print(report)


if __name__=="__main__":
    main()
