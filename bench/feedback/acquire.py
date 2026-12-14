"""Qualified adapter contract and offline acquisition rehearsal, SV5 only."""
from pathlib import Path
from ..model import require,dumps,sha,digest,utc,number,now
from . import protocol as core
from firmware import feedback


class Recorder:
    """A logic-level adapter for compiling the exact action sequence."""
    def __init__(self,panel):
        self.panel=panel
        self.actions=[]
        self.cycles=0
        self.first=0
        self.b=0

    def begin(self):
        self.actions.append(["begin"])
        return "ready_low"

    def slow(self,release,command,value):
        self.actions.append(["slow",release,command,value])
        if not release:
            self.b=self.cycles=0
        elif command==31:
            self.b=value
        elif command==48:
            self.first=value
            self.cycles=0
        elif command==47:
            require(value==self.first,"changed slow operand")
            self.cycles+=1
        else:
            raise ValueError("unrecognized command")

    def pair(self,command,a,period_ps):
        require(command==47 and self.first==a and self.cycles==0,"not armed")
        self.actions.append(["pair",command,a,period_ps])
        self.cycles=2

    def read(self,k):
        self.actions.append(["read",k])
        return core.expected(self.panel,self.first,self.b,self.cycles)[k]

    def isolate(self):
        self.actions.append(["isolate"])
        return "isolated"


def commands(f):
    core.validate(f)
    p=f["profile"]
    for index,event in enumerate(core.schedule(f)):
        kind,name,rep,t=event
        if kind in ("before","after"):
            actions=[["calibrate",t]]
        else:
            rec=Recorder(p["panel"])
            a,b=p["arms"][name]["operands"]
            feedback.run(rec,p["panel"],a,b,t)
            actions=rec.actions
        yield dict(index=index,event=event,actions=actions,endpoint=f["endpoint"],
                   evidence=f["evidence"],authorizes_operation=False)


def collect(rig,plan,procedure,pin,root):
    """The adapter retains raw files on refusal. Nothing here grants lab access.

    rig.calibrate(period) returns a reference CSV byte string. rig.adapter(event)
    owns the pins and the scope for the entire transaction, returning the bytes
    from pair(). rig.environment() returns a voltage, temperature and UTC time.
    Calibration also completes with the instrument isolated.
    """
    f=core.frozen(plan,procedure,pin)
    require(rig.evidence==core.CLASS[f["evidence"]],"wrong rig")
    p=f["profile"]
    c=f["calibration"]
    root.mkdir(parents=True,exist_ok=False)
    header=core.header(f,pin)
    tail=digest(dumps(header).encode())
    complete=0
    def environment():
        mv,t,stamp=rig.environment()
        require(utc(c["valid_from"])<=utc(stamp)<utc(c["valid_until"]),"calibration expired")
        require(number(mv) and number(t) and abs(mv-f["voltage_mv"])+c["u_mv"]<=f["tolerance_mv"]
                and abs(t-f["temperature_c"])+c["u_c"]<=f["tolerance_c"],"environment out of range")
        return mv,t,stamp
    with (root/"events.jsonl").open("x") as stream:
        stream.write(dumps(header)+"\n")
        stream.flush()
        for i,event in enumerate(core.schedule(f)):
            kind,name,rep,period=event
            environment()
            if kind in ("before","after"):
                data,trace={},rig.calibrate(period)
            else:
                a,b=p["arms"][name]["operands"]
                data,trace=feedback.run(rig.adapter(event),p["panel"],a,b,period)
            tracefile=root/(str(i)+".csv")
            with tracefile.open("xb") as out:
                out.write(trace)
            # Retain the raw response before rejecting a malformed trace or control.
            mv,t,stamp=rig.environment()
            row=dict(index=i,event=event,utc=stamp,voltage_mv=mv,temperature_c=t,
                     data=data,trace_sha256=sha(tracefile),previous=tail)
            stream.write(dumps(row)+"\n")
            stream.flush()
            tail=digest(dumps(row).encode())
            core.measure(data,f,event)
            core.clock(tracefile,f,event)
            require(number(mv) and number(t) and abs(mv-f["voltage_mv"])+c["u_mv"]<=f["tolerance_mv"]
                    and abs(t-f["temperature_c"])+c["u_c"]<=f["tolerance_c"]
                    and utc(c["valid_from"])<=utc(stamp)<utc(c["valid_until"]),
                    "invalid conditions after trial")
            complete+=1
        require(rig.isolated() is True,"rig shutdown incomplete")
        stream.write(dumps(dict(count=complete,last=tail,isolated=True))+"\n")
    return core.replay(plan,procedure,pin,root)


def settings(layout="two",energy=True):
    """Artificial fixture values only. They are unrelated to device specifications."""
    return dict(layout=layout,run_id="exercise",condition_id="example",voltage_mv=1000,
        temperature_c=25,tolerance_mv=12,tolerance_c=2,lab_id="fixture",device_id="virtual01",
        lot_id="none",seed=311,repeats=3,sweep_ps=[1200,1500,1800,2100,2400],
        guard_ps=4000,calibration=dict(id="idealized",valid_from="2000-01-01T00:00:00Z",
        valid_until="2100-01-01T00:00:00Z",min_period_ps=900,min_high_ps=250,min_low_ps=250,
        low_max_mv=100,high_min_mv=800,threshold_mv=500,u_clock_mv=5,min_clock_mv=-50,
        max_clock_mv=1000,max_sample_ps=20,u_ps=8,u_mv=1,u_c=.5,tolerance_ps=30,
        reference_ps=2000,reference_u_ps=5,
        energy=dict(rail="fixture",start_ps=-150,stop_ps=5000,u_pj=.05) if energy else None))


def waveform(period,power,third=False):
    cols="time_ps,clk_mv"+(",vdd_mv,current_ua" if power else "")
    rows=[cols]
    for t in range(-500,6501,20):
        high=(0<=t<400 or period<=t<period+400 or third and period+800<=t<period+1200)
        rows.append(str(t)+","+str(900 if high else 0)+(",1000,200" if power else ""))
    return ("\n".join(rows)+"\n").encode()


class Fixture:
    """Deterministic artificial boundaries exercise agreement and disagreement."""
    evidence="synthetic_fixture"
    def __init__(self,plan,third=False):
        self.f=plan
        self.third=third
        self.idle=True
        self.j=0

    def environment(self):
        return 1000,25,"2026-12-14T06:00:00Z"

    def calibrate(self,period):
        return waveform(period,False)

    def isolated(self):
        return self.idle

    def adapter(self,event):
        kind,name,rep,period=event
        profile=self.f["profile"]
        spec=profile["arms"][name]
        power=self.f["calibration"]["energy"] is not None
        rig=self
        class Model(Recorder):
            errors=()
            def begin(self):
                rig.idle=False
                return super().begin()
            def pair(self,cmd,a,t):
                super().pair(cmd,a,t)
                if kind=="sample":
                    limits=(1700,1700,2000,2000)
                    if name in ("model","reference","add_search"):
                        limits=(2100,2100,1500,1500)
                    if name in ("binary","fir_search"):
                        limits=(2100,1500,1500,2100)
                    self.errors=[j for j,u in zip(spec["lanes"],limits,strict=True) if t<u]
                return waveform(t,power,third=rig.third)
            def read(self,k):
                return super().read(k)^((1<<spec["target"]) if k in self.errors else 0)
            def isolate(self):
                rig.idle=True
                return super().isolate()
        return Model(profile["panel"])


def example(dest,layout="two"):
    dest.mkdir(parents=True,exist_ok=False)
    doc=dest/"exercise.txt"
    doc.write_bytes(b"Artificial waveform and data example. No physical interaction.\n")
    f=core.bind(settings(layout),doc.read_bytes())
    lock=dest/"plan.json"
    lock.write_text(dumps(f)+"\n")
    pin=sha(lock)
    (dest/"pin.txt").write_text(pin+"\n")
    (dest/"commands.jsonl").write_text("".join(dumps(dict(r,freeze=pin))+"\n" for r in commands(f)))
    record=collect(Fixture(f),lock,doc,pin,dest/"raw")
    (dest/"analysis.json").write_text(dumps(record)+"\n")
    return record
