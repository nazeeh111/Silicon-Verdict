"""Cross the issued FPGA netlists with one router. No programming interface."""

import argparse
import json
import platform
import re
import shutil
import subprocess
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations
from pathlib import Path
from statistics import median

from asic.recurrence import archives

from . import evidence, fixture, io, rank, replica, truth
from .sources import DATA, HERE, LABELS, WORK, dump, need, put, sha

PRIMARY = DATA / "cross"
HOSTS = ("macos", "linux")
PLAN = "3c7e6a89ee27e2802d81d854cf9ecf935afe804ee013435fede237862cb0c265"
PIN = "ec4f2df9dd27486b0ebf928c7156637a629cd39a21881f460978b0250a76aca0"


def digest_cells(top):
    pin_names = ["ports", "cells"]
    data = {k: top[k] for k in pin_names}

    def remove(obj):
        if type(obj) is dict:
            return {k: remove(v) for k, v in obj.items() if k != "attributes"}
        if type(obj) is list:
            return [remove(x) for x in obj]
        return obj

    return sha(dump(remove(data)))


def sources(fetch=False):
    need(sha((HERE / "hosts.md").read_bytes()) == PLAN, "different diagnostic plan")
    ci = evidence.receipt("screen")
    raw = archives.raw(ci, "products-screen", fetch)
    local = replica.MACHINE
    index = json.loads((local / "paths.json").read_bytes())
    need(
        sha((local / "paths.json").read_bytes()) == replica.LOCAL_PIN
        and sha((local / "logic.json").read_bytes()) == replica.RAW,
        "local reports",
    )
    full = [json.loads((dir / "logic.json").read_bytes()) for dir in (local, DATA)]
    need(
        full[0]["tools"]["nextpnr"] == full[1]["tools"]["nextpnr"],
        "different reported router",
    )
    result = {}
    for k in LABELS:
        name = io.filename("logic", k)
        mac = (local / name).read_bytes()
        need(sha(mac) == index[k]["posted"], "local capture")
        for i, archive in enumerate((mac, raw[evidence.PREFIX + name])):
            book, files = io.decode("logic", k, archive)
            target = full[i]["rows"][k]["observation"]
            identity = sha(files["ice.json"].encode())
            top = json.loads(files["ice.json"])["modules"]["wrapper"]
            need(
                book["success"] is True
                and book["source"] == target["source"]
                and files["pins.pcf"] == fixture.PCF
                and identity
                == (index[k]["ice_portable"] if not i else target["ice_sha256"])
                and truth.fpga(top) == target["ice"]
                and target["generic"]["table"] == target["ice"]["table"],
                "network " + k,
            )
            meta = {
                "ice": identity,
                "connectivity": digest_cells(top),
                "cones": replica.structure(files),
                "periods": [target["seeds"][str(s)]["ps"] for s in fixture.SEEDS],
                "table": target["ice"]["table"],
            }
            result[HOSTS[i], k] = (meta, files["ice.json"])
    return result, full[0]["tools"]["nextpnr"]


def trial(folder, k, body):
    put(folder / "ice.json", body.encode())
    put(folder / "pins.pcf", fixture.PCF.encode())
    reports = {}
    for seed in fixture.SEEDS:
        io.run(folder, fixture.pnr(seed), f"seed-{seed}.log")
        # Preserve every reported path. No local executable paths in published records.
        raw = (folder / f"route-{seed}.json").read_bytes()
        need(not re.search(rb"/(Users|private|Volumes)/", raw), "private absolute path")
        reports[str(seed)] = raw.decode()
    print("Routed", folder.parent.name, k, flush=True)
    return reports


def identity(expected):
    command = shutil.which("nextpnr-ice40")
    b = Path(command).resolve()
    msg = subprocess.check_output(
        [command, "--version"], stderr=subprocess.STDOUT, text=True
    ).strip()
    need(msg == expected, "router release")
    actual = b.parents[1] / "libexec/nextpnr-ice40"
    return {
        "version": msg,
        "wrapper": sha(b.read_bytes()),
        "binary": sha(actual.read_bytes() if actual.is_file() else b.read_bytes()),
    }


def run(inputs, target, folder, host="macos"):
    need(
        platform.system() == {"macos": "Darwin", "linux": "Linux"}[host],
        "run on the stated operating system",
    )
    build = identity(target)

    def single(pair):
        h, k = pair
        root = folder / h / k
        reports = trial(root, k, inputs[pair][1])
        contents = io.encode(
            "logic",
            k,
            {**build, "host": host, "input": h, "verified": inputs[pair][0]},
            reports,
        )
        put(folder / "data" / (h + "-" + k + ".json"), contents)

    with ThreadPoolExecutor(max_workers=2) as workers:
        list(workers.map(single, inputs))


def identifier(source, host):
    return source + ("_again" if source == host else "_here")


def summarize(rows, host="macos"):
    output = {}
    for c, d in combinations(
        ("macos", "linux", identifier("macos", host), identifier("linux", host)), 2
    ):
        methods = [(rows[m][c], rows[m][d]) for m in LABELS]
        med = {k: (median(rows[k][c]), median(rows[k][d])) for k in LABELS}
        reversal = []
        types = Counter()
        for a, b in combinations(LABELS, 2):
            kind = rank.classify(
                *(rank.order(i, j) for i, j in zip(med[a], med[b], strict=True))
            )
            types[kind] += 1
            if kind == "reversal":
                reversal.append([a, b])
        output[c + "_vs_" + d] = {
            "matched_seeds": sum(
                i == j for x, y in methods for i, j in zip(x, y, strict=True)
            ),
            "matched_medians": sum(a == b for a, b in med.values()),
            "pairs": dict(types),
            "largest_difference_ps": max(abs(a - b) for a, b in med.values()),
            "strict_reversals": reversal,
        }
    return output


def check(inputs, router, folder, record=False, host="macos"):
    rows = {}
    evidence_files = {}
    tools = None
    for k in LABELS:
        scores = {}
        specs = {}
        for h in HOSTS:
            file = h + "-" + k + ".json"
            b = (folder / file).read_bytes()
            meta, logs = io.decode("logic", k, b)
            evidence_files[file] = sha(b)
            need(
                meta["host"] == host
                and meta["input"] == h
                and meta["verified"] == inputs[h, k][0]
                and meta["version"] == router
                and set(logs) == {"1", "2", "3"},
                "rerun provenance",
            )
            run_tools = {
                field: meta[field] for field in ("binary", "wrapper", "version")
            }
            if tools is None:
                tools = run_tools
            need(run_tools == tools, "different router")
            specs[h] = meta["verified"]
            scores[h] = specs[h]["periods"]
            scores[identifier(h, host)] = [
                truth.routed(json.loads(logs[str(s)]))["ps"] for s in fixture.SEEDS
            ]
        need(specs["macos"]["table"] == specs["linux"]["table"], "product mismatch")
        rows[k] = {
            **scores,
            **{
                fld: specs["macos"][fld] == specs["linux"][fld]
                for fld in ("connectivity", "cones")
            },
        }
    summary = summarize(rows, host)
    result = {
        "schema": "product-router-repeat-1",
        "plan": PLAN,
        "approved": False,
        "physical": False,
        "rows": rows,
        "summary": summary,
        "tools": tools,
        "archives": evidence_files,
    }
    data = dump(result)
    output = folder / "comparison.json"
    if record and not output.exists():
        put(output, data)
    need(
        output.read_bytes() == data and (folder != PRIMARY or sha(data) == PIN),
        "different host result",
    )
    print(
        "REPORT",
        sha(data),
        *[sum(r[f] for r in rows.values()) for f in ("connectivity", "cones")],
    )
    for k, v in summary.items():
        print(
            k,
            v["matched_seeds"],
            v["matched_medians"],
            v["pairs"],
            v["largest_difference_ps"],
        )
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--run", type=Path)
    cli.add_argument("--trial", type=Path)
    cli.add_argument("--host", choices=HOSTS, default="macos")
    args = cli.parse_args()
    need(not (args.run and args.trial), "one stage")
    inputs, expected = sources(args.fetch)
    dest = PRIMARY
    if args.run:
        need(
            not args.run.exists() and WORK in args.run.resolve().parents,
            "new subfolder under build/product required",
        )
        run(inputs, expected, args.run.resolve(), args.host)
        dest = args.run.resolve() / "data"
    if args.trial:
        dest = args.trial.resolve() / "data"
    check(inputs, expected, dest, dest != PRIMARY, args.host)
