"""Account for the mapped fixture's electrical warnings without accepting the layout."""

import argparse
import json
import re

from benchmark.product import asic, evidence
from benchmark.product.sources import DATA, LABELS, dump, need, put, sha

from . import coverage, net

FILE = coverage.OUTPUT / "mapped-warnings.json"
PIN = "aca6cd22e91dec1c0b7f1b7cdb7ae8998bb29b48a4d20ad2d4cbb121e4486e4a"


def parse(core, text):
    # A printed slack of -1 can appear as a blank in this OpenSTA table.
    need(
        text.strip().startswith("max fanout")
        and not re.search(r"(?m)^max (?!fanout)", text),
        "unexpected warning type",
    )
    results = {}
    for line in text.splitlines():
        if "VIOLATED" not in line:
            continue
        m = re.fullmatch(
            r"\s*(\S+)/(\w+)\s+(\d+)\s+(\d+)\s+(?:(-\d+)\s+)?\(VIOLATED\)\s*", line
        )
        need(m, "unexpected violation syntax")
        k, p, lim, val, slack = m.groups()
        limit, actual = int(lim), int(val)
        need(
            limit == 8 < actual
            and core.output(k) == p
            and k not in results
            and (
                (slack is None and actual == 9)
                or (slack is not None and int(slack) == limit - actual)
            ),
            "fanout limit, pin or slack",
        )
        results[k] = actual
    count = {
        k: len(core.loads[q]) for k, q in core.outputs.items() if len(core.loads[q]) > 8
    }
    need(count == results, "fanout census differs from report")
    return [
        {"pin": k + "/" + core.output(k), "loads": n, "launch": k in core.launch}
        for k, n in sorted(results.items())
    ]


def read(fetch):
    runs = coverage.archive("mapped", fetch)
    lib = asic.LIBS["tt"].read_text()
    need(
        re.findall(r"(?m)^ +(?:default_)?fanout_load : (\S+);", lib) == ["1"]
        and re.findall(r"(?m)^ +(?:default_)?max_fanout : (\S+);", lib) == ["8"],
        "fanout semantics",
    )
    rows = evidence.read("mapped")
    records = {}
    for k in LABELS:
        data = coverage.recover("mapped", runs, k)
        core = net.Isolated(data["net.v"])
        warnings = parse(core, data["tt-limits.rpt"])
        need(len(warnings) == rows[k]["ideal"]["limit_violations"], "limit coverage")
        records[k] = {
            "warnings": warnings,
            "net": sha(data["net.v"].encode()),
            "report": sha(data["tt-limits.rpt"].encode()),
            "type": "max fanout",
            "limit": 8,
            "electrically_clean": not warnings,
        }
    return {
        "phase": "mapped-ideal",
        "source": sha((DATA / "mapped.json").read_bytes()),
        "records": records,
        "physical": False,
        "approved": False,
    }


def check(raw=False, fetch=False, record=False):
    if raw or fetch:
        if fetch:
            asic.flow.pdk(True)
        data = dump(read(fetch))
        if record and not FILE.exists():
            put(FILE, data)
        need(FILE.read_bytes() == data, "different ideal reports")
    buf = FILE.read_bytes()
    need(sha(buf) == PIN or (record and PIN is None), "fanout record")
    result = json.loads(buf)
    records = result["records"]
    models = evidence.read("mapped")
    need(
        set(records) == set(LABELS)
        and result["approved"] is result["physical"] is False
        and result["source"] == sha((DATA / "mapped.json").read_bytes()),
        "row scope",
    )
    for k, r in records.items():
        need(
            r["net"] == models[k]["map"]
            and len(r["warnings"]) == models[k]["ideal"]["limit_violations"] > 0
            and r["limit"] == 8
            and not r["electrically_clean"],
            "ideal model",
        )
    names = [w for q in records.values() for w in q["warnings"]]
    print(
        sha(buf),
        len(names),
        "max fanout warnings",
        sum(int(z["launch"]) for z in names),
        "at launch",
        max(z["loads"] for z in names),
        "maximum",
    )
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("fetch", "raw", "record"):
        p.add_argument("--" + arg, action="store_true")
    args = p.parse_args()
    check(args.raw or args.record, args.fetch, args.record)
