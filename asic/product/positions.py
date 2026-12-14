"""One uncut gate exercise for every eligible launch/output and method pair."""

import argparse
import gzip
import json
import re
import tempfile
from pathlib import Path

from benchmark.product.sources import dump, need, put, sha

from . import (
    chains,
    coverage,
    device,
    feasibility,
    integrated,
    pairs,
    pincheck,
    preflight,
    projection,
)

PATH = coverage.OUTPUT / "mapped-pins.json.gz"
PIN = "9734e0c5fd9cf999fd81180c4640c282fb7bd83e23f861fa10d67248beac6423"


ROUTED_PIN = "5c99f2370c6455d54123447e6a8e2af8ee293c9d7771be684274a34b21c10f81"


def collect(circuit):
    for l, bit, data, _, records, masks, overlap, six in chains.windows(circuit):
        if bit == 0:
            found = []
        for (i, j), words in overlap.items():
            if not words:
                continue
            u = pairs.first(words)
            scheduled = {
                **pairs.answer(u, u ^ (1 << l)),
                "launch": l,
                "bit": bit,
                "pair": [i, j],
            }
            rows = []
            for bank in (*chains.banks(i), *chains.banks(j)):
                (path,) = [p for p in records[bank] if p.mask >> u & 1]
                row = chains.describe_one(
                    circuit.words[bank], bit, l, data[bank], path, u
                )
                need(
                    feasibility.direct(row, data[bank])[-1] == path.mask,
                    "direct pin support",
                )
                rows.append(row)
            found.append({**scheduled, "rows": rows})
        if bit == 15:
            yield found


def replay(full=False, record=False, routed=False, fetch=False):
    if routed:
        from . import delivery
        from . import routed as record_module

        net = record_module.read()["net"].encode()
        if full or fetch or record:
            need(delivery.record("mask", fetch)[1] == net, "different route")
        base = projection.replay("mask")["grid"]
        target = PATH.with_name("mask-pins.json.gz")
        pin = ROUTED_PIN
    else:
        info = gzip.decompress(preflight.BUNDLE.read_bytes())
        need(sha(info) == preflight.PIN, "preflight provenance")
        net = json.loads(info)["mapped.v"].encode()
        base = projection.replay()["grid"]
        target = PATH
        pin = PIN
    if full or record:
        device.BUILD.mkdir(parents=True, exist_ok=True)
        holder = Path(tempfile.mkdtemp(dir=device.BUILD, prefix="probe-all-"))
        records = []
        for n, case in enumerate(collect(integrated.Circuit(net.decode()))):
            records.append(
                {"vectors": case, "proof": pincheck.run(net, case, holder / str(n))}
            )
        body = dump(records)
        if record and not target.exists():
            put(target, gzip.compress(body, mtime=0))
        need(body == gzip.decompress(target.read_bytes()), "different gate behavior")
    body = gzip.decompress(target.read_bytes())
    need(sha(body) == pin or (record and pin is None), "unknown exercise")
    data = json.loads(body)
    observed = []
    tests = reads = pins = 0
    for r in data:
        mark = pincheck.check(net, r["vectors"], r["proof"])
        stats = re.fullmatch(r"PASS trials=(\d+) reads=(\d+) pins=(\d+)", mark)
        need(stats, "coverage mark")
        tests += int(stats[1])
        reads += int(stats[2])
        pins += int(stats[3])
        for example in r["vectors"]:
            i, j = example["pair"]
            need(
                [v["lane"] for v in example["rows"]]
                == [*chains.banks(i), *chains.banks(j)],
                "wrong copies",
            )
            observed.append((example["launch"], example["bit"], i, j))
    want = [
        (r["launch"], r["bit"], i, j)
        for r in base
        for i, j in chains.COMPARISONS
        if r["strict"][f"pair{i}{j}"]
    ]
    need(
        len(data) == 16
        and observed == want
        and tests == len(want)
        and reads == tests * 128,
        "position list",
    )
    print("PINTEST", sha(body), tests, reads, pins)
    return data


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("live", "record", "fetch", "routed"):
        p.add_argument("--" + k, action="store_true")
    a = p.parse_args()
    if a.fetch:
        from benchmark.product import asic

        asic.flow.pdk(True)
    replay(a.live or a.fetch, a.record, a.routed, a.fetch)
