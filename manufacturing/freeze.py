"""Bind the engineering forecasts to a future lab plan without driving a device.

A real qualification, calibrated setup and independent timestamp are external
evidence. This program has no hardware adapter, order API or submission path.
"""
import argparse
import csv
from pathlib import Path

from bench.model import check_plan, loads, label
from bench.phase import check as check_phase, REQUIRED
from bench.study import validate_freeze

from .comparison import read_table, ROOT, CORNERS, compile_table
from .records import HERE, digest, formatted, require

PROJECT = HERE.parent
BASE = PROJECT/"characterization/results"
ARCHIVE = HERE/"predictions"
CHECKSUM = "ea7ecd2398adcf9b335e2e14223d090b88609c1120fa5dd84413f5b04bbc8741"


def declared_vectors():
    directed = loads((BASE/"transitions.json").read_bytes())
    pairs = [r["inputs"] for r in directed["stimuli"]]
    require(len(pairs)==33, "original workload changed")
    with (PROJECT/"data/vectors.csv").open() as stream:
        frame = [[int(r[k]) for k in ("a0","b0","a1","b1")] for r in csv.DictReader(stream)]
    require(len(frame)==346,"transition frame changed")
    # Preserve first occurrence. The original directed set is included for
    # comparability. It does not certify paths in the other mapped designs.
    unique = [list(t) for t in dict.fromkeys(tuple(v) for v in pairs+frame+REQUIRED if v[:2]!=v[2:])]
    require(all(v in unique for v in REQUIRED),"phase controls missing")
    return unique


def commitments():
    require(digest((ROOT/"manifest.json").read_bytes())==CHECKSUM,"changed results manifest")
    records=read_table(ROOT)
    require(formatted(compile_table(records))==(ROOT/"sensitivity.json").read_bytes(),"changed screening rule")
    original=loads((BASE/"forecast.json").read_bytes())
    require(original["gds_sha256"]==records["reference"]["gds_sha256"],"unmatched control macro")
    vectors=declared_vectors()
    result={"workload.json":formatted(vectors)}
    for key,record in records.items():
        if record["electrical_exceptions"]:
            continue
        timing=record["timing"]
        common=dict(schema="sv-engineering-forecast-v1", evidence="extracted_prediction",
                    role="original",plan_status="unbound",authorized_for_testing=False,
                    gds_sha256=record["gds_sha256"], process="ihp-sg13cmos5l",
                    record_sha256=digest(formatted(record)), netlist_sha256=record["netlist"],
                    vectors_sha256=digest(result["workload.json"]), variant=key,
                    lanes=original["lanes"],task=original["task"],design_sha256=original["design_sha256"])
        candidates=[str(i) for i in range(2,14)]
        for mode in ("held","select"):
            if mode not in timing["tt"]:
                continue
            bounds={c:timing[c][mode] for c in CORNERS}
            values={k:bounds["tt"]["paths_ps"]["capture_"+k.zfill(2)]["max"] for k in candidates}
            blocked={str(i):["reference_can_fail_first_"+c for c in CORNERS
                             if i in bounds[c]["possible_veto"]] for i in range(2,14)}
            conditions={k:v for k,v in blocked.items() if v}
            proposal=dict(common,controls=conditions)
            if mode=="held":
                proposal.update(endpoint="two_edge_period",periods_ps=values, plans=[],
                                features=timing["tt"]["held_features"],command="0xd0")
            else:
                proposal.update(endpoint="ui0_select_to_capture",predicted_phase_ps=values,command="0xff")
            result[key+"-"+mode+".json"]=formatted(proposal)
    return result


def verify():
    outputs=commitments()
    for name,b in outputs.items():
        require((ARCHIVE/name).read_bytes()==b,"forecast drift "+name)
    require(set(outputs)=={p.name for p in ARCHIVE.glob("*.json")},"extra forecasts")
    return outputs


def bind(data,mode,run_id,plans,procedure,grid):
    """Prepare a new physical-format lock. Never infer operator approval."""
    require(label(run_id) and plans and procedure, "missing plan identity")
    proposal=loads(data)
    require(proposal["authorized_for_testing"] is False and proposal["plan_status"]=="unbound",
            "need an engineering forecast")
    encoded=[p.read_bytes() for p in plans]
    require(len(encoded)==len(set(encoded)),"duplicate plan")
    vectors=loads(grid)
    require(digest(grid)==proposal["vectors_sha256"], "workload digest")
    procedure_hash=digest(procedure.read_bytes())
    if mode=="held":
        require(proposal["endpoint"]=="two_edge_period","incompatible endpoint")
        conditions=[]
        for raw in encoded:
            plan=loads(raw)
            check_plan(plan)
            require(plan["vectors"]==vectors and plan["condition_id"] not in conditions,
                    "changed workload or repeated condition")
            conditions.append(plan["condition_id"])
        final=dict(proposal,schema="sv-physical-v1",evidence="asic_prediction",run_id=run_id,
                   plans=[digest(raw) for raw in encoded], procedure_sha256=procedure_hash,
                   plan_status="bound_pending_lab_qualification")
        return validate_freeze(final)
    require(mode=="select" and proposal["endpoint"]=="ui0_select_to_capture" and
            len(encoded)==1 and not proposal["controls"], "unqualified phase mode")
    body=loads(encoded[0])
    require(not (set(body)&{"schema","evidence","endpoint","run_id","gds_sha256","procedure_sha256",
                            "lanes","predicted_phase_ps","vectors"}), "controller must not override predictions")
    final=dict(body,schema="sv-phase-freeze-v1",endpoint=proposal["endpoint"],evidence="asic_phase_prediction",
               run_id=run_id,gds_sha256=proposal["gds_sha256"],procedure_sha256=procedure_hash,
               lanes=proposal["lanes"],predicted_phase_ps=proposal["predicted_phase_ps"],vectors=vectors)
    check_phase(final)
    return final


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    cmd=parser.add_subparsers(dest="action",required=True)
    cmd.add_parser("verify")
    cmd.add_parser("regenerate")
    lock=cmd.add_parser("bind")
    lock.add_argument("variant")
    lock.add_argument("--mode",choices=("held","select"),required=True)
    lock.add_argument("--plan",type=Path,action="append",required=True)
    lock.add_argument("--procedure",type=Path,required=True)
    lock.add_argument("--run-id",required=True)
    lock.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    if args.action=="regenerate":
        ARCHIVE.mkdir(exist_ok=True)
        for name,b in commitments().items():
            dest=ARCHIVE/name
            require(not dest.exists() or dest.read_bytes()==b,"create a new forecast revision")
            if not dest.exists():
                with dest.open("xb") as f:
                    f.write(b)
    official=verify()
    print(len(official)-1,"engineering forecasts and",len(loads(official["workload.json"])),"distinct transitions")
    if args.action=="bind":
        key=args.variant+"-"+args.mode+".json"
        require(key in official, "unknown or excluded layout and endpoint")
        out=bind(official[key],args.mode,args.run_id,args.plan,args.procedure,official["workload.json"])
        with args.out.open("xb") as f:
            f.write(formatted(out))
        print("Publish this digest and file before tests", digest(formatted(out)))
        print("No authority to operate, spend or submit is granted.")
