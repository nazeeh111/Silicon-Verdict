"""SV Open 01. Compile a bounded straight-line byte graph to trusted Verilog."""
import argparse
import json
import operator
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from designs import TASKS, WRAP, PCF, miter, sha
import screen

OPS = {"add":("+",operator.add), "sub":("-",operator.sub), "xor":("^",operator.xor),
       "or":("|",operator.or_), "and":("&",operator.and_), "shl":("<<",operator.lshift),
       "shr":(">>",operator.rshift)}
COLLECTION = ("add","fir35","fir57","fir93","fir117","fir1311","fir197","sub")
LIMIT = 16384


def require(value, why):
    if not value:
        raise ValueError(why)


def decode(raw):
    require(0 < len(raw) <= LIMIT, "file size")
    def unique(kv):
        d = dict(kv)
        require(len(kv)==len(d), "duplicate JSON key")
        return d
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique)


def read_bytes(path):
    require(path.is_file() and not path.is_symlink(), "invalid entry file")
    with path.open("rb") as f:
        return f.read(LIMIT+1)


def compile_graph(obj):
    keys = {"schema","id","source","creator","version","task","nodes","forecast","license"}
    require(type(obj) is dict and set(obj)==keys,"unexpected fields")
    require(obj["schema"]=="sv-open-01" and obj["license"]=="Apache-2.0","round or license")
    require(obj["source"] in ("human","model","hybrid","conventional"),"source")
    for field in ("id","creator","version"):
        require(type(obj[field]) is str and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,62}",obj[field]),field)
    require(obj["task"] in COLLECTION,"task")
    pred=obj["forecast"]
    require(type(pred) is dict and set(pred)=={"stage","period_ps","direct_ps","win_ppm"},"forecast")
    require(pred["stage"] in ("ice40_route","ihp_extracted","die_pair"),"forecast stage")
    for key in ("period_ps","direct_ps"):
        require(type(pred[key]) is int and 0<pred[key]<=10000000,"period range")
    require(type(pred["win_ppm"]) is int and 0<=pred["win_ppm"]<=1000000,"win probability")
    nodes=obj["nodes"]
    require(type(nodes) is list and 1<=len(nodes)<=64,"graph size")
    nets=["a","b"]
    rtl=["module dut(input wire [7:0] a,b, output wire [7:0] y);"]
    uses=set()
    for k,node in enumerate(nodes,2):
        require(type(node) is list and len(node)==3,"each node is [op, left, right]")
        op,i,j=node
        require(type(op) is str and op in OPS,"operator")
        require(type(i) is int and type(j) is int and 0<=i<k,"left parent")
        uses.add(i)
        if op in ("shl","shr"):
            require(1<=j<=7,"literal shift")
            rhs=str(j)
        else:
            require(0<=j<k,"right parent")
            uses.add(j)
            rhs=nets[j]
        nets.append(f"n{k}")
        rtl.append(f"  wire [7:0] n{k} = {nets[i]} {OPS[op][0]} {rhs};")
    require(uses==set(range(len(nets)-1)),"unreachable node or unused operand")
    return "\n".join(rtl+[f"  assign y = {nets[-1]};","endmodule",""])


def exhaustive(obj):
    x,y=TASKS[obj["task"]]
    ops=[(OPS[op][1],i,j,op in ("shl","shr")) for op,i,j in obj["nodes"]]
    for a in range(256):
        for b in range(256):
            ns=[a,b]
            for fn,i,j,literal in ops:
                ns.append(fn(ns[i],j if literal else ns[j])&255)
            if ns[-1]!=(x*a+y*b)&255:
                raise ValueError(f"counterexample a={a}, b={b}, y={ns[-1]}, wanted={(x*a+y*b)&255}")


def evaluate(path,implement=False):
    raw=read_bytes(path)
    obj=decode(raw)
    rtl=compile_graph(obj)
    exhaustive(obj)
    candidate=sha(rtl.encode())
    receipt={"entry":obj["id"],"stage":obj["forecast"]["stage"],
             "payload_sha256":sha(raw),"rtl_sha256":candidate,
             "checked_inputs":65536,"evidence":"functional_enumeration"}
    if not implement:
        return receipt
    folder=Path("build/entries")/candidate
    folder.mkdir(exist_ok=True,parents=True)
    (folder/"dut.v").write_text(rtl+miter(obj["task"])+WRAP)
    (folder/"pins.pcf").write_text(PCF)
    screen.run(["yosys","-p",screen.CIRCUIT],folder,"yosys.log")
    require("SAT proof finished - no model found: SUCCESS!" in (folder/"yosys.log").read_text(),
            "missing solver proof")
    base=screen.Logic(folder/"simple.json")
    mapped=screen.Logic(folder/"mapped.json")
    ticks=max(base.simulate(obj["task"]))
    mapped.simulate(obj["task"])
    old=screen.BUILD
    try:
        screen.BUILD=folder.parent
        report=screen.route(dict(task=".",method=candidate))
    finally:
        screen.BUILD=old
    del report["task"],report["method"]
    receipt.update(report,ticks=ticks,depth=mapped.depth,gates=len(mapped.nodes),
                   sat="pass",cone_sha256=mapped.fingerprint,evidence="fpga_route_estimate")
    (folder/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    return receipt


def score(forecast,stage,period_ps,direct_ps):
    require(forecast["stage"]==stage,"incompatible evidence")
    require(stage in ("ice40_route","ihp_extracted"),"use uncertainty intervals for physical trials")
    require(all(type(v) is int and v>0 for v in (period_ps,direct_ps)),"invalid periods")
    p=forecast["win_ppm"]/1e6
    return {"brier":None if period_ps==direct_ps else (p-int(period_ps<direct_ps))**2,
            "period_ape":abs(forecast["period_ps"]/period_ps-1),
            "decision_regret":(period_ps if p>0.5 else direct_ps)/min(period_ps,direct_ps)-1}


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("file",type=Path)
    p.add_argument("--implement",action="store_true")
    args=p.parse_args()
    print(json.dumps(evaluate(args.file,args.implement),indent=2,sort_keys=True))
