"""SV5 typed trial archive. No physical devices are opened from this module."""
from collections import defaultdict
from functools import lru_cache
import json
import re
from pathlib import Path

from firmware import feedback
from ..model import (names,number,positive,label,byte_array,digest,sha,dumps,loads,utc,require)
from ..trace import pair

HERE=Path(__file__).resolve().parent
PROFILES="bf7d7e93f350b3337507c4f8dbff334e13afb1a4993ac77880ae17e795220c1f"
SETTINGS=("layout run_id condition_id lab_id lot_id device_id calibration "
          "voltage_mv temperature_c tolerance_mv tolerance_c sweep_ps guard_ps repeats seed")
CLASS={"sv5_fixture":"synthetic_fixture","sv5_operator_plan":"declared_asic_data"}
BINDING="integrated_gds_sha256 post_integration_forecast_sha256 interface_sha256"
RX=r"[0-9a-f]{64}"


def profile(layout):
    b=(HERE/"profiles.json").read_bytes()
    require(digest(b)==PROFILES and layout in loads(b),"wrong profile")
    return loads(b)[layout]


def bind(settings,procedure,integration=None):
    names(settings,SETTINGS)
    p=profile(settings["layout"])
    plan=dict(settings,schema="sv5-clock-trial-1",endpoint="second_clock_target_bit",
            profile=p,firmware_sha256=sha(Path(feedback.__file__)),procedure_sha256=digest(procedure),
            integration=integration,evidence="sv5_fixture" if integration is None else "sv5_operator_plan",
            authorizes_operation=False)
    validate(plan)
    require(procedure.strip(),"missing procedure")
    return plan


def validate(f):
    names(f,SETTINGS+" schema endpoint profile firmware_sha256 procedure_sha256 integration evidence authorizes_operation")
    require(f["schema"]=="sv5-clock-trial-1" and f["endpoint"]=="second_clock_target_bit"
            and f["authorizes_operation"] is False and f["evidence"] in CLASS and
            f["firmware_sha256"]==sha(Path(feedback.__file__)) and
            re.fullmatch(RX,f["procedure_sha256"]) and dumps(f["profile"])==dumps(profile(f["layout"])),
            "trial identity")
    x=f["integration"]
    if f["evidence"]=="sv5_fixture":
        require(x is None,"unexpected hardware identifier")
    else:
        names(x,BINDING)
        require(all(re.fullmatch(RX,v) for v in x.values()) and len(set(x.values()))==3
                and x["integrated_gds_sha256"]!=f["profile"]["gds"],"missing final geometry or forecast")
    validate_conditions(f, len(f["profile"]["arms"]))


def validate_conditions(f, arm_count):
    """Shared instrument limits for stopped two-pulse readout."""
    require(type(arm_count) is int and arm_count > 0, "trial arms")
    require(all(label(f[k]) for k in ("lab_id","device_id","lot_id","condition_id","run_id")),"identifiers")
    require(positive(f["voltage_mv"]) and positive(f["tolerance_mv"]) and
            number(f["temperature_c"]) and positive(f["tolerance_c"]),"environment")
    c=f["calibration"]
    names(c,"id valid_from valid_until min_period_ps min_high_ps min_low_ps low_max_mv "
            "high_min_mv threshold_mv u_clock_mv min_clock_mv max_clock_mv max_sample_ps "
            "u_ps u_mv u_c tolerance_ps reference_ps reference_u_ps energy")
    require(label(c["id"]) and utc(c["valid_until"])>utc(c["valid_from"]),"calibration validity")
    require(all(positive(v) for k,v in c.items() if k.endswith(("_mv","_ps","_c")) and k!="min_clock_mv")
            and number(c["min_clock_mv"]) and c["min_clock_mv"]<c["low_max_mv"]<
            c["threshold_mv"]-c["u_clock_mv"]<c["threshold_mv"]+c["u_clock_mv"]<
            c["high_min_mv"]<c["max_clock_mv"],"invalid clock units")
    require(c["u_mv"]<=f["tolerance_mv"] and c["u_c"]<=f["tolerance_c"] and
            2*c["max_sample_ps"]<min(c["min_high_ps"],c["min_low_ps"])
            and c["min_period_ps"]>=c["min_high_ps"]+c["min_low_ps"]
            and c["max_sample_ps"]+c["u_ps"]<=c["tolerance_ps"],"calibration resolution")
    levels=f["sweep_ps"]
    require(type(levels) is list and 2<=len(levels)<=10000 and
            all(type(v) is int and v>0 for v in levels+[f["guard_ps"],c["reference_ps"]])
            and levels==sorted(set(levels))
            and f["guard_ps"]-c["tolerance_ps"]>max(levels)+c["tolerance_ps"]
            and min(levels+[c["reference_ps"]])-c["tolerance_ps"]>=c["min_period_ps"],
            "unsupported grid")
    require(type(f["seed"]) is int and 0<=f["seed"]<2**64 and type(f["repeats"]) is int
            and 2<=f["repeats"]<=10000 and len(levels)*f["repeats"]*arm_count<=100000,
            "sweep size")
    if c["energy"] is not None:
        e=c["energy"]
        names(e,"rail start_ps stop_ps u_pj")
        require(label(e["rail"]) and number(e["start_ps"]) and e["start_ps"]<0
            and positive(e["stop_ps"]) and e["stop_ps"]>f["guard_ps"] and positive(e["u_pj"]),
            "energy specification")


def schedule(f):
    arms=sorted(f["profile"]["arms"])
    ref=f["calibration"]["reference_ps"]
    yield ["before",None,0,ref]
    for key in arms:
        yield ["guard",key,0,f["guard_ps"]]
    for rep in range(f["repeats"]):
        frame=[["sample",k,rep,p] for k in arms for p in f["sweep_ps"]]
        yield from sorted(frame,key=lambda x:digest(dumps([f["seed"],x]).encode()))
    for key in reversed(arms):
        yield ["guard",key,1,f["guard_ps"]]
    yield ["after",None,0,ref]


def clock(data,settings,command):
    c=settings["calibration"]
    kind,key,rep,p=command
    if kind in ("before","after"):
        # Check the independently specified reference interval AND both widths.
        ref=pair(data,c)
        require(pair(data,c,p)==ref,"reference intervals")
        return ref
    return pair(data,c,p,settings if c["energy"] is not None else None)


def header(f,published):
    return dict(schema="sv5-capture-1",evidence=CLASS[f["evidence"]],endpoint=f["endpoint"],
                device=f["device_id"],freeze=published,layout=f["layout"],integration=f["integration"])


def frozen(plan,procedure,pin):
    data=plan.read_bytes()
    require(digest(data)==pin,"wrong public freeze")
    f=loads(data)
    validate(f)
    require(sha(procedure)==f["procedure_sha256"] and procedure.read_bytes().strip(),"wrong procedure")
    return f


def expected(panel,a,b,n):
    """Second implementation by a geometric sum, independent of the driver."""
    if n==0:
        return [b]*15+[160]
    xor=b if n%2==0 else a^b
    out=[a,xor]
    for i in range(2,14):
        if panel=="legacy":
            x,y=(1,1) if i<8 else (3,5)
        else:
            x,y=(3,27) if i<=5 else (19,25) if i<=9 else (21,25)
        out.append((b*pow(y,n)+x*a*sum(pow(y,j) for j in range(n)))%256)
    return out+[xor,159+pow(2,n)]


def measure(dut,f,event):
    kind,name,_,_=event
    if kind in ("before","after"):
        require(dut=={},"unexpected reference bytes")
        return [],[]
    names(dut,"preflight before after again")
    spec=f["profile"]["arms"][name]
    a,b=spec["operands"]
    states=[expected(f["profile"]["panel"],a,b,n) for n in range(4)]
    require(type(dut["preflight"]) is list and all(byte_array(x,16) for x in
        [*dut["preflight"],dut["before"],dut["after"],dut["again"]]),"expected byte arrays")
    require(states==dut["preflight"] and dut["before"]==states[0],"preflight or reset")
    actual=dut["after"]
    require(actual==dut["again"] and all(actual[i]==states[2][i] for i in (0,1,14,15)),
            "unstable result or failed control")
    failed=[i for i in range(2,14) if actual[i]!=states[2][i]]
    targets=[i for i in spec["lanes"] if (actual[i]^states[2][i])&(1<<spec["target"])]
    require(kind=="sample" or not failed,"failed guard")
    return failed,targets


def bracket(groups,lane):
    if any(max(p[1] for p in a)>=min(p[0] for p in b) for a,b in zip(groups,groups[1:])):
        return ["overlapping_levels",None,None]
    failed=[p[0] for group in groups for p in group if lane in p[2]]
    passed=[p[1] for group in groups for p in group if lane not in p[2]]
    if not failed:
        return ["left_censored",None,min(passed)]
    if not passed:
        return ["right_censored",max(failed),None]
    if max(failed)>min(passed):
        return ["nonmonotonic",None,None]
    if any(len({lane in row[2] for row in block})>1 for block in groups):
        return ["mixed_repeats",max(failed),min(passed)]
    return ["bracketed",max(failed),min(passed)]


def compare(groups,spec):
    bounds={str(j):bracket(groups,j) for j in spec["lanes"]}
    out=[]
    for u,v in zip(spec["lanes"][:2],spec["lanes"][2:],strict=True):
        a,b=bounds[str(u)],bounds[str(v)]
        if a[0]!="bracketed" or b[0]!="bracketed":
            out.append(dict(order="unresolved",regret_ps=None))
            continue
        winner,other=(b,a) if spec["winner"] else (a,b)
        order=("agrees" if winner[2]<other[1] else "reverses" if other[2]<winner[1] else "overlap")
        out.append(dict(order=order,regret_ps=[max(0,winner[1]-other[2]),max(0,winner[2]-other[1])]))
    signs=[r["order"] for r in out]
    result=signs[0] if signs[0]==signs[1] else (
            "copy_disagreement" if set(signs)=={"agrees","reverses"} else "unresolved")
    rates=[dict(repeats=len(block),low_ps=min(x[0] for x in block),high_ps=max(x[1] for x in block),
                wrong={str(lane):sum(lane in x[2] for x in block) for lane in spec["lanes"]})
           for block in groups]
    return dict(status=result,copies=out,thresholds_ps=bounds,by_level=rates)


def replay(plan,procedure,pin,root):
    f=frozen(plan,procedure,pin)
    events=iter((root/"events.jsonl").read_text().splitlines())
    expect=header(f,pin)
    require(dumps(loads(next(events,"{}")))==dumps(expect),"wrong source class or device")
    groups=defaultdict(lambda:defaultdict(list))
    outcomes=[]
    prior=None
    tail=digest(dumps(expect).encode())
    for i,event in enumerate(schedule(f)):
        row=loads(next(events,"{}"))
        names(row,"index event utc voltage_mv temperature_c data trace_sha256 previous")
        require(type(row["index"]) is int and row["index"]==i and
                dumps(row["event"])==dumps(event) and row["previous"]==tail,"incomplete event order")
        tail=digest(dumps(row).encode())
        c=f["calibration"]
        time=utc(row["utc"])
        require(utc(c["valid_from"])<=time<utc(c["valid_until"]) and (prior is None or time>=prior),
                "outside calibration window")
        prior=time
        for qty,u in [("voltage_mv","mv"),("temperature_c","c")]:
            require(number(row[qty]) and abs(row[qty]-f[qty])+c["u_"+u]<=f["tolerance_"+u],
                    "condition drift")
        trace=root/(str(i)+".csv")
        require(not trace.is_symlink() and sha(trace)==row["trace_sha256"],"trace differs")
        timing=clock(trace,f,event)
        bad,bits=measure(row["data"],f,event)
        a,b=timing.lower_ps,timing.upper_ps
        if event[0]=="sample":
            groups[event[1]][event[3]].append((a,b,bits))
        rail=timing.rail_pj
        energy=None if rail is None else [rail-c["energy"]["u_pj"],rail+c["energy"]["u_pj"]]
        outcomes.append(dict(event=event,interval_ps=[a,b],failed_bytes=bad,target_bits=bits,
                             integrated_rail_pj=energy))
    end=loads(next(events,"{}"))
    require(dumps(end)==dumps(dict(count=len(outcomes),last=tail,isolated=True)) and
            next(events,None) is None,"incomplete termination")
    scores={name:compare([points[p] for p in f["sweep_ps"]],f["profile"]["arms"][name])
            for name,points in groups.items()}
    return dict(expect,origin_verified=False,authorized=False,events=outcomes,summary=scores)
