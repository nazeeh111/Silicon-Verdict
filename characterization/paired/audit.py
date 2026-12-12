"""Verify exact matched stimuli and both independent reconstructions."""
import argparse
import csv
from io import StringIO
import json
from pathlib import Path
from manufacturing.comparison import ARMS, CORNERS, fs
from manufacturing.records import HERE, digest, formatted, require, tree
from .replay import OUT, PINS, read, tests, interpret, evaluate, command

COMMIT = "0e50396fdb92557cb903f451bdfb5a793123782e"
SEAL = "ee199a99b010629d7b077a72484cf240fefe51585c5a0ee89a44e60ed24f0dd7"


def verify(saved=None):
    inventory = (OUT/"manifest.json").read_bytes()
    require(digest(inventory)==SEAL, "timing manifest")
    signed = json.loads(inventory)
    checksums = signed["files"]
    report = (OUT/"replay.json").read_bytes()
    require(signed["conclusion"]=="success" and len(checksums)==193 and
            checksums["audit/replay.json"]==digest(report), "invalid timing archive")
    if saved is not None:
        require(saved["manifest.json"]==inventory and all(digest(saved[k])==v
                for k,v in checksums.items()), "incomplete raw evidence")
    report = json.loads(report)
    require(report["physical"] is report["authorized_for_testing"] is False and
            report["input_hashes"] == {k:v[-1] for k,v in PINS.items()}, "evidence type")
    result = StringIO()
    writer = csv.writer(result,lineterminator="\n")
    writer.writerow("endpoint layout contrast changed certified classes target a0 b0 a1 b1 "
                    "search_order sdf_pair_fs sdf_control_fs sta_pair_fs sta_control_fs "
                    "status clears_25ps".split())
    seen = 0
    for kind in PINS:
        for label,data in sorted(read(kind).items()):
            tag = kind+"_"+label
            scenario = report["scenarios"][tag]
            ctl = json.loads((HERE/"comparison"/(label+".json")).read_bytes())
            require(data["gds_sha256"] == ctl["gds_sha256"] and data["netlist"] == ctl["netlist"]
                    and ctl["electrical_exceptions"] == {}, "layout identity")
            for c in CORNERS:
                mode = "select" if kind=="lead" else "held"
                require(data["control_fs"][c] == fs(ctl["timing"][c][mode]["control_ps"]),
                        "changed control")
            body,counts = tests(kind,data)
            require(scenario["gate"]==dict(**counts,test_sha256=digest(body.encode()),
                    netlist_sha256=data["netlist"],false_pin_rejected=True,physical=False),
                    "gate regression")
            reports = scenario["paths"]
            require(len(reports)==48 and set(data["comparisons"])==set(ARMS), "missing probes")
            for key,row in sorted(data["comparisons"].items()):
                chosen = row["selected"]
                for c in CORNERS:
                    for x in chosen["paths"]:
                        name = f"{key}-{c}-{x['lane']:02}"
                        addr = f"audit/{kind}/{label}/{name}.json"
                        r = reports[name]
                        require(r["report_sha256"]==checksums[addr] and
                                r["commands_sha256"]==digest(command(kind,x).encode()), "different pin query")
                        if saved is not None:
                            actual = evaluate(kind,x,saved[addr])
                            require(all(r[k]==v for k,v in actual.items()), "different path receipt")
                        seen += 1
                outcome = interpret(data,row,key,reports)
                require(outcome==scenario["contrasts"][key], "wrong pair reduction")
                writer.writerow([kind,label,key,row["changes"],row["certified"],row["classes"],
                                 chosen["target"],*chosen["stimulus"],chosen["direction"],
                                 chosen["gap_fs"],chosen["control_gap_fs"],outcome.get("margin_fs"),
                                 outcome.get("control_gap_fs"),outcome["status"],outcome.get("clears_25ps")])
    require(seen==192, "endpoint count")
    return result.getvalue().encode()


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    source=parser.add_mutually_exclusive_group()
    source.add_argument("--local-objects",action="store_true")
    source.add_argument("--fetch",action="store_true")
    parser.add_argument("--write",type=Path)
    a=parser.parse_args()
    raw=tree(COMMIT, a.fetch) if a.fetch or a.local_objects else None
    data=verify(raw)
    if a.write:
        with a.write.open("xb") as f:
            f.write(data)
    else:
        require((OUT/"contrasts.csv").read_bytes()==data,"stale contrasts")
    print("Recomputed 16 contrasts from 192 "+("raw reports" if raw else "path receipts"))
