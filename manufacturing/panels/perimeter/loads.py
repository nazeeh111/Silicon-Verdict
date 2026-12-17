"""Recompute per-network load changes for the chosen Metal2 setback."""

import argparse
import gzip
import json

from manufacturing import dsp_pex
from manufacturing.flat import network, proof
from manufacturing.loading import collect, passive, single
from manufacturing.records import digest, require

from . import check
from . import propose as p

OLD = "edge-four"
LEDGER = check.ROOT / "loads"
PIN = "8f31f1e36190a4ddbff9a195693d0804fafca3147f2db89cdba91fa2bbacf054"


def measured(summary, receipt, artifacts, placed, table):
    """Recheck every finger before using the prior placed-net correspondence."""
    ledger = single.STORE / OLD
    prior = (ledger / (single.STUDY + ".json")).read_bytes()
    require(digest(prior) == single.PINS[OLD], "prior certificate")
    body = gzip.decompress((ledger / "network.json.gz").read_bytes())
    require(
        digest(body)
        == json.loads(prior)["manifest"]["files"]["audit/fourway/reports/network.json"],
        "prior network digest",
    )
    cert = json.loads(body)
    _, signals = single.members(table, cert["ports"])
    require(digest(placed) == cert["pnl"], "changed placement")
    reference = proof.recover(cert["extracted"]["edges"])
    mapping = cert["extracted"]["nets"]
    cases = {}
    for name, row in summary["networks"].items():
        text = dsp_pex.unpack(json.loads(artifacts[p.PREFIX + name + ".json"]))
        require(digest(text.encode()) == row["text_sha256"], "changed network")
        circuit = network.Extracted(text)
        require(
            circuit.edges == reference
            and circuit.signs == row["signs"]
            and circuit.series == row["elements"]
            and not circuit.signs.get("negative"),
            "different device graph or counts",
        )
        model = passive.project(
            {s: mapping[s] for s in signals}, circuit.nodes, circuit.load
        )
        cases[name] = {
            "gds": row["gds"],
            "input_sha256": row["text_sha256"],
            "stats": circuit.summary(),
            "model": model,
        }
        if name == "bare":
            require(cases[name] == cert["networks"]["bare"], "changed baseline")
        print("NETWORK", name, len(mapping), row["elements"], flush=True)
        del circuit
    return {
        **cert,
        "networks": cases,
        "layout": "perimeter",
        "source": receipt["pin"]["commit"],
    }


def analyze(raw=False, fetch=False, record=False, search=False):
    require(
        not record or (PIN is None and (raw or fetch) and search),
        "record requires full reconstruction",
    )
    summary, receipt, _, artifacts = check.restore(raw, fetch)
    placed, _, table, _ = single.inputs(OLD)
    file = LEDGER / "network.json.gz"
    if artifacts:
        decoded = measured(summary, receipt, artifacts, placed, table)
        blob = collect.packed(decoded)
        if record:
            LEDGER.mkdir(parents=True, exist_ok=False)
            with file.open("xb") as out:
                out.write(blob)
        require(
            gzip.decompress(file.read_bytes()) == gzip.decompress(blob),
            "projected circuit drift",
        )
    binary = gzip.decompress(file.read_bytes())
    cert = json.loads(binary)
    require(
        (record or digest(binary) == PIN)
        and cert["layout"] == "perimeter"
        and cert["source"] == receipt["pin"]["commit"],
        "unbound certificate",
    )
    files = single.solve(placed, {"records": summary["networks"]}, table, cert, search)
    for k, v in files.items():
        path = LEDGER / k
        if record:
            with path.open("xb") as handle:
                handle.write(v)
        require(path.read_bytes() == v, "changed output " + k)
    print("LOADS", digest(binary), json.loads(files["summary.json"])["signals"], "HOLD")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for k in ("raw", "fetch", "record", "search"):
        cli.add_argument("--" + k, action="store_true")
    a = cli.parse_args()
    analyze(a.raw, a.fetch, a.record, a.search)
