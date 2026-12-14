"""Reconstruct each path from the public SDF, then compare with held-command STA."""

import argparse
import gzip
import json
from types import SimpleNamespace

from asic.accumulator.paths import Network
from asic.accumulator.study import unpack
from asic.recurrence import archives, evidence, held
from benchmark.product.sources import dump, need, sha
from manufacturing.comparison import CORNERS

from . import budget, caseview, coverage, derates

PILOT = "two"
RECEIPT = "bf34c636e691702976728961b1704a4627ef68b09d489ca059f28085f8f65d20"
PINS = {
    "sensitivity": "18bdf08ae428a41d299bfbc5ee99fe4369e3267067c967697e1cc0f5b5105680",
    "pilot": "b1863d9d6551b479bf881d6a27f16096bd82dbfb131b6cfbdcca021da716aec5",
}
GROUPS = {"pilot": (PILOT,), "sensitivity": tuple(evidence.HISTORY)}


def rows(c, table, items):
    output = []
    for row in items:
        period = caseview.PERIOD - budget.as_fs(row["slack"])
        info = budget.data_chain(c, row, period, table, False)
        record = derates.observe(info, table)
        need(
            derates.miss(period, record["estimates"]["raw"])
            in (-info["sdf"]["distance_fs"], info["sdf"]["distance_fs"]),
            "SDF interval reconstruction",
        )
        record.update(
            start=c.io.registers[record["q"][:-2]][0],
            end=c.io.registers[record["d"][:-2]][0],
            path=sha(dump(info["condition"])),
        )
        output.append(record)
    return sorted(output, key=lambda r: r["end"])


def assessment(reference, report):
    meta, net, sdc, spef, sdf = reference
    derates.validate(sdc)
    c = SimpleNamespace(io=Network(net))
    tables = budget.tables(c, reference)
    result = {}
    for k in CORNERS:
        view = report[k]
        reports = view["reports"]
        need(held.inspect(net, reports) == view["summary"], "different held report")
        measured = rows(c, tables[k], caseview.parse(reports["held_max.json"]))
        data = [r for r in measured if 16 <= r["end"] < 112]
        need(len(data) == 96 and len(measured) == 115, "endpoint coverage")
        result[k] = {
            "full": derates.describe(measured),
            "data": derates.describe(data),
            "rows": measured,
            "sdf": sha(sdf[k]),
            "sta": sha(reports["held_max.json"].encode()),
            "library": view["library"],
        }
    return {
        "run": meta["run"],
        "views": result,
        "sdc": sha(sdc),
        "spef": sha(spef),
        "net": sha(net),
    }


def compute(group, fetch=False):
    receipt = (archives.RECORDS / "feedback-screen.json").read_bytes()
    need(sha(receipt) == RECEIPT, "pilot source")
    blobs = archives.raw(json.loads(receipt), "feedback-screen", fetch)
    trials = {}
    for key in GROUPS[group]:
        body = blobs["audit/recurrence/analysis/" + key + "-held.json"]
        views = unpack(json.loads(body))
        record = evidence.record(key, fetch)
        trials[key] = assessment(record, views)
    return {
        "schema": "sv-derate-recovery-1",
        "physical": False,
        "approved": False,
        "group": group,
        "protocol": derates.PLAN,
        "screen": RECEIPT,
        "trials": trials,
    }


def check(group, raw=False, fetch=False, record=False):
    path = coverage.OUTPUT / ("timing-" + group + ".json.gz")
    if raw or fetch or record:
        latest = dump(compute(group, fetch))
        if record and not path.exists():
            coverage.save(path, gzip.compress(latest, mtime=0), True)
        need(gzip.decompress(path.read_bytes()) == latest, "raw envelope replay drift")
    buf = gzip.decompress(path.read_bytes())
    need((record and group not in PINS) or sha(buf) == PINS[group], "different study")
    data = json.loads(buf)
    need(
        data["approved"] is data["physical"] is False
        and data["screen"] == RECEIPT
        and data["protocol"]
        == derates.PLAN
        == sha((derates.device.BASE / "derates.md").read_bytes())
        and set(data["trials"]) == set(GROUPS[group]),
        "wrong group",
    )
    for key, entry in data["trials"].items():
        for k, details in entry["views"].items():
            applied = details["rows"]
            need(
                derates.describe(applied) == details["full"]
                and derates.describe([r for r in applied if 16 <= r["end"] < 112])
                == details["data"],
                "coverage",
            )
            print(
                key,
                k,
                [
                    (label, v["covered"], v["max_distance_fs"])
                    for label, v in details["full"].items()
                ],
            )
    print("RECOVERY", group, sha(buf))
    return data


if __name__ == "__main__":
    cmd = argparse.ArgumentParser(description=__doc__)
    cmd.add_argument("group", choices=GROUPS)
    for flag in ("raw", "fetch", "record"):
        cmd.add_argument("--" + flag, action="store_true")
    args = cmd.parse_args()
    check(args.group, args.raw, args.fetch, args.record)
