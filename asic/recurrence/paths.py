"""Enumerate every ordered feedback transition and certify single-switch paths."""
from collections import defaultdict
from functools import lru_cache
from itertools import product
import re

from asic.accumulator.paths import Network, Delays, canonical
from characterization.paired.search import (
    FULL, PathRecord, describe, groups, score, margins,
)
from manufacturing.comparison import ARMS as LEGACY, CORNERS
from manufacturing.records import digest, require
from .stage import ARMS, COEFFICIENTS
from transitions import BITS

OLD = {i: ((1,1) if i<8 else (3,5)) for i in range(2,14)}
PANELS = {"legacy": (LEGACY,OLD), "dsp": (ARMS,COEFFICIENTS)}


def coefficient(a,b,x,y):
    return (a*x+b*y)%256


def stimulus(x,y,b,c):
    """Invert the multiplier of the fixed pin operand, never the stored operand."""
    require(all(type(t) is int and 0<=t<=255 for t in (x,y,b,c)) and x%2==1,
            "byte inputs and an invertible coefficient required")
    return ((c-y*b)*pow(x,-1,256))%256


def planes(data):
    """Eight bit planes packed by word index A + 256 B."""
    rows=[bytearray(8192) for _ in range(8)]
    for i,v in enumerate(data):
        for j in range(8):
            if (v>>j)&1:
                rows[j][i//8]|=1<<(i%8)
    return [int.from_bytes(row,"little") for row in rows]


@lru_cache(None)
def census(x,y):
    """Construct a bijection from pairs of states to all pin/preload pairs."""
    require(x%2==y%2==1 and 0<x<256 and 0<y<256,"need odd byte coefficients")
    first=bytearray(65536)
    second=bytearray(65536)
    seen=bytearray(65536)
    changed=quiet=0
    for b,c in product(range(256),repeat=2):
        a=stimulus(x,y,b,c)
        word=a+256*b
        require(not seen[word] and coefficient(a,b,x,y)==c,"inverse collision")
        seen[word]=1
        first[word]=c
        second[word]=coefficient(a,c,x,y)
        require((second[word]==c)==(c==b),"failure to transport a change")
        changed+=int(b!=c)
        quiet+=int(b==c)
    require(all(seen) and (changed,quiet)==(65280,256), "incomplete input population")
    state=planes(first),planes(second)
    bitflips=[a^b for a,b in zip(BITS[8:],state[0])]
    single=[]
    for bit,active in enumerate(bitflips):
        for k,other in enumerate(bitflips):
            if k!=bit:
                active &= FULL^other
        require(active.bit_count()==256, "launch partition")
        single.append(active)
    require(sum(single).bit_count()==2048,"repeated launch pair")
    return dict(ordered=len(first),changed=changed,unchanged=quiet,one_bit=2048,
                first_sha256=digest(first),second_sha256=digest(second)),state,single


class Feedback:
    """Actual Q0 and Q1, including all multi-input changes for the full oracle."""
    mask = FULL

    def __init__(self,x,y):
        _,self.state,self.single=census(x,y)

    def assignment(self,wire,lane):
        wire=canonical(wire)
        if wire in ("ena","rst_n"):
            return FULL,FULL
        if m:=re.fullmatch(r"uio_in\[([0-7])\]",wire):
            value=FULL if 47>>int(m[1])&1 else 0
            return value,value
        if m:=re.fullmatch(r"ui_in\[([0-7])\]",wire):
            v=BITS[int(m[1])]
            return v,v
        if m:=re.fullmatch(r"q(\d+)\[([0-7])\]",wire):
            require(int(m[1])==lane,"foreign register")
            j=int(m[2])
            return BITS[8+j],self.state[0][j]
        raise ValueError("unknown feedback leaf "+wire)

    def answers(self,_):
        return self.state


def trace_back(net,values,wire,keep,*,monitor=False):
    """Walk backwards from the changing D pin, narrowing admissible stimuli.

    Propagate a path through a particular pin only where every other gate
    input is proven stable. All edge polarities are part of the key.
    """
    routes=[]
    def visit(w,edge,mask,hops):
        if not mask:
            return
        before,after,_=values[w]
        require((before^after)&mask==mask and (before&mask)==edge*mask, "edge polarity")
        if w not in net.source:
            raise ValueError("external launch on a held port")
        cell=net.source[w]
        out=net.out[cell]
        if out=="Q":
            require(hops and (w=="count[0]" if monitor else canonical(w).startswith("q")),
                    "invalid launch")
            routes.append(PathRecord(mask,hops[-1][3],cell,hops))
            return
        inputs={pin:wire for pin,wire in net.pins[cell].items() if pin!=out}
        accepted=0
        for pin,arg in inputs.items():
            old,new,_=values[arg]
            eligible=mask&(old^new)
            for q,other in inputs.items():
                if q!=pin:
                    eligible &= values[other][2]
            require(not eligible&accepted,"ambiguous switching arc")
            accepted|=eligible
            for polarity,part in enumerate((eligible&new,eligible&old)):
                if part:
                    visit(arg,polarity,part,((cell,pin,polarity,edge),)+hops)
    a,b,_=values[wire]
    visit(wire,0,keep&b&~a,())
    visit(wire,1,keep&a&~b,())
    return routes


def bank(net,tables,lane,coef):
    pop=Feedback(*coef)
    cone=net.cone(lane)
    values=net.evaluate(lane,cone,pop)
    ends=cone[2]
    sources={net.source[w]:int(canonical(w)[-2]) for w in cone[0] if canonical(w).startswith("q")}
    require(set(sources.values())==set(range(8)), "register bank")
    result=[]
    for i,end in enumerate(ends):
        cap=net.source[f"lane_{lane}.sampled[{i}]"]
        changes=(values[end][0]^values[end][1])&sum(pop.single)
        paths=trace_back(net,values,end,changes)
        seen=0
        candidates=[]
        for p in paths:
            require(not seen&p.mask and (p.mask&pop.single[sources[p.launch]])==p.mask,
                    "nonunique or unreachable path")
            seen|=p.mask
            candidates.append((p,{c:score(tbl,p,cap) for c,tbl in tables.items()},cap,values))
        result.append((candidates,changes))
    return result


def describe_group(net,lanes,bit,mask,quad,ctrl,word,xy):
    a,b=word%256,word//256
    c=coefficient(a,b,*xy)
    d=coefficient(a,c,*xy)
    require(mask>>word&1 and (b^c).bit_count()==1 and (c^d)>>bit&1,
            "witness does not hit both transitions")
    control,pair=margins(quad,ctrl,False)
    chains=[describe(net,k,bit,word,item) for k,item in zip(lanes,quad,strict=True)]
    for row in chains:
        require(canonical(row["path"][0][0])==f"q{row['lane']}[{(b^c).bit_length()-1}]"
                and row["path"][-1][1]==(c>>bit&1), "launch or capture mismatch")
    return dict(target=bit,ab=[a,b],states=[b,c,d],members=mask.bit_count(),launch=(c^b).bit_length()-1,
                mask_sha256=digest(mask.to_bytes(8192,"little")),paths=chains,
                sdf_control_fs=control,sdf_pair_fs=pair)


def edge_key(item):
    return (-item["score_fs"],item["winner"],item["target"],
            item["ab"][0]+256*item["ab"][1])


def frame(files,panel,controls,prior=None,*,catalog=None):
    report,raw,_,_,sdfs=files
    net=Network(raw)
    shared=net.overlap()
    tables={c:Delays(net,sdfs[c]) for c in CORNERS}
    arms,coef=PANELS[panel]
    # Each class may reuse a cone. No mask crosses arithmetic functions.
    results={}
    for key,lanes in arms.items():
        xy=coef[lanes[0]]
        require(all(coef[i]==xy for i in lanes), "mismatched arithmetic")
        banks=[bank(net,tables,i,xy) for i in lanes]
        counts=[]
        best=selection=None
        classes=[]
        for bit in range(8):
            group=[b[bit] for b in banks]
            changed=group[0][1]
            require(all(g[1]==changed for g in group),"different changed outputs")
            valid=0
            num=0
            joint=pair_only=0
            for mask,quad in groups([g[0] for g in group]):
                require(not mask&valid and mask&changed==mask,"overlapping class masks")
                valid|=mask
                num+=1
                control,pair=margins(quad,controls,False)
                pair_only+=mask.bit_count()*int(max(pair)>50000)
                joint+=mask.bit_count()*int(min(control,max(pair))>50000)
                first=(mask&-mask).bit_length()-1
                if catalog is not None:
                    # Preserve the full path class, including every A+256*B word.
                    # Side values at other members may differ. Recompute them on use.
                    words=[]
                    rest=mask
                    while rest:
                        words.append((rest&-rest).bit_length()-1)
                        rest &= rest-1
                    record=describe_group(net,lanes,bit,mask,quad,controls,first,xy)
                    catalog.setdefault(key,[]).append(dict(record,words=words))
                if prior is not None:
                    # No selection on a second implementation.
                    lock=prior[key]
                    if lock and lock["target"]==bit:
                        a,b=lock["ab"]
                        word=a+256*b
                        if mask>>word&1:
                            require(selection is None,"nonunique frozen selection")
                            selection=describe_group(net,lanes,bit,mask,quad,controls,word,xy)
                            w=lock["winner"]
                            selection.update(winner=w,score_fs=min(control,pair[w]))
                    continue
                classes.append([bit,first,mask.bit_count(),control,*pair,digest(mask.to_bytes(8192,"little"))])
                for w in range(2):
                    option=dict(target=bit,ab=[first%256,first//256],winner=w,score_fs=min(control,pair[w]))
                    if best is None or edge_key(option)<edge_key(best):
                        best=option
                        selection=describe_group(net,lanes,bit,mask,quad,controls,first,xy)
                        selection.update(best)
            counts.append(dict(bit=bit,changed=changed.bit_count(),stable=valid.bit_count(),
                               classes=num,pair_only=pair_only,joint=joint))
        results[key]=dict(coefficients=list(xy),lanes=list(lanes),provenance=census(*xy)[0],
                          counts=counts,selected=selection,classes=classes)
    return dict(schema="sv5-interval-screen-1",evidence="asic_model",device_tested=False,
                gds_sha256=report["gds_sha256"],role="development" if prior is None else "retained",
                references=controls,shared_types=shared["shared_types"],panel=panel,arms=results)
