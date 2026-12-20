"""Verify all 18 original files and recover their common bytes only after comparison."""

import argparse
import gzip
import json

from asic.recurrence import archives
from manufacturing.records import formatted

from . import proof, read, simulate
from .read import digest, require


def recover(fetch=False, bind=False):
    simulate.verify(fetch)
    inputs = simulate.stimulus()
    stamps = {name: digest(data) for name, data in inputs.items()}
    outputs = {}
    reference = None
    for group, pin in proof.PINS.items():
        if fetch:
            # Obtain the complete evidence tree and validate every original file.
            receipt = json.loads((proof.ROOT / (group + "-archive.json")).read_bytes())
            files = archives.raw(receipt, proof.STAGE, True)
        else:
            receipt, files = archives.seal(pin["run"], pin["commit"], proof.STAGE)
        expected = proof.check_receipt(receipt, group)
        outputs[group + "-archive.json"] = formatted(receipt)
        for mode in read.GROUPS[group]:
            name = mode + ".json"
            meta = files[proof.PREFIX + name]
            outputs[name] = meta
            rtl = simulate.stage.rtl(mode).encode()
            net = simulate.delivery.gates(mode, fetch)
            for model in read.MODELS:
                raw = files[proof.PREFIX + f"{mode}-{model}.bin"]
                code = net if model == "routed" else rtl
                _, commands = simulate.sources(model, code, inputs)
                report = read.analyze(raw)
                doc = proof.decode_record(mode, meta, raw, expected, stamps)
                observed = doc["views"][model]
                require(
                    all(observed[k] == v for k, v in commands.items()),
                    "source or compile line differs",
                )
                if reference is None:
                    reference = raw
                    outputs["findings.json"] = formatted(report)
                require(
                    reference == raw and formatted(report) == outputs["findings.json"],
                    "simulation disagreement",
                )
                print(mode, model, len(raw), digest(raw), flush=True)

    if bind:
        proof.ROOT.mkdir(exist_ok=True)
    blob = proof.ROOT / "banks.bin.gz"
    if bind and not blob.exists():
        simulate.save(blob, gzip.compress(reference, compresslevel=9, mtime=0))
    require(gzip.decompress(blob.read_bytes()) == reference, "different raw bytes")
    for name, value in outputs.items():
        p = proof.ROOT / name
        if bind and not p.exists():
            simulate.save(p, value)
        require(p.read_bytes() == value, "different stopped result " + name)
    proof.check()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--bind", action="store_true", help=argparse.SUPPRESS)
    group.add_argument("--fetch", action="store_true")
    opts = cli.parse_args()
    recover(opts.fetch, opts.bind)
