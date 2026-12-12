"""Compile deterministic phase transactions or seal a lab's original records."""
import argparse
import hashlib
from pathlib import Path

from firmware.phase_controller import run
from .model import dumps, loads, label, digest, sha, require
from .phase import schedule, validate, TIERS, ENDPOINT


class Recorder:
    """Capture pin operations without GPIO, a clock or a sample source."""
    def __init__(self):
        self.ops=[]

    def begin(self):
        self.ops.append(["verify_low"])
        return "ready_low"

    def slow(self,rst_n,control,data):
        self.ops.append(["edge",int(rst_n),control,data])

    def read(self,address):
        self.ops.append(["read",address])

    def burst(self,delay):
        self.ops.append(["capture",255,0,1,delay])

    def isolate(self):
        self.ops.append(["isolate"])
        return "isolated"


def pattern(vector,delay):
    sink=Recorder()
    run(sink,vector,delay)
    return sink.ops


def patterns(freeze):
    raw=freeze.read_bytes()
    f=loads(raw)
    for index,event in enumerate(schedule(f)):
        _,i,_,target=event
        ops=[["calibrate",target]] if i==-1 else pattern(f["vectors"][i],target)
        yield dict(schema="sv-phase-pattern-v1",freeze_sha256=digest(raw),
                   evidence=f["evidence"],index=index,event=event,operations=ops)


def seal(freeze, observations, dest, lab, lot, device, procedure=None):
    """Accept a complete LF stream. Preserve originals and rejected archives."""
    raw=freeze.read_bytes()
    f=loads(raw)
    require(all(label(v) for v in (lab,lot,device)), "use pseudonymous IDs")
    if f["evidence"]=="asic_phase_prediction":
        require(procedure is not None and sha(procedure)==f["procedure_sha256"], "procedure changed")
    require(not dest.exists(), "refusing to overwrite an archive")
    require(not observations.is_symlink() and observations.is_file(),"observations must be a regular file")
    source_hash=sha(observations)
    header=dict(schema="sv-phase-raw-v1",endpoint=ENDPOINT,evidence=TIERS[f["evidence"]],
                freeze_sha256=digest(raw),gds_sha256=f["gds_sha256"],lab_id=lab,lot_id=lot,device_id=device)
    seal_hash=hashlib.sha256()
    dest.parent.mkdir(exist_ok=True,parents=True)
    with observations.open("rb") as inp, dest.open("xb") as out:
        head=(dumps(header)+"\n").encode()
        out.write(head)
        seal_hash.update(head)
        for i,event in enumerate(schedule(f),1):
            line=inp.readline()
            require(line.endswith(b"\n") and loads(line)["event"]==event, "bad event order or missing record")
            out.write(line)
            seal_hash.update(line)
        require(not inp.read(1) and sha(observations)==source_hash and freeze.read_bytes()==raw,
                "extra observations or inputs changed")
        out.write((dumps(dict(phase_sha256=seal_hash.hexdigest(),observations=i))+"\n").encode())
    report=validate(freeze,dest)
    report["observations_sha256"]=source_hash
    return report


if __name__=="__main__":
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest="action",required=True)
    sub.add_parser("compile").add_argument("freeze",type=Path)
    s=sub.add_parser("seal")
    for k in ("freeze","observations","output"):
        s.add_argument(k,type=Path)
    for k in ("lab","lot","device"):
        s.add_argument("--"+k,required=True)
    s.add_argument("--procedure",type=Path)
    args=p.parse_args()
    if args.action=="compile":
        for job in patterns(args.freeze):
            print(dumps(job))
    else:
        print(dumps(seal(args.freeze,args.observations,args.output,args.lab,args.lot,args.device,args.procedure)))
