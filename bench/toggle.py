"""Bind, compile and audit an AREA 0 one-bit timing study, entirely offline.

The digital adapter supplies crossing samples. No port is opened and no command
is sent. Lab identity, safe limits and actual operation require external review.
"""
import argparse
from collections import defaultdict
from pathlib import Path
import re

from . import phase
from .model import digest, dumps, expected, label, loads, names, number, require, sha, utc
from .phase_stream import pattern

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT/"characterization/toggle"
ENDPOINT = "ui0_xor_a0_to_selected_bit"
TIERS = {"toggle_fixture":"toggle_fixture", "toggle_lab_plan":"declared_device_capture"}
LANES = {"add_draw":[2,7,3,6],"add_search":[2,7,4,5],
         "fir_draw":[8,13,9,12],"fir_search":[8,13,10,11]}
SETTINGS = ("run_id condition_id voltage_mv temperature_c tolerance_mv tolerance_c u_mv u_c "
            "early_ps late_ps grid_ps repeats seed scope lab_id lot_id device_id")
CONTROL = (0,1,14)


def source():
    """This header is the published decision, before unmapped future outcomes."""
    f = (STUDY/"lock.json").read_bytes()
    require(digest(f)=="7f60008ef48d69fa402cbe42611a1a2eec99f9120c0ba8950e0f70c585a8aa0b",
            "use the committed one-bit decision")
    d = loads(f)
    require(d["schema"]=="sv-toggle-transfer-lock-v1" and d["physical"] is False
            and set(d["trials"])==set(LANES), "unrecognized predictions")
    arms = {}
    vectors = []
    for key,banks in LANES.items():
        row = d["trials"][key]
        a,b,c,e = row["stimulus"]
        require(a ^ 1 == c and b == e and row["predicted_faster"] in ("direct","challenger")
                and row["predict_clears_25ps"] is True, "different stimulation")
        target = row["target_bit"]
        require(type(target) is int and 0<=target<8, "bit")
        require(all((expected(a,b,6)[k] ^ expected(c,e,7)[k]) & (1<<target)
                    for k in banks), "inert selected bit")
        require([a,b,c,e] not in vectors, "duplicate retained stimulus")
        arms[key] = dict(vector=len(vectors), lanes=banks, bit=target,
                         shorter=row["predicted_faster"])
        vectors.append([a,b,c,e])
    return dict(arms=arms, vectors=vectors, commitment_sha256=digest(f),
                forecast_sha256=d["files"]["selection.json"]["sha256"],
                gds_sha256=d["development_gds_sha256"])


def bind(settings, procedure, fixture=False):
    names(settings,SETTINGS)
    spec=source()
    require(procedure and procedure.strip(), "empty operating procedure")
    if not fixture:
        require(sha(STUDY/"area/selection.json")==spec["forecast_sha256"],
                "published forecast changed")
    result = dict(**settings, **spec, endpoint=ENDPOINT, schema="sv-toggle-freeze-v1",
                  procedure_sha256=digest(procedure),
                  evidence="toggle_fixture" if fixture else "toggle_lab_plan")
    check(result)
    return result


def check(f):
    names(f, SETTINGS+" endpoint schema evidence procedure_sha256 arms vectors commitment_sha256 "
          "forecast_sha256 gds_sha256")
    require(f["endpoint"]==ENDPOINT and f["schema"]=="sv-toggle-freeze-v1" and
            f["evidence"] in TIERS and re.fullmatch(r"[a-f0-9]{64}",f["procedure_sha256"]),
            "wrong endpoint or source")
    require(all(label(f[k]) for k in ("run_id","condition_id","lab_id","lot_id","device_id")),
            "use pseudonymous labels")
    require(all(dumps(f[k])==dumps(v) for k,v in source().items()), "changed prediction")
    phase.check_grid(f)


def commands(freeze):
    raw=freeze.read_bytes()
    f=loads(raw)
    check(f)
    for index,event in enumerate(phase.grid_schedule(f)):
        _,i,_,delay=event
        steps=[["calibrate",delay]] if i==-1 else pattern(f["vectors"][i],delay)
        yield dict(schema="sv-toggle-pattern-v1",endpoint=ENDPOINT,evidence=f["evidence"],
                   freeze_sha256=digest(raw),index=index,event=event,operations=steps)


def classify(a,b):
    """One repeated bank. Return the strict sign and additive cost range in ps."""
    if a[0]!="bracketed" or b[0]!="bracketed":
        return "unresolved"
    if a[2]<b[1]:
        return "direct"
    if b[2]<a[1]:
        return "challenger"
    return "overlap"


def contrast(spec, trials):
    lanes=spec["lanes"]
    selected=[trials[k]["target"] for k in lanes]
    signs=[]
    losses=[]
    for a,b in zip(selected[:2],selected[2:]):
        signs.append(classify(a,b))
        if a[0] != "bracketed" or b[0] != "bracketed":
            losses.append(None)
            continue
        win,alternative=(a,b) if spec["shorter"]=="direct" else (b,a)
        losses.append([max(0,win[1]-alternative[2]),max(0,win[2]-alternative[1])])
    status = "unresolved"
    if signs[0]==signs[1] and signs[0] in ("direct","challenger"):
        status = "agrees" if signs[0]==spec["shorter"] else "reverses"
    elif set(signs)=={"direct","challenger"}:
        status = "copy_disagreement"
    return dict(prediction=spec["shorter"],status=status,by_copy=signs,
                excess_lead_ps=losses,lanes=trials)


def header(f, frozen_digest):
    return dict(schema="sv-toggle-capture-v1", endpoint=ENDPOINT, evidence=TIERS[f["evidence"]],
                freeze_sha256=frozen_digest, gds_sha256=f["gds_sha256"],
                **{k:f[k] for k in ("lab_id","lot_id","device_id","condition_id","run_id")})


def replay(freeze, observations, published, procedure):
    """Audit immutable raw LF-delimited records. Never rewrite the instrument file."""
    raw = freeze.read_bytes()
    require(digest(raw)==published, "freeze differs from published digest")
    f = loads(raw)
    check(f)
    require(sha(procedure)==f["procedure_sha256"], "different calibration or operating procedure")
    s=f["scope"]
    require(observations.is_file() and not observations.is_symlink(), "use a regular raw file")
    original=sha(observations)
    buckets=defaultdict(list)
    centers=defaultdict(list)
    zero=[]
    last=utc(s["valid_from"])
    count=0
    with observations.open("rb") as stream:
        def read():
            line=stream.readline()
            require(line.endswith(b"\n"),"truncated raw observation")
            return loads(line)
        head=header(f,published)
        require(dumps(read())==dumps(head),"device or evidence mismatch")
        for count,event in enumerate(phase.grid_schedule(f),1):
            r=read()
            kind,i,rep,target=event
            names(r,"event utc samples"+("" if i==-1 else " dut voltage_mv temperature_c"))
            require(dumps(r["event"])==dumps(event), "missing, repeated or reordered observation")
            now=utc(r["utc"])
            require(last<=now<utc(s["valid_until"]),"calibration period")
            last=now
            lo,hi=phase.phase(r["samples"],s)
            require(target-s["max_error_ps"]<=lo<=hi<=target+s["max_error_ps"], "delivery error")
            center=(lo+hi)/2
            if i==-1:
                require(lo<=target+s["reference_u_ps"] and hi>=target-s["reference_u_ps"],
                        "calibration delay")
                zero.append(center)
                continue
            for name, unit in (("voltage_mv","mv"),("temperature_c","c")):
                require(number(r[name]) and abs(r[name]-f[name])+f["u_"+unit]<=f["tolerance_"+unit],
                        "environment outside plan")
            centers[target].append(center)
            wrong=phase.readback(r["dut"],f["vectors"][i],kind)
            if kind=="sample":
                require(not any(k in wrong for k in CONTROL), "failed sample control")
                buckets[i,target].append((lo,hi,wrong,r["dut"]["after"]))
        require(not stream.read(1), "trailing observation")
    require(len(zero)==2 and abs(zero[0]-zero[1])<=s["drift_ps"],"reference drift")
    require(all(max(v)-min(v)<=s["spread_ps"] for v in centers.values()),"unstable delivery")
    require(sha(observations)==original and sha(freeze)==published and
            sha(procedure)==f["procedure_sha256"], "changed inputs during replay")
    arms={}
    for key,spec in f["arms"].items():
        i=spec["vector"]
        answer=expected(*f["vectors"][i][2:],7)
        levels=[buckets[i,t] for t in f["grid_ps"]]
        whole=[[(lo,hi,errors) for lo,hi,errors,_ in group] for group in levels]
        target=[[(lo,hi,{j for j in errors if (sample[j]^answer[j])&(1<<spec["bit"])})
                 for lo,hi,errors,sample in group] for group in levels]
        lanes={}
        for lane in spec["lanes"]:
            lanes[lane]=dict(target=phase._bracket(target,lane),word=phase._bracket(whole,lane),
                             target_errors=[sum(lane in q[2] for q in g) for g in target],
                             word_errors=[sum(lane in q[2] for q in g) for g in whole])
        arms[key]=contrast(spec,lanes)
    return dict(head,schema="sv-toggle-replay-v1",operator_identity_verified=False,
                raw_sha256=original,events=count,grid_ps=f["grid_ps"],comparisons=arms)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    commands_parser=p.add_subparsers(dest="action",required=True)
    b=commands_parser.add_parser("bind")
    b.add_argument("settings",type=Path)
    b.add_argument("procedure",type=Path)
    b.add_argument("output",type=Path)
    b.add_argument("--fixture",action="store_true",help="synthetic parser check only")
    for kind in ("compile","replay"):
        sub=commands_parser.add_parser(kind)
        sub.add_argument("freeze",type=Path)
        if kind=="replay":
            sub.add_argument("observations",type=Path)
            sub.add_argument("procedure",type=Path)
            sub.add_argument("--published",required=True)
    a=p.parse_args()
    if a.action=="bind":
        f=bind(loads(a.settings.read_bytes()),a.procedure.read_bytes(),a.fixture)
        raw=(dumps(f)+"\n").encode()
        with a.output.open("xb") as stream:
            stream.write(raw)
        print(digest(raw))
    elif a.action=="compile":
        for item in commands(a.freeze):
            print(dumps(item))
    else:
        print(dumps(replay(a.freeze,a.observations,a.published,a.procedure)))


if __name__=="__main__":
    main()
