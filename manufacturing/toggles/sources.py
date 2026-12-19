"""Reopen each of five public SPICE exports and verify topology before reuse."""

import argparse
import gzip
import json
from decimal import Decimal
from pathlib import Path

from asic.recurrence import archives
from characterization.library import CMOS, FIVE, check_files
from manufacturing import dsp_pex
from manufacturing.devices import schematic
from manufacturing.flat import graph, network, proof
from manufacturing.loading import collect, passive, single
from manufacturing.panels import extract
from manufacturing.panels.corners import physical, verify_physical
from manufacturing.panels.perimeter import check, propose
from manufacturing.records import digest, formatted, require

from . import gates

FAMILY = {"four": ("210", "285", "325"), "exchange4": ("prior", "revised")}
BASELINE = {"four": "edge-four", "exchange4": "fine-exchange4"}
NUMBERS = {
    "210": ("387f06128da61e92", "17051.81411"),
    "285": ("cd5b0247e40b8abb", "17046.77819"),
    "325": ("f1c9643cc765e151", "17049.00236"),
    "prior": ("2c2a958d5e7570d7", "17405.14107"),
    "revised": ("a67ae35b0bff96b1", "17404.65960"),
}
SCHEMA = "sv-switch-v1"


def reports(key):
    """Closed candidate set. Evidence for a later layout cannot silently replace it."""
    if key in ("210", "prior"):
        label = "edge-four" if key == "210" else "fine-exchange4"
        summary = extract.verify(label)
        _, folder, _ = extract.stage(label)
        stage, prefix = extract.STAGE, extract.PREFIX
        pin = json.loads((folder / (stage + ".json")).read_bytes())
        control = json.loads((folder / "density.json").read_bytes())["copy"]
        matches = control["lvs"]["outcomes"]
        rules = control["rules"]
        rows = summary["records"]
    elif key == "285":
        stage, prefix = propose.STAGE, propose.PREFIX
        require(
            digest((check.ROOT / (stage + ".json")).read_bytes()) == check.PIN,
            "perimeter receipt",
        )
        data, pin = archives.read(stage, check.BODY, prefix=prefix, root=check.ROOT)
        control, summary = data["checks.json"], data["summary.json"]
        require(summary["edge_nm"] == 285, "perimeter selection")
        matches = {k: v["match"] for k, v in control["devices"].items()}
        rules = control["rules"]
        rows = summary["networks"]
    elif key in ("325", "revised"):
        label = "rim" if key == "325" else "exchange4"
        stage, prefix = physical.STAGE, physical.PREFIX
        control, summary, pin = verify_physical.read(label)
        verify_physical.verdict(label, summary["header"], control, summary["status"])
        verify_physical.networks(summary, summary["header"]["streams"])
        matches = summary["status"]["device_matches"]
        rules = control["rules"]
        rows = summary["networks"]
    else:
        raise ValueError("unknown diagnostic")
    header = summary.get("header", summary)
    sha, total = NUMBERS[key]
    require(
        header["physical"] is header["approved"] is False
        and header["decision"] == "HOLD"
        and rules["gds"] == rows["filler"]["gds"]
        and rules["gds"].startswith(sha)
        and rules["markers"] == 0
        and rules["violations"] == {}
        and rules["checks"] == ["main", "antenna", "density", "sg13cmos5l_maximal"]
        and formatted(matches) == formatted(verify_physical.EXPECTED)
        and summary["numeric"]["filler"]["sum_fF"] == total,
        "unqualified or substituted network " + key,
    )
    return pin, stage, prefix, rows


def prior(mode, placed):
    label = BASELINE[mode]
    root = single.STORE / label
    payload = (root / (single.STUDY + ".json")).read_bytes()
    require(digest(payload) == single.PINS[label], "prior correspondence receipt")
    body = gzip.decompress((root / "network.json.gz").read_bytes())
    require(
        digest(body)
        == json.loads(payload)["manifest"]["files"][
            "audit/fourway/reports/network.json"
        ],
        "prior network",
    )
    ref = json.loads(body)
    require(
        ref["layout"] == label
        and ref["pnl"] == digest(placed)
        and ref["approved"] is ref["physical"] is False,
        "prior placement",
    )
    left = proof.recover(ref["placed"])
    right = proof.recover(ref["extracted"]["edges"])
    mapping = ref["extracted"]["nets"]
    graph.verify(left, right, mapping)
    return ref, left, right, mapping


def topology(mode, placed, drivers, fetch):
    filename = "spice/sg13cmos5l_stdcell.spice"
    check_files({**FIVE, "files": {filename: FIVE["files"][filename]}}, fetch, CMOS)
    ref, left, right, mapping = prior(mode, placed)
    rebuilt, pins, _ = graph.schematic_graph(placed, schematic.DEFAULT.read_bytes())
    require(rebuilt == left and pins == ref["ports"], "schematic expansion")
    require(
        all(ref["ports"][p] == name for name, p in drivers.items()), "different driver"
    )
    return ref, right, {k: mapping[k] for k in drivers}


def edge_project(terms, nodes, edges):
    """In addition to the floating block retain direct active-to-active edges."""
    names = sorted(terms)
    lookup = {terms[k]: j for j, k in enumerate(names)}
    require(len(lookup) == len(names), "aliased terminals")
    body = passive.project(terms, nodes, edges)
    direct = []
    for (a, b), v in edges.items():
        if v and a in lookup and b in lookup:
            u, w = sorted((lookup[a], lookup[b]))
            direct.append([u, w, v])
    body["direct"] = sorted(direct)
    return body


def metadata(key, ref):
    pin, stage, prefix, rows = reports(key)
    bare = rows["bare"]
    first = ref["networks"]["bare"]
    require(
        first["gds"] == bare["gds"] and first["input_sha256"] == bare["text_sha256"],
        "different bare input " + key,
    )
    total = int(Decimal(NUMBERS[key][1]) * 10**9)
    row = rows["filler"]
    return (
        {
            "source": pin["pin"]["commit"],
            "gds": row["gds"],
            "spice": row["text_sha256"],
            "printed_total": total,
            "bare": bare["text_sha256"],
            "signs": row["signs"],
            "elements": row["elements"],
        },
        pin,
        stage,
        prefix,
    )


def recover(key, ref, right, terms, fetch):
    meta, pin, stage, prefix = metadata(key, ref)
    raw = archives.raw(pin, stage, fetch)
    text = dsp_pex.unpack(json.loads(raw[prefix + "filler.json"]))
    require(digest(text.encode()) == meta["spice"], "SPICE stream")
    device = network.Extracted(text)
    require(
        device.edges == right
        and device.signs == meta["signs"]
        and not device.signs["negative"]
        and device.series == meta["elements"]
        and sum(device.load.values()) == meta["printed_total"],
        "device connectivity or value",
    )
    print(
        key,
        len(device.nodes),
        "device nodes",
        device.series,
        "netlist components",
        flush=True,
    )
    return {**meta, "projection": edge_project(terms, device.nodes, device.load)}


def build(mode, fetch):
    gates.verify_logic(fetch)
    net, placed, _ = gates.inputs(mode)
    planes, drivers, owners = gates.terminal_data(mode, net)
    ref, right, terms = topology(mode, placed, drivers, fetch)
    cases = {k: recover(k, ref, right, terms, fetch) for k in FAMILY[mode]}
    return {
        "schema": SCHEMA,
        "basis": "printed model capacitors",
        "approved": False,
        "physical": False,
        "assignment": mode,
        "plan": gates.PLAN,
        "placed": digest(placed),
        "net": digest(net),
        "gate_response": gates.key(planes),
        "drivers": drivers,
        "owners": owners,
        "cases": cases,
    }


def verify(mode, binary):
    data = json.loads(binary)
    net, placed, _ = gates.inputs(mode)
    ref, _, _, _ = prior(mode, placed)
    require(
        data["schema"] == SCHEMA
        and data["assignment"] == mode
        and data["plan"] == gates.PLAN
        and data["physical"] is data["approved"] is False
        and data["net"] == digest(net)
        and data["placed"] == digest(placed)
        and set(data["cases"]) == set(FAMILY[mode])
        and len(data["drivers"]) == gates.COUNTS[mode]
        and all(ref["ports"][p] == k for k, p in data["drivers"].items()),
        "candidate census",
    )
    for key, case in data["cases"].items():
        meta, *_ = metadata(key, ref)
        require(
            case == {**meta, "projection": case["projection"]}
            and set(case["projection"]["sources"]) == set(data["drivers"]),
            "network provenance",
        )
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=FAMILY)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    require(not args.out.exists(), "choose a fresh projection file")
    data = build(args.mode, args.fetch)
    compressed = collect.packed(data)
    body = gzip.decompress(compressed)
    require(verify(args.mode, body) == data, "lossy projection")
    args.out.parent.mkdir(exist_ok=True, parents=True)
    with args.out.open("xb") as f:
        f.write(compressed)
    print(args.mode, digest(body), len(body), "decoded bytes")


if __name__ == "__main__":
    main()
