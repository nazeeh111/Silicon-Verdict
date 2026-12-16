"""Terminal-specific sensitivity for conditional paths on the two one-tile layouts."""

import argparse
import csv
import gzip
import io
import json
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

from asic.fourway import chains, score, support
from asic.recurrence import archives
from manufacturing.devices.sources import PNL
from manufacturing.flat import graph, proof
from manufacturing.panels import extract, vault
from manufacturing.records import digest, formatted, require

from . import collect, passive, rational, recount

TRACKS = ("four", "exchange4", "fine-four", "fine-exchange4", "edge-four")
STUDY = "process-path-loads"
OUTPUT = collect.HERE.parents[1] / "build/fourway/reports"
STORE = collect.HERE / "single"
PINS = {
    "edge-four": "2bff92dcbf3eb82da32e2c197c6527c5d92a1c16f1a657825be707625a27b375",
    "fine-exchange4": "137cfb812e7c8b648e6b85a0678b6016b8fc93e5996fb82cec3a89f190f07eb9",
    "fine-four": "fff7a91bad1c1f037340282836d5ede7e320f8767c44767b721b3f07eb6fdd15",
    "exchange4": "6304a18c05895d6d749de5c1e0d011d1f7fa9f8b09d77207502b9118f439cfda",
    "four": "21b4b666a08cee13bf369b25a6e4fdee33d9492635e046963c89f94ab4f44fd7",
}


def inputs(mode):
    require(mode in TRACKS, "single tile only")
    design, folder, _ = extract.stage(mode)
    group = score.read()["layouts"][design]
    packet = vault.read(design)
    meta = json.loads(packet[f"signoff/{design}-manifest.json"])
    key = meta["files"][PNL]
    with ZipFile(io.BytesIO(packet["signoff/records.zip"])) as z:
        raw = z.read(key)
    info = extract.verify(mode)
    require(
        digest(raw) == key
        and info["records"]["bare"]["gds"] == group["gds"]
        and info["physical"] is info["approved"] is False,
        "layout binding",
    )
    records = chains.read(design)
    book = support.read()
    target = records["trials"][0]
    table = {
        "origin": "one_tile",
        "mode": design,
        "tests": {"target": [target["paths"]["6"]]},
        "reference": target,
        "all_paths": book["paths"][design],
    }
    receipt = json.loads((folder / (extract.STAGE + ".json")).read_bytes())
    return raw, info, table, receipt


def members(table, pins):
    paths = table["all_paths"]
    groups = []
    signals = set()

    def add(uid, entry, lane, trial):
        if not entry:
            require(
                table["mode"] == "four" and trial == "target" and lane == 13,
                "lost chain",
            )
            groups.append({"trial": trial, "lane": lane, "status": "unresolved"})
            return
        chain = entry["path"]
        require(
            lane == entry["lane"]
            and entry["launch_q"] == chain[0][2]
            and entry["capture_d"] == chain[-1][3],
            "wrong probe",
        )
        nets = []
        for name, _, driver, sink in chain:
            require(pins[driver] == pins[sink] == name, "mismatched net")
            nets.append(name)
        clocks = [
            pins[entry[key].split("/")[0] + "/CLK"] for key in ("launch_q", "capture_d")
        ]
        groups.append(
            {
                "trial": trial,
                "id": uid,
                "lane": lane,
                "output": entry["output"],
                "status": "resolved",
                "data": nets,
                "clocks": clocks,
            }
        )
        signals.update(nets + clocks)

    for i in range(6, 14):
        add(str(i), table["reference"]["paths"].get(str(i)), i, "target")
    for uid, p in sorted(paths.items()):
        add(uid, p, p["lane"], "common")
    require(len(groups) == len(paths) + 8, "link inventory")
    return groups, signals


def solve(placed, info, table, cert, search=False):
    left = proof.recover(cert["placed"])
    right = proof.recover(cert["extracted"]["edges"])
    mapping = cert["extracted"]["nets"]
    pins = cert["ports"]
    require(
        cert["approved"] is cert["physical"] is False
        and cert["pnl"] == digest(placed)
        and cert["plan"] == digest((collect.HERE / "single.md").read_bytes()),
        "different extraction",
    )
    graph.verify(left, right, mapping)
    if search:
        recovered, trace = graph.match(left, right)
        require(
            recovered == mapping and trace == cert["extracted"]["history"],
            "unreproducible correspondence",
        )
    require(
        collect.controls(left, right, mapping, pins, table)
        == cert["extracted"]["controls"],
        "mapping mutations",
    )
    links, signals = members(table, pins)
    require(
        links == cert["paths"] and set(cert["networks"]) == set(recount.CASES),
        "missing paths",
    )
    sets = {
        x + "_" + f: {
            name
            for p in links
            if p["status"] == "resolved" and p["trial"] == x
            for name in p[f]
        }
        for x in ("target", "common")
        for f in ("data", "clocks")
    }
    totals = {}
    exact = {}
    for k in recount.CASES:
        data = cert["networks"][k]
        base = info["records"][k]
        stats = data["stats"]
        model = data["model"]
        require(
            data["gds"] == base["gds"]
            and data["input_sha256"] == base["text_sha256"]
            and stats["fingers"] == base["elements"]["X"] == sum(left.values())
            and stats["signature"] == graph.multiset(right)
            and stats["nets"] == len(mapping)
            and stats["capacitor_rows"] == base["elements"]["C"]
            and stats["signs"] == base["signs"]
            and not stats["signs"].get("negative")
            and set(model["sources"]) == signals
            and len(model["floating"]) == stats["capacitor_only"]
            and not set(model["floating"]) & set(mapping.values()),
            "different extracted circuit",
        )
        passive_model = passive.Passive(model)
        totals[k] = {name: passive_model.solve(name) for name in sorted(signals)}
        if k in ("bare", "filler"):
            exact[k] = rational.reduce_network(model)
            for n, v in exact[k].items():
                lo, hi = totals[k][n]["floating"]
                require(lo <= v <= hi, "disjoint passive solutions")
        print(
            k, len(signals), "signals", len(passive_model.d), "free nodes", flush=True
        )
    detail = recount.changes_csv(mapping, totals, sets)
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["signal", "bare", "filler", "change", "sign", *sets])
    numeric = {}
    for name in sorted(signals):
        before, after = exact["bare"][name], exact["filler"][name]
        d = after - before
        numeric[name] = d
        lo, hi = recount.difference(
            totals["filler"][name], totals["bare"][name], "floating"
        )
        require(lo <= d <= hi, "change not enclosed")
        writer.writerow(
            [
                name,
                before,
                after,
                d,
                rational.sign(d),
                *[int(name in seq) for seq in sets.values()],
            ]
        )
    groups = {}
    for key, names in sets.items():
        maximum = max(abs(numeric[n]) for n in names)
        groups[key] = {
            "count": len(names),
            "exact": dict(Counter(rational.sign(numeric[n]) for n in names)),
            "maximum": str(maximum),
            "signals": sorted(n for n in names if abs(numeric[n]) == maximum),
            "bounded": {
                k: recount.compare(totals, names, k) for k in ("filler", "drawing")
            },
        }
    result = {
        "layout": cert["layout"],
        "source": cert["source"],
        "gds": info["records"]["filler"]["gds"],
        "units": "1e-24 F",
        "signals": len(signals),
        "groups": groups,
        "fingers": sum(left.values()),
        "nodes": len(mapping),
        "rejected": cert["extracted"]["controls"]["rejected"],
        "physical": False,
        "approved": False,
        "basis": "printed_passive_capacitors",
    }
    return {
        "summary.json": formatted(result),
        "signals.csv": detail,
        "exact.csv": output.getvalue().encode(),
    }


def derive(mode, blob, search):
    data = json.loads(blob)
    raw, info, table, receipt = inputs(mode)
    require(
        data["source"] == receipt["pin"]["commit"] and data["layout"] == mode,
        "wrong extraction source",
    )
    return solve(raw, info, table, data, search)


def run(mode, fetch=False):
    cert = collect.HERE.parents[1] / "build/loads"
    collect.generate(mode, cert, fetch)
    binary = gzip.decompress((cert / (mode + ".json.gz")).read_bytes())
    files = derive(mode, binary, True)
    OUTPUT.mkdir(exist_ok=False, parents=True)
    (OUTPUT / "network.json").write_bytes(binary)
    for name, value in files.items():
        (OUTPUT / name).write_bytes(value)
    print("VERIFIED_NETWORK", mode, digest(binary), digest(files["summary.json"]))


def local(mode, search=False, rebuild=None, fetch=False, admit=False):
    folder = STORE / mode
    meta = (folder / (STUDY + ".json")).read_bytes()
    require(
        digest(meta) == PINS.get(mode) or (admit and mode not in PINS),
        "unknown certificate",
    )
    packet = json.loads(meta)
    manifest = archives.check(packet, STUDY)
    binary = gzip.decompress((folder / "network.json.gz").read_bytes())
    files = derive(mode, binary, search)
    for key, value in files.items():
        require((folder / key).read_bytes() == value, "calculation changed " + key)
    require(
        manifest["files"]
        == {
            "audit/fourway/reports/" + k: digest(v)
            for k, v in {**files, "network.json": binary}.items()
        },
        "certificate origin",
    )
    if rebuild is not None:
        archives.raw(packet, STUDY, fetch)
        require(
            collect.generate(mode, rebuild, fetch) == digest(binary),
            "different reconstruction",
        )
    info = json.loads(files["summary.json"])
    print(
        "CHECK",
        mode,
        digest(meta),
        info["signals"],
        [(k, v["exact"]) for k, v in info["groups"].items()],
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("layout", choices=TRACKS)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--compute", action="store_true")
    cli.add_argument("--search", action="store_true")
    cli.add_argument("--admit", action="store_true")
    cli.add_argument("--rebuild", type=Path)
    a = cli.parse_args()
    if a.compute:
        run(a.layout, a.fetch)
    else:
        local(a.layout, a.search, a.rebuild, a.fetch, a.admit)
