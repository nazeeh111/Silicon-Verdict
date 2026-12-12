"""Generate the local decision inspector only from validated probe records."""
import argparse
import json
from pathlib import Path
from .audit import check_receipts
from .frame import OUT, ROOT
from manufacturing.comparison import ARMS, CORNERS
from manufacturing.records import require

PAGE = ROOT/"docs/decisions/data.js"


def data():
    index = json.loads((OUT/"builds.json").read_bytes())
    lock = json.loads((OUT/"lock.json").read_bytes())
    result = dict(stages={},arms=lock["trials"])
    for k,lanes in ARMS.items():
        result["arms"][k]["lanes"] = lanes
    for mode in ("area","delay"):
        if mode not in index or "timing_tree" not in index[mode]:
            continue
        d=check_receipts(mode)
        path=OUT/mode
        record=json.loads((path/"implementation.json").read_bytes())
        probes=json.loads((path/"paths.json").read_bytes())
        stage=dict(gds=d["gds_sha256"],control=d["control_fs"],run=record["run"],
                   mapping=record["strategy"],arms={},verified=len(probes))
        for arm,item in d["comparisons"].items():
            q=item["selected"]
            if q is None:
                stage["arms"][arm]=None
                continue
            times={c:[probes[k[c]]["required_fs"] for k in q["queries"]] for c in CORNERS}
            require(tuple(q["stimulus"])==tuple(result["arms"][arm]["stimulus"])
                    and q["target"]==result["arms"][arm]["target_bit"]
                    and q["direction"]==result["arms"][arm]["predicted_faster"],
                    "not the original choice")
            stage["arms"][arm]=dict(t=times,gaps=q["all_gaps_fs"],pair=q["gap_fs"],
                                    floor=q["control_gap_fs"],score=q["score_fs"],
                                    sdf=min(q["sdf_pair_fs"],q["sdf_control_fs"]),
                                    classes=item["exact"],proper=q["clears_25ps"],
                                    chains=[[[x[2],x[3],x[1]] for x in p["path"]] for p in q["paths"]])
        result["stages"][mode]=stage
    return result


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--check",action="store_true")
    a=p.parse_args()
    d=data()
    output="const DECISIONS="+json.dumps(d,separators=(",",":"),sort_keys=True,ensure_ascii=False)+";\n"
    if a.check:
        require(output==PAGE.read_text(),"stale decision export")
    else:
        PAGE.parent.mkdir(parents=True,exist_ok=True)
        PAGE.write_text(output)
    print("Verified",len(d["stages"]),"mappings with independent prediction identities")


if __name__=="__main__":
    main()
