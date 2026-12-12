"""Create a self-contained read-only browser dataset with no network dependency."""
import csv
from pathlib import Path
import json
import sys

from chip import mapping
from designs import TASKS, METHODS
from report import audit

ROOT=Path(__file__).resolve().parents[1]
D=ROOT/"data"


def read_json(path):
    return json.loads(path.read_text())


def rows(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def bundle():
    groups=audit(D)
    trace=ROOT/"fpga/evidence/launch.csv"
    if not trace.is_file():
        trace=ROOT/"build/fpga/launch.csv"
    result={"groups":groups,"tasks":TASKS,"methods":METHODS,"summary":read_json(D/"summary.json"),
            "pairs":rows(D/"pairs.csv"),"losses":rows(D/"regret.csv"),"map":read_json(D/"asic/map.json"),
            "lanes":mapping(read_json(D/"selection.json")),"verify":read_json(D/"verification.json"),
            "hosts":read_json(D/"linux-x64/contrast.json"),"draw":read_json(D/"selection.json"),"freeze":read_json(D/"freeze.json"),
            "trace":rows(trace),"example":read_json(ROOT/"benchmark/example/entry.json")}
    if (D/"transfer/summary.json").exists():
        result["transfer"]={"summary":read_json(D/"transfer/summary.json"),
                            "regret":rows(D/"transfer/regret.csv")}
    rec=ROOT/"manufacturing/comparison"
    result["matrix"]=read_json(rec/"sensitivity.json")
    result["contrasts"]=rows(rec/"contrasts.csv")
    result["library"]=rows(ROOT/"characterization/results/corners.csv")
    result["macro"]=read_json(ROOT/"manufacturing/sv1/reproduction.json")
    return "window.SV="+json.dumps(result,separators=(",",":"),ensure_ascii=True,allow_nan=False)+";\n"


if __name__=="__main__":
    path=ROOT/"docs/results.js"
    data=bundle()
    if "--check" in sys.argv:
        if path.read_text()!=data:
            raise SystemExit("Explorer is stale. Run python3 scripts/export.py")
    else:
        path.write_text(data)
