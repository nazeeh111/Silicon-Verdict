"""Verify ngspice and the actual IHP low-voltage models before testing any path."""
from pathlib import Path
import json
import math
import os
import re
import subprocess

from manufacturing.records import digest,formatted,require,REV
from asic.accumulator.study import pack,unpack

ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/"build/transient"
PDK=BASE/"ihp"
TECH=PDK/"ihp-sg13cmos5l/libs.tech"
LIB=PDK/"ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/spice/sg13cmos5l_stdcell.spice"
BIN=BASE/"local"
EXE=BIN/"bin/ngspice"
OUT=BASE/"reports"
VIEWS={"ff":("1.32",-40),"tt":("1.20",25),"ss":("1.08",125)}
OPTIONS={"base":("1e-4","1"),"fine":("2e-5","0.5")}


def tools():
    sha=subprocess.check_output(["git","-C",PDK,"rev-parse","HEAD"],text=True).strip()
    require(sha==REV,"PDK checkout")
    subprocess.run(["git","-C",PDK,"diff","--exit-code","HEAD"],check=True)
    version=subprocess.check_output([EXE,"--version"],text=True)
    require("ngspice-46" in version,"ngspice revision")
    spec=json.loads((ROOT/"characterization/cmos5l.json").read_bytes())
    expected=spec["files"].get("spice/sg13cmos5l_stdcell.spice")
    require(digest(LIB.read_bytes())==expected,"changed library")
    osdi={name:digest((BIN/(name+".osdi")).read_bytes()) for name in ("psp103","psp103_nqs")}
    return dict(ngspice="ebdaf58ec76a06ffaac7e0f138360dd1cf5ee4b6",pdk=REV,osdi=osdi,cells=expected,
                executable=digest(EXE.read_bytes()),openvaf=(BIN/"openvaf.version").read_text().strip())


def selected_library(types):
    # A raw replay needs only the byte-identical cell schematics. A live run
    # separately checks the full, clean PDK checkout in tools().
    from characterization.library import CMOS, FIVE
    name="spice/sg13cmos5l_stdcell.spice"
    src=LIB if LIB.is_file() else CMOS/name
    require(digest(src.read_bytes())==FIVE["files"][name],"changed cell schematics")
    blocks=re.findall(r"(?ims)^\.subckt\s+(\S+)(.*?^\.ends[^\n]*$)",src.read_text())
    items={k:".subckt "+k+text for k,text in blocks if k in types}
    require(set(items)==set(types),"missing subcircuit")
    return "\n".join(items[k] for k in sorted(items))


def startup(text):
    labels=[s.strip() for s in text.splitlines()
            if re.search(r"fatal|error|warning|singular|abort",s,re.I)]
    if not labels:
        return None
    warning="Warning: Dynamic gmin stepping failed"
    pattern=("Note: Starting dynamic gmin stepping",warning,
             "Note: Starting true gmin stepping","Note: True gmin stepping completed",
             "Initial Transient Solution","No. of Data Rows","SV_TRANSIENT_COMPLETE")
    where=[text.find(s) for s in pattern]
    require(labels==[warning] and all(text.count(s)==1 for s in pattern)
            and min(where)>=0 and where==sorted(where), "unresolved solver diagnostic "+str(labels[:5]))
    return list(pattern[:4])


def simulate(tag,deck,columns,timeout=1200,*,io_models=False):
    dest=BASE/"jobs"/tag
    dest.mkdir(exist_ok=False,parents=True)
    model=TECH/"ngspice/models"
    (dest/"models").symlink_to(model,target_is_directory=True)
    compiled=("psp103","psp103_nqs")+(("r3_cmc","mosvar") if io_models else ())
    (dest/".spiceinit").write_text("setcs sourcepath = ( $sourcepath ./models )\n"+
        "".join(f"osdi '{BIN}/{k}.osdi'\n" for k in compiled))
    (dest/"test.cir").write_text(deck)
    p=subprocess.run([EXE,"-b","test.cir"],env=dict(os.environ,HOME=str(dest),LC_ALL="C"),
            cwd=dest,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout,text=True)
    (dest/"log").write_text(p.stdout)
    try:
        initial=startup(p.stdout)
        require(p.returncode==0 and "SV_TRANSIENT_COMPLETE" in p.stdout and
                (dest/"raw.dat").is_file(),"simulator execution")
    except ValueError as error:
        raise ValueError(tag+" "+str(error)+"\n"+p.stdout[:1100]+"\n"+p.stdout[-900:]) from error
    raw=(dest/"raw.dat").read_text()
    data=parse(raw,columns)
    rows=re.findall(r"No. of Data Rows *: *([0-9]+)",p.stdout)
    require(rows==[str(len(data))],"trace output length")
    receipt=dict(input_sha256=digest(deck.encode()),columns=columns,trace=pack(raw),rows=len(data))
    if initial:
        receipt["solver_messages"]=initial
        print(tag,"DC initialization",initial,flush=True)
    return data,receipt


def parse(raw,columns):
    data=[]
    for line in raw.splitlines():
        values=list(map(float,line.split()))
        require(len(values)==len(columns)+1 and all(map(math.isfinite,values)) and
                (not data or values[0]>data[-1][0]),"trace data")
        data.append(values)
    require(len(data)>=20,"short transient")
    return data


def crossing(data,index,level,rise=True):
    points=[]
    for a,b in zip(data,data[1:]):
        if (a[index]<level<=b[index]) if rise else (a[index]>level>=b[index]):
            points.append((a[0]+(b[0]-a[0])*(level-a[index])/(b[index]-a[index]))*1e12)
    return points


def pilot(corner,quality):
    v,temp=VIEWS[corner]
    tol,step=OPTIONS[quality]
    columns=["in","small","large","rc","current"]
    return f"""SV5 inverter split and RC test
.lib models/cornerMOSlv.lib mos_{corner}
.temp {temp}
.option reltol={tol} abstol=1e-14 vntol=1e-7
{selected_library({"sg13cmos5l_inv_1"})}
Vdd rail 0 {v}
Vdrive in 0 PULSE(0 {v} 500p 20p 20p 1500p 5000p)
X1 small in rail 0 sg13cmos5l_inv_1
X2 large in rail 0 sg13cmos5l_inv_1
C1 small 0 2f
C2 large 0 15f
Vc rc_in 0 PULSE(0 {v} 500p 0.1p 0.1p 2200p 5000p)
Rcheck rc_in rc 1k
Ccheck rc 0 100f
.control
set wr_singlescale
set numdgt=12
tran {step}p 3500p 0 {step}p
wrdata raw.dat v(in) v(small) v(large) v(rc) i(Vdd)
echo SV_TRANSIENT_COMPLETE
quit
.endc
.end
""",columns


def score(data,corner):
    v=float(VIEWS[corner][0])
    require(abs(data[-1][0]-3.5e-9)<1e-16,"truncated result")
    a,=crossing(data,1,v/2)
    b,=crossing(data,1,v/2,False)
    rc,=crossing(data,4,v/2)
    require(abs(a-510)<0.01 and abs(b-2030)<0.01 and abs(rc-500.05-100*math.log(2))<0.1,
            "time scale, edge or RC check failed")
    x=[]
    for k in (2,3):
        lo,=crossing(data,k,v/2,False)
        hi,=crossing(data,k,v/2)
        require(0<lo-a<1000 and 0<hi-b<1000 and data[-1][k]>.98*v,"inverter")
        x.append([round(1000*t) for t in (lo-a,hi-b)])
    require(all(i<j for i,j in zip(*x)),"larger load did not increase both delays")
    return dict(rc_crossing_fs=round(rc*1000),small_fs=x[0],large_fs=x[1])


def run_pilot():
    meta=tools()
    print(meta,flush=True)
    records={}
    for corner in VIEWS:
        items={}
        for q in OPTIONS:
            deck,columns=pilot(corner,q)
            data,raw=simulate(corner+"_"+q,deck,columns)
            result=score(data,corner)
            print(corner,q,result,flush=True)
            items[q]=dict(raw,summary=result)
        for name in ("small_fs","large_fs"):
            require(all(abs(a-b)<=500 for a,b in zip(*(item["summary"][name] for item in items.values()))),
                    "timestep dependence")
        records[corner]=items
    OUT.mkdir(parents=True,exist_ok=True)
    meta.update(schema="sv5-inverter-check-v1",evidence="circuit_simulation",
                physical=False,authorized=False,records=records)
    (OUT/"pilot.json").write_bytes(formatted(meta))


if __name__=="__main__":
    run_pilot()
