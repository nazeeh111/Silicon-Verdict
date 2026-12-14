"""Check actual shared acquisitions against the original gate-level implementation."""

import gzip
import re
from argparse import ArgumentParser
from collections import defaultdict
from pathlib import Path

from asic.product import chains, feasibility, integrated, pairs, pincheck, routed
from bench.model import digest, dumps, loads, require, sha

from . import incidence, verify

STORE = incidence.HERE / "pins"
PINS = {
    "directed": "04a8890f9af6279df1c11e74d58abac02379b63202d220ab810422aa385cfa8b",
    "position": "37860031e36dd9188b877aaa3fa1ae0867497721f8f9b2d8bb1e53516b04259f",
}
SUITES = ("position", "directed")


def obligations(mode, request, domains):
    """Assign each requirement exactly once, to the first selected command that covers it."""
    table = {u: [] for u in request["commands"]}
    for col, bits in sorted(domains.items()):
        u = next(j for j in table if bits & (1 << j))
        order = col if mode == "position" else col // 2
        bit = order // 3
        first, last = incidence.PAIRS[order % 3]
        table[u].append([bit, first, last])
    require(all(table.values()), "redundant command")
    return table


def key(mode, launch, start):
    return f"{mode}-{launch:02d}" + ("" if start is None else f"-{start}")


def project():
    require(verify.PIN == sha(verify.SAMPLES), "unknown schedule")
    doc = loads(verify.SAMPLES.read_bytes())
    design = {}
    for mode, launch, start, inputs in incidence.cases(incidence.read()):
        (case,) = [
            r
            for r in doc["cases"][mode]
            if r["launch"] == launch and r["start"] == start
        ]
        design[key(mode, launch, start)] = {
            "mode": mode,
            "launch": launch,
            "start": start,
            "dut": obligations(mode, case, inputs),
        }
    return design


def expected(descriptor, u):
    targets = descriptor["dut"][u]
    launch = descriptor["launch"]
    v = u ^ (1 << launch)
    return {
        **pairs.answer(u, v),
        "launch": launch,
        "bit": targets[0][0],
        "targets": targets,
    }


def entries(circuit, descriptor, regions, levels):
    batch = []
    launch = descriptor["launch"]
    for u, targets in descriptor["dut"].items():
        paths = []
        for bit, i, j in targets:
            for lane in (*chains.banks(i), *chains.banks(j)):
                (p,) = [
                    candidate
                    for candidate in regions[bit][lane]
                    if candidate.mask & (1 << u)
                ]
                row = chains.describe_one(
                    circuit.words[lane], bit, launch, levels[lane], p, u
                )
                require(
                    feasibility.direct(row, levels[lane])[-1] == p.mask,
                    "altered path support",
                )
                paths.append(row)
        batch.append(dict(expected(descriptor, u), rows=paths))
    return batch


def fresh(path):
    from characterization import library

    library.verify()
    verify.check()
    net = routed.read()["net"].encode()
    batches = project()
    circuit = integrated.Circuit(net.decode())
    path.mkdir(exist_ok=False, parents=True)
    for launch, bit, data, _, records, *_ in chains.windows(circuit):
        if bit == 0:
            bank = []
        bank.append(records)
        if bit == 15:
            for label, item in batches.items():
                if item["launch"] == launch:
                    print("Run", label, flush=True)
                    records = entries(circuit, item, bank, data)
                    result = pincheck.run(net, records, path / label, grouped=True)
                    body = {"vectors": records, "proof": result}
                    with (path / (label + ".json.gz")).open("xb") as out:
                        out.write(
                            gzip.compress(
                                dumps(body).encode(), compresslevel=6, mtime=0
                            )
                        )


def replay_row(net, records, descriptor):
    rows = records["vectors"]
    require([r["u"] for r in rows] == list(descriptor["dut"]), "wrong subset")
    for item in rows:
        require(
            dumps({k: v for k, v in item.items() if k != "rows"})
            == dumps(expected(descriptor, item["u"])),
            "position substitution",
        )
    return pincheck.check(net, rows, records["proof"], grouped=True)


def summarize(data, inputs, mode):
    net = routed.read()["net"].encode()
    totals = defaultdict(int)
    require(
        set(data) == {k for k, v in inputs.items() if v["mode"] == mode},
        "incomplete batches",
    )
    for label, body in sorted(data.items()):
        result = replay_row(net, body, inputs[label])
        n, reads, ns = map(
            int,
            re.fullmatch(r"PASS trials=(\d+) reads=(\d+) pins=(\d+)", result).groups(),
        )
        totals["trials"] += n
        totals["bus_reads"] += reads
        totals["pins"] += ns
        totals["faults"] += 1
        totals["requirements"] += sum(len(v["targets"]) for v in body["vectors"])
    want = loads(verify.TABLE.read_bytes())["summary"][mode]
    require(
        totals["requirements"] == want["required"]
        and totals["faults"] == want["groups"]
        and totals["trials"] == want["commands"]
        and totals["bus_reads"] == totals["trials"] * 128,
        "unexpected totals",
    )
    return dict(totals)


def trial(mode, inputs, folder=None, admit=False):
    dst = STORE / (mode + ".json.gz")
    if folder:
        rows = {
            label: loads(gzip.decompress((folder / (label + ".json.gz")).read_bytes()))
            for label, d in inputs.items()
            if d["mode"] == mode
        }
        payload = (dumps(rows) + "\n").encode()
        if admit:
            require(mode not in PINS, "immutable")
            STORE.mkdir(exist_ok=True)
            with dst.open("xb") as out:
                out.write(gzip.compress(payload, mtime=0))
        require(payload == gzip.decompress(dst.read_bytes()), "different trial log")
    body = gzip.decompress(dst.read_bytes())
    h = digest(body)
    require(h == PINS.get(mode) or admit and mode not in PINS, "changed observations")
    table = summarize(loads(body), inputs, mode)
    print("VERIFIED", mode, h, table, flush=True)
    return table


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--simulate", type=Path)
    cli.add_argument("--folder", type=Path)
    cli.add_argument("--admit", action="store_true")
    a = cli.parse_args()
    if a.simulate:
        require(not a.folder and not a.admit, "separate acquisition")
        fresh(a.simulate)
    else:
        verify.check()
        inputs = project()
        for mode in SUITES:
            trial(mode, inputs, a.folder, a.admit)


if __name__ == "__main__":
    main()
