"""Bit-parallel settled reference. Each integer bit is a separate transaction."""
from functools import lru_cache
from hashlib import sha256
import re

from manufacturing.prove import state_map
from .model import (LANES, categories, compute, expr, loads, physical, require, vectors)


def transactions(source):
    return [(lane,trial,quiet,a,b,a if quiet else c,b if quiet else d)
            for lane in LANES for trial,(a,b,c,d) in enumerate(source)
            for quiet in (False,True)]


def word_table(cases,ring):
    """Construct flip-flop states directly from the protocol, with no gate simulation."""
    words=[dict() for _ in range(3)]
    full=(1<<len(cases))-1

    def packed(values):
        return tuple(int.from_bytes(bytes(sum(((v>>j)&1)<<i for i,v in enumerate(values[k:k+8]))
                                          for k in range(0,len(values),8)), "little") for j in range(8))

    def constant(byte):
        return tuple(full if (byte>>j)&1 else 0 for j in range(8))

    for index,name in enumerate(("a0","b0","a1","b1"),3):
        data=packed([q[index] for q in cases])
        for snapshot in words:
            snapshot[name]=data
    active={n:sum(1<<j for j,t in enumerate(cases) if t[0]==n) for n in range(15)}
    answers=[]
    for k in range(2):
        a,b=3+2*k,4+2*k
        answers.append([packed([(x*q[a]+y*q[b])&255 for q in cases]) for x,y in ((1,1),(3,5))])
    for tick,state in enumerate(words):
        if ring:
            state["monitor.lo"]=constant((1<<(tick+6))-1)
            state["monitor.hi"]=constant(0)
        else:
            state["edges"]=constant(tick+6)
        for n in range(15):
            use=active[n]
            prefix=f"lane_{n}."
            for letter in ("ab" if n else "a"):
                arg=state[letter+("0" if tick==0 else "1")]
                state[prefix+letter+"_q"]=tuple(w&use for w in arg)
            y=answers[int(tick==2)][int(n>=8)]
            state[prefix+"sampled"]=tuple(w&use for w in y)
    uio=packed([192+t[0] for t in cases])
    return words,dict({"rst_n":full,"ena":full},
        **{f"ui_in[{k}]":0 for k in range(8)},**{f"uio_in[{k}]":v for k,v in enumerate(uio)})


def states(label,text,wires,cases,gates,aliases):
    full=(1<<len(cases))-1
    ring=label!="reference"
    groups,pins,_=state_map(text,ring,label=="toggle_area")
    words,inputs=word_table(cases,ring)
    for tick,clock in ((0,0),(1,1),(1,0),(2,1),(2,0)):
        values=dict(inputs,clk=full*clock)
        for index,p in pins.values():
            name=p["Q"].strip().lstrip("\\")
            values[name]=words[tick][groups[index//8]][index%8]

        def value(name):
            if name in values:
                return values[name]
            if name in aliases:
                answer=value(aliases[name])
            else:
                kind,out,port=gates[name]
                answer=compute(expr(kind,out),{k:value(w) for k,w in port.items()},full)
            values[name]=answer
            return answer

        yield [value(w) for w in wires]


def model(label,small=False):
    v,s,design=physical(label)
    gates,aliases,tags,cones=categories(v,label)
    records=sorted(loads(s))
    names=[w for w,*_ in records]
    require(set(tags)<=set(names),"unextracted cone net")
    inputs=vectors()[:2] if small else vectors()
    cases=transactions(inputs)
    snapshots=list(states(label,v,names,cases,gates,aliases))
    rises=[[b&~a for a,b in zip(left,right)] for left,right in zip(snapshots,snapshots[1:])]
    # These checks only refer to the timing window. Failure to observe one
    # expected clock pulse could artificially improve a switching estimate.
    full=(1<<len(cases))-1
    for k,name in enumerate(names):
        if tags.get(name)=="clock":
            require([r[k] for r in rises]==[full,0,full,0],"missing clock edge "+name)
    return dict(label=label,verilog=v,records=records,names=names,design=design,
                cases=cases,snapshots=snapshots,rises=rises,tags=tags,cones=cones)


def transpose(xs,width):
    """Exact bit-matrix transpose in log2(n) parallel swap passes."""
    n=1<<(max(width,len(xs))-1).bit_length()
    require(all(type(x) is int and 0<=x<1<<width for x in xs),"row width")
    a=xs+[0]*(n-len(xs))
    full=(1<<n)-1
    size=1
    while size<n:
        mask=full//((1<<size)+1)
        for i in range(n):
            if not i&size:
                d=((a[i]>>size)^a[i+size]) & mask
                a[i]^=d<<size
                a[i+size]^=d
        size*=2
    return a[:width]


def binary(table,count):
    width=(count+7)//8
    return b"".join(x.to_bytes(width,"little") for plane in table for x in plane)


if __name__=="__main__":
    from .model import PACKAGES
    for label in PACKAGES:
        d=model(label,small=True)
        print(label,len(d["cases"]),len(d["names"]),
              sha256(binary(d["snapshots"],len(d["cases"]))).hexdigest(),flush=True)
