"""Trace the worst clocked candidate paths and export reusable fit covariates."""
from collections import Counter
import json
import re

from .records import require


def graph(verilog):
    indices,loads={},Counter()
    for inst,body in re.findall(r"^ sg13cmos5l_\w+\s+(\w+)\s*\(([^;]*)\);",verilog,re.M):
        for pin,net in re.findall(r"\.(\w+)\(([^()]*)\)",body):
            connection=net.strip().lstrip("\\")
            indices[inst+"/"+pin]=connection
            if pin not in {"X","Y","L_HI","L_LO","Q"}:
                loads[connection]+=1
    return indices, loads


def covariates(path, indices, loads):
    seq=path["source_path"]
    require(len(seq)>=2 and len(seq)%2==0 and seq[0]["pin"].endswith("/Q") and
            seq[-1]["pin"].endswith("/D"),"incomplete data path")
    launch=path["source_clock_path"][-1]["arrival"]
    capture=path["target_clock_path"][-1]["arrival"]
    wire=0
    max_fanout=0
    for out,into in zip(seq[::2],seq[1::2],strict=True):
        name=out["net"]
        require(indices[out["pin"]]==indices[into["pin"]]==name==into["net"],"disconnected timing path")
        wire+=into["arrival"]-out["arrival"]
        max_fanout=max(max_fanout,loads[name])
    delay=seq[-1]["arrival"]-launch
    require(0<=wire<=delay and max_fanout>0, "invalid delay or fanout")
    return dict(logic_stages=len(seq)//2-1,wire_fraction=round(wire/delay,9),fanout=max_fanout,
                clock_skew_ps=round((capture-launch)*1e12,3))


def extract(raw,verilog,groups,expected):
    indices,loads=graph(verilog)
    paths=json.loads(raw)["checks"]
    result={}
    for lane in range(2,14):
        key=f"capture_{lane:02}"
        candidates=[p for p in paths if groups[p["endpoint"][:-2]]==key]
        require(len(candidates)==8, "missing capture bits")
        worst=min(candidates,key=lambda p:p["slack"])
        require(groups[worst["startpoint"][:-2]]=="launch_"+key[-2:],"path outside the private bank")
        require(round(20000-1e12*worst["slack"],3)==expected[key]["max"],"period feature mismatch")
        result[str(lane)]=covariates(worst,indices,loads)
    return result
