"""Replay a published stage, optionally re-reading every original tool file."""

import argparse
import json
import re
import subprocess

import acquire as a
import issue
import rewrite as r
import signals
from rewrite import encoded, hashfile, require

from asic.recurrence import archives

PREFIX = "audit/unmapped/records/"
PINS = {
    "right": "11b2240f789ab52c12c664c8479b754a479f330466951f34e65b6d2acec156c7",
    "left": "1cd1c057d7f3a98f446cec5600c9565ae4325c21e854c03edd988bc8513595d8",
    "prepare": "a5ecb0ac3ea7b7b5d36babac8d9b549ba4f80660494ab8ec17124dca40d8f23b",
}
DATA = issue.DATA
NETS = DATA / "network.json"
PROJECTIONS = ("fpga.json", "fpga.csv", "network.json")


def names(stage, jobs):
    require(stage in a.STAGES, "unexpected stage")
    core = [stage + ".json"]
    others = [t + "_" + m + ".json" for t, m in jobs]
    if stage == "prepare":
        core.extend(PROJECTIONS)
        others.extend(signals.name(t, m) for t, m in jobs)
    return core, {PREFIX + n for n in core + others}


def version(head, items):
    for path in sorted(set(items)):
        name = str(path.relative_to(r.ROOT))
        raw = subprocess.check_output(["git", "show", head + ":" + name], cwd=r.ROOT)
        require(raw == path.read_bytes(), "build input changed " + name)


def identity(stage, jobs, raw, fetch, admit):
    key = "rewrite-" + stage
    file = DATA / (key + ".json")
    h = hashfile(file)
    if stage in PINS:
        require(PINS[stage] == h, "receipt drift")
    else:
        require(raw and admit, "unbound receipt")
        print("RECEIPT", stage, h, flush=True)
    proof = json.loads(file.read_bytes())
    meta = archives.check(proof, key)
    core, inventory = names(stage, jobs)
    artifact = meta["artifacts"][0]
    require(
        set(meta["files"]) == inventory
        and artifact["selected"] == len(inventory)
        and re.fullmatch(r"sha256:[a-f0-9]{64}", artifact["digest"])
        and artifact["size_in_bytes"] > 0,
        "different stage contents",
    )
    for item in core:
        require(
            hashfile(DATA / item) == meta["files"][PREFIX + item],
            "changed export " + item,
        )
    blobs = None
    if raw:
        blobs = archives.raw(proof, key, fetch)
        head = meta["head_sha"]
        necessary = [
            *issue.FILES,
            issue.LOCK,
            issue.digits.TRACE,
            issue.digits.SCHEDULE,
            r.TRAINING,
        ]
        if stage != "prepare":
            necessary.extend(
                (
                    a.PREPARE,
                    a.NEXT,
                    DATA / "rewrite-prepare.json",
                    *(DATA / k for k in PROJECTIONS),
                )
            )
        version(head, necessary)
    print(
        stage,
        meta["head_sha"],
        proof["pin"]["commit"],
        len(inventory),
        "published files",
        flush=True,
    )
    return meta, blobs


def network(p, ice, meta, blobs):
    report = json.loads(NETS.read_bytes())
    require(set(report) == {t + "_" + m for t, m in p.JOBS}, "gate report coverage")
    truth = {}
    for (t, m), record in zip(p.JOBS, meta["trials"], strict=True):
        row = ice[t, m]
        sub = report[t + "_" + m]
        q = sub["network"]
        require(
            q["all_inputs"] == 65536
            and q["counts"]
            == {"SB_DFF": 24, "SB_LUT4": row["lut"], "SB_CARRY": row["carry"]}
            and re.fullmatch("[a-f0-9]{64}", q["table"])
            and truth.setdefault(t, q["table"]) == q["table"],
            "different gate table",
        )
        require(
            len(sub["ticks"]) == 346
            and min(sub["ticks"]) >= 0
            and max(sub["ticks"]) == row["ticks"],
            "unit delay coverage",
        )
        require(set(sub["paths"]) == {"11", "29", "47"}, "route inventory")
        for seed, path in sub["paths"].items():
            ps = row[f"seed_{seed}_ps"]
            require(
                path["segments"] >= 2
                and path["ps"] == ps
                and abs(sum(path["fs"].values()) - 1000 * ps) <= 604,
                "inconsistent FPGA path",
            )
        if blobs is not None:
            require(
                signals.inspect(p, t, m, record, blobs[PREFIX + signals.name(t, m)])
                == sub,
                "raw gate data changed",
            )
    require(len(set(truth.values())) == len(p.TASKS), "coefficient collision")


def load(frame, ledger, stages=a.STAGES, raw=False, fetch=False, admit=False):
    require(
        stages[0] == "prepare"
        and len(set(stages)) == len(stages)
        and set(stages) <= set(a.STAGES),
        "preparation required",
    )
    require(not fetch or raw, "download used without verification")
    rows = {}
    records = {}
    with issue.toolchain(frame, ledger) as p:
        fpga = json.loads((DATA / "fpga.json").read_bytes())
        models = None
        for key in stages:
            manifest, files = identity(key, p.JOBS, raw, fetch, admit)
            sheet = json.loads((DATA / (key + ".json")).read_bytes())
            rows[key] = a.validate_sheet(sheet, key, ledger, p)
            records[key] = {
                "head": manifest["head_sha"],
                "run": manifest["html_url"],
                "receipt": hashfile(DATA / ("rewrite-" + key + ".json")),
                "table": hashfile(DATA / (key + ".json")),
            }
            if key == "prepare":
                models = sheet["tools"]
                ice = a.verify_ice(ledger, p, fpga, (DATA / "fpga.csv").read_bytes())
                network(p, ice, fpga, files)
                before = a.baseline(ledger, p)
                if a.NEXT.exists() or len(stages) > 1:
                    require(encoded(before) == a.NEXT.read_bytes(), "changed baseline")
            else:
                require(sheet["tools"] == models, "different ASIC toolchain")
            for t, m in p.JOBS:
                current = rows[key][t, m]
                require(
                    {k: v for k, v in current.items() if k not in ("left", "right")}
                    == rows["prepare"][t, m]
                    and ("left" in current) == (key == "left")
                    and ("right" in current) == (key == "right"),
                    "stage drift",
                )
                if files is not None:
                    source = files[PREFIX + t + "_" + m + ".json"]
                    require(
                        a.report(source, t, m, key) == current,
                        "unreproducible tool summary " + t + " " + m,
                    )
            print("Replayed", key, len(rows[key]), "cases", flush=True)
    return ice, rows, records, before


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--raw",
        action="store_true",
        help="read the archived tool files from local Git objects",
    )
    parser.add_argument(
        "--fetch",
        action="store_true",
        help="retrieve original evidence objects from GitHub",
    )
    parser.add_argument("--stage", choices=a.STAGES, action="append")
    parser.add_argument(
        "--admit",
        action="store_true",
        help="verify a new stage before fixing its receipt hash",
    )
    args = parser.parse_args()
    steps = tuple(dict.fromkeys(["prepare", *args.stage])) if args.stage else a.STAGES
    load(*issue.verify(), steps, args.raw or args.fetch, args.fetch, args.admit)
