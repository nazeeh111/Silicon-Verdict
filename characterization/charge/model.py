"""Recover the fixed netlists, extracted loads and Boolean cell definitions."""
import ast
from collections import Counter
from decimal import Decimal
from functools import lru_cache
import json
from pathlib import Path
import re

from characterization.library import CMOS
from manufacturing.prove import state_map
from manufacturing.records import TOP, digest, from_zip, require

BASE=Path(__file__).resolve().parent
ROOT=BASE.parents[1]
WORK=ROOT/"build/charge"
LIB=CMOS/"lib/sg13cmos5l_stdcell_typ_1p20V_25C.lib"
PACKAGES={
    "reference":("sv1/tt_submission","4576b0a3acbf62ea0f13b730fd260581a8aa654726e986c719c9c36a54786d70"),
    "counter_two":("candidates/counter_two","3a6c05de2badb715a27135bd82dd0090d4a895286138da5f80fb84c6fdc493bd"),
    "dual":("candidates/dual","d5aa604380caa93f417a1cd756fa4f40f4ddf1a5863e8b598f9d4f993e8dcb72"),
    "toggle_area":("probe/area","16f5cb59b3f8892567976699963bb975b9f72989e8cb9ea77ebc9138a8e8e909"),
}
UNITS=10**15  # integer units per pF. Never round a file value.
WORKLOAD=ROOT/"manufacturing/predictions/workload.json"
LANES=tuple(range(2,14))


def vectors():
    data=WORKLOAD.read_bytes()
    require(digest(data)=="150c74f3d438824861d8437394bf37db71af945f874eb1e98760a2c0e1eb0074",
            "different population")
    v=json.loads(data)
    require(len(v)==len(set(map(tuple,v)))==383,"incomplete workload")
    return v


def u(value):
    x=Decimal(value)*UNITS
    require(x.is_finite() and x>=0 and int(x)==x,"invalid or inexact capacitance "+value)
    return int(x)


def blocks(text,kind,n):
    return dict(re.findall(rf"^ {{{n}}}{kind} \(([^)]*)\) \{{\n(.*?)^ {{{n}}}\}}",text,re.M|re.S))


def prop(text,name):
    m=re.search(rf"^ +{name} : (.+?);",text,re.M)
    require(m is not None,"missing "+name)
    return m[1].strip('"')


@lru_cache(maxsize=1)
def library():
    text=LIB.read_text()
    require("capacitive_load_unit (1,pf);" in text and "nom_voltage : 1.2;" in text,
            "review units")
    return {name:blocks(body,"pin",4) for name,body in blocks(text,"cell",2).items()}


@lru_cache(maxsize=None)
def input_load(kind,pin):
    args=library()[kind][pin]
    require(prop(args,"direction")=="input","wrong pin direction")
    return u(prop(args,"capacitance"))


@lru_cache(maxsize=None)
def expr(kind,pin):
    text=prop(library()[kind][pin],"function")
    return ast.parse(text.translate(str.maketrans("!*+","~&|")),mode="eval").body


def compute(node,q,mask):
    if isinstance(node,ast.Name):
        return q[node.id]
    if isinstance(node,ast.Constant) and node.value in (0,1):
        return mask*node.value
    if isinstance(node,ast.UnaryOp) and isinstance(node.op,ast.Invert):
        return mask^compute(node.operand,q,mask)
    if isinstance(node,ast.BinOp):
        a=compute(node.left,q,mask)
        b=compute(node.right,q,mask)
        if isinstance(node.op,ast.BitAnd):
            return a & b
        if isinstance(node.op,ast.BitOr):
            return a | b
        if isinstance(node.op,ast.BitXor):
            return a ^ b
    raise ValueError("unexpected cell function")


def loads(text):
    require('*C_UNIT 1 PF' in text and '"PIN_CAP NONE"' in text,"unexpected SPEF units or pin loads")
    prefix,*nets=text.split("*D_NET ")
    names=dict(re.findall(r"^\*(\d+) (\S+)$",prefix,re.M))
    seen=set()
    for raw in nets:
        header,body=raw.split("\n",1)
        tag,tot=header.split()
        name=(names[tag[1:]] if tag.startswith("*") else tag).replace("\\","")
        require(name not in seen,"duplicate net")
        seen.add(name)
        links,cap=body.split("*CAP\n")
        pinload=ground=both=0
        for line in links.splitlines():
            if line.startswith("*I "):
                _,endpoint,role,kind,cell=line.split()
                require(kind=="*D" and role in ("I","O"),"pin grammar")
                if role=="I":
                    pinload+=input_load(cell,endpoint.rsplit(":",1)[1])
        for term in cap.split("*RES\n")[0].splitlines():
            fields=term.split()
            require(len(fields) in (3,4),"bad capacitor")
            value=u(fields[-1])
            if len(fields)==3:
                ground+=value
            both+=value
        total=u(tot)
        # The exported total and the individual entries have limited precision.
        require(abs(both-total)*100000<=max(total,1),"reported and summed loads differ on "+name)
        yield name,total,ground,pinload


def physical(label):
    path,wanted=PACKAGES[label]
    raw=(ROOT/"manufacturing"/(path+".zip")).read_bytes()
    require(digest(raw)==wanted,"wrong package")
    contents=from_zip(raw)
    name="tt_submission/"+TOP
    v,s,g=(contents[name+ext] for ext in (".v",".nom.spef",".gds"))
    return v.decode(),s.decode(),dict(gds_sha256=digest(g),netlist_sha256=digest(v),
                                    spef_sha256=digest(s),kit_sha256=wanted)


def parse(text):
    gates={}
    pins={}
    alias={}
    for kind,inst,block in re.findall(r"^ (sg13cmos5l_\w+)\s+(\w+)\s*\(([^;]*)\);",text,re.M):
        if kind.startswith(("sg13cmos5l_fill","sg13cmos5l_decap")):
            continue
        ports={k:s.strip().lstrip("\\") for k,s in re.findall(r"\.(\w+)\(([^()]*)\)",block)}
        require(inst not in pins,"repeated cell")
        pins[inst]=ports
        if kind=="sg13cmos5l_dfrbpq_1":
            continue
        if re.fullmatch(r"clkload\d+",inst) and set(ports)=={"A"}:
            continue
        out,=[k for k in ports if k in ("Q","X","Y","L_HI","L_LO")]
        result=ports.pop(out)
        require(result not in gates,"multiply driven net")
        gates[result]=(kind,out,ports)
    for a,b in re.findall(r"^ assign (\S+) = (\S+) *;",text,re.M):
        alias[a.lstrip("\\")]=b.lstrip("\\")
    return gates,alias


def ancestors(gates,out):
    stack=list(out)
    seen=set()
    while stack:
        w=stack.pop()
        if w in gates and w not in seen:
            seen.add(w)
            stack.extend(gates[w][2].values())
    return seen


def categories(text,label):
    gates,alias=parse(text)
    _,pins,roles=state_map(text,label!="reference",label=="toggle_area")
    endpoints=lambda key: [p["D"].strip().lstrip("\\") for cell,(_,p) in pins.items() if roles[cell]==key]
    clocks=ancestors(gates,[p["CLK"].strip().lstrip("\\") for _,p in pins.values()])|{"clk"}
    tags={k:"clock" for k in clocks}
    cones={n:ancestors(gates,endpoints(f"capture_{n:02d}")) for n in LANES}
    uses=Counter(w for ws in cones.values() for w in ws)
    for n,cone in cones.items():
        for w in cone:
            require(w not in clocks,"clock in a data path")
            tags[w]=str(n) if uses[w]==1 else "shared"
    return gates,alias,tags,cones


if __name__=="__main__":
    for label in PACKAGES:
        verilog,parasitics,meta=physical(label)
        gates,alias,tags,cones=categories(verilog,label)
        wires=list(loads(parasitics))
        names={w[0] for w in wires}
        print(label,len(wires),len(gates),len(alias),len(set(tags)-names),
              Counter(tags.values()),flush=True)
