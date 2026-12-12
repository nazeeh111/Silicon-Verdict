"""Check the actual pilot bus program on the one-tile RTL and uncut IHP netlist."""
import argparse
import json
from pathlib import Path

from firmware import control_only
from .. import accumulator_demo as full
from ..model import digest, require
from . import rig

RECORD = Path(__file__).resolve().parent / "bus.json"


def script():
    cases, lines = [], []
    for vector in full.lab.specification()["vectors"]:
        for old in (True,False):
            stub = rig.Script(vector[1])
            control_only.run(stub,vector,-1000 if old else 5000)
            require(stub.actions[0]==["begin"] and stub.actions[-1]==["isolate"], "ownership")
            phase = False
            before,after = [],[]
            for op,*args in stub.actions[1:-1]:
                if op=="slow":
                    rst,cmd,ui = args
                    lines.append([1,int(rst),ui,cmd])
                elif op=="read":
                    (after if phase else before).append(args[0])
                    lines.append([0,1,ui,args[0]])
                else:
                    cmd,initial,new,q = args
                    require(op=="capture" and not phase and cmd==47 and ui==initial
                            and initial^new==1 and (q<0)==old, "control pulse")
                    phase = True
                    lines += [[1 if old else 2,1,initial,cmd],[2 if old else 1,1,new,cmd]]
                    ui = new
            require(before == list(range(16)) and after == [0,1,14,15]*2, "read addresses")
            cases.append([vector,"early" if old else "late"])
    return cases,"".join(" ".join(map(str,row))+"\n" for row in lines)


def decode(cases, data):
    require(len(data)==24*len(cases), "wrong number of pilot reads")
    outcomes = []
    for i,(vector,kind) in enumerate(cases):
        block = data[24*i:24*(i+1)]
        dut = dict(vector=vector,before=list(block[:16]),after=list(block[16:20]),again=list(block[20:]))
        errors = rig.observe_control(dut,vector)
        require(errors==(set(rig.CONTROL) if kind=="early" else set()), "pilot returned wrong value")
        outcomes.append(dut)
    return outcomes


def read():
    data = json.loads(RECORD.read_bytes())
    cases,steps = script()
    design = json.loads((full.STUDY/"design.json").read_bytes())
    require(data["physical"] is False and data["schema"]=="sv-control-only-bus-v1"
            and data["evidence"]=="functional_gate_simulation"
            and data["gate_hex"]==data["rtl_hex"] and data["bytes"]==144
            and data["cases"]==cases and data["gds_sha256"]==design["gds_sha256"]
            and data["netlist_sha256"]==design["netlist"] and data["rtl_sha256"]==design["rtl_sha256"]
            and data["command_sha256"]==digest(steps.encode()), "pilot trace identity")
    pilots = decode(cases,bytes.fromhex(data["gate_hex"]))
    scoring = full.read()
    for p,s in zip(pilots,scoring):
        require(p["before"]==s["before"] and p["after"]==[s["after"][k] for k in (0,1,14,15)],
                "monitor disagrees with independent full program")
    return pilots,scoring


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--simulate",type=Path)
    p.add_argument("--fetch",action="store_true")
    p.add_argument("--record",action="store_true")
    args = p.parse_args()
    if args.simulate:
        result = full.capture(args.simulate.resolve(),args.fetch,pattern=script,validate=decode)
        result["schema"] = "sv-control-only-bus-v1"
        raw = (json.dumps(result,indent=2,sort_keys=True)+"\n").encode()
        if args.record:
            with RECORD.open("xb") as f:
                f.write(raw)
        require(RECORD.read_bytes()==raw, "bus simulation drift")
    else:
        require(not args.record and not args.fetch,"--simulate required")
    read()
    print("144 pilot and 288 scoring bytes checked on separate RTL and gate programs. Simulation only.")


if __name__=="__main__":
    main()
