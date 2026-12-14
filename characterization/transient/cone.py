"""Transient simulation of the closed DSP slice, kept separate from chip tests."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import math
import re
import time
from pathlib import Path

from asic.recurrence import evidence,replay,stage
from characterization.library import verify
from manufacturing.records import formatted,digest,require
from . import simulator as sim
from .reduce import Circuit

HOME=Path(__file__).resolve().parent
ARCHIVE=HOME/"records"
SETTINGS={"base":("1e-4","8"),"fine":("2e-5","4")}
TARGET=[81,89,97,105]
MONITOR=[120,121,122,123]
FIRST=14500
WIDE=6000
PATIENT=30000
LANES=[10,13,11,12]


def preparation(launch):
    require(launch in (FIRST,FIRST+4500,PATIENT),"unknown preparation")
    if launch==PATIENT:
        return [1500,11000,20500],[3000,12500,22000]
    return [1500,5500,9250],[3000,7000,11000]


def table(clock=50,period=WIDE,monitor=False,launch=FIRST):
    pre,(load,clear,command)=preparation(launch)
    require(clock in (50,250) and type(period) is int and 450<=period<=WIDE,
            "pulse settings")
    # Each PWL edge is specified by its midpoint in ps.
    pulses=[(t,1000) for t in pre]+[(launch,min(1000,period/2)),
            (launch+period,min(1000,period/2))]
    if monitor:
        pulses.append((launch+period*2,1000))
    ctrl=[(0,0),(load,31),(clear,48),(command,47)]
    operand=[(0,0),(load,2),(clear,205)]
    io={"ena":[(0,1)],"rst_n":[(0,0),(3000,1)],
        "clk":[(0,0)]+[e for start,length in pulses for e in ((start,1),(start+length,0))]}
    for kind,vals in [("ui_in",operand),("uio_in",ctrl)]:
        for j in range(8):
            io[f"{kind}[{j}]"]=[(t,x>>j&1) for t,x in vals]
    return io,pulses[-1][0]+3500


def drive(index,port,node,pattern,v,slew):
    old=pattern[0][1]
    voltage=lambda val:v if val else "0"
    times=[(0,old)]
    for midpoint,x in pattern[1:]:
        if x!=old:
            times.extend([(midpoint-slew/2,old),(midpoint+slew/2,x)])
            old=x
    require(all(a[0]<b[0] for a,b in zip(times,times[1:])), "slew collision "+port)
    body=(voltage(old) if len(times)==1 else
          "PWL("+" ".join(f"{t:.15g}p {voltage(x)}" for t,x in times)+")")
    return f"Vin{index} {node} 0 {body}"


def configuration(circuit,corner,quality,cut="1",clock=50,period=WIDE,monitor=False,high_guess=False,launch=FIRST):
    voltage,temp=sim.VIEWS[corner]
    tol,step=SETTINGS[quality]
    block,metadata=circuit.wires(corner,cut)
    inputs,stop=table(clock,period,monitor,launch)
    if launch!=FIRST:
        metadata["first_ps"]=launch
    lines=[drive(i,p,v,inputs[p],voltage,clock if p=="clk" else 50)
           for i,(p,v) in enumerate(circuit.bindings.items())]
    watch={"clk":"v("+circuit.bindings["clk"]+")","current":"i(Vdd)"}
    for index,device in sorted(circuit.state.items()):
        for pin in ("CLK","Q","D"):
            watch[f"{index}_{pin}"]="v("+circuit.pin[device,pin]+")"
    require(len(watch)==len(set(watch.values())),"merged observables")
    metadata.update(quality=quality,clock_ps=clock,corner=corner,limit_ps=stop,period_ps=period,
                    monitor=monitor,observables=watch)
    if high_guess:
        metadata["starting_guess"]="all_q_high"
        lines.extend(f".nodeset {v}={voltage}" for k,v in watch.items() if k.endswith("_Q"))
    body=f"""SV5 sequential closure {corner} {quality}
.lib models/cornerMOSlv.lib mos_{corner}
.temp {temp}
.option reltol={tol} abstol=1e-14 vntol=1e-7
{block}
Vdd rail 0 {voltage}
{chr(10).join(lines)}
.control
set wr_singlescale
set numdgt=10
tran {step}p {stop}p 0 {step}p
wrdata raw.dat {' '.join(watch.values())}
echo SV_TRANSIENT_COMPLETE
quit
.endc
.end
"""
    return body,list(watch),metadata


def level(data,index,v,t):
    row=min(data,key=lambda r:abs(r[0]*1e12-t))
    require(abs(row[0]*1e12-t)<=10,"missing checkpoint")
    x=row[index]/v
    return 0 if -.1<=x<=.2 else 1 if .8<=x<=1.1 else None


def edges(data,idx,v,rise,start,end):
    return [n for n in sim.crossing(data,idx,v*.5,rise) if start<n<end]


def charge(data,index,v,start,stop):
    # PWL trapezoid integral, rail only. ngspice counts current into Vdd.
    total=0
    for a,b in zip(data,data[1:]):
        left,right=a[0]*1e12,b[0]*1e12
        x,y=max(start,left),min(stop,right)
        if y>x:
            scale=((x+y)/2-left)/(right-left)
            total+=-v*(a[index]+scale*(b[index]-a[index]))*(y-x)
    return round(total*1e6)  # pJ to aJ


def result(data,columns,info):
    v=float(sim.VIEWS[info["corner"]][0])
    period=info["period_ps"]
    launch=info.get("first_ps",FIRST)
    end=info["limit_ps"]
    monitor=info["monitor"]
    positions={k:i+1 for i,k in enumerate(columns)}
    require(data[0][0]==0 and abs(data[-1][0]*1e12-end)<.1,"incomplete transient")
    input_edges=edges(data,positions["clk"],v,True,0,end)
    when=preparation(launch)[0]+[launch,launch+period]+([launch+2*period] if monitor else [])
    require(len(input_edges)==len(when) and all(abs(a-b)<.1 for a,b in zip(input_edges,when)),
            "wrong clock stimulus")
    points=[(launch-400,0),(launch+period-400,1),(launch+period+2900,2)]
    if monitor:
        points.append((launch+2*period+2900,3))
    observed={}
    local={}
    for bit in info["registers"]:
        q=positions[f"{bit}_Q"]
        ck=positions[f"{bit}_CLK"]
        d=positions[f"{bit}_D"]
        up=edges(data,ck,v,True,0,end)
        down=edges(data,ck,v,False,0,end)
        require(len(up)==len(down)==len(when) and
                all(x<y for x,y in zip(up,down)) and
                all(x<y for x,y in zip(down,up[1:])),"missing or distorted local clock")
        observed[str(bit)]=[level(data,q,v,t) for t,count in points]
        expected=[stage.words(205,2,n)[bit//8]>>(bit%8)&1 for t,n in points]
        require(observed[str(bit)]==expected,f"Q{bit} {observed[str(bit)]} expected {expected}")
        local[str(bit)]=dict(high_fs=min(round((fall-rise)*1000) for rise,fall in zip(up,down)),
                            low_fs=min(round((rise-fall)*1000) for rise,fall in zip(up[1:],down)),
                            launch_fs=round((up[3]-launch)*1000))
        if monitor:
            continue
        require(level(data,d,v,launch-400)==(stage.words(205,2,1)[bit//8]>>(bit%8)&1)
                and level(data,d,v,launch+period-400)==(stage.words(205,2,2)[bit//8]>>(bit%8)&1),
                f"bad feedback level at D{bit}")
    traces={}
    if not monitor:
        for lane in LANES:
            k=str(8*lane)
            j=str(8*lane+1)
            g=local[k]["launch_fs"]
            dest=local[j]["launch_fs"]
            def event(label,rise):
                idx=positions[label]
                window=launch-150,launch+period-350
                main=edges(data,idx,v,rise,*window)
                other=edges(data,idx,v,not rise,*window)
                require(len(main)==1 and not other,"crossings "+label+" "+str([main,other]))
                return round((main[0]-launch)*1000)
            q=event(k+"_Q",True)
            changed=event(j+"_D",False)
            require(g<q<changed and changed>dest,"unphysical pin order")
            traces[str(lane)]=dict(clock_q_fs=q-g,data_fs=changed-q,skew_fs=dest-g,
                                    effective_fs=changed-dest)
    t=[traces[str(l)]["effective_fs"] for l in LANES] if traces else []
    return dict(states=observed,clock=local,paths=traces,
                skew_minus_binary_fs=[t[2]-t[0],t[3]-t[1]] if t else [],
                rail_window_ps=[launch-500,end-200],
                rail_aj=charge(data,positions["current"],v,launch-500,end-200))


def simulate(circuit,corner,quality,cut,clock,tag,monitor=False):
    start=time.monotonic()
    deck,columns,details=configuration(circuit,corner,quality,cut,clock,monitor=monitor,high_guess=tag.endswith("-initial"))
    print("Starting",tag,details["cells"],details["transistor_calls"],details["nodes"],
          digest(deck.encode()),flush=True)
    trace,record=sim.simulate(tag,deck,columns,timeout=3200)
    report=result(trace,columns,details)
    print(tag,"seconds",round(time.monotonic()-start,1),report["paths"],
          report["skew_minus_binary_fs"],"rail aJ",report["rail_aj"],flush=True)
    out=dict(record,network=details,analysis=report,physical=False,evidence="reduced_circuit_simulation",
             approved=False,protocol=digest((HOME/"protocol.md").read_bytes()),
             slew=digest((HOME/"slew.md").read_bytes()),tools=sim.tools())
    (sim.OUT/(tag+".json")).write_bytes(formatted(out))


def schedule():
    for c in sim.VIEWS:
        for mode,quality,cut,slew in (("base","base","1",50),("fine","fine","1",50),
                                      ("light","base","0.8",50),("heavy","base","1.2",50),
                                      ("slowedge","base","1",250),("initial","base","1",50),("monitor","base","1",250)):
            yield c,quality,cut,slew,c+"-"+mode,mode=="monitor"


def run(kind,fetch):
    verify(fetch)
    fixed=replay.frozen()["two"]
    source=evidence.record("two",fetch)
    require(fixed["net"]==source[0]["netlist"] and b"set_clock_transition 0.1500" in source[2],
            "layout changed")
    sim.OUT.mkdir(parents=True,exist_ok=True)
    panel=Circuit(source,TARGET)
    require(panel.stats["registers"]==sorted(TARGET+[k-1 for k in TARGET]) and
            panel.stats["cells"]==197,"not the closed DSP cone")
    if kind=="trial":
        simulate(panel,"tt","base","1",50,"trial")
    elif kind=="panel":
        check=Circuit(source,MONITOR)
        require(check.stats["registers"]==MONITOR,"counter closure")
        def job(params):
            c,q,cut,clock,tag,m=params
            simulate(check if m else panel,c,q,cut,clock,tag,m)
        with ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(job,schedule()))
    else:
        raise ValueError("unknown stage")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind",choices=["trial","panel"])
    parser.add_argument("--fetch",action="store_true")
    a=parser.parse_args()
    run(a.kind,a.fetch)
