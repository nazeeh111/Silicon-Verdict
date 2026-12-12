"""Build deterministic, self-contained review ZIPs. No payment or submission code."""
import argparse
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
import zipfile

from .comparison import read_table, ROOT
from .freeze import verify
from .records import HERE, REPOSITORY, TOP, digest, formatted, from_zip, require

BASE=HERE.parent
PUBLIC={"reference":HERE/"sv1/tt_submission.zip","counter_two":HERE/"candidates/counter_two.zip",
        "dual":HERE/"candidates/dual.zip"}


def payload(label):
    require(label in PUBLIC,"no selected engineering package")
    plans=verify()
    rec=read_table(ROOT)[label]
    raw=PUBLIC[label].read_bytes()
    require(digest(raw)==rec["kit"],"not the original workflow artifact")
    files=from_zip(raw)
    hard="tt_submission/"+TOP
    for suffix,key in ((".gds","gds_sha256"),(".v","netlist"),(".nom.spef","spef_sha256")):
        require(digest(files[hard+suffix])==rec[key],"layout identity "+key)
    require(all(files[hard+ext] for ext in (".lef",".oas")), "missing exchange format")
    ident=json.loads(files["tt_submission/commit_id.json"])
    require(ident["commit"]==rec["commit"] and ident["workflow_url"]==rec["run"],"wrong run")
    require(not rec["electrical_exceptions"] and rec["transition"]["one_transition"]=="equivalent" and
            rec["setup_slack_ns"]>0 and rec["hold_slack_ns"]>0,"open engineering fault")
    require(rec["tiles"]=="1x2" and len(rec["prechecks"])==10,"wrong check scope")
    bench=BASE
    if label=="counter_two":
        from .experiments import stage_counter
        stage_counter.stage()
        bench=stage_counter.OUT
    if label=="dual":
        from .experiments import stage_factorial
        bench=stage_factorial.stage("dual")
    result={"original/tt_submission.zip":raw, "checks/implementation.json":formatted(rec),
            "checks/workload.json":plans["workload.json"]}
    for name in ("info.yaml","src/project.v","src/config.json","LICENSE"):
        source=bench/name if (bench/name).is_file() else BASE/name
        require(files[name]==source.read_bytes(),"generated source differs "+name)
        result["source/"+name]=files[name]
    for name in ("test/Makefile","test/tb.sv","test/xunit.py","NOTICE",".github/workflows/gds.yaml"):
        source=bench/name if (bench/name).is_file() else BASE/name
        result["source/"+name]=source.read_bytes()
    # Forks should only launch the hardening flow by manual dispatch.
    flow="source/.github/workflows/gds.yaml"
    text=result[flow].decode()
    require(text.count("  push:")==1 and text.count("permissions:")==1, "check workflow events")
    result[flow]=(text.split("  push:",1)[0]+"permissions:"+text.split("permissions:",1)[1]).encode()
    # Keep the original ZIP untouched. The source tree adds variant context to
    # the original operator guide so a reviewer can identify the exact mapping.
    change={"reference":"SV1 with binary counter. No alternate data path.",
            "counter_two":"The two Johnson rings encode the edge count. The bus protocol is unchanged.",
            "dual":("Johnson monitor and optional select path. At command 0xff and enable high, "
                    "UI0 selects the second preloaded word for the next capture. Only the dedicated "
                    "phase controller may drive this operation. Hold UI0 low in the periodic experiment.")}[label]
    result["source/docs/info.md"]=files["docs/info.md"]+("\n\n## Variant\n\n"+change+"\n").encode()
    for op in ("held","select"):
        name=label+"-"+op+".json"
        if name in plans:
            obj=json.loads(plans[name])
            require(obj["gds_sha256"]==rec["gds_sha256"] and obj["record_sha256"]==digest(formatted(rec)),
                    "forecast mismatch")
            result["checks/"+name]=plans[name]
    for name in ("firmware/sv_board.py","firmware/phase_controller.py","bench/phase.md","bench/protocol.md",
                 "bench/README.md","characterization/access-and-cost.md","manufacturing/comparison/README.md"):
        if label!="dual" and "phase" in name:
            continue
        result["operator/"+name]=(BASE/name).read_bytes()
    if label != "reference":
        pair=json.loads((HERE/"candidates/reproduction.json").read_bytes())[label]
    else:
        pair=json.loads((HERE/"sv1/reproduction.json").read_bytes())
    require(pair["builds"][0]["gds_sha256"]==rec["gds_sha256"],"build comparison mismatch")
    result["checks/reproduction.json"]=formatted(pair)
    meta=dict(schema="sv-engineering-review-v1",variant=label,process=rec["process"],
              git_source=rec["commit"],pdk_build=rec["run"],archived_files=REPOSITORY+"/tree/"+rec["tree"],
              top=TOP,tiles=rec["tiles"],evidence="pre_silicon",gds_sha256=rec["gds_sha256"],
              original_kit_sha256=rec["kit"],physical_observations=0,approved_for_submission=False,
              pending=["confirmed reachability and uncertainty on the real carrier",
                       "path exercise and control attribution for the chosen workload",
                       "current shuttle and top-level integration review",
                       "actual lab and die access, device limits and signed acquisition protocol",
                       "written all-in quotation and explicit user approval for this revision"])
    result["review.json"]=formatted(meta)
    result["README.md"]=(f"""# Silicon Verdict engineering review · {label}

{change}

This ZIP is for independent checking. It does not authorize an order, upload, lab appointment or powered test. It contains no observations of a Silicon Verdict device.

* Verify all members with the SHA256SUMS file after extraction. Compare its digest with a separately published receipt.
* original/tt_submission.zip preserves the unmodified action artifact, including the source copy at the time of hardening. Its GDS has SHA-256 {rec['gds_sha256']}.
* source/ contains a stand-alone hardening project including the exact staged RTL and testbench. Verify by running make in source/test with Icarus and Python installed. For a new public fork, use the included manual GDS workflow. This project has no automated submission step.
* checks/ contains the per-corner register data, gate proof, repeat comparison and pre-lab engineering predictions. The forecasts need binding to an approved acquisition plan before testing.
* operator/ holds the controller files and guides for context. Run measurement commands from a checkout of [the full platform]({REPOSITORY}). Resolve relative documentation links there.

A top-level path summary can miss register paths in the presence of slow I/O. Read the endpoint-specific timing evidence and the [functional path audit]({REPOSITORY}/tree/main/characterization/exercise) before choosing a chip. A static ranking alone does not establish that the prescribed transitions can exercise the limiting paths.

The original [hardening run]({rec['run']}) and its [archived evidence]({meta['archived_files']}) record the complete input identity. A fresh layout changes the identity and needs a new review. Confirm compatibility with the shuttle's current requirements before any submission. A closed block is not a padframed standalone chip.
""").encode()
    from .devices.review import attach
    attach(result)
    result["SHA256SUMS"]="".join(f"{digest(v)}  {k}\n" for k,v in sorted(result.items())).encode()
    return result


def archive(members):
    buffer=io.BytesIO()
    with zipfile.ZipFile(buffer,"w") as z:
        for name,data in sorted(members.items()):
            info=zipfile.ZipInfo(name)
            info.external_attr=0o100644<<16
            z.writestr(info,data,compress_type=zipfile.ZIP_STORED)
    return buffer.getvalue()


def write(label,location):
    body=payload(label)
    blob=archive(body)
    require(from_zip(blob)==body,"package round trip")
    target=location/("silicon-verdict-"+label+"-review.zip")
    location.mkdir(exist_ok=True,parents=True)
    if target.exists():
        require(target.read_bytes()==blob,"choose a new directory for a different review record")
    else:
        with target.open("xb") as f:
            f.write(blob)
    return f"{digest(target.read_bytes())}  {target.name}"


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--layout",choices=sorted(PUBLIC))
    p.add_argument("--out",type=Path,default=Path("build/review-kits"))
    p.add_argument("--gate",action="store_true",help="check blockers and exit nonzero if any remain")
    a=p.parse_args()
    items=[a.layout] if a.layout else sorted(PUBLIC)
    with redirect_stdout(sys.stderr):
        lines=[write(name,a.out) for name in items]
    print("\n".join(lines), flush=True)
    print("HOLD. Engineering checks completed. There is no manufacturing approval.",file=sys.stderr)
    if a.gate:
        with redirect_stdout(sys.stderr):
            pending=json.loads(payload(items[0])["review.json"])["pending"]
        for item in pending:
            print("Pending",item,file=sys.stderr)
        raise SystemExit(2)


if __name__=="__main__":
    main()
