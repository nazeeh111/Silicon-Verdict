"""Lossless, content-addressed captures from the two public Icarus runs."""

import argparse
import json
import zlib
from pathlib import Path

from asic.carrytile import probe
from asic.carrytile.density78 import audit as baseline
from asic.carrytile.density82 import audit as records
from asic.recurrence import archives
from bench.carrytile.targets import drive as inject
from manufacturing.records import digest, formatted, require, tree

from . import design, drive, routes
from . import vectors as V

PINS = {
    "six": {
        "run": "51978773395",
        "commit": "6af364bdb2ad833abb53eed85eacf955c74875b7",
        "manifest_sha256": "dde545174e2a40b1e0bdc468c202abfcaf9e3b85e721f894b5175148958c87df",
    },
    "transfer": {
        "run": "51978731647",
        "commit": "e4747dcfc3995189ac23736a1061d60c09b9b832",
        "manifest_sha256": "67057e17366b1d086f53cb7367d5655b22b73c0b45300a7104c8b547ea571433",
    },
}
SOURCE = "7edc8387603ec518ddfd90dc2ecdee3c42782db6"
DIR = design.HERE / "records"
PREFIX = "audit/carryline-reports/"
NAMES = ("reads.bin", "faults.bin", "result.json")


def stage(group):
    require(group in routes.GROUPS, "unknown experiment")
    return "tile-complement-" + group


def files(group):
    names = NAMES + (("basis.json",) if group == routes.TRANSFER else ())
    return {PREFIX + key + "-" + part for key in routes.GROUPS[group] for part in names}


def member(root, key, name, blob_hash):
    # All observed bit strings remain subject to their own manifest entry.
    # A repeated binary response may share bytes with another design.
    if name.endswith(".bin"):
        return root / "readouts" / (blob_hash + ".z")
    return root / key / (name + ".z")


def read(group, *, raw=False, fetch=False, record=False, root=DIR):
    pin = PINS[group]
    job = stage(group)
    path = root / (group + ".json")
    if record:
        if fetch:
            tree(pin["commit"], True)
        receipt, remote = archives.seal(pin["run"], pin["commit"], job)
    else:
        receipt = json.loads(path.read_bytes())
        remote = archives.raw(receipt, job, fetch) if raw or fetch else {}
    meta = archives.check(receipt, job)
    require(
        receipt["pin"] == pin
        and digest(formatted(meta)) == pin["manifest_sha256"]
        and meta["head_sha"] == SOURCE
        and set(meta["files"]) == files(group),
        "capture inventory",
    )
    # Verify every digest in the archive and any previous copy before writing.
    payloads = {}
    answer = {}
    for source, wanted in sorted(meta["files"].items()):
        name = source.removeprefix(PREFIX)
        dest = member(root, group, name, wanted)
        buf = remote[source] if remote else zlib.decompress(dest.read_bytes())
        require(
            digest(buf) == wanted and payloads.setdefault(dest, buf) == buf,
            "changed capture " + name,
        )
        if dest.exists():
            require(zlib.decompress(dest.read_bytes()) == buf, "different local bytes")
        answer[name] = buf
    if record:
        if path.exists():
            require(path.read_bytes() == formatted(receipt), "different receipt")
        for target, data in payloads.items():
            if not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open("xb") as f:
                    f.write(zlib.compress(data, 9))
        if not path.exists():
            with path.open("xb") as f:
                f.write(formatted(receipt))
    require(path.read_bytes() == formatted(receipt), "receipt encoding")
    return answer


def check_layout(group, mode, doc, base, normal, faults):
    routes.audit_basis(group, mode, base)
    observer = doc["simulator"]
    inputs = observer["sha256"]
    feed = V.streams()
    instances = doc["instances"]
    require(
        doc["schema"] == "sv-complement-capture-v1"
        and doc["group"] == group
        and doc["mode"] == mode
        and doc["decision"] == "HOLD"
        and doc["physical"] is doc["approved"] is False
        and doc["registration"] == drive.FROZEN
        and doc["freeze"] == drive.HASH
        and doc["basis"] == digest(formatted(base))
        and doc["net"] == inputs["chip.v"] == base["net"]
        and doc["bench"] == digest(probe.bench(base["names"]))
        and doc["normal"] == digest(normal)
        and doc["faults"] == digest(faults)
        and len(instances) == 64 == len(set(instances)),
        "layout, observer or forecast changed",
    )
    require(
        inputs["steps.hex"] == digest(feed["steps.hex"])
        and inputs["masks.hex"] == digest(feed["masks.hex"])
        and inputs["terminals.vh"] == digest(inject.terminals(instances))
        and inputs["stopped.sv"] == digest(V.bench())
        and f"-DSTEPS={V.COUNT}" in observer["compile"]
        and len(doc["pins"]) == len(doc["banks"]) == V.ORDERS,
        "stimulus drift",
    )
    return True


def captures(group, *, raw=False, fetch=False, netlists=False, root=DIR):
    data = read(group, raw=raw, fetch=fetch, root=root)
    if netlists and group == routes.TRANSFER:
        take, traces = baseline.inputs(
            routes.second, records.PIN, records.SOURCE, True, fetch
        )
    for mode in routes.GROUPS[group]:
        normal, faults, body = (data[mode + "-" + label] for label in NAMES)
        doc = json.loads(body)
        require(body == formatted(doc), "record encoding")
        if group == routes.ORIGINAL:
            base = routes.earlier(mode)
        else:
            base = json.loads(data[mode + "-basis.json"])
        check_layout(group, mode, doc, base, normal, faults)
        if netlists:
            net = routes.source(group, mode, fetch)
            require(
                digest(net) == doc["net"] and inject.registers(net) == doc["instances"],
                "physical register names",
            )
            if group == routes.TRANSFER:
                fresh = routes.baseline(mode, net, traces, take)
                require(
                    all(base[k] == val for k, val in fresh.items()),
                    "basis disagrees with routed gates",
                )
        yield mode, doc, base, normal, faults


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--netlists", action="store_true")
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    cli.add_argument("--root", type=Path, default=DIR)
    args = cli.parse_args()
    require(V.verify() == drive.HASH, "changed predictions")
    for group in routes.GROUPS:
        if args.record:
            read(group, record=True, fetch=args.fetch, root=args.root)
        for mode, doc, base, normal, faults in captures(
            group,
            raw=args.raw,
            fetch=args.fetch and not args.record,
            netlists=args.netlists,
            root=args.root,
        ):
            print(
                group,
                mode,
                len(base["names"]),
                "pins",
                len(normal),
                len(faults),
                doc["simulator"]["changed"],
                "reported changes",
                flush=True,
            )


if __name__ == "__main__":
    main()
