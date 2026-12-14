"""Enumerate every switching reference for the two-pulse DSP protocol."""
import re
from collections import defaultdict

from manufacturing.comparison import CORNERS,fs
from manufacturing.records import digest,formatted,require
from . import paths, replay
from transitions import Signal,logic,expression,BITS,FULL,score


def snapshots(net):
    """Settle actual mux logic on the command, Q0 and Q1 for all 65,536 words."""
    visiting=set()
    data={}
    port=paths.Feedback(3,27)

    def value(w):
        if w in data:
            return data[w]
        require(w not in visiting, "combinational loop")
        visiting.add(w)
        n=net.source.get(w)
        if n and net.out[n]!="Q":
            pin=net.out[n]
            expr=expression(net.kind[n],pin)
            args={k:value(wire) for k,wire in net.pins[n].items() if k!=pin}
            before,after=[logic(expr,{k:s[i] for k,s in args.items()}) for i in range(2)]
        else:
            if m:=re.fullmatch(r"q(0|1|14)\[([0-7])\]",w):
                bit=int(m[2])
                a,b=BITS[bit],BITS[bit+8]
                first,second=b,a if m[1]=="0" else a^b
            elif w=="extra" or re.fullmatch(r"count\[[0-2]\]",w):
                first,second=0,FULL if w=="count[0]" else 0
            else:
                require(not n,"foreign control register "+w)
                first,second=port.assignment(w,-1)
            before,after=Signal(first,FULL^(first^second)),Signal(second,FULL)
        require(not (before.value^after.value)&before.stable,"unstable side logic")
        visiting.remove(w)
        data[w]=(before,after)
        return data[w]

    ends={}
    for lane in (0,1,14,15):
        for bit in range(8 if lane!=15 else 4):
            q=(f"q{lane}[{bit}]" if lane!=15 else f"count[{bit}]" if bit<3 else "extra")
            cap=net.source[q]
            w=net.pins[cap]["D"]
            before,after=value(w)
            if lane==15:
                expected=(FULL if bit==0 else 0,FULL if bit<=1 else 0)
            elif lane==0:
                expected=(BITS[bit],)*2
            else:
                expected=(BITS[bit]^BITS[bit+8],BITS[bit+8])
            require((before.value,after.value)==expected,"control function")
            changing=before.value^after.value
            require(changing|before.stable==FULL,"unresolved quiet reference")
            if changing:
                ends[lane,bit]=cap,w,changing
    require(len(ends)==17,"expected sixteen XOR bits and one monitor transition")
    return ends,{k:(b.value,a.value,b.stable) for k,(b,a) in data.items()}


def split(row,values,mask):
    pieces=[mask]
    for wire in sorted(set(row["side"].values())):
        pre,_,stable=values[wire]
        require(stable&mask==mask,"unsafe side split")
        pieces=[part for m in pieces for part in (m&pre,m&~pre) if part]
    return pieces


def enumerate_controls(net,tables):
    ends,values=snapshots(net)
    result=[]
    for (lane,bit),(cap,w,changed) in ends.items():
        covered=0
        for path in paths.trace_back(net,values,w,changed,monitor=lane==15):
            require(net.pins[path.launch]["Q"]==("count[0]" if lane==15 else f"q{lane}[{bit}]"),
                    "wrong changing source")
            info=(path,{c:score(t,path,cap) for c,t in tables.items()},cap,values)
            first=(path.mask&-path.mask).bit_length()-1
            row=paths.describe(net,lane,bit,first,info)
            for mask in split(row,values,path.mask):
                require(not covered&mask,"control overlap")
                covered |= mask
                word=(mask&-mask).bit_length()-1
                item=paths.describe(net,lane,bit,word,info)
                require(all((values[item["side"][k]][0]&mask)==mask*v
                            for k,v in item["case"].items()),"unfixed input")
                result.append((mask,item))
        require(covered==changed,"unassigned switching reference")
    return result


def requests(controls):
    return {f"r{i:03}-{c}":(row,replay.command(row,c))
            for i,(_,row) in enumerate(controls) for c in CORNERS}


def gates_for_controls(controls):
    pool=defaultdict(list)
    for mask,row in controls:
        w=(mask&-mask).bit_length()-1
        pool[w%256,w//256].append(row)
    return pool


def controls_for_words(controls,words):
    pool=defaultdict(list)
    for w in sorted(set(words)):
        for m,path in controls:
            if m>>w&1:
                pool[w%256,w//256].append(path)
        require(len(pool[w%256,w//256])==1+2*(w%256).bit_count(),"missing reference probe")
    return pool


def timing(controls,raw):
    """Maximum of every active reference, every SDF upper end and directed STA."""
    from characterization.paired.replay import evaluate
    q=requests(controls)
    require(set(q)==set(raw),"reference reports")
    ceilings={c:[0]*65536 for c in CORNERS}
    rows=[]
    for i,(mask,row) in enumerate(controls):
        detail={}
        for c in CORNERS:
            uid=f"r{i:03}-{c}"
            result=evaluate("period",row,raw[uid])
            require(result["status"]=="exact" and result["required_fs"]>0,"unresolved "+uid)
            sdf=fs(row["timing"][c]["period_ps"][1])
            limit=max(result["required_fs"],sdf)
            detail[c]=dict(directed_fs=result["required_fs"],sdf_upper_fs=sdf,limit_fs=limit,
                           command=digest(q[uid][1].encode()),report=digest(raw[uid].encode()))
            buf=mask.to_bytes(8192,"little")
            curve=ceilings[c]
            for j,b in enumerate(buf):
                while b:
                    word=8*j+(b&-b).bit_length()-1
                    curve[word]=max(limit,curve[word])
                    b&=b-1
        rows.append(dict(path=row,timing=detail,members=mask.bit_count(),
                         word=(mask&-mask).bit_length()-1,mask_sha256=digest(mask.to_bytes(8192,"little"))))
    require(all(min(v)>0 for v in ceilings.values()),"missing pulse reference")
    return rows,ceilings


def summary(curve):
    return {c:dict(min_fs=min(v),max_fs=max(v),distinct=len(set(v)),sha256=digest(formatted(v)))
            for c,v in curve.items()}
