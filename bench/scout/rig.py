"""Bind a parent plan, emit control-only commands and replay paired timing files.

This module opens files only. A matching digest binds bytes. Neither it nor a
timestamp supplied by an operator authenticates physical measurement.
"""
from collections import defaultdict
from pathlib import Path

from firmware import accumulator, control_only
from .. import accumulator as lab, phase
from ..model import byte_array, digest, dumps, expected, loads, names, number, require, sha, utc
from ..toggle import CONTROL, SETTINGS, contrast
from . import certificate

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CONFIG = SETTINGS.replace("grid_ps ", "")
STAGES = ("pilot", "score")
TIERS = {"scout_fixture":"scout_fixture", "scout_lab_plan":"declared_device_capture"}
BOUND_FILES = ("firmware/control_only.py", "firmware/accumulator.py", "bench/phase.py",
               "bench/model.py", "bench/toggle.py", "bench/accumulator.py",
               "bench/scout/plan.md", "bench/scout/rig.py", "bench/scout/grids.json",
               "bench/scout/certificate.py", "bench/accumulator_demo.py")


def bind(settings, procedure, fixture=False):
    """The parent includes all branches, fixed geometry and code identities."""
    names(settings, CONFIG)
    report = loads((HERE/"grids.json").read_bytes())
    certificate.verify(report)
    primary, = [r for r in report["rows"] if r["half_width_ps"] == 500]
    options = primary["stimuli"]
    union = sorted({x for b in options for q in [b["pilot"]["grid_ps"],*b["branches"].values()]
                    for x in q})
    # Reuse both signed-edge checks, input/plane calibration, channel logic,
    # controls, chronology, environment and metadata from the same GDS.
    base = lab.bind(dict(settings,grid_ps=union),procedure,fixture)
    require(set(base["scope"]) == {"rise","fall"}
            and all(s["max_error_ps"]<=10 for s in base["scope"].values()),
            "both polarities and a 10 ps delivery envelope are required")
    for v in base["vectors"]:
        a,b,c,d = v
        old,new = expected(a,b,161),expected(c,d,161)
        require(all(old[k]!=new[k] for k in CONTROL), "inert pilot reference")
    base.pop("grid_ps")
    base.update(evidence="scout_fixture" if fixture else "scout_lab_plan",
                schema="sv-scout-parent-v1", code={k:sha(ROOT/k) for k in BOUND_FILES},
                half_width_ps=500, pilot=[b["pilot"]["grid_ps"] for b in options],
                branches=[b["branches"] for b in options])
    return base


def open_plan(path, procedure, published):
    raw = path.read_bytes()
    require(digest(raw)==published, "parent differs from published plan")
    f = loads(raw)
    require(f["evidence"] in TIERS, "unknown plan tier")
    settings = {k:f[k] for k in CONFIG.split()}
    check = bind(settings, procedure.read_bytes(), f["evidence"]=="scout_fixture")
    require(dumps(check)==dumps(f), "different parent, procedure or controller")
    return f


def schedule(f, pilot=None):
    stage = "pilot" if pilot is None else "score"
    grids = f["pilot"] if pilot is None else pilot["score_ps"]
    ids = range(len(grids))
    for sign in lab.polarities(f):
        yield ["cal_pre",-1,0,f["scope"][sign]["reference_ps"],sign]

    def event(kind,i,rep,q):
        return [kind,i,rep,q,lab.edge(f["vectors"][i][0])]

    if stage=="score":
        for i in ids:
            for kind in ("early","late"):
                yield event(kind,i,0,f[kind+"_ps"])
    for rep in range(f["repeats"]):
        panel = [event(stage,i,rep,q) for i in ids for q in grids[i]]
        yield from sorted(panel,key=lambda e:digest(dumps([f["seed"],stage,e]).encode()))
    if stage=="score":
        for i in reversed(ids):
            for kind in ("late","early"):
                yield event(kind,i,1,f[kind+"_ps"])
    for sign in reversed(lab.polarities(f)):
        yield ["cal_post",-1,0,f["scope"][sign]["reference_ps"],sign]


def header(f, published, pilot=None):
    return dict(schema="sv-scout-stream-v1",endpoint=f["endpoint"],evidence=TIERS[f["evidence"]],
                gds_sha256=f["gds_sha256"],freeze_sha256=published,
                stage="pilot" if pilot is None else "score",
                pilot_sha256=None if pilot is None else pilot["raw_sha256"],
                pilot_replay_sha256=None if pilot is None else digest(dumps(pilot).encode()),
                **{k:f[k] for k in ("run_id","device_id","lot_id","condition_id","lab_id")})


class Script(lab.Recorder):
    """Record a valid command path. Post-edge values only drive local interlocks."""
    def capture(self, command, a, c, q):
        super().capture(command,a,c,q)
        self.oracle = expected(c,self.b,161)

    def read(self,k):
        value = super().read(k)
        return value if not self.fired else self.oracle[k]


def commands(f, published, pilot=None):
    yield header(f,published,pilot)
    for i, action in enumerate(schedule(f,pilot)):
        kind,n,_,q,sign = action
        if n == -1:
            ops = [["calibrate",sign,q]]
        else:
            vector = f["vectors"][n]
            adapter = Script(vector[1])
            controller = control_only if kind=="pilot" else accumulator
            controller.run(adapter,vector,q)
            ops = adapter.actions
            if kind=="pilot":
                pos = next(j for j,a in enumerate(ops) if a[0]=="capture")
                require(ops[pos+1:]==[["read",k] for k in (0,1,14,15)]*2+[["isolate"]],
                        "pilot requested a result")
        yield dict(index=i,event=action,operations=ops)


def observe_control(dut,vector):
    names(dut,"vector before after again")
    a,b,c,d = vector
    require(byte_array(dut["vector"],4) and dut["vector"] == vector and
            byte_array(dut["before"],16) and dut["before"] == [b]*15+[160] and
            byte_array(dut["after"],4) and byte_array(dut["again"],4) and
            dut["after"]==dut["again"] and dut["after"][3]==161, "pilot readback")
    old,new = expected(a,b,161),expected(c,d,161)
    wrong = set()
    for k,x in zip(CONTROL,dut["after"]):
        require(x in (old[k],new[k]), "unrecognized pilot byte")
        if x != new[k]:
            wrong.add(k)
    return wrong


def select(f, buckets):
    """Select once from only the three control words. No arithmetic log exists."""
    first,scoring,counts = [], [], []
    for i,levels in enumerate(f["pilot"]):
        groups = [buckets[i,q] for q in levels]
        require(all(len(g)==f["repeats"] for g in groups), "incomplete pilot")
        require(not any(phase.contradictory(groups,k) for k in CONTROL),
                "a control contradicts monotonicity")
        ok = [all(not wrong for lo,hi,wrong in g) for g in groups]
        require(any(ok) and ok==sorted(ok), "no stable passing suffix")
        start = levels[ok.index(True)]
        first.append(start)
        counts.append([[sum(k in wrong for lo,hi,wrong in g) for k in CONTROL] for g in groups])
        scoring.append(f["branches"][i][str(start)])
    return dict(first_pass_ps=first,score_ps=scoring,control_failure_counts=counts)


def decisions(f, pilot, buckets):
    results = {}
    for key,spec in f["arms"].items():
        i = spec["vector"]
        groups = [buckets[i,q] for q in pilot["score_ps"][i]]
        target = expected(*f["vectors"][i][2:],161)
        require(all(len(g)==f["repeats"] for g in groups), "incomplete scoring")
        word = [[(lo,hi,wrong) for lo,hi,wrong,_ in g] for g in groups]
        lanes = {}
        for k in spec["lanes"]:
            by_bit = [[sum(bool((data[k]^target[k]) & (1<<bit)) for _,_,_,data in g)
                       for bit in range(8)] for g in groups]
            mask = 1<<spec["bit"]
            test = [[(lo,hi, {k} if (data[k]^target[k])&mask else set())
                     for lo,hi,_,data in g] for g in groups]
            lanes[str(k)] = dict(target=phase._bracket(test,k),word=phase._bracket(word,k),
                target_errors=[r[spec["bit"]] for r in by_bit],bit_errors=by_bit,
                word_errors=[sum(k in row[2] for row in g) for g in word])
        results[key] = dict(contrast(spec,{int(k):v for k,v in lanes.items()}),
                            target_bit=spec["bit"], vector=i)
        results[key]["lanes"] = lanes
    return results


def scan(f, published, source, pilot=None):
    """Read a full LF-delimited phase. No decision before the last guard."""
    require(source.is_file() and not source.is_symlink(), "regular capture required")
    checksum = sha(source)
    h = header(f,published,pilot)
    ref = defaultdict(list)
    centers = defaultdict(list)
    buckets = defaultdict(list)
    previous = start = None
    with source.open("rb") as stream:
        def read():
            line = stream.readline()
            require(line.endswith(b"\n"), "missing or truncated observation")
            return loads(line)
        require(dumps(read())==dumps(h), "stream binding, pilot or evidence tier")
        for count,event in enumerate(schedule(f,pilot),1):
            kind,i,rep,q,sign = event
            row = read()
            names(row,"utc event samples"+("" if i==-1 else " dut voltage_mv temperature_c"))
            require(dumps(event)==dumps(row["event"]), "event order or polarity")
            now = utc(row["utc"])
            if start is None:
                start = row["utc"]
                require(pilot is None or utc(pilot["end_utc"]) < now, "pilots must precede scoring")
            s = f["scope"][sign]
            require((previous is None or previous<=now) and utc(s["valid_from"])<=now<utc(s["valid_until"]),
                    "time or calibration expired")
            previous = now
            lo,hi = lab.crossing(row["samples"],s,sign)
            require(q-s["max_error_ps"]<=lo<=hi<=q+s["max_error_ps"], "delivery error")
            center = (lo+hi)/2
            if i == -1:
                require(lo<=q+s["reference_u_ps"] and hi>=q-s["reference_u_ps"], "reference")
                ref[sign].append(center)
                continue
            for field,u in (("voltage_mv","mv"),("temperature_c","c")):
                require(number(row[field])
                        and abs(row[field]-f[field])+f["u_"+u]<=f["tolerance_"+u],
                        "environment outside plan")
            centers[sign,q].append(center)
            if kind=="pilot":
                wrong = observe_control(row["dut"],f["vectors"][i])
                buckets[i,q].append((lo,hi,wrong))
            else:
                wrong = lab.readback(row["dut"],f["vectors"][i],"sample" if kind=="score" else kind)
                if kind=="score":
                    buckets[i,q].append((lo,hi,wrong,row["dut"]["after"]))
        require(not stream.read(1),"extra events")
    require(sha(source)==checksum, "capture changed during replay")
    for sign in lab.polarities(f):
        history = ref[sign] + ([] if pilot is None else pilot["references_ps"][sign])
        require(len(ref[sign]) == 2 and max(history)-min(history)<=f["scope"][sign]["drift_ps"],
                "reference drift")
    require(all(max(v)-min(v)<=f["scope"][sign]["spread_ps"] for (sign,q),v in centers.items()),
            "same-level spread")
    extra = select(f,buckets) if pilot is None else dict(comparisons=decisions(f,pilot,buckets),
                                                       score_ps=pilot["score_ps"])
    return dict(h,schema="sv-scout-replay-v1",raw_sha256=checksum,
                start_utc=start,end_utc=row["utc"],events=count,references_ps=dict(ref),
                operator_identity_verified=False,approved_for_testing=False,**extra)


def replay(parent, procedure, published, pilot_path, scoring_path=None):
    f = open_plan(parent,procedure,published)
    pilot = scan(f,published,pilot_path)
    outcome = None if scoring_path is None else scan(f,published,scoring_path,pilot)
    require(sha(parent)==published and sha(procedure)==f["procedure_sha256"]
            and sha(pilot_path)==pilot["raw_sha256"], "input changed after pilot")
    return pilot,outcome
