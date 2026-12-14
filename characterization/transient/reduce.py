"""Preserve sequential feedback, the actual clock tree and distributed signal RC.

The cut is on outgoing fanout. Every gate feeding the observed state, including
every stateful predecessor, is retained. External loads are explicitly modeled.
"""
from collections import Counter,defaultdict
from decimal import Decimal as D
from functools import lru_cache
from pathlib import Path
import re

from asic.recurrence.paths import Network
from characterization.charge.model import blocks,prop
from characterization.toggle.run import library
from characterization.wires.spef import transform,NOMINAL
from manufacturing.records import require,formatted,digest
from . import simulator


@lru_cache(None)
def cells(corner):
    text=library(corner).read_text()
    require('capacitive_load_unit (1,pf);' in text,"unrecognized Liberty units")
    return {k:blocks(v,"pin",4) for k,v in blocks(text,"cell",2).items()}


def load(corner,kind,pin):
    body=cells(corner)[kind][pin]
    require(prop(body,"direction")=="input","expected receiver")
    value=D(prop(body,"capacitance"))
    require(0<value<1,"pin load in pF")
    return value


def closure(net,bits,expected=124):
    """Least closed set of cell instances containing the specified Q sources."""
    gates=set()
    visited=set()
    ports=set()

    def visit(wire):
        if wire in visited:
            return
        visited.add(wire)
        g=net.source.get(wire)
        if g is None:
            require(re.fullmatch(r"clk|rst_n|ena|uio?_in\[[0-7]\]",wire),"unbound "+wire)
            ports.add(wire)
            return
        require(net.pins[g][net.out[g]]==wire,"alias in structural closure")
        gates.add(g)
        for k,v in net.pins[g].items():
            if k!=net.out[g]:
                visit(v)

    state={i:n for n,(i,p) in net.registers.items()}
    require(len(state)==expected and set(bits)<=set(state),"invalid state")
    for i in bits:
        visit(net.pins[state[i]]["Q"])
    require("clk" in ports and "rst_n" in ports,"incomplete closure")
    kept={i:v for i,v in state.items() if v in gates}
    require(all(set(net.pins[g].values())<=visited for g in gates),"unmatched gate input")
    return gates,visited,ports,kept


def parse(net,raw,verilog):
    aliases=dict(re.findall(r"assign (uio_(?:oe|out)\[[0-7]\]) = (net[0-9]*);",verilog.decode()))
    transformed,info=transform(raw,NOMINAL)
    require(transformed==raw and b'"PIN_CAP NONE"' in raw,"unexpected SPEF")
    head,*segments=raw.decode("ascii").split("*D_NET ")
    names={k:v.replace("\\","") for k,v in re.findall(r"^\*(\d+) (\S+)$",head,re.M)}
    owner={}
    endpoints={}
    nets={}
    pairs=defaultdict(list)
    for part in segments:
        tag,body=part.split("\n",1)
        name=names[tag.split()[0][1:]]
        links,tail=body.split("*CAP\n")
        caps,tail=tail.split("*RES\n")
        res,_=tail.split("*END\n")
        wires=[]
        terminals=[]
        ground=[]
        adjacency=defaultdict(set)
        drivers=[]
        for row in links.splitlines()[1:]:
            fields=row.split()
            tag,node,kind=fields[:3]
            if tag=="*P":
                require(node==name or (kind=="O" and aliases.get(node)==name),"wrong port")
                terminals.append((node,None,node,kind,None))
                if kind=="I":
                    drivers.append(node)
            else:
                require(tag=="*I" and fields[3]=="*D","connection format")
                cell,pin=node[1:].split(":")
                g=names[cell]
                require(g in net.pins and net.pins[g][pin]==name and
                        fields[4]==net.kind[g],"wire/instance disagreement "+name+" "+g+" "+pin)
                require((kind=="O")==(net.out[g]==pin),"pin direction")
                terminals.append((node,g,pin,kind,fields[4]))
                if kind=="O":
                    drivers.append(node)
            key=(g,pin) if tag=="*I" else (None,node)
            require(key not in endpoints,"duplicate pin")
            endpoints[key]=node
        require(len(drivers)==1,"single driver")
        for row in res.splitlines():
            _,a,b,v=row.split()
            require(D(v)>0 and a!=b,"resistive edge")
            adjacency[a].add(b)
            adjacency[b].add(a)
            wires.append((a,b,v))
        todo=drivers[:]
        reached=set()
        while todo:
            q=todo.pop()
            if q not in reached:
                reached.add(q)
                todo.extend(adjacency[q]-reached)
        require(set(adjacency)==reached and all(q[0] in reached for q in terminals),
                "disconnected pin on "+name)
        for n in reached:
            require(n not in owner,"shared conductive node")
            owner[n]=name
        for row in caps.splitlines():
            values=row.split()
            if len(values)==3:
                _,a,v=values
                require(a in reached,"floating capacitor")
                ground.append((a,v))
            else:
                _,a,b,v=values
                pairs[tuple(sorted([a,b]))].append((name,v))
        require(name not in nets,"duplicate SPEF net")
        nets[name]=wires,ground,terminals
    edges=[]
    for (a,b),uses in pairs.items():
        require(len(uses)==2 and {t[0] for t in uses}=={owner[a],owner[b]}
                and owner[a]!=owner[b] and D(uses[0][1])==D(uses[1][1]),"coupling coverage")
        edges.append((a,b,uses[0][1]))
    return nets,edges,owner,endpoints,info


class Circuit:
    def __init__(self,files,bits,*,network=Network,expected=124):
        self.files=files
        self.net=net=network(files[1])
        self.gates,self.kept,self.ports,self.state=closure(net,bits,expected)
        self.nets,self.coupling,self.owner,terminals,self.info=parse(net,files[3],files[1])
        require(self.kept<=self.nets.keys(),"missing extracted net")
        nodes=sorted(q for q,wire in self.owner.items() if wire in self.kept)
        self.node={q:f"n{i}" for i,q in enumerate(nodes)}
        self.pin={k:self.node[q] for k,q in terminals.items() if q in self.node}
        self.types={net.kind[g] for g in self.gates}
        self.stats=dict(cell_types=dict(sorted(Counter(net.kind[g] for g in self.gates).items())),
                        cells=len(self.gates),registers=sorted(self.state),nets=len(self.kept),
                        nodes=len(nodes),ports=sorted(self.ports),spef=digest(files[3]),
                        gate_netlist=digest(files[1]),design=files[0]["gds_sha256"])
        self.bindings={p:self.pin[None,p] for p in sorted(self.ports)}
        self.subckts=simulator.selected_library(self.types)
        formals=dict(re.findall(r"(?im)^\.subckt (\w+) ([^\n]+)$",self.subckts))
        self.logic=[]
        for i,g in enumerate(sorted(self.gates)):
            kind=net.kind[g]
            pins=formals[kind].split()
            require(set(pins)==set(net.pins[g])|{"VDD","VSS"} and len(set(pins))==len(pins),
                    "formal mismatch "+kind)
            values=["rail" if p=="VDD" else "0" if p=="VSS" else self.pin[g,p] for p in pins]
            self.logic.append("Xg"+str(i)+" "+" ".join(values)+" "+kind)
        counts={k:len(v.splitlines()) for k,v in re.findall(
            r"(?ims)^\.subckt (\w+) [^\n]+\n(.*?)^\.ends",self.subckts)}
        self.stats["transistor_calls"]=sum(counts[net.kind[g]] for g in self.gates)
        self.stats["cell_library"]=digest(self.subckts.encode())

    def wires(self,corner,cut="1"):
        require(cut in ("0.8","1","1.2"),"unexpected load scale")
        lines=[]
        counts=Counter()
        sums=defaultdict(D)

        def cap(group,a,b,v):
            if D(v)>0:
                counts[group]+=1
                sums[group]+=D(v)
                lines.append(f"C{len(lines)} {self.node[a]} {self.node[b] if b else '0'} {D(v):f}p")

        for net in sorted(self.kept):
            resistors,ground,pins=self.nets[net]
            for a,b,v in resistors:
                lines.append(f"R{len(lines)} {self.node[a]} {self.node[b]} {v}")
                counts["resistors"]+=1
            for a,v in ground:
                cap("ground",a,None,v)
            for q,g,p,role,kind in pins:
                if g is not None and g not in self.gates:
                    require(role=="I","cut through a driver")
                    cap("omitted_pin",q,None,format(load(corner,kind,p)*D(cut),"f"))
        for a,b,v in self.coupling:
            x,y=a in self.node,b in self.node
            if x and y:
                cap("internal",a,b,v)
            elif x or y:
                cap("cut_to_ground",a if x else b,None,format(D(v)*D(cut),"f"))
        require(min(counts[k] for k in ("resistors","ground","omitted_pin","internal","cut_to_ground"))>0,
                "incomplete boundary model")
        info=dict(self.stats,counts=dict(counts),cap_pf={k:str(v) for k,v in sums.items()},
                  boundary_scale=cut,library=digest(library(corner).read_bytes()))
        return "\n".join([self.subckts,*self.logic,*lines]),info
