"""Bind each capacitor column to transistor terminals and settled path pins."""

import argparse
import gzip
import json
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from asic.mixed import design
from asic.recurrence import archives
from characterization.library import CMOS, FIVE, check_files
from manufacturing import dsp_pex
from manufacturing.devices import schematic
from manufacturing.devices.sources import PNL
from manufacturing.flat import graph, network
from manufacturing.panels import bounds, extract, vault
from manufacturing.records import digest, require

from . import passive

HERE = Path(__file__).resolve().parent


def inputs(mode):
    if mode not in bounds.MATCHED:
        from . import single

        return single.inputs(mode)
    require(mode in bounds.MATCHED, "layout")
    paths = design.HERE / "records" / mode
    result = json.loads((paths / "result.json").read_bytes())
    data = vault.read(mode)
    manifest = data[f"signoff/{mode}-manifest.json"]
    require(
        digest(manifest) == result["release"]["run_receipt"]["manifest_sha256"], "run"
    )
    name = json.loads(manifest)["files"][PNL]
    with ZipFile(BytesIO(data["signoff/records.zip"])) as z:
        source = z.read(name)
    info = extract.verify(mode)
    chains = (paths / "chains.json").read_bytes()
    require(
        digest(source) == name
        and result["release"]["gds_sha256"] == info["records"]["bare"]["gds"]
        and digest(chains) == result["graph"]
        and info["physical"] is info["approved"] is False,
        "different physical design",
    )
    archive = json.loads((bounds.BASE / mode / (extract.STAGE + ".json")).read_bytes())
    return source, info, json.loads(chains), archive


def members(rows, pins):
    if rows.get("origin") == "one_tile":
        from . import single

        return single.members(rows, pins)
    groups = []
    signals = set()
    cases = rows["tests"]
    require(
        set(cases) == {"target", *(f"draw{n}" for n in range(8))}, "registered cases"
    )
    for tag, entries in cases.items():
        require(len(entries) == 8, "eight lanes")
        for j, entry in enumerate(entries):
            require(entry["lane"] == j, "lane order")
            item = {"trial": tag, "lane": j}
            if "path" not in entry:
                require(
                    entry["status"] == "unresolved" and j not in rows["stable"][tag],
                    "unsupported",
                )
                groups.append({**item, "status": "unresolved"})
                continue
            path = entry["path"]
            require(
                path
                and path[0][2] == entry["launch_q"]
                and path[-1][3] == entry["capture_d"]
                and j in rows["stable"][tag],
                "endpoint binding",
            )
            nets = []
            for net, _, start, stop in path:
                require(
                    pins[start] == pins[stop] == net,
                    "wire drift " + net + " " + start + " " + pins[start],
                )
                nets.append(net)
            clocks = [
                pins[path[at][field].split("/")[0] + "/CLK"]
                for at, field in ((0, 2), (-1, 3))
            ]
            groups.append(
                {**item, "status": "resolved", "data": nets, "clocks": clocks}
            )
            signals.update(nets + clocks)
    require(sum(q["status"] == "resolved" for q in groups) == 69, "routing coverage")
    return groups, signals


def controls(left, right, mapping, pins, rows):
    """Apply one transistor edit at a time to an otherwise identical circuit."""
    a = rows["tests"]["target"][0]
    d, q = [pins[a[k]] for k in ("capture_d", "launch_q")]
    require(q != d and d not in graph.PORTS and q not in graph.PORTS, "state witnesses")
    channel = next(k for k in sorted(left) if k[3] == d)
    failed = {}
    for error in ("gate", "width", "swap"):
        altered = left.copy()
        witness = mapping.copy()
        if error == "swap":
            witness[d], witness[q] = witness[q], witness[d]
        else:
            k = list(channel)
            if error == "gate":
                k[3] = "VGND"
            else:
                k[2] += 5
            altered.subtract({channel: 1})
            altered = +altered
            altered[tuple(k)] += 1
        try:
            graph.verify(altered, right, witness)
        except ValueError as e:
            require(
                str(e)
                in (
                    "MOS connectivity, width, length, model or multiplicity",
                    "not a port-preserving bijection",
                ),
                "other rejection",
            )
            failed[error] = str(e)
        else:
            raise ValueError("accepted " + error)
    return {"channel": list(channel), "d": d, "q": q, "rejected": failed}


def rows(m):
    return [[*t, n] for t, n in sorted(m.items())]


def packed(obj):
    return gzip.compress(
        json.dumps(
            obj,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
            allow_nan=False,
        ).encode(),
        compresslevel=6,
        mtime=0,
    )


def generate(mode, out, fetch=False):
    check_files(FIVE, fetch, CMOS)
    source, info, paths, receipt = inputs(mode)
    left, pins, desc = graph.schematic_graph(source, schematic.DEFAULT.read_bytes())
    groups, nets = members(paths, pins)
    print(
        "Inputs",
        mode,
        len(nets),
        len(graph.nodes(left)),
        sum(left.values()),
        flush=True,
    )
    raw = archives.raw(receipt, extract.STAGE, fetch)
    observed = {}
    base = None
    cases = {}
    for key in network.CASES:
        row = info["records"][key]
        text = dsp_pex.unpack(json.loads(raw[extract.PREFIX + key + ".json"]))
        require(digest(text.encode()) == row["text_sha256"], "unmatched SPICE")
        cur = network.Extracted(text)
        require(
            cur.series == row["elements"]
            and cur.signs == row["signs"]
            and "negative" not in cur.signs,
            "term or sign inconsistency",
        )
        print(mode, key, "Parsed", cur.summary(), flush=True)
        nmap, progress = graph.match(left, cur.edges)
        graph.verify(left, cur.edges, nmap)
        controls_now = controls(left, cur.edges, nmap, pins, paths)
        model = passive.project({k: nmap[k] for k in nets}, cur.nodes, cur.load)
        print(
            mode,
            key,
            "Matched",
            len(nmap),
            len(progress),
            "rounds",
            len(model["mutual"]),
            "internal links",
            flush=True,
        )
        if base is None:
            base = (cur.edges, nmap)
            observed = {
                "edges": rows(cur.edges),
                "nets": nmap,
                "history": progress,
                "controls": controls_now,
            }
        else:
            require(
                base == (cur.edges, nmap)
                and progress == observed["history"]
                and observed["controls"] == controls_now,
                "different transistor graph or labels between exports",
            )
        cases[key] = {
            "gds": row["gds"],
            "input_sha256": row["text_sha256"],
            "stats": cur.summary(),
            "model": model,
        }
        del cur, text
    cert = {
        "approved": False,
        "physical": False,
        "layout": mode,
        "pnl": digest(source),
        "plan": digest(
            (HERE / ("plan.md" if mode in bounds.MATCHED else "single.md")).read_bytes()
        ),
        "cells": desc,
        "placed": rows(left),
        "ports": pins,
        "extracted": observed,
        "networks": cases,
        "source": receipt["pin"]["commit"],
        "paths": groups,
    }
    out.mkdir(exist_ok=True, parents=True)
    dest = out / (mode + ".json.gz")
    blob = packed(cert)
    with dest.open("xb") as f:
        f.write(blob)
    identity = digest(gzip.decompress(blob))
    print("CERTIFICATE", mode, len(blob), identity, flush=True)
    return identity


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("layout", choices=bounds.MATCHED)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--fetch", action="store_true")
    args = cli.parse_args()
    generate(args.layout, args.out, args.fetch)
